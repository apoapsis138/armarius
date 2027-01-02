"""The single writer (ADR 0048): the one owner of a saga's write connection.

Pattern: Active Object. Commands from the desktop and from Remote seats are
queued to one thread, which runs each in one transaction, or on one commit of
the saga if it says it `writes` nothing, as a roll does: it checks that
the actor may still ask (a revoked seat may not), that the Command's rule in
`permissions.py` lets them, and that nothing it read has changed since
(Optimistic Offline Lock, per record, or the change counter for a Command
based on the whole saga); then it applies the Command, writes its Diary
entry, commits, and tells every listener what changed.

Admitting and revoking a seat take the same lock as a transaction, so a
revocation waits for the open transaction and every later one sees it: a
revocation between a Command's check and its commit would otherwise let a
revoked seat's Command apply. A seat admitted after a revocation is a new
admission, so a Command queued before the revocation is refused; admitting
a seat already admitted only changes its role, and a Command that would run
in another role than it was queued in is refused as stale.

A move of the date stages its sibling game-state snapshot before committing
(so a failed SQLite commit never overwrites the last move's snapshot)
and publishes it after commit; a post-commit publish or cleanup failure is
logged and never turns a committed change into a failure.

The latest roll each viewer asked for, of each character, every throw of it,
is held here in memory alone (a small Memento), so that Confidence can still be spent on it
and a seat whose answer was lost can read it again.
It is replaced only once the Command that made it has been applied. One viewer's roll never replaces another's,
who would learn from it that a roll was made (ADR 0018).
"""

from __future__ import annotations

import logging
import queue
import threading
from collections.abc import Callable, Collection, Iterable, Mapping, Sequence
from concurrent.futures import Future
from dataclasses import dataclass
from functools import partial
from itertools import chain
from pathlib import Path
from typing import NamedTuple

from ..calendarium import in_words
from ..catalog import (
    BookCodes,
    Catalog,
    catalog_problem,
    load_definitive_edition,
    saga_catalog,
)
from ..diary_lines import DiaryLine
from ..records import Character, Record, SagaDate, SagaSource, Sleep
from ..rules import Check, harm_of
from ..rules.breakdown import BreakdownKind
from ..rules.dice import DieSource
from ..seats import DESKTOP, Role, Viewer, seen
from ..store import (
    SagaReads,
    SagaStore,
    SeatRepository,
    StoreError,
    Transaction,
    player_reference_problem,
)
from ..store import snapshot as season_snapshot
from ..store.game_state import GameStateMemento, PictureListing, capture_state
from .books import DeleteBook, EditBook, GiveBook
from .calendar_entries import DeleteCalendarEntry
from .checks import refusal, snapshot_refusal, store_error_refusal
from .command import (
    LEFT_TO_HOST,
    Applied,
    Change,
    ChangeEvent,
    Command,
    Move,
    NeedsConfirmation,
    RecordsRead,
    Refusal,
    Refused,
    Result,
    RollEvent,
    SagaCommand,
    Seat,
    actor_name,
)
from .creation import FinishCreation
from .creation_seasons import PlanSeasonBefore, SetSeasonsStartAge
from .dates import UndoAdvance
from .diary_entries import DiaryEntryCommand
from .edits import Create, Put
from .hermetic_background import EditHermeticBackground
from .permissions import PERMISSIONS, Rule, permits
from .questions import BotchDice, ask, botch_dice_for
from .rolling import RollCommand
from .season_plans import PlanSeason
from .seats import Admission, SeatWriter
from .study_path import PlanPath
from .teaching_requests import AskForLesson, RequestCommand
from .who_knew import keep_who_knew

Request = Command | UndoAdvance

Listener = Callable[[ChangeEvent], None]
RollListener = Callable[[RollEvent], None]

log = logging.getLogger(__name__)

#: The rolls that change their character, so that something else may since have
#: changed what they did.
_CHANGED_BY: frozenset[BreakdownKind] = frozenset(
    {
        "fatigue_roll",
        "recovery",
        "bound_to_realm",
        "night_terrors",
        "sleep_disorder",
    }
)


@dataclass(frozen=True, slots=True)
class _Job:
    command: Request
    #: The seat's admission when the Command was queued; None for the desk
    #: or a seat not admitted.
    admission: Admission | None
    expected_admission: int | None
    expected_role: Role | None
    future: Future[Result]


