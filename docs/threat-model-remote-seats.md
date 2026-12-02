# Threat model: Remote seats

Status: reviewed, 2026-11-09 (STORY-2218): every threat below has a control, a test and a Help line, and the crypto and handshake had an independent read; its findings are fixed or listed under residual risks. Worked through in STORY-2212. Design: [ADR 0009](adr/0009-remote-seats-are-outbound-only.md). Terms: see GLOSSARY.md (Remote seat, Invite, Device credential).

## 1. What we protect

Ranked by what a leak or a change would cost.

1. The saga's Secrets, and records the players don't yet know.
2. The integrity of the saga: no unauthorised edits, no lost data.
3. The storyguide's PC and the rest of their files.
4. Each player's computer and files.
5. Each player's passcode and Device credential.
6. Players' IP addresses and when they play.
7. Availability on game night.

## 2. Who we defend against

| | Actor | Note |
|---|---|---|
| A | A bad player who holds a real seat | Can send any message the protocol allows |
| B | An outsider who finds the public address | Reaches only the handshake and redemption |
| C | Someone who steals an Invite or Device credential | |
| D | A network eavesdropper or modifier, including the tunnel provider | |
| E | A malicious or compromised host | Attacks players |
| F | A player's own compromised computer | Cannot be fully defended from inside the app; the model says what is and isn't promised |

## 3. Parties and trust boundaries

```mermaid
flowchart LR
    subgraph P["Player's computer"]
        PA["Desktop app (Remote seat client)"]
        PK[("OS keychain: Device credential")]
        PA --- PK
    end

    subgraph T["Tunnel provider (untrusted for content)"]
        TN["HTTPS tunnel"]
    end

    subgraph H["Storyguide's computer"]
        L["Listener: handshake and Invite redemption only"]
        C["Core: message registry, validation, viewing.py, players.guard_changes"]
        S[("Saga folder")]
        HK[("OS keychain: host private key")]
        O["Rest of the PC (never reachable)"]
        L --> C --> S
        L --- HK
    end

    PA -- "B1: outbound WebSocket, end-to-end encrypted" --> TN
    TN -- "B2: forwards to localhost only" --> L
    L -. "B3: untrusted input becomes validated message" .-> C
    C -. "B4: only the saga folder" .-> S
```

Boundaries:

1. **B1**: the player's desktop to the tunnel provider.
2. **B2**: the tunnel provider to the host's listener. End-to-end encryption means the provider carries what it cannot read or alter.
3. **B3**: the listener to the core. Most controls live here.
4. **B4**: the core to the host's files. This is where "keep the host safe" is decided.

## 4. Decisions made while modelling

