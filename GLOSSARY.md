# Armarius

Armarius is a storyguide's tool for the paperwork of an *Ars Magica* saga:
its characters, covenants, laboratories and books, the seasons they spend,
and the world around them. This glossary fixes the words the app, its help
and its stories use for those things.

The *Ars Magica* terms are in "Book terms" at the end, each defined from the books with book and page cited.

## Language

### The saga and who uses it

**Saga**:
One campaign as the app keeps it: its date, its books in play, its settings
and every record in it.
_Avoid_: Campaign, game, save

**Storyguide**:
A role a Player holds, and the host: while in it, a storyguide reads and
changes the saga as the storyguide does, Secrets included, except the
records assigned to another storyguide. In troupe-style play several hold
it, and each can switch to playing, when they see only what a player sees.
_Avoid_: GM, DM, referee

**Assigned storyguide**:
The storyguide who runs a record (a threat, a place, a lord, a creature, a
character or a covenant): only they read its Secrets and change it; with
none assigned, every storyguide may. The books' beta storyguide, given free
rein over one part of the saga (DE pp. 529-530).
_Avoid_: Owner, beta (alone)

**Host**:
The storyguide whose computer keeps the saga and opens it to the troupe.
Only the host decides who may join and with which role (the saga's
Players, their roles and Host for Players), and only the host may delete
the saga.
_Avoid_: owner, admin, server

**Troupe**:
The players and the storyguide who play the saga together.
_Avoid_: Party, group, table

**Troupe covenant**:
A covenant the troupe plays, as opposed to the covenants of the Region.
_Avoid_: Player covenant, home covenant

**Player character**:
A character whose players are named (one, several in troupe-style play, or
everyone in the troupe), whichever covenant they belong to.
_Avoid_: PC

**Record**:
Any one thing the saga holds that opens on its own sheet: a character,
covenant, laboratory, familiar, book, Tribunal, neighbour or creature.
_Avoid_: Entity, item, object

**Connections**:
The records a record is tied to, as its sheet lists them, each under a
heading that says why (Located in, Member of, Rules, Linked from, In
stories).
_Avoid_: References, backlinks

**Link**:
A tie between two records that a person typed in, with a note: to a
character, covenant, laboratory, book, possession, familiar, neighbour,
place or creature. Linked from on a character's, covenant's,
laboratory's, neighbour's or creature's page lists the Links made to
it, In stories the ones a story made.

**Hosted saga**:
A saga the storyguide opens to the troupe, so each player reads and changes
it from their own computer while everyone's changes are kept.
_Avoid_: Server, shared saga

**Remote seat**:
A Player's desktop app connected to a hosted saga over the internet, seeing
and changing only what that Player may.
_Avoid_: Remote session, client

**Invite**:
A single-use code, good for a short time, that the storyguide gives one Player
so their desktop app can ask for a Remote seat; the storyguide approves the
request before the seat opens.
_Avoid_: Link, token, password

**Device credential**:
The key a Player's desktop app makes for one computer when it redeems an
Invite, kept in that computer's OS keychain while the storyguide's saga file
keeps only its SHA-256 hash, computer name, three host-picked verification
words, host key pin, last-seen time and revoked state. Good once the
storyguide approves and across restarts of the storyguide's app; the
storyguide can revoke one computer without interrupting that Player's other
computers or any other Player's, and saga exports never include it.
_Avoid_: Session key, login

**Seat view**:
The saga as one reader may have it: everything that reader may see and
nothing hidden from them, the copy a Remote seat holds and what a Player's
export carries.
_Avoid_: Filtered saga, player copy, snapshot (that is how it travels)

**Joined game**:
A hosted saga a Player's desktop holds a Remote seat in, listed on their
shelf beside their own sagas.
_Avoid_: Remote saga, connection

**Picture**:
An image a record shows: a map's, a character's portrait, and later a
handout's. The host keeps it, named by its contents, so the same image is
one Picture wherever it is shown, and each kind has its own largest size.
_Avoid_: Image file, attachment, upload

### The table

**Session**:
One evening of play at the table, with its storyguide, who came, who is away and which character each player played. A character may have several Players, but on any one evening it is played by one person at most; a Player may play several characters that evening. It need not sit inside one season (DE p. 528: a pulsed saga may play many Sessions in one season, or years between Sessions).
_Avoid_: game, meeting, sitting

**App session**:
One run of the program, or one sign-in to a hosted saga. Not a Session.
_Avoid_: session (alone)