class _Refuse(Exception):
    def __init__(self, refused: Refused) -> None:
        super().__init__(refused.words)
        self.refused = refused


class SingleWriter:
    """Applies Commands to one saga, one at a time, on a thread of its own."""

    def __init__(
        self,
        path: Path,
        *,
        dice: DieSource,
        permissions: Mapping[type[SagaCommand], Rule] = PERMISSIONS,
        catalog: Catalog | None = None,
    ) -> None:
        """The single writer of the saga at `path`, throwing its dice from
        `dice` and reading the rules' entries from `catalog`, the Definitive
        Edition's alone if none is given, and the saga's own sources. Raises as
        `SagaStore.open` does if the saga can't be opened."""
        self._dice = dice
        self._books = load_definitive_edition() if catalog is None else catalog
        #: Each with the change counter the saga is played by it from, the
        #: latest last. Replaced whole, under `_lock`.
        self._catalogs: tuple[tuple[int, Catalog], ...] = ()
        self._permissions = permissions
        self._jobs: queue.SimpleQueue[_Job | None] = queue.SimpleQueue()
        self._lock = threading.Lock()
        self._seat_writer = SeatWriter(
            lock=self._lock,
            repo=self._seat_repo,
            drop_rolls=self._drop_seat_rolls,
        )
        self._listeners: list[Listener] = []
        self._roll_listeners: list[RollListener] = []
        self._listeners_lock = threading.Lock()
        self._queueing = threading.Lock()
        self._closed = False
        #: Opened on `_thread`, used only while `_lock` is held.
        self._store: SagaStore | None = None
        #: Every throw of it, by the character's id and who asked; read and
        #: changed under `_lock`.
        self._latest_rolls: dict[tuple[str, Viewer], tuple[RollEvent, ...]] = {}
        ready: Future[None] = Future()
        self._thread = threading.Thread(
            target=self._run, args=(path, ready), name="single writer", daemon=True
        )
        self._thread.start()
        ready.result()

    @property
    def seats(self) -> SeatWriter:
        """Thread-safe seat persistence and admission collaborator sharing this
        writer's transaction lock."""
        return self._seat_writer

    def _seat_repo(self) -> SeatRepository:
        """Return the open store's seat repository. Caller holds `_lock`."""
        if self._store is None:
            raise RuntimeError("The single writer is closed.")
        return self._store.seats()

    def _drop_seat_rolls(self, seat_id: str | None) -> None:
        """Drop held rolls for `seat_id`, or every remote seat when None,
        always keeping the host desk's own held rolls. Caller holds `_lock`."""
        if seat_id is None:
            self._drop_rolls(lambda _, asked_by: asked_by != DESKTOP)
        else:
            self._drop_rolls(lambda _, asked_by: asked_by.id == seat_id)

    def catalog_for(self, saga: SagaReads) -> Catalog:
        """The entries `saga` is played by as it reads: the books' and those of
        its own sources in play. In one snapshot with what else is read of the
        saga, the two always agree, whatever is committed meanwhile."""
        with saga.snapshot():
            counter = saga.change_counter
            for since, catalog in reversed(self._catalogs):
                if since <= counter:
                    return catalog
            # It reads the saga as it was before any that is still kept.
            return saga_catalog(self._books, saga.saga_sources())

    def _play_by(self, catalog: Catalog, since: int) -> None:
        """Have the saga played by `catalog` from that change on. Called before
        the change is committed, so nobody reads the one without the other. If it
        never is, the next change to get its number takes its place."""
        # Most who read the saga just before need no more than these.
        were = tuple(each for each in self._catalogs if each[0] < since)[-2:]
        same = were[-1][1] is catalog
        self._catalogs = were if same else (*were, (since, catalog))

    def admit(self, seat: str, role: Role) -> int:
        """Admit `seat` in `role` through `self.seats.admit`."""
        return self._seat_writer.admit(seat, role)

    def revoke(self, seat: str) -> None:
        """Revoke `seat` through `self.seats.revoke`."""
        self._seat_writer.revoke(seat)

    def on_change(self, listener: Listener) -> None:
        """Call `listener`, on the writer's thread, after each later change."""
        with self._listeners_lock:
            self._listeners.append(listener)

    def off_change(self, listener: Listener) -> None:
        """Stop calling `listener` on later changes."""
        with self._listeners_lock:
            if listener in self._listeners:
                self._listeners.remove(listener)

    def on_roll(self, listener: RollListener) -> None:
        """Call `listener`, on the writer's thread, with each later roll once
        its Command has been applied. A listener that shows one in the host's
        window or sends it to a seat has to settle who may see it (ADR 0018):
        the event holds the character whole, another storyguide's included."""
        with self._listeners_lock:
            self._roll_listeners.append(listener)

    def submit(
        self,
        command: Request,
        *,
        expected_admission: int | None = None,
        expected_role: Role | None = None,
    ) -> Future[Result]:
        """Queue `command`; its future answers `Applied`, `NeedsConfirmation`
        or `Refused`. RuntimeError once the writer is closing."""
        future: Future[Result] = Future()
        with self._queueing:
            if self._closed:
                raise RuntimeError("The single writer is closed.")
            self._jobs.put(
                _Job(
                    command,
                    self._admission(command),
                    expected_admission,
                    expected_role,
                    future,
                )
            )
        return future

    def base_botch_dice(
        self,
        asked: RollCommand,
        saga: SagaReads,
        *,
        expected_role: Role | None = None,
    ) -> BotchDice | Refused:
        """The botch dice `asked` would have before its adjustment, read from
        `saga` on the caller's own thread, with the entries, rules and seats
        the roll would be judged by."""
        return self._ask(
            asked,
            saga,
            expected_role,
            lambda viewer: botch_dice_for(asked, saga, self.catalog_for(saga), viewer),
        )

    def creation_checklist(
        self,
        asked: FinishCreation,
        saga: SagaReads,
        *,
        expected_role: Role | None = None,
    ) -> tuple[Check, ...] | Refused:
        """How each step of creation `asked` would finish stands, read as
        `base_botch_dice` is. It says so whether or not finishing would be
        held back by it."""
        return self._ask(
            asked,
            saga,
            expected_role,
            lambda _: asked.checklist(saga, self.catalog_for(saga)),
        )

    def would_refuse(
        self,
        asked: Command,
        saga: SagaReads,
        *,
        expected_role: Role | None = None,
    ) -> Refused | None:
        """Why `asked` would be refused before it is applied: whoever asks may
        not, or has read something that has changed. None if it wouldn't be."""
        return self._ask(asked, saga, expected_role, lambda _: None)

    def _ask[A](
        self,
        asked: Command,
        saga: SagaReads,
        expected_role: Role | None,
        answer: Callable[[Viewer], A],
    ) -> A | Refused:
        now = self._admission(asked)
        viewer = _viewer(asked, now, now, None, expected_role)
        if isinstance(viewer, Refused):
            return viewer
        return ask(asked, viewer, saga, self._permissions, answer)

    def close(self) -> None:
        """Finish the Commands already queued, then close the saga."""
        with self._queueing:
            if not self._closed:
                self._closed = True
                self._jobs.put(None)
        if threading.current_thread() is not self._thread:
            self._thread.join()

    def _admission(self, command: Request) -> Admission | None:
        if not isinstance(command.actor, Seat):
            return None
        return self._seat_writer.admission_for(command.actor.id)

    def _run(self, path: Path, ready: Future[None]) -> None:
        try:
            # All uses of this connection are serialized under `self._lock`,
            # including seat-table writes invoked from outside `_thread`.
            store = SagaStore.open(path, check_same_thread=False)
        except BaseException as error:  # noqa: BLE001 - the constructor waits on `ready` and raises it there
            ready.set_exception(error)
            return
        try:
            catalog = saga_catalog(self._books, store.saga_sources())
            self._catalogs = ((store.change_counter, catalog),)
        except BaseException as error:  # noqa: BLE001 - the constructor waits on `ready` and raises it there
            store.close()
            ready.set_exception(error)
            return
        self._store = store
        ready.set_result(None)
        try:
            while (job := self._jobs.get()) is not None:
                self._answer(store, job)
        finally:
            with self._lock:
                self._store = None
                store.close()

    def _answer(self, store: SagaStore, job: _Job) -> None:
        if not job.future.set_running_or_notify_cancel():
            return
        rolls: list[RollEvent] = []
        try:
            with self._lock:
                result = self._execute(store, job, rolls)
                if isinstance(result, Applied):
                    # Listeners hear of a roll made or amended, not one read again.
                    held = [*chain.from_iterable(self._latest_rolls.values())]
                    rolls = [made for made in rolls if made not in held]
                    self._hold(rolls)
        except BaseException as error:  # noqa: BLE001 - the submitter's result() raises it, and the writer goes on to the next Command
            job.future.set_exception(error)
            return
        if isinstance(result, Applied):
            if result.event is not None:
                with self._listeners_lock:
                    change_listeners = tuple(self._listeners)
                _tell(change_listeners, result.event)
            if rolls:
                with self._listeners_lock:
                    roll_listeners = tuple(self._roll_listeners)
                for made in rolls:
                    _tell(roll_listeners, made)
        job.future.set_result(result)

    def _execute(self, store: SagaStore, job: _Job, rolls: list[RollEvent]) -> Result:
        """The answer to `job`, with what it rolled added to `rolls`."""
        command = job.command
        viewer = _viewer(
            command,
            job.admission,
            self._admission(command),
            job.expected_admission,
            job.expected_role,
        )
        if isinstance(viewer, Refused):
            return viewer
        rule = self._permissions.get(type(command))
        if isinstance(command, UndoAdvance):
            return self._execute_undo(store, command, viewer, rule)
        staged_snapshot: Path | None = None
        checks: list[Check] = []
        moves: list[Move] = []
        try:
            with store.write() if command.may_write else store.look() as tx:
                refused = refusal(rule, viewer, command, store)
                if refused is not None:
                    raise _Refuse(refused)
                before_counter = store.change_counter
                catalog = self.catalog_for(store)
                stood = self._as_rolls_left(store)
                captured = capture_state(store) if command.takes_snapshot else None
                change = Change(
                    store,
                    tx,
                    self._dice,
                    viewer,
                    catalog,
                    self._catalog_of(store),
                    rolls,
                    checks,
                    {
                        character_id: made
                        for (character_id, asked_by), made in self._latest_rolls.items()
                        if asked_by == viewer
                    },
                    self._roll_of,
                    [],
                    partial(_enter, tx, command, viewer),
                    moves,
                    [],
                )
                try:
                    told = command.apply(change)
                    if tx.change_counter is None:
                        return _applied(None, rolls, checks, catalog.codes)
                    if tx.sources:
                        catalog = self._catalog_with(
                            tx.sources, store, catalog, change.catalog_now
                        )
                    _keep_account(tx, change, command, told)
                except Refusal as error:
                    raise _Refuse(
                        Refused(error.reason, str(error), tuple(checks), catalog.codes)
                    ) from error
                except StoreError as error:
                    raise _Refuse(store_error_refusal(error, viewer)) from error
                if captured is not None:
                    staged_snapshot = _stage_snapshot(
                        store, captured, before_counter, tx.change_counter
                    )
                    tx.mark_undoable(True)
                event = ChangeEvent(
                    tx.change_counter, frozenset(tx.records), tx.saga_changed
                )
                # Whoever moves the date may not know of a book finished by it.
                created_id = None if command.takes_snapshot else tx.created_id
                removed = frozenset(tx.removed)
                self._play_by(catalog, tx.change_counter)
                stands = self._as_rolls_left(store)
        except (_Refuse, StoreError) as error:
            _unlink_best_effort(staged_snapshot)
            refusing = isinstance(error, _Refuse)
            return error.refused if refusing else store_error_refusal(error, viewer)
        except BaseException:
            _unlink_best_effort(staged_snapshot)
            raise
        if staged_snapshot is not None:
            _publish_or_clear_snapshot(staged_snapshot, store.path)
        # An id could be put back for another character.
        self._drop_rolls(lambda character_id, _: character_id in removed)
        move = moves[0] if moves else None
        self._drop_settled(
            stood, stands, rolls, change.settled_rolls, moved=move is not None
        )
        return _applied(event, rolls, checks, catalog.codes, created_id, move)

    def _catalog_of(self, store: SagaStore) -> Callable[[], Catalog]:
        """What builds the catalog of the saga's sources as `store` has them,
        the last one built handed back while they are the same."""
        last: tuple[tuple[SagaSource, ...], Catalog] | None = None

        def build() -> Catalog:
            nonlocal last
            sources = store.saga_sources()
            if last is None or last[0] != sources:
                last = sources, saga_catalog(self._books, sources)
            return last[1]

        return build

    def _catalog_with(
        self,
        changed: Collection[str],
        store: SagaStore,
        before: Catalog,
        build: Callable[[], Catalog],
    ) -> Catalog:
        """The catalog the open change leaves, having `changed` those sources.
        Refusal if one doesn't fit the saga any more. One that didn't before may
        be mended a House rule at a time."""
        sources = store.saga_sources()
        now = build()
        already = {out.source_id for out in before.out_of_play if out.problem}
        if why := catalog_problem(now, before, sources, {*changed} - already):
            raise Refusal(why)
        return now

    def _hold(self, rolls: Sequence[RollEvent]) -> None:
        """Hold what one Command rolled in place of the roll before it, or, where
        it amended one throw of that, beside the others."""
        by_holder: dict[tuple[str, Viewer], tuple[RollEvent, ...]] = {}
        for made in rolls:
            holder = made.character.id, made.asked_by
            by_holder[holder] = (*by_holder.get(holder, ()), made)
        for holder, made in by_holder.items():
            were = self._latest_rolls.get(holder, ())
            now = {each.id: each for each in made}
            amends = any(each.id in now for each in were)
            self._latest_rolls[holder] = (
                tuple(now.get(each.id, each) for each in were) if amends else made
            )

    def _drop_rolls(self, dropped: Callable[[str, Viewer], bool]) -> None:
        self._latest_rolls = {
            held: made
            for held, made in self._latest_rolls.items()
            if not dropped(*held)
        }

    def _roll_of(self, character_id: str, roll_id: str) -> RollEvent | None:
        every = chain.from_iterable(
            made
            for (rolled_for, _), made in self._latest_rolls.items()
            if rolled_for == character_id
        )
        return next((each for each in every if each.id == roll_id), None)

    def _as_rolls_left(self, store: SagaStore) -> dict[str, _Standing]:
        """How each character out of creation stands, whose held roll changed
        them."""
        stands: dict[str, _Standing] = {}
        for (character_id, _), held in self._latest_rolls.items():
            kinds = {made.roll.breakdown.total_kind for made in held}
            if not kinds & _CHANGED_BY:
                continue
            found = store.look_up(character_id)
            if found is None or not isinstance(who := found.record, Character):
                continue
            if who.play_state != "In Creation":
                stands[character_id] = _Standing(
                    store.info().date,
                    who.short_term_fatigue,
                    who.tonights_sleep,
                    harm_of(who),
                )
        return stands

    def _drop_settled(
        self,
        before: Mapping[str, _Standing],
        after: Mapping[str, _Standing],
        rolls: Collection[RollEvent],
        settled: Collection[str],
        *,
        moved: bool,
    ) -> None:
        """Let nobody spend Confidence on a roll once something else changed what
        it did: the point would undo that too. To move the date is also to pass
        on every roll for a wound or a night, even where it comes to rest on the
        same one, and so is the next roll for one of their wounds, whoever makes
        it."""
        rolled = {
            made.character.id
            for made in rolls
            if made.roll.breakdown.total_kind in ("recovery", "bound_to_realm")
        }
        slept = frozenset(before) if moved else _slept(before, after)
        harmed = frozenset(before) if moved else _harmed(before, after) | rolled
        since: dict[BreakdownKind, frozenset[str]] = {
            "fatigue_roll": _rested(before, after, () if moved else rolls),
            "recovery": harmed,
            "bound_to_realm": harmed,
            "night_terrors": slept,
            "sleep_disorder": slept,
        }
        left = {
            holder: tuple(
                made
                for made in held
                if made.id not in settled
                and holder[0] not in since.get(made.roll.breakdown.total_kind, ())
            )
            for holder, held in self._latest_rolls.items()
        }
        self._latest_rolls = {holder: held for holder, held in left.items() if held}

    def _execute_undo(
        self,
        store: SagaStore,
        command: UndoAdvance,
        viewer: Viewer,
        rule: Rule | None,
    ) -> Result:
        """Restore the game state from before the last move of the date in one transaction.
        Returns `NeedsConfirmation` if changes it would discard landed after the move and
        `confirm_at` does not match the current counter, or `LEFT_TO_HOST`
        for a Remote seat when another storyguide made changes after it, one of
        the changed records is one the seat can't read or the snapshot can't be
        put back."""
        if rule is None or not permits(rule, viewer, command, store):
            return Refused(
                "not permitted",
                f"A {viewer.role} may not make that change.",
            )
        try:
            loaded = season_snapshot.load_snapshot(store.path)
        except StoreError as error:
            return snapshot_refusal(error, viewer)
        try:
            current_counter = store.change_counter
            cant = _cant_restore(loaded, store)
        except StoreError as error:
            return store_error_refusal(error, viewer)
        if cant:
            return Refused("invalid", cant)
        if command.confirm_at is not None and (
            command.confirm_at < loaded.advance_change_counter
            or (
                current_counter == loaded.advance_change_counter
                and command.confirm_at != current_counter
            )
        ):
            return Refused(
                "stale",
                "That confirmation no longer matches the last move of the date.",
            )
        if current_counter > loaded.advance_change_counter:
            try:
                changed, saga_changed = store.changes_since(
                    loaded.advance_change_counter
                )
                # What somebody typed in a Diary since, which undo leaves as it is,
                # takes back nobody's confirmation.
                confirmed = (
                    command.confirm_at is not None
                    and command.confirm_at <= current_counter
                    and not any(store.changes_since(command.confirm_at))
                )
                blocked_for_seat = isinstance(command.actor, Seat) and (
                    store.other_storyguide_changed_since(
                        loaded.advance_change_counter, command.actor.id
                    )
                    # A removed record counts as unreadable: who could read it is gone.
                    or any(seen(viewer, store, i) is None for i in changed)
                )
            except StoreError as error:
                return store_error_refusal(error, viewer)
            if blocked_for_seat:
                return Refused(
                    LEFT_TO_HOST,
                    "Changes made after the date was moved leave this undo to the host.",
                )
            if (changed or saga_changed) and not confirmed:
                return NeedsConfirmation(
                    change_counter=current_counter,
                    changed_records=changed,
                    saga_changed=saga_changed,
                    words="Changes were made after the date was moved; confirm to "
                    "discard them.",
                )
        try:
            with store.write() as tx:
                affected = tx.restore_game_state(
                    loaded.state.info,
                    loaded.state.records,
                    loaded.state.overflow,
                    loaded.pictures,
                    loaded.state.sources,
                )
                catalog = saga_catalog(self._books, store.saga_sources())
                assert tx.change_counter is not None
                tx.mark_undoable(False)
                tx.mark_undone(loaded.advance_change_counter)
                tx.write_diary(
                    actor_name(command.actor),
                    f"Undid the last move of the date, to {in_words(loaded.advanced_to)}, "
                    f"returning to {in_words(loaded.state.info.date)}.",
                    _told_of(tx, affected),
                    as_player=viewer.role == "player",
                    kind="date",
                )
                keep_who_knew(store, tx, affected)
                event = ChangeEvent(tx.change_counter, frozenset(affected), saga=True)
                self._play_by(catalog, tx.change_counter)
        except StoreError as error:
            return snapshot_refusal(error, viewer)
        _remove_snapshot_best_effort(store.path)
        # The points spent on them may have come back with the older saga.
        self._latest_rolls.clear()
        return Applied(event)


