# How to download and run the app
<!-- help: guide-download -->

You want Armarius on a new computer, or a friend at the table wants to try it. You don't need Python: each Release on the app's GitHub page, under **Releases**, has a download for Windows and one for Linux.

Each is a zip named like `Armarius-X.Y.Z-windows.zip`, where X.Y.Z is the version. It holds the whole app, with its books' catalogs, the Tribunal packs and the tutorials. Your sagas are never inside it. They're kept in your [save folder](help:saga-picker), so a newer download finds them.

### Windows
<!-- help: guide-download-windows -->

1. **Unzip it.** Download the Windows zip, right-click it and choose **Extract All**. Put the folder it makes, `Armarius-X.Y.Z`, wherever you keep programs, such as your Documents.
2. **Start it.** Open the folder and double-click **Armarius**. **armarius-host**, in the same folder, is the program that hosts Remote seats; the app starts it for you.
3. **Let Windows run it.** The first time, Windows may say "Windows protected your PC", because the app isn't signed with a paid certificate. Click **More info**, then **Run anyway**. It asks only once for each version.
4. **Pin it.** Right-click **Armarius** and choose **Pin to Start**, or **Send to**, then **Desktop (create shortcut)**.

### Linux
<!-- help: guide-download-linux -->

1. **Unzip it.** Download the Linux zip and run `unzip Armarius-X.Y.Z-linux.zip`.
2. **Start it.** Run `./Armarius-X.Y.Z/Armarius`.

It runs on Ubuntu 22.04 and other systems of that age or newer, and needs the usual desktop libraries. If it won't start, run it from a terminal to see which one is missing.

On GNOME the app draws its windows through X11. If you'd rather use Wayland, start it with `QT_QPA_PLATFORM=wayland ./Armarius`.

### A newer version
<!-- help: guide-download-update -->

The app tells you when a newer version is out: a notice on the title page, with **Check now** to ask at once and **Skip this version** to set one aside (see [How to check for an App update](help:guide-app-update)). Getting it is done by hand, as before:

1. **Unzip the new one.** Download the newer zip and unzip it beside the old folder.
2. **Start the new one.** Your sagas and settings carry over, since they aren't in the app's folder.
3. **Delete the old folder** once the new one works.

An older version still opens a saga the newer one saved, but says so, and can't show what only the newer one knows. If your troupe shares a saga, move to the new version together.

### Hosting from a download
<!-- help: guide-download-hosting -->

Hosting works from a download just as it does from the source (see [How to host a saga for your troupe](help:guide-hosting)). The first time you host, Windows asks whether to let **armarius-host** through the firewall, as it asks about Python when you run from the source. Allow it on **private** networks.

Players who join with Remote seats need the same major version of Armarius as you, the first number of the version (the 5 in 5.0.0).

**See also:** [Saga picker](help:saga-picker), [Getting started](help:guide-getting-started), [How to host a saga for your troupe](help:guide-hosting)

# Getting started
<!-- help: guide-getting-started -->

Your troupe is ready to begin a saga, and you want its books, its covenant, its characters and their laboratories in place before the first story. Here's the way from the start screen to a saga you can play, and how to find your way around once you're there.

### Create and open a saga
<!-- help: guide-getting-started-saga -->

1. **Choose New Saga.** The app opens on its [title page](help:title-page). New Saga goes to the [Sagas page](help:saga-picker), which shows the sagas saved on this computer as cards ("No sagas yet" the first time), and opens its New Saga form. On the Sagas page itself, **New Saga** above the cards opens the same form.
2. **Fill in the form.** Create a New Saga asks for a Name and a Storyguide, both required, a Start Year and Start Season, and an optional one-line Description. Choose **Start**, or **Set up** to choose its books first. Both make the saga. A new saga has only the Definitive Edition in play, unless you've saved settings on another saga's Saved Saga Settings card (see Choose the books and optional rules, below), and one started from a pack has that pack's book in play too.
3. **Start playing.** Start opens the new saga at once, on [its page](help:saga). Set up opens it on Saga Content's **Books** chapter, to tick the supplements your troupe uses (see Choose the books and optional rules, below), with its page's Saga Settings a click away in the trail. Next time, click its card on the Sagas page, or choose **Open Saga** on the title page to go back to the saga you had open last.

