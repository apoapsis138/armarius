# Join a Saga
<!-- help: join-game -->

Join a saga your storyguide hosts on their own computer, from your own copy of Armarius, over the internet. Click **Join a Saga** on the Sagas page. The first time takes a few steps. After that you sign in with your passcode.

### The first time
<!-- help: join-game-first -->

1. **Paste the invite** your storyguide sent you, a line that begins `armarius6:`. If you already copied a valid invite, Armarius fills it in from your clipboard automatically (anything else on your clipboard is ignored and discarded). Each invite works once, on one computer, for 24 hours. Click **Continue**.
2. **Check the six words and name your computer.** Your storyguide reads six words out on your call. Compare every one with the six on your screen, since the first two or three alone are far easier to fake. Check or edit this computer's name, so your storyguide knows which computer is asking. If all six words match, click **They match, ask for a seat**.
3. **Stop if they differ.** If they don't match, click **They don't match**. The invite may have been changed on its way to you, so nothing is sent. Ask for a new one, by another way if you can.
4. **Read your three words** to your storyguide. Your storyguide's computer picks three fresh words for this request. When they match what their screen shows, they let you in, and the window moves on by itself.
5. **Type your passcode**, the one your storyguide gave you (at least 14 characters). The saga opens.

The saga then stays on your Sagas page, marked **Hosted elsewhere**.

### When your version and the host's differ
<!-- help: join-game-versions -->

Joining compares your protocol version with your storyguide's on the very first message. If the two versions do not match, joining stops and tells you whether your copy of Armarius or your storyguide's is older so the older copy can be updated.

### Coming back, reconnecting, and leaving
<!-- help: join-game-again -->

Click the saga's **Hosted elsewhere** card on the Sagas page and type your passcode. You stay signed in until you close Armarius, open a saga on this computer, leave the saga, or your seat ends. Returning to the Sagas page and opening it again during the same session does not ask for your passcode again, unless you opened a saga on this computer in between.

If the connection drops or your storyguide restarts Armarius while you play, the page you were reading stays under a note, **Connection lost; trying again…**, and your app reconnects automatically with back-off using the key held in memory for this session. [How to play from a Remote seat](help:guide-remote-seat) says what happens to a change or a roll you were making. Any refusal (a revoked seat, a rotated host key, or a changed passcode) stops reconnecting, clears the view, and explains why.

If the host's address has changed, **Can't Reach the Host** lets you paste the new address and click **Try Again** while keeping your seat.

If your seat has ended (your storyguide revoked it or rotated their host key), **Seat Ended** explains why and offers **Forget It**. To join again you will need a new invite. **Leave Saga** on the saga's card forgets this computer's seat from your side after asking you to confirm.

### Changing or forgetting your passcode
<!-- help: join-game-passcode -->

**Change Passcode** on the saga's card changes it without involving your storyguide. Type the passcode you have now, then the new one twice. It needs at least 14 characters, and a few words you will remember, such as "grey owl over the mill", are easiest. A wrong current passcode counts toward the lock-out on this computer, as signing in does. From then on you use the new passcode on every computer you join from, and any other computers signed in with the old passcode are signed out.

Forgotten it? Click the saga on the Sagas page, then **I've forgotten my passcode** in the sign-in window. Your storyguide is asked. They check it is really you, on your call say, and give you a new passcode, which you type in the same sign-in window. Your old passcode holds until then, and signing in with it cancels the request. This computer keeps its seat, so you need no new invite. Only a computer that already has a seat can ask.

### What a host can and can't see or do
<!-- help: what-a-host-sees -->

- **Your saga, as you may see it, is all you receive.** Secrets you have not been told, records you do not know of, and other things your storyguide keeps to themselves never leave their computer.
- **Nothing of the saga is saved on your computer.** This computer stores only its Device credential in your operating system's keychain (Windows Credential Manager, macOS Keychain, or a Linux Secret Service) and the public hosted-saga list (saga id, name, address, and host pin) in app settings. The derived passcode key stays in memory only and is forgotten when you close Armarius. The saga stays in memory while open.
- **Your passcode never crosses the internet.** Signing in, your app proves it knows the passcode against a fresh nonce bound to the host's pin, which is useless to anyone who overhears or pretends to be the host. When you change it, only the new passcode's scrambled form is sent inside the encrypted connection.
- **The six words are your check that you reached your storyguide**, not someone in the middle. Compare all six on your call each time you join from a new invite.
- **What your storyguide's computer sees:** your internet address, as any website does, when you play, and the changes you make. Each change is recorded in their audit log by which record it touched, never your passcode, credential, or what you typed. Their tunnel provider sees that you connected, not what passed.
- **What it can't do:** reach anything on your computer. Your app checks the size and shape of every page and every reply before use, runs nothing it receives, and shows any HTML in the host's text as plain characters.

### What keeps you safe
<!-- help: join-game-safety -->

In plain words, what happens when you join and play:

- **The handshake.** Before anything else, your app and your storyguide's set up a private TLS 1.3 connection of their own inside the tunnel's WebSocket. Nobody on the way, such as your network, the internet, or the tunnel provider, can read it or change a byte unnoticed. A changed message ends the connection, and each connection has fresh keys.
- **The pin.** Your Invite carries the fingerprint (pin) of your storyguide's host key. Your app checks the host it reaches against that pin before sending anything at all and stops if they differ. The six words are that same pin made easy to read aloud.
- **Your computer's Device credential.** Your app creates its own Device credential and keeps it only in your operating system's keychain, sending only its hash when redeeming an Invite. Without an OS keychain, joining is refused before the Invite is spent. Your storyguide approves the request only after your three words match, and can revoke the computer at any time.
- **The limits.** A wrong passcode locks only that computer for growing intervals up to about a minute, without holding up your other computers.
- **If something looks wrong**, such as six words that do not match, a passcode you know being refused, or a seat ended that you did not leave, stop and check with your storyguide on your call before trying again.

# How to join a saga as a player
<!-- help: guide-join-saga -->

Your storyguide hosts the saga on their own computer, and you will play from yours over the internet.

1. **Get your Invite and passcode.** Your storyguide adds you as a Player with a passcode of at least 14 characters, tells you the passcode by voice, and sends you an Invite beginning `armarius6:`. Each Invite works once, on one computer, for 24 hours.
2. **Copy the Invite and open Join a Saga.** Copy the Invite line, then click **Join a Saga** on the Sagas page. Armarius fills the Invite in from your clipboard automatically. Click **Continue**.
3. **Compare the six words and name your computer.** On your call, compare all six words with your storyguide's screen, check this computer's name, and click **They match, ask for a seat** (or **They don't match** to stop with nothing sent).
4. **Read your three words.** Read the three host-picked words aloud to your storyguide. Once they approve, Armarius moves straight to the passcode screen.
5. **Sign in.** Type your passcode and click **Sign In**. The saga opens and stays on your Sagas page marked **Hosted elsewhere**.
6. **Come back next time.** Click the saga's card on the Sagas page and type your passcode. If the connection drops or your storyguide restarts, Armarius reconnects automatically.

**When it won't connect.** If your storyguide's address changed, paste the new address into **Can't Reach the Host** and click **Try Again**; your seat stays. A seat that has ended needs a new Invite.

**See also:** [How to play from a Remote seat](help:guide-remote-seat), [Join a Saga](help:join-game), [What a host can and can't see or do](help:what-a-host-sees), [What keeps you safe](help:join-game-safety), [How to change or reset your passcode](help:guide-passcode)

# How to play from a Remote seat
<!-- help: guide-remote-seat -->

You have joined a saga your storyguide hosts, and you play your character from your own computer.

1. **Open the saga.** Click its **Hosted elsewhere** card on the Sagas page. Its pages open as they do in a saga of your own, and hold what you may see.
2. **Read and change your character.** Open their sheet and use its forms and boxes. Your storyguide's computer checks each change by the same rules as its own and saves it. When someone else changes a page you are reading, it is drawn again.
3. **Roll.** Make any roll your character's sheet offers. The host's dice make it, and you are shown how it fell.
4. **Choose a portrait.** Click the portrait on your character's sheet and pick a picture: PNG, JPEG or WebP, up to 5 MB. **Sending the picture to the host…** shows until the host has it. The host keeps its own copy of what the picture shows with the saga, without anything else in the file, such as where a photograph was taken. Everyone who can see your character sees it.

**When the connection drops.** **Connection lost; trying again…** stands over the page, which stays as you last saw it. You can go on reading it.

- A change you make now isn't sent: *The connection is lost, so nothing was sent.* Make it again once you are connected.
- A form that was open can't be saved: *The connection was lost. This form cannot be saved. Close then re-open to resume editing.* It keeps what you typed until you close it, so copy anything long first.
- A change that was on its way may or may not have been saved, and it is never sent twice. Look at the page once you are connected again.
- A picture that was only partly sent isn't kept: *The connection is lost, so the picture wasn't sent. Nothing was changed.* Choose it again once you are connected.
- A roll that was on its way isn't lost. If the host made it, **Your Roll Came Back** shows how it fell when you are connected again.

**Confidence on a roll that came back.** If Confidence can be spent on the roll, **Your Roll Came Back** offers **Spend Confidence**, and asks how many points if more than one may be spent. Each point adds 3 to the total (Ars Magica Definitive Edition, p. 29). **Keep the Roll** leaves it as it fell.

**See also:** [How to join a saga as a player](help:guide-join-saga), [Rolling](help:rolling), [Coming back, reconnecting, and leaving](help:join-game-again)

# How to change or reset your passcode
<!-- help: guide-passcode -->

You joined a hosted saga from your own computer and want a passcode that is easier to remember, or you have forgotten it.

1. **Change it yourself.** On the Sagas page, click **Change Passcode** on the saga's card, type your current passcode and the new one twice (at least 14 characters), and click **Change**. The new passcode works on every computer you join from and signs out other computers using the old one.
2. **Forgotten it? Ask your storyguide.** Click the saga's card on the Sagas page, then click **I've forgotten my passcode** in the sign-in window.
3. **Wait for your storyguide to check.** They verify it is really you, set a new passcode, and tell it to you. Your old passcode keeps working until then, and signing in with it cancels the request.
4. **Sign in with the new passcode.** Type the new passcode in the sign-in window and click **Sign In**. This computer keeps its seat.

If your storyguide sets a new passcode while you are signed in, Armarius signs you out and returns to the Sagas page so you can sign in with the new one.

**See also:** [Changing or forgetting your passcode](help:join-game-passcode), [How to join a saga as a player](help:guide-join-saga)
