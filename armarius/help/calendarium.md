# The Calendarium
<!-- help: calendarium -->

The saga's calendar, a chapter of the [saga's page](help:saga). It shows one month, each day with what falls on it, and the storyguide moves the saga's date on from here.

**The Saga date** is one day of a year, and either its day or its night. The season panel shows it on every page, with a sun by day and a moon by night.

Click a day to read in the Inspector what falls on it, and how each event recurs. The arrow keys move from day to day, and the arrow buttons turn to another month. A mark says what each thing is:

- a cross: a holy day
- a triangle: an evil day
- a diamond: an entry of the storyguide's own that is neither
- a ring: something that falls due, such as a Recovery roll

An event that is neither holy nor evil has its name alone. Two imported events of the same name on the same day are shown once.

### Moving the date
<!-- help: moving-the-date -->

Only the storyguide moves the date, and only forward. None of these passes the last night of the season but **Advance Season**.

- **Nightfall**, the moon on the season panel, brings the night. By night it is a sun, **Next Morning**.
- **Advance Here**, in the Inspector, moves to the morning of the day you chose. Where a question comes first, it lists what is on the way.
- **Advance Until…** lists where the date can move to this season: the next nightfall or morning, the next thing due, each event on its next day, and the season's end. Type a few letters to narrow it. It asks as **Advance Here** does.
- **Advance Season** goes through the season's last night to the first morning of the next. It first asks for any [plan still missing](help:advance-season-confirm).

**Do not ask this again** turns that question off for **Advance Here** and **Advance Until…** together, once you press **Advance**. It is kept on your own computer, not in the saga. **Reset Cautions**, in Settings, brings it back.

A move works out what falls due on the way, in order: nights of rest and days of hard travel for Fatigue, Recovery rolls for wounds, Conditions that end and, on the season's last night, hunger for vis and the Stamina roll of someone [Bound to (Realm)](help:bound-to-realm). The Inspector then lists it day by day, and the Diary keeps it. The calendar marks the next of each, but not a night's rest, nor that Short-Term Fatigue passes with any move.

The date stops short of where you sent it when something needs you:

- a wound leaves someone Incapacitated or dead, or Fatigue leaves someone Unconscious;
- a roll could have Confidence spent on it: spend it or not, as you choose;
- a roll waits for dice you enter yourself (see [Who rolls the dice](help:entered-dice)).

Once that is settled, move the date again. [Wounds and recovery](help:wounds-and-recovery) and [Fatigue](help:fatigue) say what each roll and night does.

### Bound to (Realm)
<!-- help: bound-to-realm -->

Someone with this Flaw "must live in a supernatural aura of 5 or greater to remain healthy" (DE p. 120), of the realm they are bound to. If they spend most of a season outside one, they make a Stamina roll against 9 less their Size:

- **Made:** they stay well.
- **Failed:** they take a Heavy Wound.
- **Failed in the season just before too:** they take an Incapacitating Wound instead, and the date stops.

The roll falls due on the season's last night, and stops the date wherever a Recovery roll would.

The book leaves some of this open, and Armarius reads it like this:

- **Where they are** is the Place their [Season plan](help:planning-a-season) names, or else where their covenant stands. That one Place counts for the whole season. With neither, nothing is rolled.
- **Outside** means that no aura of their realm, at 5 or more, [holds sway](help:places-sway) there. A stronger aura of another realm puts them outside even where theirs is 5 or more.
- **The usual aura counts**, and not what it is on a holy day or at night.
- **A season in the right aura starts the count again**, and so does a roll that is made or a season that **Set Date** passes over.
- **Someone bound to two realms** makes one roll a season, if either isn't met.

Their sheet says so, marked ☞, while the season as it stands won't keep them well, or while there is no Place to go by. A player's sheet goes by the Places and auras they know of, so it can differ from what the storyguide reads.

Switching off **Realm Interaction** in [Saga Settings](help:saga-settings) stops these rolls.

### Undo Advance
<!-- help: undo-advance -->

**Undo Advance** puts the saga back as it was before the date last moved, by any of the moves above, by [Run Downtime](help:downtime-run) or by **Set Date**. Only the last move can be undone.

It undoes everything else done in the saga since that move too. If there is any, it asks first, every time. Those changes can't be brought back. The Diary keeps its entries about the move and all that followed, each marked **Undone**. What someone [wrote in a Diary](help:diary-write) stays as it is, and isn't marked.