**Steward**:
The Player who keeps a character between Sessions and decides what it does in its downtime. Any character with no Players named on it may have one, including one everyone in the troupe plays, as pooled grogs often are (DE p. 529 describes this for pooled grogs, and the word "steward" is the app's own). A character with named Players never has a Steward.
_Avoid_: owner, handler

**Player**:
A person at the table, saved in the saga file with a never-reused id, name,
role (`player` or `storyguide`) and optional scrambled passcode; the host has
no Player row of its own. A troupe without sign-ins still has Player records
without passcodes, and saga exports carry only Players' ids, names and roles
(never passcodes or Device credentials). Removing a Player or demoting a
storyguide is refused while records in the saga still name them.
_Avoid_: user, member

**Table-only Player**:
A Player with no passcode: named at the table, never able to sign in from a Remote seat.
_Avoid_: guest, offline player

**Away**:
A Player who is not coming to a given Session. Their characters are not played that evening.
_Avoid_: absent, no-show

**Planned Session / Played Session**:
A Session not yet played, and one that has been. A Session goes from Planned to Under way to Played. The next planned Session is the earliest unplayed one; its date may be blank.
_Avoid_: upcoming, past

**Under way**:
Said of a Session between Begin Session and End Session. Only the Session's storyguide begins or ends it, and at most one Session of a saga is Under way at a time.
_Avoid_: in play, live, running

**Chronicle**:
A Session's record of everything said, rolled, set and shown while it is Under way, kept with the Session afterwards.
The saga page's Chronicle chapter holds every Session's Chronicle and what the storyguide prepares for them.
_Avoid_: log, Session log, feed, chat, transcript

**Scene**:
A part of a Session at one place and time, with who is present and its aura, prepared ahead or made on the night. It may name the Story chapter it plays.
_Avoid_: encounter

**Audience**:
Who may see a Chronicle entry: the Table (everyone at the Session), the Session's storyguide alone, or chosen Players (with the Session's storyguide always). Any other storyguide of the troupe at the Session counts as a Player that evening. A Remote seat is told only whether an entry is for it, never who else it is for.
_Avoid_: visibility (for the entry's setting), permissions, scope

**Public roll**:
A roll whose Audience is the Table: everyone at the Session sees it.
_Avoid_: open roll

**Private roll**:
A roll whose Audience is the roller chosen alone: only the roller and the Session's storyguide see it.
_Avoid_: secret roll, hidden roll

**Blind roll**:
A roll whose number has the Session's storyguide alone as its Audience; the roller sees only that it was rolled. Only a storyguide asks for one.
_Avoid_: secret roll, GM roll

**Free roll**:
A roll made from the Chronicle rather than from a sheet, with a modifier the roller types and a line saying what it is for.
_Avoid_: quick roll, custom roll, manual roll

**Table roll**:
A roll the story calls for in the moment, made for a character acting in a scene. One made while a Session is Under way goes to its Chronicle. A roll the season, the year or a project calls for is not a Table roll.
_Avoid_: live roll, session roll

**Standard roll card**:
A Table roll's card in the Chronicle that shows its working: who rolled and for what, each term the total adds up, the die, any division or multiplier, the total, what it was against and the verdict in words: Cast, Cast short, Failed or Botch. Casts are drawn on it first, then the covenant's, manors' and towns' rolls; a roll against another roll reads Higher, Tied or Lower.
_Avoid_: roll breakdown, roll widget

**Roll kind**:
One kind of roll the app works out, such as a Casting Score or a Lab Total, which names the sources its score gathers: the scores, the aura, wounds and Fatigue, Virtues, Conditions and the rest that count in it.
_Avoid_: roll type, check type

**Rule family**:
One of the groups of related rules that move onto the recipe together, such as Dice and shared rules, Combat and war, or Covenant and vis. The recipe is ADR 0053's.
_Avoid_: rules area, rule group

**Roll request**:
A storyguide's call for chosen characters to roll a Characteristic, with or without an Ability, saying what it is for, who sees each roll, and any Ease Factor, which the storyguide may keep to themselves. Each answer is a roll of its own, gathered under the request.
_Avoid_: check, prompt

**Strike**:
The storyguide's taking of a roll from the count, with a reason. The roll stays in the Chronicle, shown struck through with the reason.
_Avoid_: void, cancel, rollback, delete, undo

**Entered die**:
A die a person rolled by hand and entered, allowed by a saga option and marked as entered by them.
_Avoid_: typed die, manual roll

**Message**:
Words someone at the Session puts in its Chronicle, to the Table or, as a Whisper, to chosen people, spoken as a character, or out of character when none is chosen. Plain words that may name records; once sent, it stays as sent.
_Avoid_: chat, post, table talk

**Whisper**:
A Message to chosen people at the Session. The Session's storyguide always sees it, and everyone is told so.
_Avoid_: DM, private message

**Speaking as**:
The character whose words and rolls a person's Chronicle line makes, or none, for out of character. A player may speak as a character they play tonight, or a shared grog they Steward that no one plays tonight; the Session's storyguide as any character or Bestiary creature.
_Avoid_: persona, voice, alias

**Chronicle line**:
Where someone at a Session types Messages and Chronicle commands into its Chronicle, at the foot of the Chronicle pane.
_Avoid_: chat box, input

**Chronicle command**:
A word starting with `/` typed in the Chronicle line that does one thing at the table, such as `/w` for a Whisper or `/as` to change Speaking as.
_Avoid_: slash command, macro

**Condition**:
A named state a spell or effect leaves on a character for a duration (Paralysed, Blinded, Flying), shown on the sheet until it lapses. It may have a last day, and clears itself the morning after, when the date advances past it; one without stays until someone deletes it. It changes no roll.
_Avoid_: status, buff

**Solo**:
A saga with no Player in the player role: one person storyguides and plays any character (a storyguide-role Player record doesn't end it). Attendance, Stewards and absences are never asked.
_Avoid_: single-player

**Attendance not recorded**:
How a Session shows when it was made while the saga was solo and the saga has since gained players. It is not read as everyone being Away.

### What a saga draws on

**Sourcebook**:
A published *Ars Magica* book the app knows, whose Virtues, spells, rules and
other entries it can offer.
_Avoid_: Supplement (when the core book is meant too), source

**Books in play**:
The sourcebooks a saga uses; only their entries, rules and activities are
offered, and the core book is always among them. Each other book is In
play, Content only or Out of play (shown as Disabled); a book a pack
brought into the saga stays In play while the pack is there.
_Avoid_: Enabled books, active books

**Book's sheet**:
A book's own page under Saga Content: its state, its rules grouped by
family, and its content lists, each of which the saga can switch off for
that book alone.
_Avoid_: Book page, book details

**Content only**:
A book in play for its listed entries alone (Virtues, Flaws, Boons,
Hooks, Abilities, spells, Shapes & Materials, Goods and beasts): its
rules, activities, templates and other content stay off, as for a book
out of play. A saga source has no Content only.
_Avoid_: Partly in play, entries only

**Saga source**:
A source the saga has for its own entries, beside the sourcebooks, so its
House rules can be cited and switched in and out of play like a book. A
Content pack brought in becomes one.
_Avoid_: Custom book

**Catalog**:
The app's shared reference list of one kind of entry (Virtues and Flaws,
Boons and Hooks, Abilities, spells...), each entry citing the book it comes
from.
_Avoid_: Database, list

**House rule**:
An entry of the saga's own (a Virtue, Flaw, Boon, Hook, Ability or spell),
offered beside the catalog's. It was made in the saga, or came in a Content pack.
_Avoid_: Custom entry

**Optional rule**:
A rule a supplement offers on one subject, beside or instead of the
Definitive Edition's, that a troupe switches on while its book is in play.
Each is listed once, with its book, pages, family and kind (adds, extends or
replaces).
_Avoid_: Variant, setting

**Replacement rule**:
An optional rule that settles a subject instead of the Definitive Edition's
rule. It waits until the troupe picks it, and picking it turns off any other
replacement on that subject.
_Avoid_: Override

**Rule system**:
The optional rules one book switches as a whole, such as Art & Academe's
medicine covering both injuries and disease: one switch, saved under the
system's key.
_Avoid_: Rule group, module

**Rule clash**:
Two supplements in play offering different rules on one subject. The
Definitive Edition's rule stands where it settles the subject; where it is
silent, the newer book's rule applies until the troupe picks one.
_Avoid_: Conflict, override

**Ruling template**:
A saga's own wording for a Tribunal ruling, with blanks to fill in when a
case is ruled on.

**Content pack**:
Content made to be brought into a saga, as one file or a folder: House rules, which the saga then
has as a Saga source, or a Tribunal or region sourcebook's world written out
as records (its Tribunal, covenants, magi, places, neighbours, stories and
history), so a saga begins in a land already peopled, or both.
_Avoid_: Book pack, package, module

**Export**:
A record, or a group of them, written out of one saga so another can import
it; a content pack is one too.
_Avoid_: Backup (which is the whole saga)

**Format version**:
The number an export carries for the shape of its envelope (the keys around
its saga), raised only when an older copy of the app would misread the file.
_Avoid_: Schema version, pack version (a pack's content changing is another
matter)

**Saga notes**:
The saga written out as a folder of linked Markdown notes, one per record,
to read in Obsidian or any Markdown reader; nothing reads them back into a
saga.
_Avoid_: Export (for these), vault copy, backup

**Shape check**:
The check that data coming in (a saga file, an export, a Remote seat's
change or snapshot) has the form its records expect, refusing it by field
otherwise.
_Avoid_: Validation (too broad: a form's own checks are not this)

**Plain id**:
An id made only of lowercase letters, digits, `_` and `-`, starting with a
letter or digit, at most 200 characters. A record's id, and its links to
other records, must be one when it comes in, as ids name files.
_Avoid_: Safe id, slug (a slug is how a name becomes an id)

**Saga Content**:
The one place listing what a saga's pickers offer: its books in play and
sources, the catalogs and what it hides from them, its house rules, its own
spells and its players.

### Records and how much of them is written

**Sheet**:
The view a record opens on, divided into tabs and sections.
_Avoid_: Screen, form

**Tab**:
One part of a sheet, shown on its own; the desktop calls it a chapter.
_Avoid_: Page, panel

**Section**:
A titled part of a tab holding one list or one set of facts, with its own
Add, Edit and Delete.
_Avoid_: Box, group, pane

**Direct edit**:
A change made by clicking a value on a sheet, applied at once with no form.
_Avoid_: inline edit, quick edit

**Picker**:
A window asking the user to choose one of several entries; one of four kinds,
a Catalog picker, a Record picker, a Menu or a Question. In code a picker is
a `Choose` step (a Question is a `Confirm`).
_Avoid_: Chooser, list, dialog

**Catalog picker**:
A picker over one of the catalogs (Virtues and Flaws, spells, Abilities...),
searchable, with filters and the highlighted entry's rules beside the list.

**Filter bar**:
The search box, count and row of filters over a picker's list, the same in
every picker of a catalog: facets (one value per entry), a level range and
ticks, with Clear filters.
_Avoid_: Filter panel, facet bar

**Record picker**:
A picker over the saga's own records (characters, books, places...),
searchable.

**Menu**:
A picker of a few things to do next, with no search: it drops from the
button that asked it.
_Avoid_: Popup, action list

**Question**:
A picker with only answers to give: its own answer (Delete, Draw from Wealth)
or Cancel, sometimes with a second answer beside them (Keep Chapters, Remove).
_Avoid_: Prompt, yes/no picker

**Detail level**:
How much of a character or covenant is written down: a Line, a Sketch or
Full. Only a Full one is played.

**Line**:
The least detail level: a name and who they are.

**Sketch**:
The middle detail level: what play needs, as the books print their
non-player characters and covenants.
_Avoid_: Stat block (for the level), NPC

**Promote** / **Demote**:
To move a record one detail level up or down, keeping everything it already
holds.

**In Creation**:
The state of a covenant, laboratory or character still being built by the
book's steps, with the Creation Worksheet open on it.
_Avoid_: Draft, new

**In Play**:
The state of a record whose creation is finished, so seasons, aging and
upkeep apply to it.
_Avoid_: Active, live

**Creation Worksheet**:
The walk through the book's creation steps for one record In Creation, with
each step's budget and checks; it edits the real record.
_Avoid_: Wizard, character builder

**Creation stage**:
A part of a character's life before play and the points it gives them to
spend, such as early childhood, each year after it, or a magus's
apprenticeship, starting spells and years since. A point is an experience
point, or one level of a spell. (DE pp. 48-51)
_Avoid_: Phase, life stage

**Creation ledger**:
The list on a character's Creation Worksheet of what each creation stage's
points were spent on, and of the lab seasons in each year.
_Avoid_: History, log

**Lab seasons**:
How many seasons of one year after apprenticeship, and before play, a magus
gave to lab work. Each takes from that year's points. (DE p. 51)
_Avoid_: Lab time, work seasons

**Starting spell limit**:
The highest level of a spell a magus may begin with: Technique + Form +
Intelligence + Magic Theory + 3, each as it counts in use. (DE p. 44)
_Avoid_: Spell cap, maximum spell level

**Creation check**:
How one creation step stands, with its book and page: done (✔), breaking
something the book says must be so (✘), not begun (○), or advice (☞). Only a
saga that enforces the creation rules strictly holds a record In Creation for
a ✘ or a ○, and never for points left to spend.
_Avoid_: Validation, error, warning

**Interest**:
A kind of deed a character or covenant takes up; an interest that's off
leaves its actions, and any chapter of its own, off the sheet.
_Avoid_: category, filter

**Default Interests**:
The interests a new character of a given type starts with; the player can
change them on the worksheet's Review Interests step and later on the
Manage chapter.

**Library**:
Every book at a covenant: those it owns and those owned by its laboratories
and characters. It is a view, not a record of its own.
_Avoid_: Book collection

**Shared library**:
The books a covenant itself owns, which all its members may read. Its
research bonus and its holding of a subject come from these alone; a book
a magus keeps, or keeps in a laboratory, is in the Library but not in the
shared library.
_Avoid_: Covenant library (ambiguous with Library)

**Holding**:
The shared library's Level and Quality in one subject, its books read as
one: under the Large Library rule, its best summa raised by the other
books near it; without the rule, its best summa's own. A subject with no
summa has none. (Transforming Mythic Europe p. 105)
_Avoid_: Library score, the library on it

**Armarium**:
Every book in the saga in one list, whoever holds it, unassigned books
included; the storyguide's place to make books for the players to find. A
view, like the Library, not a record of its own.
_Avoid_: Unassigned Books, book list

**Custodia Mirabilium**:
"The keeping of wonders": every enchanted device in the saga in one list,
whoever holds it, unassigned devices included. A view, not a record.
_Avoid_: Device list, item vault

**Unassigned**:
Said of a character, laboratory or book that belongs to no covenant (or, for
a book or an enchanted device, to nobody).
_Avoid_: Orphaned, loose, unowned

**Modifier**:
One effect an entry (a Virtue, a Flaw, a Boon, a Hook) has on one figure,
written as data on the entry; every figure is worked out from the modifiers
that reach it.
_Avoid_: Bonus, effect (alone), adjustment

**Circumstance**:
Something the roller says is so of one roll, such as that it involves sight,
which a Modifier may need before it counts. Whether it is so is the troupe's
call.
_Avoid_: Condition, situation, tag

**With**:
Whom a roll based on social interaction is made with: a character, or one of
six kinds of being. A roll with nobody is not a social one.
_Avoid_: Target, audience, recipient

**The other person**:
Whoever a character deals with, as a rule sees them: what kind of being they
are, and whether The Gift bothers them.
_Avoid_: Target, opponent

### Seasons and time

**Saga date**:
The day the saga has reached, in the Julian calendar, and whether it is day or
night. Whatever happened in the saga is dated by one.
_Avoid_: Current date, timestamp, today

**Advance**:
Moving the Saga date on to a later day or night in the same season, working out
all that falls due on the way, in order of time. It rests early on a day that
needs the storyguide, and never passes the season's last night.
_Avoid_: Pass days, skip, fast-forward

**Event**:
Anything named on the saga's calendar, with how it recurs: once, every year or
every month, on a date, a weekday or so many days from Easter. It is an
imported event or a Calendar entry. A Story event is another thing.
_Avoid_: Named day, holiday

**Imported event**:
An event from a Content pack, a Saga source or a file.
_Avoid_: Named day, pack event

**Holy day**:
A day marked as sacred, on which the power of the Dominion increases, as it
does on a Sunday. (DE pp. 415, 418)
_Avoid_: Feast day, saint's day

**Evil day**:
A day marked as unholy, on which the power of the Dominion wanes, as it does at
night. (DE p. 418)
_Avoid_: Unlucky day, cursed day

**Set date**:
Putting the saga on another day, earlier or later, with nothing worked out.
_Avoid_: Change date, jump

**Undo Advance**:
Taking back the last Advance, Advance Season, run of Downtime or Set date,
whichever it was.
_Avoid_: Undo Season, rewind

**Reckoning**:
How a date is read as a season and a year. Seasons are whole months, Spring
beginning in March, and a Winter keeps the year it began in.
_Avoid_: Calendar system, season rules

**Gain (of a season's study)**:
The book's three steps (DE p. 376): the **Source Quality**, the **Advancement
Total** it makes, and the **experience gained** of that, which a **Gain Limit**
may hold to a score.

**Season plan**:
What one character is to do with one season. It may be changed until the season
ends, which applies it, and it is then kept as what they did. Their storyguide
may say on it how many days of the season they are away, that it counts as one of
their Seasons of work, and that they share the book they read.
_Avoid_: Action, schedule

**Lesson**:
A season in which one character, its **teacher**, teaches another or several,
its **students**, one Ability or Art: by **Teaching** a class or by **Training**
one of them (DE pp. 377-378). It is the teacher's Season plan that gives it, and a
student joins it with a plan of their own.
_Avoid_: Course, tuition, class (for the lesson itself)

**Teaching request**:
What a character's player sends to ask another's to teach them one Ability or Art in
one season. It plans nothing until the **teacher**'s side accepts it. It lapses if
nobody answers before the season ends.
_Avoid_: Petition, invitation

**Reading**:
A season spent on one book, a **summa** or a **tractatus** (DE p. 378). One
character at a time has each copy, unless their storyguide lets them share it.
_Avoid_: Studying (for books alone), borrowing

**Source Quality**:
How good a season's source of experience is (DE p. 376). Practice, Adventure and
Worship share theirs out as points among the Abilities and Arts they teach.
_Avoid_: Study points, study value

**Other work**:
A season of work that no other activity covers, told in the words of whoever
plans it. It gives Exposure and counts as one of their Seasons of work.
_Avoid_: Custom activity, miscellaneous, labor

**Seasons of work**:
How many seasons of a year a character owes to the work that keeps them: two for
most and none for a magus, before what their Virtues and Flaws add or take
(DE p. 376). A season of worship that someone owes isn't one of them.
_Avoid_: Work seasons, labor, duty

**Advance Season**:
Moving the saga on by one season: an Advance to its last night, then every plan
for the season ending is worked out from the saga as it stood and all of them
are applied, and the next season begins on its first morning.
_Avoid_: End turn, next season

**Downtime**:
Seasons the troupe lets pass without playing them out. The storyguide **runs**
it to a later season: one Advance Season after another, made as a single move,
which stops before the first season that needs somebody.
_Avoid_: Fast-forward, skip, time skip

**Season record**:
The kept account of one past season: what everyone did and what it gave
them.
_Avoid_: Log, history

**The World Turns**:
The yearly step in Winter that proposes what the year brought beyond the
covenants (threats, places, fairs, loans, neighbours); only what the
storyguide ticks is applied.
_Avoid_: World update, world tick

**Diary**:
The saga's dated account of what happened, in plain words: one entry for
each change, in the order made, with the Saga date it was made on and the
Remote seat that asked for it. Each entry has a **kind**, which settles whether
the player of a character it is about may read it.
_Avoid_: Log, journal, history

**Undone**:
What a Diary entry is marked once **Undo Advance** has taken back what it tells
of. The entry stays.
_Avoid_: Reverted, struck out, deleted

**Typed entry**:
A Diary entry somebody wrote by hand, on a character's Diary. Only its writer
edits it, and **Undo Advance** leaves it as it is.
_Avoid_: Note, manual entry, custom entry

**Removed**:
What a typed entry is marked once somebody has taken it off the Diary. The
latest 50 on a character are kept and can be Put Back.
_Avoid_: Deleted, archived, hidden

**History**:
One timeline, oldest first, of everything dated that is written about a
covenant: its Diary and the diaries of what lies at its place.
_Avoid_: Diary (which is one record's own)

**Calendar entry**:
An event the storyguide marks on the saga's calendar, that belongs to no other
record: a council, a market, an evil day. It says how it recurs, may say that
its days are holy or evil ones, and is closed to the players until Revealed.

**Default plan**:
What a character does with a season nobody planned for them: one of their own,
else the saga's for their type if they have no player, else as the rules suggest.

**Days away**:
How many days of a season a character spent somewhere else, such as on an
adventure. Each full month of them is lost to what they learn (DE p. 379).

**Needs You**:
Everything in the saga waiting on whoever looks, gathered afresh from every part
of it each time it is shown: for a storyguide, of those they run and whoever the
season waits for; for a player, of their own characters.
_Avoid_: To-do list, inbox, attention

**Ahead**:
What is coming in the seasons ahead, season by season, gathered afresh from
every part of the saga; Looking Ahead is its list.
_Avoid_: Forecast, upcoming

**Undertaking**:
Something the troupe sets out to do besides the seasons' plans: a journey, a
hunt, or a covenant's great work.
_Avoid_: Task, project (alone)

### The world beyond the troupe

**Region**:
The saga's world beyond the troupe's covenants: its Tribunals, the covenants
the troupe doesn't play, and its neighbours. On a filter of neighbours or
stories, a region is a place that sits inside no other (the Black Forest),
with everything in it.
_Avoid_: World, setting, map

**Neighbour**:
Anyone or anything of the Region the troupe deals with: a lord, town,
church, university, faction or custom. A lord neighbour is
the lordship, not the man: its lands, manors, household and Diary pass from
holder to holder at an inheritance, and the holder of the day is its ruler.
Its name may carry the holder's name, and may change with the holder.
_Avoid_: NPC, contact, location

**Place**:
Somewhere in the saga (a forest, a ruin, a regio, the ground a covenant
stands on), kept with its own **Auras**. It may be inside another Place. Not
a **Neighbour**, and not the Index Locorum's **Place**.
_Avoid_: Location, site

**Custom**:
The land's lore rather than a company: what the people of a place do and
believe, with what keeping it asks and gives.
_Avoid_: Culture, tradition (which is a magical one)

**Faction**:
Any company with a will of its own, from a hedge coven to a gild to a
noble family.
_Avoid_: Group, organization

**Story** (in the saga):
One of the saga's tales, kept in the Region apart from its neighbours: a
record with a story kind, a movement, a lead and stages. Not the piece of
work of "Building the app" below.
_Avoid_: Plot, quest, adventure

**Story kind**:
What sorts a story and gives its stages their words: Tale, Threat or
Opportunity. A fixed list; a new kind is one more entry.
_Avoid_: Story type, category

**Tale**:
A story kind: a story the troupe takes part in. Its lead is Who; a stage
happens or is resolved otherwise.

**Threat**:
A story kind: a story that grows if the troupe leaves it alone. Its lead
is the Antagonist; a stage happens, or is stopped or turned. Before
stories, a threat was a neighbour of its own.
_Avoid_: Clock, front, villain

**Opportunity**:
A story kind: a chance that closes if it is not taken. Its lead is
Offered by; a stage is missed or taken.

**Lead**:
Who drives a story, named as its kind calls it (Who, Antagonist, Offered
by): one of the records it involves, or a name typed. Optional. Deleting
the record keeps its name.
_Avoid_: Villain, patron, owner

**Movement**:
How a story's stages come: it waits for the troupe, or moves on its own
by dates, along a track or by an omen count. A story moving on its own
has a clock, comes due and can be delayed.
_Avoid_: Speed, pace, "moves by"

**Involves**:
The records a story is about, each a Link on the story: a character,
covenant, laboratory, neighbour, place, creature, familiar, book or
possession. A familiar, book or possession shows no In stories. Its page
heads its Links section Involves.
_Avoid_: Concerns, cast, participants

**In stories**:
The stories that involve a record, as its Connections or its page's facts
list them: the way back from Involves, worked out when the page is drawn
and never stored. A story's Link is listed here, not under Linked from.

**Stage**:
One step of a story, with when it comes and the clues that show it.

**Gives away**:
The Secrets a stage tells the players, picked on the stage's form from
the Secrets of the records its story Involves (picking one makes it Part
of the story). Recording the stage's outcome offers each not yet
revealed, ticked, to Reveal. Kept by each Secret's id; deleting the
Secret or its record drops it. The storyguide's alone: a player's seat
never gets it.
_Avoid_: Unlocks, reveals

**Threat clock**:
A place's trigger tied to a story moving along a track or by an omen
count: when it comes up and the troupe fails it, the story moves on.

**Dormant**:
Said of a story the storyguide hasn't begun: it reaches no stage until
it is begun.
_Avoid_: Paused, inactive

**Story event**:
The dated line in a covenant's Diary where a story starts (an
experiment's, a Disaster's, a Hook's, or one written by hand), naming
the story it starts. The phrase comes from the books' laboratory
results (DE p. 276).

**Story seed**:
A sourcebook's short outline of a possible story, which a content pack
brings in as a dormant story or as a line on the record it belongs to.

**Open story**:
A story not yet told.
_Avoid_: Plot hook, quest

**Told**:
Said of a story the troupe has finished: Resolve marks it told and
writes its ending in each troupe covenant's Diary. A told story leaves
the saga's Stories chapter unless the filter asks for it.
_Avoid_: Closed, done, finished

**Story chapter**:
One dated account of what the troupe did, met or avoided when it took a
story up again.
_Avoid_: Chapter (alone, which on the desktop is a tab), session

**Revisit**:
The year an open story asks to be looked at again.

**Attitude**:
How a neighbour or another covenant feels toward each troupe covenant, with
the reasons it moved.
_Avoid_: Reputation, relationship, disposition

**Standing**:
A neighbour's attitude, the favours owed between it and the troupe, and its
links to other records, taken together.

**Favour**:
A debt of service owed between a neighbour (or covenant) and the troupe.

**Roll table**:
A storyguide's own table of what a place, threat, faction or lord might
bring, rolled on with a named die.
_Avoid_: Random table, encounter table

**Bestiary**:
The saga's creatures (beasts, spirits, faeries, demons), each with its stat
block; it belongs to the whole saga, not to a covenant.

**Creature**:
One being of the Bestiary.
_Avoid_: Monster, NPC

**Atlas**:
The saga's maps, each with a pin for the records that lie on it.

**Conflict**:
A battle, fight or siege the saga plays out.
_Avoid_: Combat, encounter

**Agent**:
Someone a character controls through a personal bond.
_Avoid_: Contact, follower, retainer

### Who knows what

**Secret**:
Something about a record only the storyguide should know, with a title,
its words and whether and when it was revealed.
_Avoid_: GM note, hidden note

**Part of**:
The stories a Secret is a line of, kept on the Secret by each story's id
and chosen on the Secret's form. Deleting a story drops the ties to it.
_Avoid_: Belongs to, tagged with

**Tied line**:
A Secret that is Part of a story, as the story's page gathers it under
its record: worked out when the page is drawn and never stored on the
story, each read as the reader may read its record. Another storyguide's
hidden lines are only a count.
_Avoid_: Story secret, clue (a stage's clues are its own)

**Known to the players**:
Said of a record of the Region the players know exists; one they don't is
left out of everything they see. The troupe's own records are always known.
_Avoid_: Visible, discovered

**Known by name**:
Said of a hidden character whose name a Player knows, and nothing else, since
they shared a lesson or the character tends theirs. It is kept for each Player,
lasts until the storyguide has them **Forget** it, and is not being Known to
the players.
_Avoid_: Aware, half known

**Reveal** / **Hide from the Players**:
To tell the players of a record (which writes a dated line in each troupe
covenant's Diary), or to take that back. For a Calendar entry, the storyguide
picks the covenants whose Diaries get the line.

**Player view**:
The saga shown as the players may read it, with Secrets and unknown records
left out; a signed-in player always sees it this way.
_Avoid_: Player mode, spoiler mode

**Show**:
To put a record, picture or Handout on chosen Players' screens as it is at that moment, without telling the troupe of it (that is Reveal). Only the Session's storyguide Shows; each Show leaves a Handout with each Player shown.
_Avoid_: push, share (which gives Reads or Edits on a Handout)

**Withdraw**:
The storyguide's taking back of a Show: its Handout leaves the Players' Handouts, and the Chronicle keeps a line saying it was withdrawn.
_Avoid_: unshow, recall, delete, Strike (which is for rolls)

**Handout**:
A page kept in the saga for the troupe to read: written by the storyguide or a Player, its owner, or made by Showing a record or picture. Its owner gives each Player **Reads** or **Edits**; the storyguide reads every one.
_Avoid_: note, journal entry, prop, attachment

**Reads** / **Edits**:
What a Handout's owner gives a Player: to read it, or to read and change it. Giving them is to **Share** the Handout.
_Avoid_: permission, access level, Limited

**Stationery**:
The look a Handout is drawn on (vellum, a sealed letter, a proclamation, a page).
_Avoid_: paper, template, theme

**Bookmark**:
A record a reader has marked to keep at hand, kept on their own computer
rather than in the saga.

### Using the app

**Front-end**:
The app's way of being shown and used, over the core: the desktop app, the
one front-end. It only draws what the core describes, so another front-end
could be added without changing the core.
_Avoid_: UI, client, version

**Core**:
Everything in the app that is not a front-end: the records, the rules and
what each sheet and form holds.
_Avoid_: Backend, engine

**Desktop app**:
The front-end drawn as a book, one page at a time.
_Avoid_: GUI (in the help), window app

**Save folder**:
The folder on this computer holding a user's sagas, their backups, exports,
portraits, maps and settings: by default the app data folder, or one
chosen in the app or by ARMARIUS_DATA.
_Avoid_: Data folder (the repo's data/ catalogs)

**Headless host**:
A computer with nobody at it that keeps one hosted saga open for Remote
seats, run from the Armarius image.
_Avoid_: server, Host (which is the storyguide)

**Inspector**:
The panel beside a sheet's chapter that shows whatever was last chosen on
it.
_Avoid_: details pane, sidebar

**More**:
The menu of a sheet's rarer actions.
_Avoid_: Actions menu, overflow

**New**:
The menu of what can be created from where the user is.
_Avoid_: Create menu

**Theme**:
The look the desktop app is drawn in: its colours, paper, ornament and
heading type. Scriptorum is a theme; so is each House theme. Each is drawn
light or dark (see Light and dark).
_Avoid_: Skin, palette (which is only a theme's colours), Scriptorum Dark
(now Scriptorum, dark)

**Light and dark**:
The app-wide switch that draws every theme in its light or its dark
palette, saved on this computer beside the theme. Not a record's mode,
which is In Creation or In Play.
_Avoid_: Mode, dark mode, night theme

**House family**:
One of the three groups the Houses fall into (True Lineages, Mystery Cults,
Societates), seen in the app as the shared form of their House themes:
frame, corners, rules and heading type.
_Avoid_: House type, category, lineage

**House theme**:
A theme for one House, built on its House family's form, in the House's
own colours, mark and texture, in its own mood and the other brightness.
_Avoid_: House skin, House palette

**Window**:
Anything the desktop opens over the main window (a form, list, question,
notice or viewer), wearing the app's title bar.
_Avoid_: Pop-up, dialog

**Quick and Advanced**:
How a long form used at the table is shown. Quick holds only the rows a
usual use needs; Advanced, a pill at the form's top right, adds the rest,
which count only while shown. This computer keeps each form's last choice.
_Avoid_: mode, simple, expanded

**Settings window**:
The window the settings gear opens, holding the theme and the app's other
settings.
_Avoid_: Preferences, options, settings menu

**Virtual Tabletop (Preview)**:
The setting, off by default, that shows the Chronicle and Begin Session while the Virtual Tabletop is still being built, until it is finished in version 5.0. Remote seats work without it.
_Avoid_: online play (Remote seats are online play already), VTT (in the help), beta, experimental, feature flag

**Trail**:
The row of crumbs across the top of the desktop app, from Sagas down to the
page on show; each crumb opens its page again. Each **Place** (in the
Index Locorum) is addressed by its Trail.
_Avoid_: breadcrumbs, path

**My sheet**:
The sheet of a character you play, one click or key away from any page
while you are Playing.
_Avoid_: home, my character page

**App update**:
A Release of Armarius newer than the one running, with a Build for this
platform. A security App update is one whose changelog has a bullet marked
Security:.
_Avoid_: a bare "Update" (taken by Update from a File), patch, upgrade, new
version

**App update notice**:
How the app tells you an App update is waiting.
_Avoid_: popup, alert, nag

**Version mismatch**:
Your app's version differs from your host's. A major one (the first number
differs) stops you joining; a minor one lets you join, though the two
versions haven't been tested together.
_Avoid_: incompatible, out of date

### Building the app

**Feature**:
One of the app's lasting areas of work, named in the changelog, that every
story belongs to.
_Avoid_: Epic, module

**Index Locorum**:
The list, kept in the source, of every **Place** (in the Index Locorum) in
the app, each by its **Trail**, with a plain name, its Feature, its help
topic and the actions it offers. A guard test fails when the app has a
Place the list leaves out, or the list names one the app no longer has.
_Avoid_: feature map, sitemap, route list

**Place** (in the Index Locorum):
One entry in the Index Locorum: a page, one of its tabs, a section, or a
process dialog. A record's row (one spell, one book) is not a Place; the
section holding it is. Not the saga's **Place**, somewhere in its world.
_Avoid_: screen, view, location

**Story**:
One piece of work on a feature, small enough to review and commit on its
own.
_Avoid_: Ticket, task, issue

**Edition**:
A finished round of work on a feature, given a name and the version it was
finished in.
_Avoid_: Milestone

**Release**:
A version of the app published for people to download, with a **Build**
attached for each platform, made by pushing a version tag on main.
_Avoid_: Edition (a feature's finished round, not a version), drop

**Fragment**:
One changelog entry waiting for its Release: a small file in `changelog.d/`
named for its feature, which the Release gathers into CHANGELOG.md.
_Avoid_: news file, changelog line

**Build**:
The app packed to run on one platform without installing Python, given out
as one download.
_Avoid_: Binary, executable, installer, package

## Book terms

These come from the *Ars Magica* books, defined from the Definitive Edition
(DE) first, then the supplements and the errata, with the book and printed
page cited beside each.

### People

**Magus**:
A member of the Order of Hermes trained in Hermetic magic; "maga" is the
feminine and "magi" the plural. (DE pp. 6, 25)

**Companion**:
A central character who is not a magus, such as a knight, a friar or an
unGifted Redcap; each belongs to one player. (DE pp. 6, 25)

**Mythic Companion**:
A companion whose supernatural powers bring them near a magus in strength,
though outside the Order; they take a Free Virtue naming their kind and are
usually played instead of a magus. (DE pp. 25-26, 55)

**Mythic Companion kind**:
What sort of Mythic Companion a character is, such as a Devil Child or a
Nephilim. It gives a Free Virtue naming it and a free Minor one, requires
others, and may ask for a least score in some Abilities. (DE pp. 55-58)

**Grog**:
A minor, supporting character, often shared among the players; at the
covenant the word also means its full-time soldiers. A grog never has The
Gift. (DE pp. 6, 26, 190)

**Covenfolk**:
Everyone living at a covenant apart from its magi and companions: grogs,
servants, craftsmen, specialists, laborers, teamsters and dependents.
(DE p. 190)

**Points of Inhabitants**:
What a covenant's people and animals count for when its servants,
teamsters and upkeep are reckoned: each kind of person a set number by the
covenant's season (DE p. 190). An animal counts against a Size +3 horse at
1 point, halved for each Size smaller and doubled for each Size larger,
and doubled again for a carnivore; a herd's fractions are added before
rounding up (Hermetic Projects p. 123; Errata p. 82).
_Avoid_: Inhabitant points, upkeep points

**Carnivore**:
For Points of Inhabitants, an animal that eats meat (a hound, a cat, a
wolf); every other animal counts as the baseline, whatever else it eats
(Hermetic Projects p. 123; Errata p. 82).
_Avoid_: Diet, herbivore (as a choice)

**Familiar**:
A magical beast a magus befriends and then binds to himself by laboratory
magic; it keeps a will of its own. (DE p. 265)

**Heartbeast**:
The one animal a Bjornaer magus can turn into, a part of their own nature
and held in place of a familiar. (DE p. 234)

**Heartbeast shape**:
The Heartbeast's body, which the magus wears after changing: their rolls
use the two sets of Characteristics combined, and they cast without words or
gestures. (DE pp. 234, 441)

**Apprentice**:
A Gifted person being trained in Hermetic magic by a magus, from the season
the master opens their Arts until they pass their Gauntlet, normally about
fifteen years later. (DE pp. 270, 273)

**Redcap**:
A messenger of the Order of Hermes, of House Mercere; most have no Gift.
(DE p. 6)

**Quaesitor**:
A magus empowered by the Order to investigate Hermetic crimes and bring the
evidence before a Tribunal; most are of House Guernicus. (DE pp. 6, 14)

**Hedge wizard**:
The Order's scornful name for anyone who works magic other than Hermetic
magic ("hedge magic"). (DE p. 6)

**Tradition**:
A group whose members share and teach a particular set of supernatural powers.
A character belongs by joining it; having one of its powers doesn't make them a
member. House Ex Miscellanea gathers several inside the Order. (DE pp. 203,
243-246)

### The Order

**Order of Hermes**:
The order of wizards spread across Mythic Europe, bound by an oath not to
fight one another or rule the mundanes. (DE p. 6)

**House**:
One of the twelve lineages or societies into which the Order is divided,
all but Ex Miscellanea descended from one of its Founders. (DE p. 12)

**True Lineage**:
One of the four Houses (Bonisagus, Guernicus, Mercere, Tremere) made up
only of magi trained in an unbroken line from its founder, so none can
join it later. (DE p. 12)

**Societas**:
One of the four Houses (Ex Miscellanea, Flambeau, Jerbiton, Tytalus) that
gather magi of common interests, which a magus may join fairly easily
after training; plural Societates. (DE p. 12)

**Tribunal**:
One of the thirteen regions into which the Order divides Mythic Europe,
and the meeting of that region's magi, normally held every seven years.
(DE pp. 6, 22)

**Roll call**:
The first business of a Tribunal meeting: each covenant answers for its
magi in person and the proxies (sigils) it carries for magi not there,
and the Presiding Quaesitor allows the proxies or sets them aside. It
settles who votes, and whether the meeting is quorate: twelve magi in
person from four covenants, and a Quaesitor. Everyone is present unless
marked absent. (DE p. 22; Houses of Hermes: True Lineages p. 50)

**Hall**:
Where a Tribunal meets, drawn on the Meeting page with a seat for every
vote, the covenants' wedges, the Praeco and the speakers on the floor, and
the tally beneath. Each Tribunal meets in its own: the Rhine's Forum of
Hermes, an amphitheatre with the Mercere Portal's arches (Guardians of the
Forests pp. 25-26); Thebes' marble-stepped hollow ringed by pillars, the
sherd jar on its floor at the ostrakismos (The Sundered Eagle p. 76); Transylvania's horseshoes round the Praeco's dais (Against the Dark
p. 54); the Levant's ring of chairs in a khan's courtyard (Blood and Sand
p. 105, 4th Ed.); Stonehenge's cave hall of tables (Heirs to Merlin p. 118,
4th Ed.); Hibernia's hilltop ráth round the Lia Fáil (The Contested Isle
p. 32). A motion carries by a simple majority of the votes cast. (DE p. 22;
Houses of Hermes: True Lineages p. 58)

**Voting sigil**:
The token of a member of the Order, a magus or a Redcap, for their vote at
Tribunal. No one else has one or can hold one. Its owner casts it, or another
member who holds it: as a proxy for one meeting, or for good (a Tremere's
parens or exarch, a Rhine master holding a retired magus's). The holder
casts it with their own covenant. (DE pp. 15, 16, 22, 224; Guardians of the
Forests p. 16)
_Avoid_: vote (a sigil casts one vote, but a vote is also its side)

**Seat**:
One voting sigil in the Hall: whose it is, who holds it, and the side it
voted. A seat that may not vote (its holder absent, a proxy set aside, a
custom that bars it) keeps its place, faded, with the reason. Seats are
worked out from the meeting, never stored. A covenant's seats, or those
of envoys the customs seat together, make one bench.

**Proxy**:
A voting sigil given to another member for one meeting. Its owner may
direct it, For or Against on each case (in the Rhine, with their gild),
or leave it free for the holder to cast as they see fit. A holder who
casts against a direction commits a high crime; an owner may disown a
free proxy's vote, taking its legal responsibility back and insulting
the holder. (Houses of Hermes: True Lineages p. 48)
_Avoid_: proxy for the member who carries it (that is its holder)

**Secret ballot**:
A vote whose seats' sides are known to no one but the storyguide: the
Hall and the players see the tally alone. A house rule a Tribunal on the
core rules may choose; the books give secret ballots to covenant
councils only. (Covenants p. 34)

**Name-one ballot**:
A ballot on which each voter writes one name, or none, rather than For or
Against: the Greater Alps' ostracism, where a magus is exiled for
twenty-one years if they are on the most sherds and at least one sherd in
four, blanks counted (Sanctuary of Ice pp. 11-12, 4th Ed.); and the
Theban ostrakismos, where a polites with a shard is ostracised for seven
years unless "no one" is on the most sherds, voted again between those
tied on a draw (The Sundered Eagle p. 34). Only the counts are kept,
never who wrote which name.
_Avoid_: vote (it has no sides)

**Leaning**:
The side a seat or covenant takes on a case before the debate sways it:
a covenant's from whether it is a party and its attitudes (the app's
reading), a magus's from their standing view of a covenant. The debate
sways only an Undecided leaning; undecided seats left at the count
abstain. (Houses of Hermes: Societates p. 92)

**Bloc**:
A faction of magi and covenants who vote together at a Tribunal's
meetings, whatever their House or covenant: a Rhine gild (Guardians of
the Forests p. 27), the English Council of Hibernia (The Contested Isle
p. 32), a Normandy liege and the vassals who vote as it directs (The
Lion and the Lily pp. 27, 30), an alliance the storyguide makes. A magus
belongs to the bloc that names them, else to their covenant's.

**Bloc stance**:
What a bloc asks of its members on one case: For, Against, Abstain, a
free vote, or follow a covenant's leaning. Unless the storyguide sets
it, a bloc sharing a member with one party takes that party's side, and
otherwise leaves the vote free (the app's reading). A member who votes
against it is a rebel.

**Code of Hermes**:
The oath every member swears on joining, which sets the Order's structure
and the limits on what magi may do; also called the Hermetic Oath.
(DE pp. 6, 18)

**Peripheral Code**:
Every decision made in Tribunal since the Order's founding, taken as
precedent, though later Tribunals are not bound by it. (DE p. 18)

**Charter of Covenant**:
A covenant's written oath with its bylaws: what a member is owed, what they
owe, and what befalls them if they fail; once a Quaesitor notarizes it, it
is enforceable as part of the Tribunal's Peripheral Code. (Covenants p. 32)

**Gild**:
A formal political faction of the Rhine Tribunal's magi, cutting across
House and covenant, whose members vote together; it has no magical
purpose. (Guardians of the Forests p. 27)
_Avoid_: Guild (a mundane trade body)

**Mystery Cult**:
A body that teaches a mystery, a path to greater magical power gained by
Initiation rather than study alone; four of the Houses (Bjornaer, Criamon,
Merinita, Verditius) are Mystery Cults, joined by Initiation into the
cult's Outer Mystery. (DE pp. 12, 233)

**Initiation Script**:
The written procedure, like a Lab Text, that a Mystagogue follows to
Initiate someone into a mystery Virtue, whose ordeals and conditions give
it its bonus. (DE p. 388)

**Certamen**:
The formal, nonlethal magical duel by which magi settle a dispute or
precedence, fought with a Technique and Form both agree on. (DE p. 230)

### Covenants

**Covenant**:
A group of magi bound by an agreement beyond the Code of Hermes, and by
extension the place where they live, with everyone who lives there with
them. (DE pp. 6, 18)

**Boon**:
A feature that makes a covenant better, Minor or Major, paid for with
Hooks rather than Build Points. (DE p. 183)

**Hook**:
A feature of a covenant that leads to stories rather than weakening it;
each Minor Hook gives one point, and each Major three, to spend on Boons.
(DE p. 181)

**Build Points**:
The measure of a new covenant's resources (books, Lab Texts, vis, enchanted
devices, specialists), set by its power level. (DE p. 179)

**Loyalty**:
A covenant's Prevailing Loyalty: the average Loyal to Covenant Personality
Trait of its servants, specialists and soldiers, kept as loyalty points and
read as a score. (DE pp. 185-186)

**Laboratory**:
The workshop where a magus does the seasonal work of magic: inventing
spells, enchanting devices, binding a familiar and the like. (DE p. 249)

**Laboratory Virtue / Laboratory Flaw**:
A feature of one laboratory that helps or hinders work in it, Major, Minor
or Free like a character's, and shifts its eight Characteristics; the
lab's Size limits how many it can hold. (DE p. 286)

**Hermetic Project**:
A grand magical undertaking, such as building a covenant inside a volcano,
pursued by a magus, council or covenant through many seasons of laboratory
work and stories. (Hermetic Projects pp. 6-7)

**Hermetic Works**:
A covenant's chapter for the magic worked on the whole covenant: its Aegis
of the Hearth on top, its Hermetic Projects below.
_Avoid_: Projects (the chapter's old name)

### Magic

**Art**:
One of the fifteen Hermetic Arts, the five Techniques and ten Forms; every
magus has a score in each. (DE p. 206)

**Technique**:
An Art naming what magic does, given as a Latin verb: Creo, Intellego,
Muto, Perdo, Rego. (DE pp. 206-208)

**Form**:
An Art naming what magic acts on, given as a Latin noun: Animal, Aquam,
Auram, Corpus, Herbam, Ignem, Imaginem, Mentem, Terram, Vim.
(DE pp. 206, 208-209)

**Spell**:
A single working of magic; a Hermetic spell has a Technique, a Form and a
level. (DE pp. 6, 213)

**General spell**:
A spell printed with no fixed level (Gen), which may be learned at any level:
the higher, the stronger. A magus knows it at the level of the version he
invented or learned, and needs a new version to go higher. (DE p. 313)
_Avoid_: Gen-level spell, levelless spell

**Ritual**:
A spell cast slowly, with vis of its Technique or Form spent for each
magnitude, adding Artes Liberales and Philosophiae to the roll. It always
rolls a stress die and costs long-term Fatigue even when it succeeds. It
takes minutes per magnitude, not a season. (DE pp. 213, 216)

**Requisite**:
A further Art a spell or enchanted effect also uses. When lower than its own
Art of the same kind, it stands in for that Art in the Casting Total and the
Lab Total, but not for vis, resistance or effects keyed on its Arts.
(DE pp. 258, 311-312)

**Magical Focus**:
A Virtue (Major or Minor; Mythic Blood carries one) naming a narrow field
of magic, which counts an Art again for magic inside it. (DE pp. 94, 99)
_Avoid_: Focus bonus, specialty

**Within the Focus**:
Of a spell or lab work inside a magus's Magical Focus: the lowest Art
actually in its total, a requisite's included, is counted again. Each known
spell is marked as within it or not, which its Casting Score and the limit
on learning it follow, and a cast starts from that mark. (DE p. 94)
_Avoid_: focused spell, in focus, focus flag

**Spell guideline**:
The base level the books give for one kind of effect in a Technique and
Form, from which a spell's level is worked out. (DE p. 313)

**Enchanted device**:
An object holding magical effects that can be used without casting: an
invested device, a lesser enchanted device or a charged item. (DE p. 253)
_Avoid_: Magic item, enchanted item

**Casting Score**:
The sum a magus casts a spell from, before any die: Technique + Form +
Stamina − Encumbrance + Aura Modifier. (DE p. 213)

**Casting Total**:
The number that decides whether a spell is cast: the Casting Score worked
out in a different way for each type of spell (Formulaic, Ritual,
Spontaneous), most of them adding a die roll. (DE pp. 213-214)

**Lab Total**:
The sum a magus uses for laboratory work: Technique + Form + Intelligence +
Magic Theory + aura. (DE p. 249)

**Lab Text**:
A magus's notes on one effect he created, which let him or another magus
make it again far faster; Laboratory Text in full. (DE p. 262)

**Casting Tablet**:
A book of instructions for casting one spell, written by a magus who
mastered it, which lets a magus who doesn't know the spell cast it. Its
author fixes everything about the spell, its vis included, and casting from
it has its own, riskier results. Reading one needs Artes Liberales and Latin.
(DE p. 263; Apprentices p. 36)
_Avoid_: tablet spell, scroll

**Vis**:
Raw magical power held in a physical substance, attuned to one Art and
spent when used; it is counted in pawns. (DE pp. 6, 212)

**Lot**:
Some pawns of raw vis of one Art that a character has, kept as a row of its
own with what it is held in. Two lots never join, even if they are alike.
(DE p. 212)
_Avoid_: stack, batch, stock

**Taint**:
What the Faerie, Divine or Infernal aura that raw vis was found in leaves on
it, or a taint a Content pack adds. Most vis has none. Only the character's
storyguide says what a lot's is and whether the players know; until they do,
the lot looks like any other. (DE p. 422)
_Avoid_: realm of the vis, corruption

**Vis source**:
A place, creature or thing that yields vis again every year, unlike a
one-off find. (DE pp. 180, 527)

**Aegis of the Hearth**:
The Ritual that protects a covenant within its boundary for a Year, as a
Parma Magica protects a magus: its level keeps out foreign creatures and
hinders foreign magic. A new casting replaces the old one. (DE pp. 173,
370-371)
_Avoid_: the covenant's Parma

**Participant**:
Anyone who takes part in casting an Aegis of the Hearth, magus or mundane.
Each participant is a native of that Aegis until it ends. Not the same as
a **Vigil member**. (DE p. 371)

**Vigil member**:
A magus joined with others through Wizard's Vigil to cast one Ritual
together, whether or not they cast the Vigil themselves. The members share
the Ritual's level and each takes Warping from its botch. Only magi can be
members; an Aegis's participants can be anyone. (DE p. 370)
_Avoid_: participant (for a Vigil)

**Native**:
Someone or something the Aegis of the Hearth doesn't hinder: its
participants, those a participating magus invites with the ritual's token,
and enchanted items present or made within it. The natives are set afresh
at each casting; everyone else is foreign. (DE p. 371)
_Avoid_: member, resident

**Participating magus**:
A participant with The Gift opened to the Hermetic Arts, a magus or an
apprentice. Only a participating magus may invite someone into the Aegis,
and any of them may revoke an invitation. (DE p. 371)

**Invited native**:
Someone who didn't take part in casting the Aegis but was given its token
by a participating magus, and so is a native until it is cast again, ends
or the invitation is revoked. (DE p. 371)
_Avoid_: guest

**Token**:
The small object designated in the Aegis ritual that a participating magus
gives to make someone an invited native. Revoking needs no token, only the
name. (DE p. 371)
_Avoid_: key, pass

**Harvest**:
Gathering a vis source's yield in its season, once a year: by the
season's play, or by hand with Harvest vis by hand on. (Covenants pp. 35,
137)
_Avoid_: Collection, gathering run

**Harvester**:
Who gathered a hand harvest: one of the covenant's magi, companions or
grogs, or the covenfolk.

**Aura**:
The strength, from 1 to 10, of one realm's influence over a place, which
modifies supernatural acts there; a place without one is mundane. Its usual
rating is the one it has on any day with no rating of its own. Where two
realms share a place, only the stronger holds sway. (DE p. 410)

**Realm**:
One of the four sources of supernatural power: the Divine, Faerie, the
Infernal and Magic. (DE pp. 5, 409)

**Regio**:
A place where levels of ever stronger aura share one spot of ground, each
hidden from the level below. Each level is a **Place** of its own, inside the
one below it. (DE p. 420)

**Gift**:
The capacity to work magic; only the Gifted can learn Hermetic magic, and
The Gift unsettles the people around them. (DE pp. 6, 203)

**Warping**:
The lasting change a person suffers from strong auras or long exposure to
supernatural effects, counted as Warping Points and a Warping Score.
(DE p. 389)

**Twilight**:
Wizard's Twilight, a Hermetic magus's reaction to sudden Warping, in which
they leave the world for a time and return changed, or never return (Final
Twilight). (DE p. 228)

### Characters

**Personality Trait**:
A word for how a character tends to behave, such as Brave, with a score. A
Personality roll is a stress die + the Trait and nothing else. (DE p. 28)
_Avoid_: Personality score, mood

**Reputation**:
What a character is known for: its content, its type, a score, and whether it
is good or bad. The type, such as Local, Ecclesiastical or Hermetic, says among
whom, and how hard it is to have heard of them at each distance. Good or bad
changes no roll. (DE pp. 28-29, 386)
_Avoid_: Fame, renown

**Virtue / Flaw**:
A trait most people lack: a benefit (a Virtue), or a drawback or hook for
stories (a Flaw). (DE p. 26)

**Social Status**:
The type of Virtue or Flaw that says a character's place in society. (DE p. 64)
_Avoid_: Class, rank

**Ability Group**:
Abilities the book names together and doesn't list, such as social Abilities.
The catalog lists them, and a Pack may add to them. (DE p. 107)
_Avoid_: Ability type, which is one of the book's own five

**Culture**:
A society the book lists the Social Statuses of, such as Western Christendom.
The lists advise: a character has no culture of their own. (DE pp. 64-65)
_Avoid_: Region, country

**Structural Virtue**:
A Virtue whose book effect changes a procedure, adds an action or changes what a roll is, so it can't be expressed as a Modifier or declared field on its entry.

**Choice**:
What a Virtue or Flaw names when it is taken, written after its name: the
Art of an Affinity with Creo, the spiders of a Fear (spiders). Each entry
says which Choices it takes; some are picked from a list, others written
in freely.
_Avoid_: Parameter, detail, note

**Quality / Inferiority**:
A being with Might's counterpart to a Virtue or Flaw, bought with Quality
points equal to its Might Score; Qualities need not balance Inferiorities.
The Qualities that grant a power each have a Virtue twin of the same name
for characters without Might. (RoP:M p. 36)

**Ability**:
A learned skill, raised with experience over the saga. (DE p. 27)

**Characteristic**:
One of eight inborn attributes (Intelligence, Perception, Strength,
Stamina, Presence, Communication, Dexterity, Quickness), scored around 0
and fixed for most people. (DE p. 27)

**Cunning**:
An animal's wits, held in place of Intelligence by a creature with animal
intelligence and rolled wherever Intelligence would be; it solves simple
problems but has no imagination or reason. (DE pp. 426, 436)

**Season**:
Three months of game time, the span in which a character studies, works
in the laboratory and gains experience. (DE pp. 249, 375)

**Aging**:
The yearly roll from age 35 that may add apparent age, Aging Points and
Decrepitude, and can bring on a crisis. (DE p. 391)

**Aging Points**:
Points aging leaves in a Characteristic; once they pass the size of its
score it drops by one and they are lost. Each also counts toward
Decrepitude. (DE pp. 391-392)

**Decrepitude**:
A score that rises with every Aging Point as an Ability does with
experience; at 4 a character is very frail, and at 5 bedridden and dying.
(DE p. 392)

**Apparent age**:
How old a character looks, which each aging roll may raise by a year; it
can be younger than their age, which is what aging rolls go by. (DE p. 391)

**Longevity Ritual**:
A season's work that takes a bonus off the subject's aging rolls, lasting
until an aging crisis, which they survive and which spends it. (DE pp. 261, 391)

**Confidence**:
A score and a pool of points an important character spends to improve
rolls; grogs have none. (DE p. 29)

**Experience**:
Points a character gains each season from what they did, spent to raise
Arts and Abilities. (DE p. 375)

**Gear**:
What a character has with them or has left behind: weapons, shields, armor and
plain items. Each piece is somewhere: in hand, worn, carried or left behind.
_Avoid_: Possessions

**In hand**:
Of a weapon or shield: held ready to use. Only what is in hand is in use; one
that is carried only weighs.
_Avoid_: Equipped, wielded, drawn

**Load**:
How heavy or awkward a piece of gear is, and the sum of all a character has but
what is left behind. (DE p. 403)
_Avoid_: Weight

**Burden**:
What a character's Load comes to on the book's table, before Strength.
(DE p. 403)

**Encumbrance**:
How much a character's gear hinders them: Burden less a positive Strength, and
never below 0. (DE p. 403)

**Wound**:
One injury, disease or poisoning a character has, at a level: Light, Medium,
Heavy or Incapacitating. Each heals by its own Recovery rolls, but for one
roll that is for all their Incapacitating ones. (DE pp. 404-406)
_Avoid_: Damage, hit points

**Tonight's sleep**:
Whether someone with Night Terrors or a Sleep Disorder sleeps soundly tonight,
as they rolled. The morning acts on it. (DE pp. 138-139, 144)

**Recovery roll**:
The stress roll that says whether a wound gets better, stays stable or gets
worse. It falls due a week, a month or a season after the last, by the wound's
level, and at each sunrise and sunset for someone Incapacitated. (DE p. 405)
_Avoid_: Healing roll

**Aggravated injury**:
A Lingering Injury made worse by a botch in physical activity, until it recovers
as a Light Wound does. It isn't one of the character's wounds. (DE p. 135)

**Chirurgeon**:
Whoever tends a character's injuries, adding their Chirurgy to each Recovery
roll. (DE p. 405)
_Avoid_: Surgeon, healer

**Physician**:
Whoever tends a character's diseases and poisonings, adding their Medicine to
each Recovery roll. (DE pp. 405-406)
_Avoid_: Doctor, healer

**Goal**:
Something a character is working toward, in their player's words, which may
name an Art or Ability with the score to reach, and a year to do it by. It is
read by the character's player and storyguide, and by the troupe once it is
shared. It gives no experience, and is **met** once the score is reached.
_Avoid_: Ambition, objective, target

**Study Path**:
The seasons that would take a character to a **Goal**, each at the source that
gives the most experience then, for whoever plans for them to change and save. It
is saved as **Season plans** and **Teaching requests**, and isn't kept itself.
_Avoid_: Study plan, training plan, roadmap

### Books

**Summa**:
A book with a level and a quality, studied again and again until the
reader's score reaches its level. (DE pp. 179, 379)

**Tractatus**:
A short book with a quality but no level, which each reader can study only
once. (DE pp. 179, 380)

### The mundane world

**Lord**:
A noble who holds land (a fief) and is owed service, chiefly military, by
vassals holding land from him, with some justice over it. (DE p. 506)

**Gratitude**:
Points a character earns by serving their lord beyond what their station
asks, later redeemed for office, land or goods. (Lords of Men p. 7)

**Town charter**:
The grant from a lord that makes a settlement a town and sets its
townsmen's rights and taxes; it can be amended over time.
(City & Guild pp. 8-9)

**Guild**:
A body of a town's workers in one trade (craft, service or merchant), with
ranks from apprentice to dean. (City & Guild pp. 41, 43)
_Avoid_: Gild (a faction of the Rhine magi)

**Relic**:
An object, often part of a saint's body, holding Divine power, with a
Faith score, Divine Might and powers of its own. (DE p. 419)
