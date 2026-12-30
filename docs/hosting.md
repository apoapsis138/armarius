# Hosting a saga for your troupe

In Armarius 6, the storyguide hosts Remote seats directly inside their own
desktop app (ADR 0048). There is no separate server program, no headless host
image, and no second copy of the saga file to sync or merge.

## How hosting works

- **One writer, one saga file:** your app owns the `.armarius` file through
  its single writer. When you open hosting, a dedicated background thread
  listens for Remote seats on `127.0.0.1` and hands each seat's request to
  the same writer your own window uses. A saga open in one Armarius can't be
  opened in a second until the first closes it or stops.
- **No separate server process:** hosting runs in-process on a dedicated
  background thread while the saga is open and stops cleanly when hosting
  stops or the saga closes.
- **End-to-end TLS 1.3:** every seat connects through your HTTPS tunnel
  (such as Cloudflare Tunnel, Tailscale Funnel, or an SSH reverse tunnel) to
  your local listener. Inside the WebSocket, Armarius runs a second TLS 1.3
  session pinned to your host public key so the tunnel provider cannot read
  or alter saga data.
- **Keychain storage:** your host private key lives only in your operating
  system's keychain (Windows Credential Manager, macOS Keychain, or a Linux
  Secret Service), never in your save folder.
- **Saved seats survive restart:** Players, approved Device credential hashes,
  unused Invite code hashes (24 hours), waiting join requests (1 hour) and
  forgotten-passcode requests are saved in the `.armarius` saga file through
  the single writer. Closing and reopening Armarius re-admits every live
  computer matching your host key so players sign in again without a fresh
  Invite. Moving the saga file to a computer with a different host key leaves
  those rows intact (so moving it back restores them) while preventing sign-in
  under the mismatched key. Exports carry Players' ids, names and roles only —
  never passcodes, Device credentials, Invites or requests — and Undo Advance
  never touches saved seats or revocations.

## Fresh Invites in Armarius 6

Invites from Armarius 5.x are **not** honoured. After upgrading to Armarius 6,
send each player a fresh Invite:

1. On the saga's page, open **Saga Management**, click **Host for Players**,
   then **Host**. Give the **Tunnel address**, the **Tunnel** and the **Port**
   (8790 unless you change it), and point your tunnel at that port on this
   computer.
2. Under **Players**, click **Add** and name the player. Keep the passcode
   Armarius suggests or type one of your own of at least 14 characters, and
   tell it to them by voice.
3. Click **Add and Invite**, or **Issue Invite** for a player already there,
   and copy the line (`armarius6:...`). Each Invite lets in one
   computer, expires after 24 hours, and is bound to this saga and to your
   current host key. Your saga file keeps only a hash of the Invite's code.
4. Send the Invite to the player and compare the **six-word host fingerprint**
   by voice before they finish signing in. The passcode itself never crosses
   the internet; only a scrambled proof bound to your host key pin is sent.
5. The player's computer now waits for you, for up to an hour. Their app has
   made a Device credential of its own (kept in their OS keychain), and your
   saga file keeps only its hash. Have the player read out the three
   host-picked verification words it shows. If they match those under
   **Requests**, click **Approve**.

A player with a second computer needs an Invite for it too, and signs in with
the same passcode.

## Managing seats during play

- **What seats see:** every seat receives only its own `seat_view` — never
  unrevealed Secrets, hidden records, other players' private notes, or another
  storyguide's assigned records (ADR 0015). Live updates are pushed only when
  something a seat is allowed to read changes.
- **Changing roles and removing players:** switching a seat between player and
  storyguide pushes a fresh view immediately and refuses any in-flight edit
  queued under the old role. Demoting a storyguide while records are assigned
  to them, or removing a player while records name them, is refused; removed
  player ids are never reused.
- **Revoking:** **Revoke**, under **Seats**, immediately closes that computer's
  connection, clears any passcode request it sent, drops held rolls and
  refuses Commands queued before the revoke across that player's computers
  while keeping the player's other computers connected for fresh changes.
  Revoking a whole seat closes all of the player's computers and ends their
  unused Invites and requests. Letting in another computer ends nothing.
- **Wrong passcodes:** each one makes that computer wait longer before it may
  try again, up to about a minute. The player's other computers aren't held up.
  Lockout counts and seat generations stay in memory and are not saved in the
  saga file.
- **Rotating the host key:** **Rotate Host Key**, under **Seats**, ends every
  existing Invite and Device credential; issue fresh Invites afterwards.
- **Forgotten passcode:** there is no automatic reset. Verify the player by
  voice, then use **Set New Passcode** under **Requests**. Only a computer you have
  already let in can send you the request.
- **Changing a passcode:** a player who knows theirs can change it themselves,
  without you. A new passcode, theirs or yours, holds for all of that player's
  computers at once and signs the others out.