So a character, a Place or an entry that was there before the last move comes back with it if you have deleted it since. The question before you delete says "Only Undo Advance brings them back" where that is so, and "This cannot be undone." where it isn't, as for one made since that move.

From a Remote seat, a storyguide's undo is left to the host where the season snapshot can't be restored, or where a change made since that move is another storyguide's. Nothing is changed.

### Set Date
<!-- help: set-date -->

**Set Date** puts the saga on the morning of any day, earlier or later. Nothing is worked out for the days between. Short-Term Fatigue passes, and wounds, rest and travel are counted again from the new date. Use it to begin on a certain day or to put a mistake right, and the moves above to play the days.

A date is typed, such as 18 June 1220, or picked from the small calendar its button opens.

### Calendar entries
<!-- help: calendar-entries -->

An entry is an event the storyguide adds by hand. **Add Entry** asks for one, starting from today, or from the day you chose when you use it in that day's menu. Right-click a day, or press `Menu` or `Shift+F10` on it, for everything you can do there. `Delete` asks to delete the day's entry.

**Recurs** says when it falls:

- **Once**, on one date.
- **Every year, on a date**, such as 24 June.
- **Every year, counted from Easter**: so many days after Easter Sunday, or before it for a number below zero.
- **Every year, on a weekday of a month**, such as the last Friday of May.
- **Every month, on a weekday**, such as the third Thursday.
- **Every year, on the first weekday on or after a date**, such as the first Sunday on or after 1 December.

**First year** and **Last year** keep one that recurs to those years and the ones between. Leave either empty for no limit.

**Kind of day** makes it a holy day, an evil day or neither (see [Kinds of day](help:kinds-of-day)).

Players don't see an entry until you **Reveal** it. That shows them every day it falls on, past and to come, and not only the one you clicked. Tick a covenant to put a line in its Diary saying when the entry falls. **Hide** closes the entry to players again, and the Diary keeps its line.

**Edit** changes an entry on all its days. **Delete** asks first, and takes away every day it falls on with each aura's rating for it. [Undo Advance](help:undo-advance) says when it can come back.

### Importing events
<!-- help: calendar-imports -->

To bring in a whole list of events, or the app's own list of holy and evil days, use **Import Events** or **Suggest Events** on [Saga Content](help:importing-events). Those are open to every player from the start.

### What players see
<!-- help: calendarium-players -->

A player sees the Saga date, the calendar, imported events and the entries you have Revealed. Of what falls due, they see only their own character's hunger for vis, on the season's last day until the season has had its pawn. The other players don't see it. They see nothing that says an entry is hidden, and no way to move the date. A storyguide who has joined from another computer can do all of it.

### How the calendar is counted
<!-- help: calendar-counted -->

The book says that seasons are three months long (DE p. 375), and leaves the rest to you. Armarius counts like this:

- **Seasons are whole months.** Spring is March to May, Summer June to August, Autumn September to November and Winter December to February.
- **The year turns on 1 January.** A Winter keeps the year it began in, so January 1221 is in Winter 1220.
- **The calendar is the Julian one**, with a leap year every fourth year. It runs from the year 1 to 9999.
- **A day comes before its own night.** The night of 10 June is the one that follows the day of 10 June.
- **A week, a month or a season later** is the same day a week, a month or three months on. If that month has no such day, it is the month's last.
- **"Last" is the last one in the month**, whether that is the fourth or the fifth.
- **29 February** falls on the 28th in a year without one.
- **"On or after" can land in the next month, or the next year.** The first Sunday on or after 30 December may be in January. First and last years go by the year it lands in.

### Kinds of day
<!-- help: kinds-of-day -->

"On Sundays and holy days the power of the Dominion increases; at night and on evil days it wanes" (DE p. 418). Infernal auras "tend to reduce in strength during the day, and particularly on holy days, and to increase in power at night", and are "particularly strong on Easter Saturday" (DE p. 415).

Armarius knows Sundays, nights and Easter Saturday by itself, the day before Easter Sunday. Holy and evil days are those your events and entries say they are, whether or not the players know of them. The book doesn't say by how much an aura changes, so nothing changes until you set it: for the whole saga under **Auras by Day** in [Saga Settings](help:saga-settings), or for one Place (see [How the day changes an aura](help:places-days)).
