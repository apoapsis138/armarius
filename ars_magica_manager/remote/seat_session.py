"""A Player's Remote seat as the desktop uses it: one call at a time, each
waiting for its answer, on the connection's own thread (bridge.py).

It joins (redeem an Invite, wait for the Storyguide, sign in), reads the
saga and sends changes, and connects again by itself when the connection
drops. To do that without asking for the passcode again it keeps the
passcode's derived key (its scrypt digest under the host's salt) in memory
for as long as this session lasts; it is never written anywhere, and the
passcode itself is not kept at all.

Pattern: Facade over the client's conversation (client.py), and the
player's half of the Remote Proxy (saga_store.py).
"""

from __future__ import annotations

import asyncio
import contextlib
import random
import secrets
from collections.abc import Callable, Coroutine, Generator
from typing import Any

from .. import (
    aegis_invites,
    chronicle,
    fight_turns,
    handout_arrangement,
    picture_files,
    players,
    references,
    table_rolls,
    tribunal_proxies,
)
from ..models import Saga, Session
from ..rules import dice as dice_rules
from ..saga_store import NotSaved
from ..undo_season import Undo
from .bridge import TIMEOUT, LoopThread
from .client import (
    ActRefused,
    AegisRefused,
    ChangeNotSaved,
    ChronicleRefused,
    MessageRefused,
    NoCredential,
    ProxyRefused,
    RemoteClient,
    RollRefused,
    SceneRefused,
    ShowRefused,
    SignInError,
    UnreadableReply,
    new_device_secret,
)
from .secure import ChannelError
from .vault import DeviceVault
from .words import device_words, host_words, two_lines

#: A picture is waited for this long (seconds) for the host's answer, plus
#: PICTURE_WAIT_PER_MB for each megabyte the answer says is coming: a big map
#: over a slow tunnel still arrives. The wait is on the pictures' own thread
#: (picture_files.HeldPictures), never the window's.
PICTURE_WAIT = 4.0
PICTURE_WAIT_PER_MB = 1.0


def picture_wait(size: int) -> float:
    """How long a picture of `size` bytes is waited for, all told."""
    return PICTURE_WAIT + PICTURE_WAIT_PER_MB * size / picture_files.MB


#: A picture sent up is waited for this long, plus UPLOAD_WAIT_PER_MB for
#: each megabyte: a home connection sends far slower than it fetches.
UPLOAD_WAIT = 10.0
UPLOAD_WAIT_PER_MB = 6.0


def upload_wait(size: int) -> float:
    """How long sending a picture of `size` bytes up is waited for."""
    return UPLOAD_WAIT + UPLOAD_WAIT_PER_MB * size / picture_files.MB


class InviteRefused(Exception):
    """The host didn't take the Invite: unknown, used or expired."""


class SeatEnded(Exception):
    """This device's seat has ended: revoked, expired, or the host key
    rotated. The Player needs a new Invite."""


class NeedsPasscode(Exception):
    """A reconnect needs the passcode again (it changed on the host)."""


#: Seconds before a dropped Chronicle connection is tried again.
CHRONICLE_RETRY = 3.0
#: The longest one exchange on the game's connection may take: reading or
#: sending the whole saga, or sending up the largest picture.
LONGEST_TURN = max(
    120.0, upload_wait(max(kind.cap for kind in picture_files.KINDS.values()))
)
#: What a seat is told when the host's answer to a picture can't be read.
HOST_DIDNT_TAKE = "The host didn't take the picture."
#: Turns a connection's opening takes: connecting, then greeting.
OPEN_TURNS = 2
#: The longest closing a connection is waited for.
CLOSE_WAIT = 5.0
#: The longest a roll may hold the window.
ROLL_WAIT = 8.0
#: The longest reading a played Session or an arrangement may hold the
#: window: a lost host must not freeze the seat for long.
OPEN_WAIT = 12.0


@contextlib.contextmanager
def _seat_ends_if_refused() -> Generator[None]:
    """SeatEnded for a sign-in the host refuses outright: it no longer
    knows this device (the one refusal it gives a credential it won't
    take)."""
    try:
        yield
    except SignInError as error:
        if error.kind == "refused":
            raise SeatEnded("This device's seat has ended.") from error
        raise