def _cant_restore(kept: season_snapshot.LoadedSnapshot, saga: SagaReads) -> str:
    """Why that snapshot can't be put back; empty if it can."""
    moved_at = kept.advance_change_counter
    if saga.info().date != kept.advanced_to or saga.undoable_at not in (None, moved_at):
        return (
            f"The saga has moved on from {in_words(kept.advanced_to)}; "
            "the move that reached it can no longer be undone."
        )
    if (
        kept.saga_id != saga.saga_id
        or saga.change_counter < moved_at
        or not saga.has_diary_at(moved_at, kept.advanced_to)
    ):
        return "The season snapshot does not match this saga and cannot be restored."
    if _snapshot_names_removed_or_demoted_player(kept.state.records, saga):
        return (
            "A Player named in the season snapshot has since been removed "
            "or changed role."
        )
    return ""


def undo_brings_back(saga: SagaReads, record_id: str) -> bool:
    """Whether Undo Advance would bring that record back were it deleted: it was
    there before the last move of the date, which can still be undone."""
    if not saga.undoable_at:
        return False
    try:
        kept = season_snapshot.load_snapshot(saga.path)
        if _cant_restore(kept, saga):
            return False
    except StoreError:
        return False
    return any(each.id == record_id for each in kept.state.records)


def _stage_snapshot(
    store: SagaStore,
    captured: GameStateMemento[PictureListing],
    captured_at: int,
    advanced_at: int,
) -> Path:
    after = store.info()
    try:
        return season_snapshot.stage_snapshot(
            store.path,
            captured,
            saga_id=store.saga_id,
            captured_at_change_counter=captured_at,
            advance_change_counter=advanced_at,
            advanced_to=after.date,
        )
    except OSError as error:
        log.exception("Failed to save the season-undo snapshot.")
        raise _Refuse(
            Refused("invalid", "Could not save the season snapshot.")
        ) from error


