# Hosting a saga for your troupe

In Armarius 6, the storyguide hosts Remote seats directly inside their own
desktop app (ADR 0048). There is no separate server program, no headless host
image, and no second copy of the saga file to sync or merge.

## How hosting works

- **One writer, one saga file:** your app owns the `.armarius` file through
  its single writer. When you open hosting, a dedicated background thread
  listens for Remote seats on `127.0.0.1` and hands each seat's request to
  the same writer your own window uses.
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

## Fresh Invites in Armarius 6

Invites from Armarius 5.x are **not** honoured. After upgrading to Armarius 6,
send each player a fresh Invite:

1. Open the in-process listener on `127.0.0.1` and point your tunnel at its
   bound port.
2. Add the player with a passcode, one Armarius suggests or one of your own of
   at least 14 characters, and tell it to them by voice.
3. Issue an Invite for the player (`armarius6:...`). Each Invite lets in one
   computer, expires after 24 hours, and is bound to this saga and to your
   current host key.
4. Send the Invite to the player and compare the **six-word host fingerprint**
   by voice before they finish signing in. The passcode itself never crosses
   the internet; only a scrambled proof bound to your host key pin is sent.
5. The player's computer now waits for you, for up to an hour. Have the player
   read out the three words it shows, and let it in if yours are the same. Their
   app has made a Device credential of its own, and your machine keeps only its
   hash.

A player with a second computer needs an Invite for it too, and signs in with
the same passcode.

## Managing seats during play

- **What seats see:** every seat receives only its own `seat_view` — never
  unrevealed Secrets, hidden records, other players' private notes, or another
  storyguide's assigned records (ADR 0015). Live updates are pushed only when
  something a seat is allowed to read changes.
- **Changing roles:** switching a seat between player and storyguide pushes a
  fresh view immediately and refuses any in-flight edit queued under the old
  role.
- **Revoking:** revoking a seat immediately closes the connections of all its
  computers, ends its unused Invites and refuses any Command still waiting in
  the writer's queue. Letting in another computer ends nothing.
- **Wrong passcodes:** each one makes that computer wait longer before it may
  try again, up to about a minute. The player's other computers aren't held up.
- **Rotating the host key:** rotating your host key in the keychain ends every
  existing Invite and Device credential; issue fresh Invites afterwards.
- **Forgotten passcode:** there is no automatic reset. Verify the player by
  voice and set another passcode from the host. Only a computer you have
  already let in can send you the request.
- **Changing a passcode:** a player who knows theirs can change it themselves,
  without you. A new passcode, theirs or yours, holds for all of that player's
  computers at once and signs the others out.
