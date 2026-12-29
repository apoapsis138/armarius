# Saga Management
<!-- help: saga-management -->

A chapter of the saga's page, for the storyguide. **Host for Players** opens the [Host for Players](help:host-for-players-window) window, where you host the saga and manage who joins. While the saga is hosted, its line gives the address players come through.

### Players
<!-- help: section-players -->

Who may join this saga from Armarius on their own computers. Each signs in with the passcode you give them. Your own window never asks for one.

The list gives each player's role, the characters they play, and whether they can sign in: **✔ Ready**, or **✘ No passcode: table only**. Someone without a passcode sits at your table and is only named in the saga.

- **Add** asks for a Name, a Role, the characters they play and a Passcode. Armarius suggests a passcode. Change it if you like, to one of at least 14 characters. **Add and Invite** also makes their Invite, and needs the saga to be hosted. **Add only** keeps them to invite later.
- **Edit** changes any of these. A blank **New passcode** keeps the one they have. A new one signs their computers out until they type it.
- **Delete** asks first. A player some record still names can't be deleted until it no longer does.
- **Issue Invite** makes an [Invite](help:issue-invite) for the player chosen.

A character has one player at most, so a character someone else plays isn't offered. A player needn't have a character, and a storyguide isn't offered any. Any character they already have is listed with a tick, a grog or a storyguide's included. Clear it to take the character from them. A player who still has one can't be deleted.

**Storyguides.** A player with the role **Storyguide** sees everything in the saga, Secrets included, except what another storyguide keeps as theirs. They may change any record they see. Making someone a storyguide asks first if their computers already have seats. Who may join, and as what, is decided only on the computer that hosts.

Passcodes are kept scrambled, so no one can read one back from the saga file. If a player forgets theirs, give them a new one.

**See also:** [Host for Players](help:host-for-players-window), [How to host for Remote seats](help:guide-hosting-internet)

# Host for Players
<!-- help: host-for-players-window -->

Open it from **Host for Players** in the saga page's [Saga Management](help:saga-management) chapter. It stays open while you play.

Players join with **Remote seats**: each runs their own Armarius, which connects over the internet through a tunnel you set up. See [How to host for Remote seats](help:guide-hosting-internet).

The window says whether the saga is hosted, with **Host** or **Stop Hosting**. Closing the app, going back to the Sagas page or opening another saga also stops hosting, and asks first.

It shows the host's **six words**, which you read aloud on your group's call. **Requests**, **Seats** and **Log** are its three pages. The window's title and **Requests** count the requests waiting.

### Host for Remote Seats
<!-- help: host-remote-seats -->

**Host** asks for:

- **Tunnel address:** the https address your tunnel gives you, such as `https://saga.example.com`, with nothing after the name.
- **Tunnel:** Cloudflare Tunnel, or another. It tells the app where the tunnel passes on each player's own address, so the limits on connections count each player apart.
- **Port:** the port on this computer the tunnel points at.

The app listens on this computer alone, and only the tunnel reaches it. Your answers are remembered on this computer, not in the saga file.

The host's key is kept in your computer's keychain. If there is no keychain, the app can't host, but you can still add players.

### Issue Invite
<!-- help: issue-invite -->

**Issue Invite**, under Players or on **Requests**, asks which player to invite. Only players with a passcode are offered.

The Invite is a line starting `armarius6:`. **Copy** it and send it by chat or email. It works once, on one computer, for 24 hours. The window also gives your six words to read on the call, and the passcode if you have just set it. The line and the passcode are shown only this once, so if you close the window without sending the line, issue another.

A player with two computers needs an Invite for each.

### Requests
<!-- help: remote-seats-requests -->

When a player uses an Invite, their computer waits here with its **three words**. Ask the player to read you the words on their screen.

- **Approve** shows the words to check, then gives the computer a seat. A **☞** warns you if it is a storyguide's, as it will see everything, including Secrets.
- **Reject** turns it away. Its Invite is spent.

A request lapses after an hour.

A player who has forgotten their passcode asks here too, and **Asks for** says *A new passcode*. Check that it's really them. **Set New Passcode** opens their player form: type a new passcode and tell it to them. **Reject** turns them down, and they keep the one they have.