def _applied(
    event: ChangeEvent | None,
    rolls: Sequence[RollEvent],
    checks: Sequence[Check],
    book_codes: BookCodes,
    created_id: str | None = None,
    move: Move | None = None,
) -> Applied:
    return Applied(
        event,
        tuple(made.shown for made in rolls),
        tuple(made.id for made in rolls),
        created_id=created_id,
        checks=tuple(checks),
        move=move,
        book_codes=book_codes,
    )


def _viewer(
    command: Request,
    then: Admission | None,
    now: Admission | None,
    expected_admission: int | None,
    expected_role: Role | None,
) -> Viewer | Refused:
    """Who asked, in their role; refused for a seat revoked since, or given
    another role, since each role's view leaves out things the other could
    clear without knowing. `then` is the seat's admission when it asked."""
    actor = command.actor
    if not isinstance(actor, Seat):
        return DESKTOP
    if (
        now is None
        or then is None
        or now.number != then.number
        or (expected_admission is not None and now.number != expected_admission)
    ):
        return Refused("revoked", "That seat has been closed.")
    if now.role != then.role or (
        expected_role is not None and now.role != expected_role
    ):
        return Refused("stale", "That seat's role has changed since it asked.")
    return Viewer(actor.id, now.role)


def _tell[E](listeners: Iterable[Callable[[E], None]], event: E) -> None:
    for listener in tuple(listeners):
        try:
            listener(event)
        except Exception:
            log.exception("A listener failed.")