class SeatSession:
    """A Player's conversation with one host."""

    def __init__(
        self,
        url: str,
        pin: str,
        vault: DeviceVault | None = None,
        loop: LoopThread | None = None,
    ) -> None:
        self.url, self.pin = url, pin
        self.vault = vault or DeviceVault()
        self._loop = loop or LoopThread()
        self._client: RemoteClient | None = None
        #: Held for each exchange on `_client` (`_in_turn`).
        self._turn = asyncio.Lock()
        #: The passcode's derived key under each salt the host has sent,
        #: for this session only.
        self._keys: dict[bytes, bytes] = {}
        self.host_version = ""
        #: Who this device signed in as, once it has.
        self.player_name = ""
        #: The Chronicle's events connection, while it runs (on the loop).
        self._follow_task: asyncio.Task[None] | None = None
        #: The host's pictures, as every page at this seat reads them.
        self.pictures = picture_files.HeldPictures(self.picture)

    # -- the connection --------------------------------------------------------

    def _talk(self) -> RemoteClient:
        if self._client is None:
            raise ConnectionError("Not connected.")
        return self._client

    def _exchange[T](
        self,
        work: Callable[[RemoteClient], Coroutine[Any, Any, T]],
        timeout: float = TIMEOUT,
    ) -> T:
        """`work` on the game's connection, in its turn (`_in_turn`), given
        `timeout` seconds once its turn comes; ConnectionError at once with
        none open."""
        self._talk()
        # A backstop only: the longest turn ahead, then this one's own.
        return self._loop.run(
            self._in_turn(work, timeout), timeout=LONGEST_TURN + timeout
        )

    async def _in_turn[T](
        self,
        work: Callable[[RemoteClient], Coroutine[Any, Any, T]],
        timeout: float,
    ) -> T:
        """`work` on the game's connection, alone, within `timeout` seconds
        of its turn coming: the window's sync and the pictures' thread both
        talk on it, and a request's reply (with any parts that follow it)
        must be read by the one that asked. Each waits its turn here, on
        the loop. One that ends part way (out of time, cancelled, a reply
        it can't read) closes the connection before its turn ends, so what
        is still on its way is never read as the next one's reply: that
        one finds it dropped and reconnects, as after any dropped
        connection. A refusal the host sent whole keeps it open. Pattern:
        none classic, a mutual exclusion lock; a request and its reply are
        one turn."""
        async with self._turn:
            client = self._talk()
            try:
                async with asyncio.timeout(timeout):
                    return await work(client)
            except asyncio.CancelledError, TimeoutError, ConnectionError:
                await self._drop(client)
                raise

    async def _drop(self, client: RemoteClient) -> None:
        """Close `client` if it is still the game's connection: a reconnect
        on another thread may have opened a newer one."""
        if self._client is not client:
            return
        self._client = None
        try:
            async with asyncio.timeout(CLOSE_WAIT):
                await client.close()
        except OSError, TimeoutError:
            pass  # already gone

    async def _open(self) -> RemoteClient:
        """A new connection (the host's key checked against the pin),
        greeted; the host's app version kept."""
        client = await RemoteClient.connect(self.url, self.pin)
        try:
            self.host_version = await client.hello()
        except BaseException:
            await client.close()
            raise
        return client

    def connect(self) -> str:
        """Open the connection and greet; the host's app version.
        ChannelError (or VersionMismatch) when it can't."""
        self.close_connection()
        self._client = self._loop.run(self._open(), timeout=OPEN_TURNS * TIMEOUT)
        return self.host_version

    def close_connection(self) -> None:
        if self._client is not None:
            client, self._client = self._client, None
            try:
                self._loop.run(client.close(), timeout=5)
            except ConnectionError, TimeoutError:
                pass  # already gone

    def close(self) -> None:
        """End the session: the connection, its thread and the key kept."""
        self.stop_chronicle()
        self.close_connection()
        self._keys.clear()
        self._loop.stop()

    def host_words(self) -> str:
        """The host's six words (two lines), from the pin."""
        return two_lines(host_words(self.pin))

    # -- joining -----------------------------------------------------------------

    def has_credential(self) -> bool:
        return bool(self.vault.load(self.pin))

    def redeem(self, code: str, device: str) -> tuple[str, str]:
        """Ask for a seat with an Invite's code; the request's secret and the
        device's three words to read to the Storyguide. NoKeychainError
        before anything is spent if this computer has no keychain;
        InviteRefused if the host won't take the code."""
        self.vault.ensure_available()
        secret = new_device_secret()
        reply = self._exchange(lambda c: c.redeem(code, device, secret, self.vault))
        if reply.type != "pending":
            raise InviteRefused("The invite wasn't accepted.")
        return secret, " ".join(device_words(secret))

    def request_state(self, secret: str) -> str:
        """How the request stands: "pending", "approved" (the credential is
        now in the keychain), "rejected", or "gone" (lapsed or unknown)."""
        reply = self._exchange(lambda c: c.request_status(secret, self.vault))
        state = reply.body.get("state")
        if reply.type != "state" or not isinstance(state, str):
            return "gone"
        return state

    def sign_in(self, passcode: str) -> str:
        """Sign in; the Player's name. Keeps the passcode's derived key for
        reconnecting. SignInError, NoCredential or ChannelError."""
        used: dict[bytes, bytes] = {}

        def key(salt: bytes) -> bytes:
            used[salt] = players.passcode_digest(passcode, salt)
            return used[salt]

        name = self._signed_in(key)
        self._keys.update(used)
        return name

    def _signed_in(self, key: Any) -> str:
        """Sign in with `key`; SeatEnded when the host no longer knows this
        device (the one refusal it gives a credential it won't take)."""
        with _seat_ends_if_refused():
            self.player_name = self._exchange(lambda c: c.sign_in_with(key, self.vault))
            return self.player_name

    def reconnect(self) -> str:
        """Connect and sign in again with the key kept in memory; the
        Player's name. NeedsPasscode if the host's salt changed (a new
        passcode); ChannelError while the host can't be reached. The new
        connection is the game's only once signed in, so no picture is
        asked for on it before."""
        self.close_connection()

        async def opened() -> tuple[RemoteClient, str]:
            client = await self._open()
            try:
                return client, await client.sign_in_with(self._key, self.vault)
            except BaseException:
                await client.close()
                raise

        with _seat_ends_if_refused():
            client, name = self._loop.run(opened(), timeout=(OPEN_TURNS + 1) * TIMEOUT)
        self._client, self.player_name = client, name
        return name

    def change_passcode(self, old: str, new: str) -> None:
        """Change this Player's passcode (ADR 0013): `new` checked here (the
        host never sees it), then, on a connection of its own so the
        game's own talks go on, a fresh sign-in with `old` and the new
        one's digest under a fresh salt sent. The key kept for reconnecting
        becomes the new one's. ValueError for a new passcode too short;
        SignInError (a wrong `old`, or a lock-out), SeatEnded, ChangeNotSaved
        or ChannelError otherwise."""
        problem = players.passcode_problem(new)
        if problem is not None:
            raise ValueError(problem)
        salt = secrets.token_bytes(16)

        async def change() -> bytes:
            client = await RemoteClient.connect(self.url, self.pin)
            async with client:
                await client.hello()
                try:
                    await client.sign_in(old, self.vault)
                except SignInError as error:
                    if error.kind == "refused":
                        raise SeatEnded("This device's seat has ended.") from error
                    raise
                digest = players.passcode_digest(new, salt)
                await client.change_passcode(salt, digest)
                return digest

        digest = self._loop.run(change(), timeout=60)
        self._keys = {salt: digest}

    def ask_reset(self) -> None:
        """Ask the storyguide for a new passcode, from this device's seat:
        connects first. SeatEnded when the host no longer knows the device;
        NoCredential or ChannelError otherwise."""
        self.connect()
        try:
            self._exchange(lambda c: c.ask_reset(self.vault))
        except SignInError as error:
            raise SeatEnded("This device's seat has ended.") from error

    def forget_seat(self) -> None:
        """Leave the game: the credential goes from the keychain."""
        self.vault.forget(self.pin)

    # -- the saga ----------------------------------------------------------------

    def read(self, since: str = "") -> tuple[str, Saga | None]:
        """The saga, as the host's copy is: ValueError (naming the field)
        when it sends one this app can't read, which ends the conversation
        (the next read connects again). A new saga may name a picture the
        host hadn't: it is asked for again."""
        try:
            revision, saga = self._exchange(
                lambda c: c.read_saga(since), timeout=LONGEST_TURN
            )
        except UnreadableReply as problem:
            self.close_connection()
            raise ValueError(str(problem)) from None
        if saga is not None:
            self.pictures.forget_missing()
        return revision, saga

    def send_change(
        self,
        kind: str,
        key: str,
        before: dict[str, Any] | None,
        after: dict[str, Any] | None,
    ) -> list[str]:
        try:
            return self._exchange(lambda c: c.send_change(kind, key, before, after))
        except ChangeNotSaved as refused:
            raise NotSaved(f"{kind}:{key}") from refused

    def send_saga(self, before: dict[str, Any], after: dict[str, Any]) -> list[str]:
        """A storyguide's change to the whole saga; the overlaps. NotSaved
        when the host refused it; AlreadyAdvanced as client.send_saga."""
        try:
            return self._exchange(
                lambda c: c.send_saga(before, after), timeout=LONGEST_TURN
            )
        except ChangeNotSaved as refused:
            raise NotSaved("saga") from refused

    def send_picture(self, folder: str, record: str, data: bytes) -> str:
        """Send a new picture up for the host to keep, for `record`: the
        name it keeps it under (a PictureKeeper, through
        saga_store.RemoteStore). PictureNotKept, saying why, when the host
        won't take it or can't be reached; a send that fails part way
        closes the connection, as any turn does, and the next connects
        again."""
        try:
            return self._exchange(
                lambda c: c.send_picture(folder, record, data),
                timeout=upload_wait(len(data)),
            )
        except UnreadableReply as garbled:
            # Before ConnectionError, which it is: the host answered.
            raise picture_files.PictureNotKept(HOST_DIDNT_TAKE) from garbled
        except (ConnectionError, TimeoutError) as lost:
            raise picture_files.PictureNotKept(
                "The picture couldn't be sent to the host just now: check the "
                "connection and try again."
            ) from lost

    def undo_offer(self) -> Undo | None:
        """What the host can undo (undo_season.HostUndo), or None."""
        found = self._exchange(lambda c: c.undo_offer())
        if found is None:
            return None
        back_to, now, lost = found
        return Undo(0, back_to, now, tuple(lost))

    def undo_season(self, now: str) -> str:
        """Ask the host to undo the advance that reached `now`."""
        return self._exchange(lambda c: c.undo_season(now), timeout=60)

    def switched(self, *, playing: bool) -> None:
        """Tell the host a storyguide switched to Playing or to their
        storyguide role, for its log (ADR 0015)."""
        self._exchange(lambda c: c.switched(playing))

    def here(self, record: str) -> list[str]:
        """Say which record this seat has open; who else has it open."""
        return self._exchange(lambda c: c.here(record))

    def picture(self, folder: str, name: str) -> bytes | None:
        """A picture the saga names: a few seconds and time for its size at
        most, so a slow or lost host never holds up the pictures after it
        for long (ConnectionError or TimeoutError; PictureWait when the
        host says to wait, the connection kept). Pages read `pictures`,
        which runs this on a thread of its own and keeps what it sends.
        It takes its turn on the game's connection (`_in_turn`), so it
        waits for a sync under way to finish first, and its wait starts
        once its turn comes; one that fails part way closes the
        connection, as any turn does."""
        found = picture_files.kind(folder)
        return self._exchange(
            lambda c: self._fetch(c, folder, name),
            # A backstop only: the fetch's own wait ends first.
            timeout=picture_wait(found.cap if found else 0) + 1,
        )

    @staticmethod
    async def _fetch(client: RemoteClient, folder: str, name: str) -> bytes | None:
        """The picture, waited for in proportion to the size announced."""
        async with asyncio.timeout(PICTURE_WAIT) as wait:
            started = asyncio.get_running_loop().time()

            def sized(size: int) -> None:
                wait.reschedule(started + picture_wait(size))

            return await client.picture(folder, name, sized)

    # -- the Chronicle (protocol 2, ADR 0019) -------------------------------------

    def _key(self, salt: bytes) -> bytes:
        """The passcode's key kept for this session, under the host's salt."""
        if salt not in self._keys:
            raise NeedsPasscode("The passcode changed on the host.")
        return self._keys[salt]

    def roll(
        self, request: chronicle.RollRequest, faces: tuple[int, ...] = ()
    ) -> str | None:
        """Ask the host to roll `request`, or to take the `faces` this
        seat's person entered for it; None once it is in the Chronicle,
        else the host's reason (or why it can't be asked). It goes on a
        short connection of its own, so it never crosses the game's own
        talk with the host, and waits a few seconds at most."""
        return self._ask_roll(lambda c: c.roll(request, faces))

    def roll_dice(
        self, request: chronicle.DiceRequest, faces: tuple[int, ...] = ()
    ) -> str | None:
        """Ask the host to roll other dice (`request`), as `roll`."""
        return self._ask_roll(lambda c: c.roll_dice(request, faces))

    def _ask_roll(
        self, ask: Callable[[RemoteClient], Coroutine[Any, Any, int]]
    ) -> str | None:
        """`ask` the host for a roll on a short connection of its own: None
        once it is in the Chronicle, else the reason."""
        try:
            self._loop.run(self._own(ask), timeout=ROLL_WAIT)
        except RollRefused as refused:
            return refused.why
        except NeedsPasscode, NoCredential:
            return "Sign in again to roll."
        except ChannelError, SignInError, ConnectionError, TimeoutError:
            return "The host can't be reached just now."
        return None

    def say(
        self,
        words: str,
        to: tuple[str, ...],
        links: tuple[references.Ref, ...],
        speaker: str = "",
    ) -> str | None:
        """Ask the host to write a Message (to `to`, none: the Table),
        spoken as `speaker` (none: out of character); None once it is in
        the Chronicle, else the host's reason (as `roll`)."""
        try:
            self._loop.run(
                self._own(lambda c: c.say(words, to, links, speaker=speaker)),
                timeout=ROLL_WAIT,
            )
        except MessageRefused as refused:
            return refused.why
        except NeedsPasscode, NoCredential:
            return "Sign in again to send a Message."
        except ChannelError, SignInError, ConnectionError, TimeoutError:
            return "The host can't be reached just now."
        return None

    def show(self, call: chronicle.ShowCall) -> str | None:
        """Ask the host to make Show `call`; None once it is in the
        Chronicle, else the host's reason (as `roll`)."""
        try:
            self._loop.run(self._own(lambda c: c.show(call)), timeout=ROLL_WAIT)
        except ShowRefused as refused:
            return refused.why
        except NeedsPasscode, NoCredential:
            return "Sign in again to show something."
        except ChannelError, SignInError, ConnectionError, TimeoutError:
            return "The host can't be reached just now."
        return None

    def withdraw(self, number: int) -> str | None:
        """Ask the host to withdraw Show `number` (as `show`)."""
        try:
            self._loop.run(self._own(lambda c: c.withdraw(number)), timeout=ROLL_WAIT)
        except ShowRefused as refused:
            return refused.why
        except NeedsPasscode, NoCredential:
            return "Sign in again to withdraw a Show."
        except ChannelError, SignInError, ConnectionError, TimeoutError:
            return "The host can't be reached just now."
        return None

    def played_session(self, session_id: str) -> chronicle.SeatChronicle | str:
        """Played Session `session_id`'s Chronicle as the host sends it to
        this seat's Player (filtered and stamped there, as the live one is),
        held as a seat holds one; else why not."""
        try:
            found = self._loop.run(
                self._own(lambda c: c.played_session(session_id)),
                timeout=OPEN_WAIT,
            )
        except ChronicleRefused as refused:
            return refused.why
        except NeedsPasscode, NoCredential:
            return "Sign in again to read it."
        # UnreadableReply is a ChannelError.
        except ChannelError, SignInError, ConnectionError, TimeoutError:
            return "The host can't be reached just now."
        held = chronicle.SeatChronicle()
        for entry in found:
            held.take(session_id, entry)
        return held

    def set_scene(self, call: chronicle.SceneCall) -> str | None:
        """Ask the host to set the Scene `call` names; None once its banner
        is in the Chronicle, else the host's reason (as `roll`)."""
        return self._scene_move(lambda c: c.set_scene(call))

    def end_scene(self) -> str | None:
        """Ask the host to end the Scene playing (as `set_scene`)."""
        return self._scene_move(lambda c: c.end_scene())

    def _scene_move(
        self, work: Callable[[RemoteClient], Coroutine[Any, Any, int]]
    ) -> str | None:
        try:
            self._loop.run(self._own(work), timeout=ROLL_WAIT)
        except SceneRefused as refused:
            return refused.why
        except NeedsPasscode, NoCredential:
            return "Sign in again to run the Scene."
        except ChannelError, SignInError, ConnectionError, TimeoutError:
            return "The host can't be reached just now."
        return None

    def act(self, call: fight_turns.ActCall) -> str | None:
        """Ask the host to take the fight's turn `call` names; None once
        the blow is in the Chronicle, else the host's reason (as `roll`)."""
        # The host refuses these without a reason: said here instead.
        if (out := fight_turns.why_not_in_bounds(call.blow)) is not None:
            return out
        try:
            self._loop.run(self._own(lambda c: c.act(call)), timeout=ROLL_WAIT)
        except ActRefused as refused:
            return refused.why
        except NeedsPasscode, NoCredential:
            return "Sign in again to act."
        except ChannelError, SignInError, ConnectionError, TimeoutError:
            return "The host can't be reached just now."
        return None

    def aegis(self, call: aegis_invites.AegisCall) -> str | None:
        """Ask the host to invite into an Aegis or revoke an invitation, as
        a participating magus this seat's Player plays; None once saved,
        else the host's reason."""
        try:
            self._loop.run(self._own(lambda c: c.aegis(call)), timeout=ROLL_WAIT)
        except AegisRefused as refused:
            return refused.why
        except NeedsPasscode, NoCredential:
            return "Sign in again to invite or revoke."
        except ChannelError, SignInError, ConnectionError, TimeoutError:
            return "The host can't be reached just now."
        return None

    def proxy(self, call: tribunal_proxies.Call) -> str | None:
        """Ask the host to name who holds a sigil and its directions, or to
        disown a free proxy's vote, for a magus this seat's Player plays;
        None once saved, else the host's reason."""
        try:
            self._loop.run(self._own(lambda c: c.proxy(call)), timeout=ROLL_WAIT)
        except ProxyRefused as refused:
            return refused.why
        except NeedsPasscode, NoCredential:
            return "Sign in again to name a proxy."
        except ChannelError, SignInError, ConnectionError, TimeoutError:
            return "The host can't be reached just now."
        return None

    def arrangement(self, player_id: str) -> handout_arrangement.Arrangement | str:
        """This seat's Player's own arrangement, from the host."""
        try:
            return self._loop.run(
                self._own(lambda c: c.handout_arrangement(player_id)),
                timeout=OPEN_WAIT,
            )
        except ShowRefused as refused:
            return refused.why
        except NeedsPasscode, NoCredential:
            return "Sign in again to read your Handouts."
        except ChannelError, SignInError, ConnectionError, TimeoutError:
            return "The host can't be reached just now."

    def arrange(self, player_id: str, call: handout_arrangement.Arrange) -> str | None:
        """Ask the host to change this seat's Player's own arrangement."""
        try:
            self._loop.run(
                self._own(lambda c: c.arrange_handouts(player_id, call)),
                timeout=ROLL_WAIT,
            )
        except ShowRefused as refused:
            return refused.why
        except NeedsPasscode, NoCredential:
            return "Sign in again to arrange your Handouts."
        except ChannelError, SignInError, ConnectionError, TimeoutError:
            return "The host can't be reached just now."
        return None

    async def _own[T](
        self, work: Callable[[RemoteClient], Coroutine[Any, Any, T]]
    ) -> T:
        """`work` on a short connection of its own, signed in with the key
        kept, closed after."""
        client = await self._connect_own()
        try:
            return await work(client)
        finally:
            await client.close()

    def spend_confidence(self, number: int, points: int) -> str | None:
        """Ask the host to spend `points` Confidence on roll `number`; None
        once it is in the Chronicle, else the host's reason (as `roll`)."""
        try:
            self._loop.run(
                self._own(lambda c: c.confidence(number, points)), timeout=ROLL_WAIT
            )
        except RollRefused as refused:
            return refused.why
        except NeedsPasscode, NoCredential:
            return "Sign in again to spend Confidence."
        except ChannelError, SignInError, ConnectionError, TimeoutError:
            return "The host can't be reached just now."
        return None

    def mythic_feat(self, character_id: str, feat: str) -> str | None:
        """Ask the host to record a Mythic Feat for `character_id`; None once
        it is in the Chronicle, else the host's reason."""
        try:
            self._loop.run(
                self._own(lambda c: c.mythic_feat(character_id, feat)),
                timeout=ROLL_WAIT,
            )
        except RollRefused as refused:
            return refused.why
        except NeedsPasscode, NoCredential:
            return "Sign in again to record a Mythic Feat."
        except ChannelError, SignInError, ConnectionError, TimeoutError:
            return "The host can't be reached just now."
        return None

    def answer(
        self,
        request: int,
        character_id: str,
        specialty: bool = False,
        faces: tuple[int, ...] = (),
    ) -> str | None:
        """Ask the host to answer Roll request `request` for
        `character_id`, with the `faces` entered for it if any; None once
        it is in the Chronicle, else the host's reason (as `roll`)."""
        return self._ask_roll(
            lambda c: c.answer(request, character_id, specialty, faces)
        )

    def open_form_roll(
        self, opening: table_rolls.Opening, entered: random.Random | None = None
    ) -> SeatFormRoll:
        """A Table roll made from a form at this seat: its dice drawn from
        the host one at a time, or the faces `entered` gives, sent there."""
        return SeatFormRoll(self, opening, entered)

    def table(self, held: chronicle.HasEntries) -> SeatTable:
        """The table as this seat acts at it, its Chronicle being `held`."""
        return SeatTable(self, held)

    async def _connect_own(self) -> RemoteClient:
        """A new connection of its own, signed in with the key kept."""
        client = await RemoteClient.connect(self.url, self.pin)
        try:
            await client.sign_in_with(self._key, self.vault)
        except BaseException:
            await client.close()
            raise
        return client

    def follow_chronicle(
        self,
        deliver: Callable[[str, chronicle.Entry], None],
        held: Callable[[], tuple[str, int]],
    ) -> None:
        """Keep a second connection open for the Chronicle's events, signed
        in with the key kept in memory: each entry the host sends goes to
        `deliver` (called on the connection's thread: the caller hands it
        to its own). After a dropped connection it asks again from what
        `held` says the seat holds (its Session, its last entry)."""
        if self._follow_task is not None and not self._follow_task.done():
            return
        self._loop.run(self._spawn(deliver, held))

    async def _spawn(
        self,
        deliver: Callable[[str, chronicle.Entry], None],
        held: Callable[[], tuple[str, int]],
    ) -> None:
        self._follow_task = asyncio.create_task(self._follow(deliver, held))

    def stop_chronicle(self) -> None:
        """End the Chronicle's connection, waiting for it to close."""
        if self._follow_task is not None:
            try:
                self._loop.run(self._end_follow(), timeout=5)
            except TimeoutError:
                pass  # left to the loop's own end
            self._follow_task = None

    async def _end_follow(self) -> None:
        task = self._follow_task
        if task is None:
            return
        task.cancel()
        try:
            await task
        except asyncio.CancelledError:
            pass  # ended as asked

    async def _follow(
        self,
        deliver: Callable[[str, chronicle.Entry], None],
        held: Callable[[], tuple[str, int]],
    ) -> None:
        while True:
            try:
                client = await RemoteClient.connect(self.url, self.pin)
                try:
                    await client.sign_in_with(self._key, self.vault)
                    session_id, last = held()
                    async for found, entry in client.events(last, session_id):
                        deliver(found, entry)
                finally:
                    await client.close()
            except NeedsPasscode, NoCredential, SignInError:
                # Refused or locked out: the game's own connection says so
                # and asks for the passcode; asking again here would only
                # add to a lock-out.
                return
            except ChannelError, ConnectionError, TimeoutError:
                pass  # dropped for now: try again shortly
            await asyncio.sleep(CHRONICLE_RETRY)