- The host's private key lives only in the OS keychain, never in the synced data folder; with no keychain, Remote seats are refused.
- "Rotate host key" invalidates every Invite and Device credential at once.
- End-to-end protection is a second TLS 1.3 session inside the WebSocket, pinned to the host certificate hash carried by the Invite. TLS gives fresh session keys, forward secrecy and replay protection; the spike in STORY-2213 confirmed it is practical, and `tests/test_remote_secure.py` proves it is authenticated encryption (a changed byte ends the session) at TLS 1.3.
- The inner session proves the *host* to the player and hides traffic from the tunnel provider. It does not prove the *player* to the host: anyone who finds the address completes the same handshake. The player half comes from redeeming an Invite, then the Device credential and the passcode, all sent only after the handshake (the order SSH uses).
- Player ids are not secrets. Every seat's snapshot lists each Player by id and name, every Chronicle frame carries its author's id, and a Roll request names each character's roller. Nothing may treat knowing a Player id as proof of who someone is or as leave to do something: sign-in is the Device credential and the passcode, and the host decides every right from the signed-in connection. A change that keys a capability, link or secret to a Player id breaks this assumption and must be threat-modelled again.
- The pin is not a secret. Every outsider who connects sees the host's certificate and so its pin. A leaked pin is not an incident; the pin only tells a player which host to trust.
- The Invite will travel over chat apps, not in person, so the channel is the trust root and can be altered in transit. An attacker who swaps the address and pin sends the player to a fake host. Two controls: (1) the player's app shows the host's fingerprint as six short words (about 66 bits; three words, about 33, could be matched by an attacker generating keys until one fits), and the Storyguide reads them out on the voice call the group is already on; (2) the passcode is never sent, only a proof bound to the host's pin (below), so a fake host with a different pin learns nothing it can replay.
- Passcode proof. The host sends the saga's stored salt and a fresh random nonce; the client derives the scrypt digest from the passcode and that salt, and answers HMAC(digest, nonce + pin). The host holds the same digest (it is what `players.py` stores) and checks the answer. A proof made for a fake host is bound to the fake's pin and fails at the real one. Trade-offs, stated plainly: the stored digest is password-equivalent for this proof, so the saga file must be guarded (it already holds the Secrets); and a fake host can still guess a weak passcode offline from the proof it receives. A stronger scheme (a password-authenticated key exchange) has no well-reviewed Python library today. A minimum passcode length is proposed to limit the offline-guess case. Accepted; built in STORY-2215.
- Nothing secret goes in the outer URL, path, query or headers. The tunnel provider logs the HTTP upgrade request. An Invite's code, a credential or a passcode travels only inside the private session, so a later convenience such as "put the invite code in the link" must not be added. The link may carry the host address and the pin, which are not secret.
- A connection that has not signed in within ten minutes is closed (redeeming an Invite and waiting for the storyguide's approval fit well inside), so strangers can't hold the places open; and the limits count an IPv6 address by its /64 network, which one person holds whole. A proof is refused unless it is 64 hex digits, before anything is compared. A player's app refuses a challenge whose salt or nonce isn't the size the app makes, so a hostile host can't give every player one short salt and guess them all from one table.
- Behind a tunnel every connection arrives from the same local address, so per-address limits would put a flooder in one bucket with every player. Whatever starts the host behind a tunnel must turn on `trust_forwarded_address` (the header is safe to trust because the listener accepts only local connections). The listener control sets it (STORY-2219).
- A pin a player pastes is normalised (case, spaces, colons) before it is compared; text that cannot be a pin is refused with a plain message.
- The audit log lives in the host's data folder outside the saga file, so players never receive it. It records events and ids (who, when, which record), never passcodes, credentials or message bodies. The Storyguide sees it in the Remote seats list, and it is kept for a year.
- Repeated wrong passcodes lock only that device on that seat, with growing delays and a note to the Storyguide, so a guesser cannot lock a real player out. A Device credential is needed to reach the passcode step at all.
- A Device credential is made at the moment the player's app collects it after approval, handed over in that one reply and never stored in plain text on the host (only its SHA-256). If the reply is lost the player redeems a fresh Invite; there is no resend. The credential belongs to one player, so sign-in has no name to type or guess. A signed-in connection is checked against the device before every message, and a revoke also closes it at once.
- A passcode must be at least 14 characters to be set, and an older shorter one cannot be used from a Remote seat (it still works at the table) until it is changed. A fake host can guess a weak passcode offline from one challenge; length is the defence. Which passcodes are long enough is noted in the host's data folder, not the saga (keyed to the passcode's salt, so a passcode changed any other way counts as too short until set again), and no export of the saga carries its Players: the passcode hashes are password-equivalent for the proof, so they never leave the saga file.
- A player changes their own passcode (ADR 0013) by signing in afresh with the old one, on a connection of its own, then sending the new one's scrypt digest under a salt their app chose; the passcode itself is never sent. The host takes the change only as the very next message after a passcode proof on that connection, so a seat signed in earlier (a borrowed or stolen computer) cannot take the passcode over; and every sign-in remembers the passcode's salt it was made with, so a change by the player or a reset by the storyguide ends every other sign-in at its next message (the closing review, STORY-2218). The 14-character rule is checked by the player's app, since the host can't; a modified app could set a shorter passcode, but only for its own player. A wrong old passcode counts toward the lock-out. A forgotten passcode is reset out of band: a device that already has a seat asks (`ask_reset`, its credential required; anything else gets the uniform refusal), the ask waits in the storyguide's Requests, and the storyguide confirms by voice before setting a new passcode. No email links or secret questions. The audit log records the change and the ask, never a passcode.
- A Player in the Storyguide role (troupe-style play, ADR 0014) may hold a Remote seat. Its snapshot is the whole saga, Secrets included, less the passcode hashes, and the host's Remote seat files never leave. Its saves go as one change to the whole saga (only the places that changed, before and after), refused for any player's seat; the host folds it in with the hosted three-way merge, refuses any change to the saga's Players, refuses an advance made from a date the saga has left (naming who advanced), and backs the saga up before an advance. Only the host grants the role; approving a storyguide's device, and promoting a Player whose devices have seats, say plainly that the device will see everything, and a role change is logged. A storyguide's device is therefore as sensitive as the host's saga file: revoke it as soon as it is lost.
- Rotating the host key ends every Invite, request and Device credential, because players' apps pin the old key; players need new Invites.
- The listener runs as a process of its own, started and stopped from the Storyguide's Host for Players window. The two share the Remote seat files in the host's data folder, each change made under a lock with the file read again, so a revoke is never overwritten by an older copy; the listener cuts the connection of an ended device within a second, and checks the device before every message. Behind a tunnel the forwarded-address header is always trusted (the listener answers this computer only), and of a list header (X-Forwarded-For) only the last entry, the one the tunnel added, counts.
- A seat reads one snapshot of the saga, built by `seat_view`: the pages hide much from a player only as they are drawn, so the snapshot takes all of it out of the data itself (unknown records and every line, link, pin and member that names one, unrevealed Secrets, a story's stages to come, its lead and clock, and whether it moves on its own, is delayed or has begun, Roll Tables, hidden research targets, a season record's lines of a character, covenant, laboratory or place the reader may not read, passcode hashes). A test seeds a marked word in each hiding place and requires none of them in the snapshot. A player's export is their seat view too. A revision is a hash of that seat's view, so a player learns only of changes they can see. Pictures go by name, only those the snapshot names, never by path. The snapshot travels compressed in parts after one request, checked by size and SHA-256, capped at 50 MB packed and unpacked; the player's copy is held in memory only and opened as a saga file is, and anything it can't read ends the conversation. Each side refuses another major app version.
- A seat changes the saga one record at a time (ADR 0010): the record as its Seat view had it and as the Player left it, merged three ways onto the host's full record, then what is hidden from the Player (Secrets, links and Diary lines about unknown records, a hidden research target) put back from the host's, so a change can never remove what the Player couldn't see, and Secrets a Player sends are ignored. `players.guard_changes` checks every change on the host; season plans and lab projects are only the Player's own characters'. A change is at most 2 MB packed and unpacked, sent in parts with its size and SHA-256 announced; a malformed or forbidden one gets the uniform refusal, counts as a strike and is logged, and every saved change is logged by record (kind and id, never content).
- A Secret can be Part of one or more stories (its `part_of`, a list of story ids), and a story's page gathers its Tied lines when drawn. A story's id is made from its name, so a tie names the story as surely as its title: `seat_view` takes out of every Secret a seat holds the ties to stories that seat may not read, as it takes out links to unknown records. The Tied lines are each drawn through the reader's read of the line's own record (`viewing.as_read_by`), never from the story, so a tie is never a way to read a Secret. On the host's own window, a storyguide reading a story sees another storyguide's hidden lines only as a count, by storyguide; a seat holds none of another storyguide's hidden Secrets, so it shows no count at all. A seat edits a Secret's ties by the record-edit messages it already sends: a player's Secrets are ignored (the host's are put back), and a storyguide's change has the ties it couldn't see put back from the host's record before the merge (`saga_delta.fold`), so a change can never remove a tie to a story its sender can't read. A tie must be a plain id (ADR 0028).
- A Message is spoken as a character, or out of character (Speaking as). The seat sends only the id of whom it speaks as; the host checks it against the signed-in Player (`table_rules.why_not_speak_as`: a character they play tonight, a shared grog they Steward that no one plays tonight, or, for the Session's storyguide, any character or Bestiary creature), takes the name from its own saga, and sends seats that name alone, never the id. An id the seat may not speak as and one that names nothing get the same refusal. A storyguide who voices a creature tells the table its name, by their own choice.
- The Chronicle line sends what the pane's buttons send (`chronicle_commands`): plain words become a Message to the Table, and a Chronicle command becomes the same Table verb call. Nothing new crosses the network, and the host checks each call as it checks the buttons' (`chronicle.why_not_message`, `table_rules.why_not_speak_as`), so a seat's parsing is never trusted. The risk the line adds is words meant for a few reaching everyone. A line starting with `/` is always a command and never a Message, so a mistyped command, or a Whisper with no `:` or an unknown or Away name, is refused under the line and sends nothing; a Whisper never falls back to the Table. `/as` chooses only among those Speaking as offers, and a name that matches none gets the same refusal whether or not a character of that name exists. The line's history (Up) is kept in memory only, never written.
- Remote messages are handled in their own process that reaches the saga only through the core. No operating-system sandbox in the first version: a flaw in the core could still reach the Storyguide's user account.

## 5. Threats and controls (STRIDE per boundary)

S spoofing, T tampering, R repudiation, I information disclosure, D denial of service, E elevation of privilege.

| Boundary | | Threat | Control |
|---|---|---|---|
| B1 player to tunnel | S | A fake host (E, D) | Host public key from the Invite; handshake fails on a mismatch |
| | S | An Invite altered in transit, sending the player to a fake host (C, D) | Host fingerprint shown as words and read aloud on the group's voice call; if they differ the app sends nothing (no redemption, no device key, no passcode proof); passcode sent only as a proof bound to the host's pin |
| | T, I | Eavesdrop or alter (D) | End-to-end authenticated encryption, forward secrecy |
| | D | Tunnel drops | Client reconnects by itself with the passcode's derived key, held in memory only, until the app closes, the game is left or the seat ends (going back to the shelf keeps the game signed in, so reopening it asks nothing); changes made meanwhile wait in memory and closing first asks; a refused device is not retried |
| B2 tunnel to listener | S | An outsider reaches the address (B) | Listener answers only the handshake and redemption |
| | T | Replay (D) | Ephemeral session keys, message counter |
| | I | Metadata: IP, timing, size | Accepted and documented; payload unreadable to the provider |
| | D | Floods (B) | Connection caps, rate limits, provider's own protection |
| | I | Host-to-seat events (protocol 2, ADR 0019): a Private or Blind roll, or a whisper, reaching a seat outside its Audience (A) | Who may see each Chronicle entry is decided at the host (`chronicle.sees`) before it is sent; an entry a seat may not see is never sent, rather than sent and hidden; a Blind roll's Player is sent only that it was rolled; only an entry's Audience kind travels, never the Players chosen; a Whisper's body names those it is to by name only, which each of them already reads on its card, and their Player ids stay at the host (each kind's `held_back`); each frame says only whether the entry is for that seat's Player (`for_you`, worked out at the host from the whole Audience, ADR 0031), never who else it is for; Player ids that do travel, by design, are each frame's author and a Roll request's rollers (Player ids are not secrets, section 4); a test seeds a marker in a Private and a Blind roll, and in a Whisper, and requires it absent from every other seat's frames, and tests over real connections require no recipient's Player id in the Audience or body of any seat's Whisper, from the host or from a Player |
| | D, E | Events connection held open or flooded (A, B) | A second connection, signed in like the first and used for nothing else: anything the seat sends on it ends it; it ends with the sign-in; frames within the message cap; rolls limited per seat (30 a minute) apart from other requests; a roll is what to roll, never a number, rolled at the host (ADR 0018) for a character the seat's Player plays that evening, or a shared grog they Steward that no one plays that evening (`table_rules.rolls_for`); a roll from the sheet names only the Characteristic, Ability and Specialty, and the host reads the scores from its own saga; a Confidence spend counts as a roll, and the host checks it against the roll it names, the Confidence Score and the points left; an answer to a Roll request counts as a roll and is checked against the request, the character named and who rolls it; a hidden Ease Factor is written in an entry of its own for the storyguide alone, so it is never in a frame a seat is sent (a test seeds it and requires it absent) |
| B3 listener to core | S | Stolen Invite or credential (C) | Single use, 24 h, Storyguide approval; passcode as well; Device credential in keychain; revoke; idle expiry |
| | T | Malformed or oversized messages (A, B) | Registry of allowed types; type, shape and size checks; no deserialiser that runs code; a change's records checked field by field against the app's own record types, strictly (unknown keys and older shapes refused), the field named in the log (`shapes.py`, ADR 0012) |
| | E | A seat asks for more than its rights (A) | Seat checked on every message; `viewing.py` and `players.guard_changes`; a change to the whole saga only from a Storyguide-role seat, never to the Players |
| | S, E | A seat speaking as a character not its own, or naming a hidden one to learn it exists (A) | The host checks the Speaking as id against the signed-in Player (`table_rules.why_not_speak_as`), never what the seat claims; the name shown is the host's; an unknown id and one not theirs get the same refusal; the id stays at the host (the Message's `held_back`), seats are sent the name; the field is a short optional string in the message registry |
| | I | A Whisper typed in the Chronicle line reaching the Table: a mistyped command, a Whisper with no `:`, or one naming someone unknown or Away (A, by mistake) | A line starting with `/` is never a Message (`chronicle_commands.run_line`): an unknown command or bad words are refused under the line with nothing sent; a Whisper's names must each be a Player at the Session or the whole line is refused, naming them; the audience is shown above the line before Enter (tests in `tests/test_at_table.py`) |
| | S, I | `/as` naming a character the person may not speak as, to speak as it or learn it exists (A) | `/as` matches only among `table_rules.speaking_as`'s offers; no match and a hidden match get one refusal; the host checks the speaker on every Message regardless |
| | I | Learning that a hidden record exists (A) | An unreadable record is treated as not existing; one uniform error; presence ("here") names others only on a record the seat may read, and notes no other |
| | I, E | One storyguide reading or changing another's story (A, a Storyguide-role player) | ADR 0015: a record with its own storyguide leaves the host for any other storyguide's seat as the players have it (`seat_view.py`); a whole-saga change touching it, or taking a record for anyone but the sender, is refused (`saga_delta.fold`); Advance Season is left to the host's computer while another storyguide runs stories; each switch between Playing and the storyguide role is logged |
| | I | A season's record or Previously On naming someone hidden from the seat (A, a Storyguide-role player) | A season record's line is of one record (a character, covenant or laboratory, or a place whose upkeep went unpaid; an older save's line with no id is known by its name); `viewing.record_lines` and `viewing.season_records` give a reader only the lines of records they may read, and every season reader asks them (the Seasons page and Summary, the saga page, the tree, Previously On), the host's own window in Player view too; `seat_view` takes the other lines out of the snapshot, so a seat never holds them (marked lines in `tests/test_seat_view.py`); a storyguide's seat that holds only some of the lines can't change the seasons recorded, since its shorter list would replace the host's (`saga_delta.fold`); Previously On leaves out of a chapter's cast any name its reader may not read, rather than writing "(unknown)", which would say someone was there; a recap is built when asked and never kept |
| | I | A story hidden from the seat named by a Secret's Part of, or another storyguide's hidden Secrets read through a story's Tied lines (A, a Storyguide-role player) | `seat_view` drops a tie to a story the seat may not read from each Secret it keeps (marked story in `tests/test_seat_view.py`); the Tied lines read each record through `viewing.as_read_by`, so a hidden line of a record another storyguide runs is at most a count on the host's window and nothing on a seat |
| | T | A storyguide's change dropping another storyguide's tie it couldn't see, or a tie naming a file path (A, a Storyguide-role player) | `saga_delta.fold` puts back, Secret by Secret, the ties to stories the sender may not read; a player's Secrets are the host's (`seat_changes`); `part_of` is shape-checked as plain ids (`shapes.RECORD_LINKS`, ADR 0028) |
| | I | A player's private notes and goals read by another player (A) | `viewing.reads_private`: only the character's players, Steward and storyguide; `seat_view` leaves them out of every other seat and export, unshared goals too |
| | S | A forgotten-passcode reset used to take over a seat (C) | Only a seated device can ask; the storyguide confirms by voice and sets the passcode; no automated reset |
| | R | "I never did that" | Audit log of invites, approvals, sign-ins, revocations, changes, passcode changes and resets asked |
| | D | Expensive requests (A) | Per-seat rate limits and result-size caps |
| B4 core to files | E | Path traversal (A) | Records by id, never client-supplied paths |
| | T | Bulk overwrite (A) | Per-record changes only, merged per ADR 0005 |
| | I, E | Reaching other files on the PC | Separate process, saga access only through the core; residual risk stated above |
| | D | Disk fill | Size caps on records and portraits |
| Host to player | all | A malicious host (E) | Client converts and checks everything once on load (the snapshot shape-checked strictly, field by field, ADR 0012), caps sizes, executes nothing; a shown written Handout's text is drawn only through the tag parser (handout_markup.blocks), which knows the app's own six tags and turns anything else into escaped words, its Stationery one of the app's own (else vellum), and its pictures only bare file names in the Show folder, each fetched by the picture request; a Joined game's saga and pictures stay in memory, and only the game's address, pinned fingerprint and name are written (settings) and its Device credential (keychain); bookmarks and local files never sent |
| Player's own computer | all | Malware (F) | Not defended from inside the app; the credential sits in the keychain and the Storyguide can revoke |

## 6. Alternative transport considered: WebRTC (not now)

A peer-to-peer data channel (for example `aiortc`) would drop the tunnel. It is not used in the first version because it gives every player the host's IP address (the very actor A we model first), still needs a rendezvous step, fails behind carrier-grade NAT without a relay, is heavy to package, and opens inbound UDP on the host. If it is added later it enters at boundaries B1 and B2 and must be threat-modelled again; B3 and B4 do not change.

## 7. Residual risks we accept and state plainly

- The tunnel provider sees metadata (IP addresses, timing, message sizes) but not content.
- A player who skips the voice check and receives an altered Invite connects to a fake host; the passcode proof limits the harm to an offline guess at a weak passcode, but what the fake host then shows the player is the fake's.
- A compromised player computer (malware) is out of the app's reach.
- A compromised host PC exposes the whole saga, and a flaw in the core could reach the Storyguide's user account.
- A hostile Storyguide sees players' IP addresses.
- Availability depends on the tunnel and on the host's PC being on.
- For "another tunnel" the listener trusts the last entry of `X-Forwarded-For`. A tunnel that sets no such header puts every player in one bucket for the limits; one that passes a player's own header on without adding its own would let them choose their bucket. Cloudflare Tunnel (its own header), ngrok and Caddy add the entry; the hosting guide names the tunnels it describes.
- A player's own passcode change is checked for length by their app only (ADR 0013): a modified app could set a short passcode for its own player. For a Storyguide-role player that weakens the seat that reads most; the host's Players list shows whether a passcode is long enough.
- Six words are a strong check (about 66 bits) only if all six are compared: the Help asks for all six.
- A Session's Chronicle (ADR 0020) is kept whole on the host's computer, Private and Blind rolls and whispers included; the Audience decides what each seat is sent and what the host's own window shows, not what the host could read. The Help says so.
- A season record's line keeps the words it showed when the season was applied ("what" and the result, such as who taught whom). A line a reader may read is shown whole, so its words could name a record hidden from them; the line itself is about a record they know.
- A storyguide for each story (ADR 0015) is kept by the app, not by encryption: the host's saga file holds every record whole, so the host can read another storyguide's Secrets by opening the file. It keeps friends from spoiling each other's stories, and says so in the Help.
- A storyguide reading a story on the host's window learns how many hidden lines another storyguide has tied to it, and whose they are (never what they say, nor which record holds them). The count is there so a storyguide knows to talk to the other before the story moves on.
- A storyguide's seat may tie its own Secret to a story it can't read, if it guesses the story's id (a name). The host keeps the tie: it reveals nothing back to the seat, which no longer sees it, and the other storyguide sees that line as any other record's.

## 8. A self-hosted box (headless host)

A headless host (a container on a NAS, an always-on Linux box, a small rented server) runs this same listener, so everything above holds there too. What changes when the host key is a file on the box, the code comes from a published image, and the host is looked after from a shell (the file key store, the container and its tunnel, the admin word, backups and the rotation runbook) has a model of its own: [Threat model: A headless host](threat-model-headless-host.md), designed in [ADR 0022](adr/0022-a-headless-host-keeps-its-key-in-a-file.md).