def _publish_or_clear_snapshot(staged: Path, saga_path: Path) -> None:
    try:
        season_snapshot.publish_snapshot(staged, saga_path)
    except OSError:
        log.exception("Failed to publish the season-undo snapshot.")
        _unlink_best_effort(staged)
        _remove_snapshot_best_effort(saga_path)


def _unlink_best_effort(path: Path | None) -> None:
    if path is None:
        return
    try:
        path.unlink(missing_ok=True)
    except OSError:
        log.exception("Failed to remove temporary snapshot file %s.", path)


def _remove_snapshot_best_effort(saga_path: Path) -> None:
    try:
        season_snapshot.remove_snapshot(saga_path)
    except OSError:
        log.exception("Failed to remove the season-undo snapshot.")


def _snapshot_names_removed_or_demoted_player(
    records: Sequence[Record], store: SagaReads
) -> bool:
    """Whether restoring `records` would assign any record to a removed Player
    or a storyguide who has since been demoted to a player."""
    retired = store.retired_players()
    roles = {player.id: player.role for player in store.players()}
    return any(
        player_reference_problem(record, retired, roles) is not None
        for record in records
    )


def _found(command: Command) -> set[str]:
    """The ids of the records its Diary entry is about since `command` read and
    found them in the saga. A roll changes its own character alone, so naming
    whom it is made with can't keep the entry from the character's storyguide."""
    if isinstance(command, RollCommand):
        return {command.character_id}
    if isinstance(command, DeleteCalendarEntry):
        # A deleted record's lines are read by nobody, and each Place that had
        # a rating for the day has a line that its storyguide reads.
        return set()
    if isinstance(command, EditBook | DeleteBook | GiveBook):
        # Its lines are about its holders (`_told_of`).
        return set()
    if isinstance(command, RequestCommand):
        # The request it read is its student's, whom the entry is about already.
        return set()
    if isinstance(command, AskForLesson | PlanSeasonBefore | SetSeasonsStartAge):
        return {command.character_id}
    if isinstance(command, PlanSeason | PlanPath):
        # Each line is about whose plans it tells of (`_told_of`), and the one for
        # their teacher's half isn't about the student too.
        return set()
    if isinstance(command, EditHermeticBackground):
        return command.told_of
    if not isinstance(command.read, RecordsRead):
        return set()
    return {i for i, version in command.read.versions.items() if version}