class SeatTable:
    """The table as a Remote seat acts at it (at_table.Table): each verb
    asked of the host over the seat's connection, the Chronicle as the
    host sent it. Pattern: the seat's Adapter at the Table's seam."""

    def __init__(self, seat: SeatSession, held: chronicle.HasEntries) -> None:
        self.seat, self._held = seat, held

    def roll(
        self, request: chronicle.RollRequest, faces: tuple[int, ...] = ()
    ) -> str | None:
        return self.seat.roll(request, faces)

    def roll_dice(
        self, request: chronicle.DiceRequest, faces: tuple[int, ...] = ()
    ) -> str | None:
        return self.seat.roll_dice(request, faces)

    def spend(self, number: int, points: int) -> str | None:
        return self.seat.spend_confidence(number, points)

    def mythic_feat(self, character_id: str, feat: str) -> str | None:
        return self.seat.mythic_feat(character_id, feat)

    def answer(
        self,
        number: int,
        character_id: str,
        specialty: bool,
        faces: tuple[int, ...] = (),
    ) -> str | None:
        return self.seat.answer(number, character_id, specialty, faces)

    def say(
        self,
        words: str,
        to: tuple[str, ...],
        links: tuple[references.Ref, ...],
        speaker: str = "",
    ) -> str | None:
        return self.seat.say(words, to, links, speaker)

    def open_form_roll(
        self, opening: table_rolls.Opening, entered: random.Random | None = None
    ) -> SeatFormRoll:
        return self.seat.open_form_roll(opening, entered)

    def show(self, call: chronicle.ShowCall) -> str | None:
        return self.seat.show(call)

    def withdraw(self, number: int) -> str | None:
        return self.seat.withdraw(number)

    def picture(self, folder: str, name: str) -> bytes | None:
        return self.seat.pictures(folder, name)

    def picture_coming(self, folder: str, name: str) -> bool:
        return self.seat.pictures.coming(folder, name)

    def arrangement(self, player_id: str) -> handout_arrangement.Arrangement | str:
        return self.seat.arrangement(player_id)

    def arrange(self, player_id: str, call: handout_arrangement.Arrange) -> str | None:
        return self.seat.arrange(player_id, call)

    def set_scene(self, call: chronicle.SceneCall) -> str | None:
        return self.seat.set_scene(call)

    def end_scene(self) -> str | None:
        return self.seat.end_scene()

    def act(self, call: fight_turns.ActCall) -> str | None:
        return self.seat.act(call)

    def aegis(self, call: aegis_invites.AegisCall) -> str | None:
        return self.seat.aegis(call)

    def proxy(self, call: tribunal_proxies.Call) -> str | None:
        return self.seat.proxy(call)

    def held(self) -> chronicle.HasEntries | None:
        return self._held

    def played(self, session: Session) -> chronicle.HasEntries | str:
        return self.seat.played_session(session.id)