To begin with a Tribunal and its covenants already written, choose a pack in **Start from a pack** on the New Saga form. It offers the sourcebooks' packs shipped with the app (see [How to start a saga from a sourcebook](help:guide-book-packs)), then the saga starters, ready-made covenants or sagas such as Dammërstein. It also lists any pack in your exports folder (see [Content packs](help:export-pack)). A pack imported into a saga that already exists can leave parts out, such as the mundane world or the history (see [Choosing what a pack imports](help:import-pack)).

The saga is saved in your [save folder](help:saga-picker) as soon as it's made, and every change after that is saved as you make it. There's no Save command to remember.

### Choose the books and optional rules
<!-- help: guide-getting-started-rules -->

1. **Find the chapters.** [The saga's page](help:saga) lists its chapters in the rail on the left, such as The Covenants, Seasons and Saga Settings, with The Troupe at its foot.
2. **Choose the books.** In **Saga Settings**, click the **Saga Content** card under Content in Play. On its **Books** chapter, click the **In play** stop of each book your troupe uses, on the switch at its card's upper right. A book line's switch sets every book under it, and **All books** sets them all. **Content only** offers a book's Virtues, Flaws, Abilities, spells and other entries without its rules, and **Disabled** takes it out of play. Pickers then hide entries from books out of play (see [Saga Content](help:section-books-in-play)). Clicking a book's card opens [its sheet](help:section-book-sheet), where any of its content lists, such as its bestiary, can be switched off on their own, and so can each of its rules. A book's rules are all on when it goes into play: switch off any your troupe doesn't use. A new saga starts with the Definitive Edition only, so put each supplement you want in play. A saga made by an older version keeps every book in play until you change it.
3. **Go back to the settings.** Click the saga's name in the trail to return to its page's **Saga Settings** chapter. A card's switch changes it at once, and clicking the card explains it in the Inspector.
4. **Turn on the optional rules you want.** Each is off until you turn it on, such as Simple dice only and Enforce creation rules strictly. The one exception is The storyguide confirms spell effects, which is on until you turn it off. These are the Definitive Edition's options and the app's own readings, and the line under each says what it does. A supplement's own rules are on its sheet, from step 2.
5. **Keep season records.** **Keep season records** keeps a record of each season under Seasons. Leave it on unless you only want the characters' Diaries to keep them.
6. **Choose the medallions.** **Medallion style** chooses how the desktop draws the seasons as medallions, on the band at the top of every page, the Seasons page, the calendars and a siege's page. Stained glass is the default, and the others include a wax seal and Limoges enamel.
7. **Say what an unplanned season gives.** **Magi / Companions / Grogs with nothing planned** set what a season left unplanned gives when it's advanced, Work / Exposure (the default) or Nothing. See [Unplanned seasons](help:advance-unplanned).
8. **Name idle characters, if you like.** **Name Idle Non-Player Characters**, off by default, makes Advance Season name non-player characters with nothing planned too.
9. **Set the Story Flaw spotlight.** **Story Flaw Spotlight**, 3 years by default and 0 for off, is how long a player character's Story or Major Personality Flaw may go without a told story before [Needs You](help:section-attention) names them.
10. **Save them for your next saga.** On the **Saved Saga Settings** card, beside Saga Content's, click **Save Current Settings**. Each new saga made on this computer then starts with these books, rules and settings, and **Load Saved Settings** puts them on a saga you already have (see [Saga Settings](help:saga-settings)).

You can come back to these settings at any time.

### Make the first covenant
<!-- help: guide-getting-started-covenant -->

1. **Choose New Covenant.** On the saga's page, open **The Covenants** and click the **New Covenant** card at the end of the Covenants.
2. **Name it.** Type a Name and, if you like, a one-line note under Notes.
3. **Choose its Season and aura.** The Season, Spring unless you change it, sets what each inhabitant counts for. The Aura realm starts at Magic, since the creation rules assume a Magic aura, and a Faerie aura is a Hook. Choose Create. The covenant starts at the creation baseline's aura of 3.
4. **Build it by the book.** The covenant starts In Creation, so its Creation Worksheet opens. To build it step by step (Baseline, Resources, Boons & Hooks), see [How to create a character, covenant or laboratory](help:guide-creation).
5. **Or fill it in by hand.** Click the covenant's name in the trail. Its [page](help:covenant) is drawn on drafting vellum while it's In Creation. Use the **Edit** and **Add** buttons on its header and in its chapters.

### Add characters and laboratories
<!-- help: guide-getting-started-people -->

1. **Choose the kind of character.** On the covenant's page, open its **People** chapter. Each group ends in a New card, **New Magus**, **New Companion** or **New Grog**. Click the one you want. The new character starts in the covenant on show.
2. **Fill in the form.** Give a Name, a Type and the Covenant, and a Template, or None to build the character step by step (see [New Character](help:character-group-new)).
3. **Create.** Choose Create. A character built step by step opens on their Creation Worksheet, and one made from a template opens on their [sheet](help:character). Either way, their card joins the covenant's People.
4. **Add a laboratory.** Open the covenant's **Laboratories** chapter and click the **New Laboratory** card. The form asks for a Name, a Size, the Covenant, and whether it's **A covenant's starting lab**, ticked for you while the covenant is In Creation. See [Laboratories group](help:laboratory-group).

### Give a magus their laboratory
<!-- help: guide-getting-started-lab -->

A laboratory's owner is the magus whose lab work is planned on it and whose Lab Totals it shows. You can set it from either side, and the app keeps the two in step.

1. **From the laboratory.** Open its page and click **Edit** in its header. Choose the magus as **Owner** in the [Identity](help:section-lab-identity) form and save.
2. **Or from the magus.** On their sheet, click **Edit** in the header and choose the **Assigned Laboratory** in [Character info](help:section-char-info).

A laboratory has only one owner at a time. Giving a laboratory to a magus who already had one frees their old laboratory.

### Find your way around
<!-- help: guide-getting-started-moving -->

1. **The trail.** The top left of the window names the pages above the one on show. Click one to go back to it, or a card to open the page of what it shows. See [The trail and the pages](help:workspace-tree).
2. **Chapters.** A page is a book of chapters, listed in the rail on its left. Click one to show it.
3. **The buttons that act.** A section's **Add** adds to it, and **Edit** and **Delete** act on the row or card last clicked in it. Forms open in a window of their own. See [What the buttons act on](help:workspace-keys).
4. **Making and managing.** A **New** card at the end of a page's cards makes one more, such as New Covenant or New Laboratory. The rarer actions are buttons in the chapter or section they act on. A record's own **Manage** chapter holds actions such as Export, Print to PDF and Delete.
5. **The top bar.** **Find** opens any record of the saga by its name, and **Help**, beside it, opens help on the page on show. Past a thin rule, the **gear** opens the Settings window, to choose the theme, turn the sounds on or off, and reduce motion (see [How to choose a theme](help:guide-themes)).
6. **Advance Season.** The card at the foot of the chapters, with the present season's medallion, is the **Advance Season** button. Click it, or press Space or Enter on it (see [Advance Season](help:advance-season)).
7. **The Inspector.** The right of a page shows whatever you last clicked in full, with the rules text of a Virtue, Flaw or spell. See [The Inspector and the theme](help:workspace-status).
8. **Your troupe, close at hand.** Fill in each player character's **Player** in their Biographical Detail, in their Description chapter. They then gather on **The Troupe**, the row at the foot of every page's rail, a click from their sheets. See [The Troupe](help:saga-troupe).
9. **Bookmarks.** For any other page you keep going back to, such as a rival magus, a Tribunal or a neighbour, open it and click the ribbon at the right of its header. It joins The Troupe too.

### Help
<!-- help: guide-getting-started-help -->

Click **Help** in the top bar, or press `?` or F1, for help on the page and chapter on show. Help lists THIS SCREEN first, then the REFERENCE pages, the HOW-TO GUIDES and ALL PAGES. The reference pages include About this App, and What's New, which shows what each release changed, by feature and edition, then every version in its Chronicle.

The box above the list filters the topics, and finds About and What's New by their titles too. Click a topic to read it, and a link to follow it. Esc, or the trail, leads back to the page you came from, and `q` quits the app.

On a topic about a chapter of the page you came from, **Go there** under the topic list goes back to that page, open at that chapter. Some steps in the guides end with a **Go there** link that does the same. If the page you came from has no such chapter, Help stays open and says which page it's on.

The desktop's help and its guides are also on the [Armarius docs](https://docs.armarius.apoapsis.me/), with how to install the app and answers to common setup questions. It's handy on another screen, or before you install.

The walkthrough guides (see [How to learn with the tutorials](help:guide-tutorials)) are on the [Armarius website](https://armarius.apoapsis.me/guides/) too, a page each, to read on a phone or link to.

### Where to go next
<!-- help: guide-getting-started-next -->

- [How to create a character, covenant or laboratory](help:guide-creation): building by the book with the Creation Worksheet.
- [How to plan and run a season](help:guide-seasons): planning everyone's season and advancing the saga.
- [How to manage the covenant](help:guide-covenant): its people, possessions and money.
- [How the app handles advancement](help:guide-advancement): study, books and teaching.
- [How lab planning works](help:guide-lab-planning): inventing spells, enchanting and other lab projects.
- [How to bind and keep a familiar](help:guide-familiars).
- [How to import and export](help:guide-import-export): moving records between sagas.
- [How to start a saga from a sourcebook](help:guide-book-packs): the shipped content packs.
- [How to add a map and place its records](help:guide-atlas): the saga's Atlas.
- [How to fit the window to your screen](help:guide-window-size): high-resolution screens and display scale.
- [Jump to your sheet and back](help:guide-my-sheet): your character's sheet from any page while you are Playing.

**See also:** [Saga picker](help:saga-picker), [The workspace](help:workspace), [The saga](help:saga), [Keys](help:keys)

# How to create a character, covenant or laboratory
<!-- help: guide-creation -->

Your troupe is founding a new saga's covenant and its magi, or a new character is about to join play. The Creation Worksheet walks each one through the book's steps, with its budget and checks beside you.

### In Creation and In Play
<!-- help: guide-creation-modes -->

Every new covenant, laboratory and character starts **In Creation**, and its page is drawn on drafting vellum. While a record is In Creation the app runs its creation checks. Once it's **In Play** the checks stop. See [In Creation and In Play](help:creation-worksheet-modes).

The header of the record's page has a button that shows its mode, **In Creation** or **In Play**. While it's In Creation, a **Worksheet** button sits under it.

The exception is a character made from one of the Definitive Edition's templates. Those are finished characters, so they start In Play. The other templates, such as a Grogs template or a quick recipe, start In Creation, built from the choices you made.

### Choose the order
<!-- help: guide-creation-order -->

The three kinds of record depend on each other, so this order saves going back:

1. **The covenant first.** Its Power Level sets the Build Points the storyguide gives it, and those Build Points pay for its starting laboratories.
2. **Then the magi.** A covenant gets one standard laboratory free for each of its magi, so the Build Points come out right once the magi are in it. A laboratory's builder also needs Magic Theory 3, which a magus gains in their Apprenticeship.
3. **Then the laboratories**, each given to its magus, and the companions and grogs whenever you like.
4. **Last, review the covenant** and move everything to In Play.

You can move freely between records and steps. Nothing is locked in by the order.

### Start a character, with or without a template
<!-- help: guide-creation-character-new -->

1. **Choose New Character.** On the covenant's page, open its **People** chapter and click the New card at the end of a group, **New Magus**, **New Companion** or **New Grog**.
2. **Give a Name and a Type.** A Mythic Companion's templates are its kinds, such as Faerie Doctor (DE) or Zahid (RoP:D).
3. **Choose a template, or None.** Leave Template at None to build the character yourself, and the line above Create says the character starts In Creation. See [New Character](help:character-group-new) for the templates.
4. **Choose Create.** Some templates ask for their choices next, then make a character In Creation for you to finish on its worksheet: [A Grogs template](help:grog-templates), [Animal grogs](help:animal-grogs), [Quick and Easy Virtues and Flaws](help:quick-virtues-flaws), [A Mythic Companion template](help:mythic-companion-templates), [A supplement's character](help:companion-sample-templates) and [A Grogs template as a companion](help:grog-template-companion).

### Open the worksheet
<!-- help: guide-creation-open -->

A new covenant, laboratory or character opens its worksheet by itself. To open it again later:

1. **Open the record's page.**
2. **Click Worksheet.** It's under the In Creation button in the page's header, and only there while the record is In Creation.
3. **Find your way in it.** The [Creation Worksheet](help:creation-worksheet) opens as a page of its own. The rail on the left lists the steps, each with its mark. The chapter shows the chosen step under its heading, with all its buttons beside it: its budget, its list, then its Creation Checks. The Inspector on the right names the step to work on next until you click a row, then the row clicked.
4. **Move around.** Click a step in the rail to show it. The trail leads back to the record's page.

The buttons open the sheet's own forms and change the real record, so everything is saved as you go. When a form closes, the worksheet works out the budget and checks again.

### Build a covenant
<!-- help: guide-creation-covenant -->

Each step's list has an add button named for what it adds, such as **Buy something**, and **Edit** and **Delete** (or **Remove**) for the row last clicked.

The rules each step checks, with their book pages, are in [Steps and their marks](help:creation-worksheet-steps).

1. **Baseline: choose the Power Level.** Choose Power Level asks for the Power Level, the storyguide's Build Points, how many magi go without a laboratory and the Year Founded. The step shows the season and aura, which Edit covenant (season, aura) changes, what every covenant has free, and the highest level of text or enchanted effect allowed.
2. **Baseline: set the income.** Set starting income makes the covenant's sources of income by the rules. The step lists them. Add a source of income adds one, Edit edits and Delete deletes.
3. **Use a Covenant Situation, if you like.** It takes one of the books' ready-made sets of Boons and Hooks, and the step shows which. Choosing another Situation warns first, then swaps the earlier one's Boons and Hooks for the new ones. The ones you added yourself stay.
4. **Or start from a base covenant.** Use a base covenant starts from one of the book's three base covenants. It sets the Power Level and Build Points, and adds its books and vis as placeholders. Edit on a placeholder's Resources row chooses its subject or Art.
5. **Resources: buy what the covenant owns.** Buy something asks what to buy, such as a new book, a vis source, an enchanted item or a specialist. Enchanted items kept in the starting laboratories are bought here too. The step shows the Build Points spent and left, and lists each purchase under its category.
6. **Buy a book the saga already has.** A book from the saga's books picks from the unassigned books in [the Armarium](help:armarium) that a new covenant may buy. Ticking **Show everything** also lists the others, marked with why. The covenant gets its own copy, and the saga's book stays in the Armarium.
7. **Change or remove a purchase.** Edit and Delete act on the chosen row. Lab Texts and Casting Tablets are bought as a pool of levels, so editing or deleting a text changes the pool's levels and Build Points to match. A laboratory is set up on its own worksheet.
8. **Boons & Hooks: balance them.** Add a Boon adds a Boon and Add a Hook adds a Hook. Edit edits the chosen one and Remove removes it. The step shows the chosen one's rules, and the Boon and Hook points, which should balance.
9. **Tie a resource Hook to its source.** A Contested, Indiscreet or Dwindling Resource Hook is about one of the covenant's vis or income sources. Edit on it chooses which, and that source is then marked Contested or Dwindling. That can wait until the source exists.
10. **Review Interests.** Edit Interests turns off what the covenant will never take up, such as its Manors or its Ships, leaving them off the sheet. Everything starts on, and you can change them at any time as its interests grow (see [Interests](help:interests)).
11. **Review.** It lists every step that still has a check open, and the Build Points tally. **Add the baseline's people** puts the grogs and other covenfolk the baseline gives for free in the covenant's **Covenfolk** chapter (DE p. 179).

The covenant's [Build chapter](help:tab-cov-build) shows the same Build Points.

### Set up a laboratory
<!-- help: guide-creation-lab -->

A laboratory's worksheet has two steps, Setting Up and Review.

1. **Choose the owner.** On Setting Up, Edit identity (owner) chooses the magus who builds it.
2. **Set its Size and Refinement.** Edit Characteristics sets them.
3. **Add its Virtues and Flaws.** The step lists them with the chosen one's rules. Add a Virtue or Flaw adds one and Remove removes it.
4. **Say whether it's a starting lab.** Starting lab: yes/no says whether the covenant's Build Points pay for it. For a starting lab the step shows its Build Points.
5. **Install magic items, if any.** Install a magic item installs an enchanted device in it, making the device first if need be (see [How to install a magic item in a laboratory](help:guide-lab-magic-item)). The step shows what each one gives.
6. **Review.** It lists any check still open, such as an owner without Magic Theory 3, or Virtues that don't fit in Size plus Refinement.

See the [Laboratory sheet](help:laboratory).

### Build a character
<!-- help: guide-creation-character -->

The steps follow the book's order, and each one's buttons are named for what they do. The rules each step checks, with their book pages, are in [Steps and their marks](help:creation-worksheet-steps).

On a step with a list, its add button is named for what it adds, such as **Spend xp**, and the buttons for the row last clicked for what they do, such as **Change its xp** and **Take it back**.

1. **Concept.** Edit type (any type, while the character is In Creation) and Edit Year Born. A magus also has Edit House, a button to add The Gift and Hermetic Magus if they're missing, and Add the House Virtue. A magus of Ex Miscellanea with no tradition has Add the House Virtues instead, picking the House's three free entries in one form. A Mythic Companion chooses their status Virtue.
2. **Virtues and Flaws.** The step shows the Virtue points spent against those allowed, and the Flaw points and Minor Flaws against their limits. Open **Add Virtues…** or **Add Flaws…**, tick the entries you want, then click **Add** to keep them together. Click a table row to read its rules in the Inspector or use **×** to remove it.
3. **Characteristics.** Edit Characteristics, or Fill from an array. To fill from one, choose one of the pre-bought arrays, then place its scores, one select per Characteristic. The step shows each score, what it cost and the points spent of the budget. On the character's sheet, double-click a Characteristic card to type one score there, or use the **Characteristics** button, after **Edit** in the name's row, for all eight. While a card is edited, the inspector shows the points spent and left as the score changes, and warns of a score bought outside -3 to +3 or of too many points spent; the score is saved all the same.
4. **Early Childhood.** Set the Native Language, then type the childhood Abilities' xp in the Abilities table and Save, or Use a sample childhood. With the Grogs book in play, Covenant Upbringing and Feral Upbringing offer those childhoods. An animal grog has **Pre-adult Life** instead (see [Animal grogs](help:animal-grogs)).
5. **Later Life.** Type each Ability's xp in the Abilities table and Save, use the button for any Virtue that gives its own xp, or Take a training package where one is offered. The step shows the years, the xp a year, what's spent and left, and the Ability cap at this age.
6. **Apprenticeship** (magi only). Type the Arts' xp in the Arts grid and the Abilities' xp in the Abilities table, then use Add a spell… below the Spells table. Choose a row to see its details, or × to remove it. Save keeps the whole step.
7. **Years past Gauntlet** (magi only). Years and conditions sets the years and working conditions. Type the xp these years gave each Art under Add in the Arts grid, beside what it had Before, and each Ability's in the Abilities table, then use Add a spell… to spend points on spells. Save keeps the whole step. Under **Pre-play Aging**, **Longevity Ritual…** gives them a ritual, then **Roll pre-play aging** makes the years' rolls under it (see [Longevity Ritual before play](help:creation-worksheet-longevity)).
8. **Equipment.** Add an item adds the weapons, armor and tools the character starts with (DE p. 44, the summary's step 11). They're kept in their Inventory. The step is advice (☞) until something is recorded.
9. **Review Interests** (not an animal). The character starts with the interests that fit its type, House and Virtues and Flaws, and the step says where each one comes from. An interest that's off leaves its actions off the sheet. Edit Interests turns on the kinds of deed the character takes up, such as Knightly for a knight or Scholarly for a scholar, and turns off the rest. The interests follow the character until you save Edit Interests, and Restore the defaults, beside it, hands them back to the defaults. You can change them at any time (see [Interests](help:interests)).
10. **Finishing Touches.** Add a Personality Trait, Add a Reputation and Edit Confidence, then read the review of every step. The step's list shows the Personality Traits and Reputations: choose one to Edit or Delete it. A character other than a magus has the **Pre-play Aging** section here, with **Longevity Ritual…** and, when older than 35, **Roll pre-play aging**. With the Grogs book in play, a grog can Use the Grogs Aging Chart instead (see [The Grogs Aging Chart](help:creation-worksheet-aging-chart)). With entered dice allowed, either can take the dice you roll at the table (see [Pre-play aging's dice](help:creation-worksheet-aging-dice)).

On these xp steps the Abilities are one table: each Ability with the xp earlier steps gave it, a box for this step's xp, the score as it is and as it would be, and its Specialty. Type in the boxes, watch the budget bars, then Save keeps every row at once; Undo changes drops what was typed, and Add an Ability… adds a row. A magus's Apprenticeship and years past Gauntlet put the Arts above it in a grid of three groups (the Techniques, the first five Forms, the last five), each Art with its box and Score, and on the years past Gauntlet what it had Before; the same Save keeps the Arts, Abilities and spells.

### Give an older magus a Longevity Ritual
<!-- help: guide-creation-longevity -->

A magus who starts the saga old usually has one already.

1. On **Years past Gauntlet**, set the years and working conditions with Years and conditions, and type the Arts and Magic Theory they had when they made it.
2. Under **Pre-play Aging**, click **Longevity Ritual…**. Check the Lab Total, or type the bonus you agreed with the storyguide, and set the age it was made.
3. Click **Roll pre-play aging**. The years from that age are rolled under the ritual.
4. If a Crisis ends the ritual, the rolling stops. Choose **Renew the ritual** or **Carry on without it**, then click **Roll pre-play aging** again for the remaining years.

See [Longevity Ritual before play](help:creation-worksheet-longevity).

### Marks: rule broken, not done yet, advice
<!-- help: guide-creation-marks -->

Each step in the rail is marked ✔ (done), ✘ (rule broken), ○ (not done yet) or ☞ (advice) by how its checks stand, and the worksheet's header sums them up in the same words, for example "1 rule broken, 3 not done yet, 11 advice". A rule with nothing entered for it yet is not done yet, not broken. See [Steps and their marks](help:creation-worksheet-steps).

Checks never stop an edit. They only matter when you move the record to In Play.

### Move to In Play
<!-- help: guide-creation-play -->

1. **Choose Move to In Play.** It's on the worksheet's last step. The confirmation lists the rules broken under Against the rules, then what's not done yet and the advice under Not yet done (fine), and for a covenant the Build Points left, which become Mythic Pounds. Choose Move to In Play to go ahead.
2. **Or use the mode button.** From the record's page, click the **In Creation** button in its header. It asks the same question.
3. **Fix what's broken or not done, if the saga is strict.** If **Enforce creation rules strictly** is turned on in the saga's settings, a record with a rule broken or not done yet stays In Creation, and a message says how many rules are broken or not done yet. Advice never stops it.
4. **See it in play.** The page is no longer drawn on drafting vellum, and its header says In Play. A covenant keeps what its Build Points were spent on, shown in the Initial column of its Build chapter.

You can move a record back to In Creation the same way, and its checks return until it moves to In Play again. See [Moving to In Play](help:creation-worksheet-play).

**See also:** [Creation Worksheet](help:creation-worksheet), [Characters group](help:character-group), [Laboratories group](help:laboratory-group), [Covenant sheet](help:covenant), [Character sheet](help:character), [The saga](help:saga), [Getting started](help:guide-getting-started)