class _Standing(NamedTuple):
    date: SagaDate
    #: The Short-Term levels lost.
    tired: int
    sleep: Sleep | None
    harm: tuple[object, ...]


def _moved_on(was: _Standing, now: _Standing | None) -> bool:
    """Whether they have gone back In Creation or reached another date."""
    return now is None or now.date != was.date


def _rested(
    before: Mapping[str, _Standing],
    after: Mapping[str, _Standing],
    rolls: Collection[RollEvent],
) -> frozenset[str]:
    """Who has rested or moved on. A Command that made `rolls` rests nobody:
    Confidence gives levels back too, for the roll it amends."""
    return frozenset(
        character_id
        for character_id, was in before.items()
        if _moved_on(was, now := after.get(character_id))
        or (now is not None and now.tired < was.tired and not rolls)
    )


def _slept(
    before: Mapping[str, _Standing], after: Mapping[str, _Standing]
) -> frozenset[str]:
    """Whose night is no longer to come as a roll said, or who has moved on."""
    return frozenset(
        character_id
        for character_id, was in before.items()
        if _moved_on(was, now := after.get(character_id))
        or (now is not None and now.sleep is None)
    )


def _harmed(
    before: Mapping[str, _Standing], after: Mapping[str, _Standing]
) -> frozenset[str]:
    """Whose wounds or death have changed, or who has moved on. A roll that did
    it is held only after this."""
    return frozenset(
        character_id
        for character_id, was in before.items()
        if _moved_on(was, now := after.get(character_id))
        or (now is not None and now.harm != was.harm)
    )