class SeatFormRoll:
    """A Table roll made from a form at a Remote seat (Remote Proxy): the
    form takes `dice` as any source of chance, but each die is drawn by
    the host, on a connection of its own kept open for this roll, so the
    host can write the dice drawn as cancelled if the seat drops."""

    def __init__(
        self,
        seat: SeatSession,
        opening: table_rolls.Opening,
        entered: random.Random | None = None,
    ) -> None:
        self._seat, self.opening = seat, opening
        self._client: RemoteClient | None = None
        self.dice = _HostDice(self, entered)

    def _run[T](self, work: Callable[[RemoteClient], Coroutine[Any, Any, T]]) -> T:
        """Run `work` on this roll's connection, opened at its first die."""

        async def go() -> T:
            if self._client is None:
                self._client = await self._seat._connect_own()
            return await work(self._client)

        return self._seat._loop.run(go(), timeout=ROLL_WAIT)

    def draw(self, start: int, stop: int, step: int, face: int | None = None) -> int:
        """One die from the host, or the `face` this seat's person entered
        for it, sent for the host to write. DiceUnavailable says why it
        can't be."""
        return self._asked(
            lambda c: c.form_die(self.opening, start, stop, step, face=face)
        )

    def secret_invocation(self, rolled: int) -> bool:
        """Whether the storyguide's secret die, drawn by the host, hears
        `rolled`; the seat never sees the die."""
        return self._asked(lambda c: c.form_secret(rolled))

    def _asked[T](self, work: Callable[[RemoteClient], Coroutine[Any, Any, T]]) -> T:
        """`work` on this roll's connection; DiceUnavailable says why it
        couldn't be done."""
        try:
            return self._run(work)
        except RollRefused as refused:
            raise table_rolls.DiceUnavailable(refused.why) from None
        except NeedsPasscode, NoCredential:
            raise table_rolls.DiceUnavailable("Sign in again to roll.") from None
        except ChannelError, SignInError, ConnectionError, TimeoutError:
            raise table_rolls.DiceUnavailable(
                "The host can't be reached just now."
            ) from None

    def finish(
        self, lines: list[str], kept: chronicle.FormRollKept | None = None
    ) -> str | None:
        if self._client is None:
            return None  # no die drawn: nothing to write
        try:
            self._run(lambda c: c.form_done(lines, kept))
        except RollRefused as refused:
            return refused.why
        except ChannelError, SignInError, ConnectionError, TimeoutError:
            return "The host can't be reached just now."
        finally:
            self._close()
        return None

    def cancel(self) -> None:
        if self._client is None:
            return
        try:
            self._run(lambda c: c.form_cancel())
        except ChannelError, SignInError, ConnectionError, TimeoutError:
            pass  # the host writes it as cancelled when the connection closes
        finally:
            self._close()

    def _close(self) -> None:
        client, self._client = self._client, None
        if client is not None:
            try:
                self._seat._loop.run(client.close(), timeout=5)
            except ConnectionError, TimeoutError:
                pass  # already gone