### Seats
<!-- help: remote-seats-list -->

Each computer given a seat, with its words, when it was last seen, and whether it is **Live** or **Revoked**.

- **Revoke** cuts off the computer chosen at once. It needs a new Invite to come back. The player's other computers keep their seats.
- **Rotate Host Key** gives the host a new key. Every Invite, waiting request and seat ends at once. Send each player a new Invite, and read them the new six words.

### Log
<!-- help: remote-seats-log -->

What happened to Remote seats, newest first: Invites, requests, sign-ins, wrong passcodes, changes made and refused, seats revoked and new host keys. **Show** narrows it to one player.

It never records a passcode or an Invite's code. It is kept outside the saga file, so players never receive it.

# How to host for Remote seats
<!-- help: guide-hosting-internet -->

Your players live in three different towns, and each has Armarius on their own computer. They join your saga over the internet while it stays on yours.

The app listens to **this computer only**. Nothing on your network or the internet can reach it directly, so a **tunnel** carries players to it.

1. **Set up a tunnel.** Choose one from [Choosing a tunnel](help:guide-hosting-tunnels) and point it at `http://localhost:8790`.
2. **Host.** On the saga's page, open **Saga Management** and click **Host for Players**, then **Host**. Give the **Tunnel address**, the **Tunnel** and the **Port** (see [Host for Remote Seats](help:host-remote-seats)).
3. **Add the players.** Under **Players**, click **Add**, name the player, tick who they play, and click **Add and Invite**.
4. **Send the Invite.** Copy the line and send it by chat or email. Tell them their passcode on the call.
5. **Check the words.** The player pastes the Invite into their app and checks your six words. They read you their computer's three.
6. **Approve.** If the three words match, choose the computer under **Requests** and click **Approve**.
7. **Keep it running.** Keep your computer awake and the tunnel running while people play.
8. **Stop.** Click **Stop Hosting**.

Seats are kept in the saga, so next time you only need to **Host** again.

**If a computer is lost or a player leaves**, **Revoke** its seat under **Seats**. **If your host key may have leaked**, such as through a copy of your keychain, **Rotate Host Key**.

### Choosing a tunnel
<!-- help: guide-hosting-tunnels -->

A tunnel is a small program on your computer that keeps a connection open to a company's servers, which give you an https address. Inside it, the app runs its own encryption, locked to your host's key. The company sees that someone connected, and when, but not what passed.

Each service changes its pages from time to time, so follow its own guide where it differs from these steps, written in November 2026.

- **Cloudflare Tunnel** is free, but you need a domain on Cloudflare. Install `cloudflared`, then run `cloudflared tunnel login`, `cloudflared tunnel create armarius` and `cloudflared tunnel route dns armarius saga.example.com`. In its `config.yml`, point the hostname at `http://localhost:8790`, then run `cloudflared tunnel run armarius`. Choose **Cloudflare Tunnel**. Its quick tunnels (`trycloudflare.com`) change address each time, which would lose every Invite, so use a named one.
- **Tailscale Funnel** is free and needs no domain. Install Tailscale, sign in, and turn on HTTPS and Funnel in its admin console. `tailscale funnel --bg 8790` publishes the app at `https://YOUR-PC.YOUR-TAILNET.ts.net`, and `tailscale funnel 8790 off` stops it. Choose **Another tunnel**.
- **ngrok** gives a free account one fixed address. Install it, add your token, then run `ngrok http 8790 --url YOUR-NAME.ngrok-free.dev`. Choose **Another tunnel**.
- **A server you rent**, with a domain. On it, run a web server that adds https and passes on each player's address, such as Caddy (`reverse_proxy localhost:8790`). From your computer, open a reverse SSH tunnel: `ssh -N -R 8790:localhost:8790 you@server`. Choose **Another tunnel**.

Opening a port on your router won't work, as the app won't listen beyond this computer.

The address isn't secret. The app tells players apart by the address the tunnel passes on. With a tunnel that passes on none, the limits count every player as one.