def _keep_account(
    tx: Transaction, change: Change, command: Command, told: str | DiaryLine
) -> None:
    """Write the Diary entry for what `command` changed, or only that a
    storyguide changed it. What is for the storyguide alone follows it,
    in an entry of its own that no player may read. Every entry that names a
    record it deleted keeps who knew of that."""
    viewer = change.viewer
    if command.writes_diary:
        if isinstance(told, str):
            told = DiaryLine(told, command.line_kind)
        about = _enter(tx, command, viewer, told, read_by_all=command.read_by_all)
        for aside in change.for_storyguide:
            tx.write_diary(actor_name(command.actor), aside, about, kind="aside")
    elif viewer.role == "storyguide" and not isinstance(command, DiaryEntryCommand):
        tx.record_storyguide_change(actor_name(command.actor))
    keep_who_knew(change.saga, tx, tx.removed)


def _told_of(tx: Transaction, changed: Iterable[str]) -> set[str]:
    """Whom a Diary entry for these changes is about: whose a Season plan or a
    book is, in place of it. One handed on is about both who had it and who has it."""
    return {who for each in changed for who in tx.stands_for.get(each, {each})}


def _enter(
    tx: Transaction,
    command: Command,
    viewer: Viewer,
    line: DiaryLine,
    also_about: Collection[str] = (),
    *,
    read_by_all: bool = False,
) -> frozenset[str]:
    """Write `line` in the Diary for what `tx` changed since its last entry, in the
    name of whoever asked for `command`. The ids of the records it is about, which an
    entry every seat reads must not have."""
    changed = _told_of(tx, tx.fresh)
    if isinstance(command, Create | Put):
        # An entry is read by whoever runs, or may know of, all it is about.
        # The Place made or handed on with a covenant may be neither to
        # somebody the covenant's entry is for.
        changed = {tx.created_id or command.record.id}
    about = frozenset(changed | _found(command) | set(also_about))
    if read_by_all and about:
        raise RuntimeError(
            f"{type(command).__name__} changed {sorted(about)} without an entry of"
            " its own, and every seat would read of it."
        )
    asked_for_by_player = viewer.role == "player"
    kind = line.kind
    if kind == "change" and not asked_for_by_player:
        kind = "change by storyguide"
    tx.write_diary(
        actor_name(command.actor),
        line.words,
        about,
        as_player=asked_for_by_player,
        read_by_all=read_by_all,
        kind=kind,
        named=line.named,
        source=line.source,
        activity=line.activity,
        brief=line.brief,
        longer_text=line.longer_text,
    )
    return about