class _HostDice(table_rolls.DrawnDice):
    """The source of chance a seat's form roll takes: every die the host's,
    or, when the seat's person enters them, each face from `entered` (the
    rules tell it which die they throw, so it can ask), sent to the host to
    write."""

    def __init__(
        self, roll: SeatFormRoll, entered: random.Random | None = None
    ) -> None:
        super().__init__()
        self._roll, self._entered = roll, entered

    def randrange(self, start: int, stop: int | None = None, step: int = 1) -> int:
        face = (
            None
            if self._entered is None
            else self._entered.randrange(start, stop, step)
        )
        if stop is None:
            start, stop = 0, start
        return self._roll.draw(start, stop, step, face)

    def rolling(self, label: str) -> None:
        if self._entered is not None:
            dice_rules.rolling(self._entered, label)

    def throwing(self, throw: dice_rules.Throw) -> None:
        if (listener := self._listener()) is not None:
            listener.throwing(throw)

    def taking_botch_dice(self, count: int) -> None:
        if (listener := self._listener()) is not None:
            listener.taking_botch_dice(count)

    def die_made(self, die: dice_rules.DieResult) -> None:
        if (listener := self._listener()) is not None:
            listener.die_made(die)

    def _listener(self) -> dice_rules.Listening | None:
        return None if self._entered is None else dice_rules.heard(self._entered)

    def randint(self, a: int, b: int) -> int:
        return self.randrange(a, b + 1)
