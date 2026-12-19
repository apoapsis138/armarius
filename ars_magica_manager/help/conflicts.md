# Conflicts
<!-- help: conflicts -->

Conflicts holds the saga's battles, fights and sieges.

- **A battle** between two armies is played as Lords of Men's few
  battlefield events (Lords of Men pp. 102-109).
- **A fight** is played blow by blow with the Definitive Edition's combat
  rules (DE pp. 394-398).
- **A siege** is played event by event with Lords of Men's siegecraft
  (pp. 111-116).

They belong to the whole saga, not to a covenant. A battle or siege that
names a lord shows in that lord's Fief too, so lords can fight and
besiege one another.

On the saga's page, the Conflicts chapter lists the battles, the fights
and the sieges as cards, each list with its Add. Every card has Edit and
Delete. A battle is played from its card. Clicking a fight or siege opens
its own page, drawn as a manuscript leaf, with the buttons that play it,
Edit and Delete. A fight's shows its order of blows and the two sides under
their arms. A siege's shows its castle's plan, the season medallions and
both armies. Deleting from its page takes you back to Conflicts. A player
sees the cards and pages without these buttons.

**See also:** [How to run a fight](help:guide-fights), [How to run a siege](help:guide-sieges)

## Conflicts' facts
<!-- help: section-conflicts-info -->

How many battles, fights and sieges the saga has, and how many fights and
sieges are still going on.

## Conflicts
<!-- help: tab-conflicts -->

The Battles, Fights and Sieges lists, over the chosen one in full.

### Battles
<!-- help: section-conflict-battles -->

Every battle in the saga. The armies, columns and form are those of a
lord's [Battles](help:section-nb-battles). More's
**Battle Event** plays the chosen battle's next event (see [Battle
Event](help:battle-event)).

### Fights
<!-- help: section-fights -->

Each fight's name, when and where, its two sides, and the fighters still
standing on each. It also says whether the fight has begun, its round, or
how it ended. The panel below shows the chosen fight in full:

- the order of blows, the one acting now marked
- each side's fighters, with their figures and wounds. The **I** box
  fills for one Incapacitating wound and shows the count when there are several.
- the last blow, worked out line by line
- the chronicle

### Sieges
<!-- help: section-sieges -->

Each siege's name, its castle and besieger, the Garrison in combat groups,
the Defenses and Supplies, and how long it has run or how it ended. The
panel below shows the chosen siege in full:

- the castle's figures and the interval its events come at
- each wall's damage levels
- the besiegers' miners, engines and soldiers
- the chronicle

# A fight
<!-- help: fights -->

A fight has two sides. Each side has combatants, and some of them may
fight together in combat groups.

The app keeps no map, since the Definitive Edition's combat has no
positions, only who acts when and whom they strike. Where the fight
happens is the fight's Where, and getting the fighters there is the
story's. Each blow names its target, and Disengage is how a fighter
leaves.

- **Add Combatant** adds one of these to a side:
  - A character with one of the weapons they carry. Their figures, wounds and Fatigue come from their sheet, and wounds they take are written onto it.
  - A creature of the Bestiary with one of its attacks. Its figures are copied. You can add several at once (Wolf 1, Wolf 2...), each with its own wounds.
  - A fighter with figures entered by hand, such as Init, Attack, Defence, Damage, Soak, Size, Combat Ability and Leadership. A blank Defence shows as Dfn n/a, as the book prints it: the fighter cannot be harmed by mundane means (see [Spell effects](help:spell-effects)).

  A character with no weapon fights with the book's Fist. Any of them may also be:
  - **Mounted**. Ride, at most +3, adds to its Attack and Defence (DE p. 397). A character's Ride comes from the sheet, and a typed fighter's is typed. A Gifted rider without the Gentle Gift is warned that a horse throws them without magic (DE pp. 82, 205). A mounted character's lance fights as a Single Weapon. On foot it's a long spear, fought with Great Weapon (DE pp. 400-401; Lords of Men p. 126).
  - **Defending** another on its side, as a shield grog defends a magus. While a defender stands, nobody may strike the one it defends. Only a defender's botched Defence lets a blow through to them (DE p. 397).
  - Given a **Magic Resistance**, such as a creature's Might, against spells and devices. A magus's comes from Parma and Form.
  - Given a **Blunted weapon**, with the Bruises rule option on: a practice sword or tournament lance, whose blows deal Bruises with no -3 to Attack (Lords of Men p. 132). A character's weapon says it instead, by **Blunted: deals Bruises** on the weapon item.
  - **Invisible**, with how clear the signs that betray it are. See **Invisible fighters** below.

  The panel at the foot of the form, **The Fighter**, shows the fighter as the fight will see it.
- **Edit Combatant** and **Remove Combatant** list the fight's combatants, each with its side under it. When they are of more than one kind, the list is A to Z and its **Kind** filter narrows it to the Magi, Companions, Grogs, Creatures or Other figures (those typed in).
- **Edit Fight** also sets the **Range increments** between the sides (0
  is hand to hand) and the **Aura** where they fight, with its **Aura
  realm**. At range only missiles strike, at -3 for each increment past
  the first (DE p. 395). Each fighter's spells take the Realm Interaction
  Table's modifier for the aura: a Hermetic spell adds a Magic aura, loses
  three times a Divine one and the whole of an Infernal one. Magic
  Resistance takes it too, and a spell cast in a foreign aura rolls a botch
  die more for each point of it (DE pp. 410-411). A realm chosen here goes
  with the fight's own Aura, never a Scene's. **The Scene's, else
  Magic**, which older fights keep, takes the realm of a Scene playing
  when the fight begins.
- **Form a Group** joins one to six fighters of a side, with a vanguard
  (DE pp. 395-396).
  - A trained group, one that spent a season improving combat skills
    together, also has a leader.
  - The group fights with the vanguard's figures.
  - A trained group's other members add their Combat Abilities to its
    Attack or its Defence, at most three times the leader's Leadership.
  - A note says when the members' totals run more than five points apart,
    which a group's shouldn't when it forms.
- **Next Blow** plays the turn of whoever acts now, and its title names
  them: **Next Blow: Murion**. The first Next Blow rolls everyone's
  Initiative (Init + stress die, once for the whole fight) before its
  form opens, since nothing is declared before Initiative (DE pp.
  393-395). Then each acts in order, highest first. Fighters who tie
  re-roll their Initiative, and the re-roll orders only them among
  themselves, again while they still tie (DE p. 394). Each re-roll shows
  in the chronicle, and with I'll roll it the app asks for its die like
  any other. Once Initiative's own dice are in, it stays rolled even if
  you close the blow's form. Choose the action and
  who it strikes. Only the actions the fighter can take are offered.
- A turn the app plays, one whose fighters are all creatures or typed
  stat blocks with no character among them, asks no Action or Against.
  **Its blow** says what it does, such as "It strikes at Murion.", the
  turn Next Round would play: it strikes whoever attacked it last, or the
  first enemy it may strike, and tries to break free when held. A
  character's turn, a foe's too, asks as usual. The
  panel at the foot of the form, **The Blow to Come**, says what the
  action does and the totals it rolls, or why it can't be done. Riding,
  range, the group bonus and the Form Bonus are all included. The actions
  are listed below, under **The actions**.
- Next Blow opens **Quick**, asking what a usual turn needs, such as the
  **Action**, **Against**, the **Spell** (or a spontaneous spell's
  **Arts**, **Level** and **Fatiguing**), the **Device and effect** and
  the **Damage**: everything but the rows below. **Advanced**, the pill
  at its top right, adds both **Casting requisite** rows, **Indirect (aimed)** and
  its **Size steps**, the **Arcane Connection** with its name and image
  ticks, and **Standing off, not engaged**; click it again to put them
  away. This computer remembers which you used last, for Next Blow and
  the action card each. While Advanced is off, those rows don't count:
  no requisites, not indirect, no Arcane Connection, and engaged.
- A group's hit lands once for each of its fighters, spread over the
  defending group with its vanguard taking the most. When a group's
  vanguard or leader falls, the group splits into individuals.
- A magus's **Form Bonus** (the Form / 5, rounded up, Puissant Art
  counted) adds to Soak against harm of its Form (DE pp. 105, 206-209):
  - Animal against teeth and claws
  - Corpus against bare hands
  - Herbam against wooden weapons
  - Terram against metal and stone ones
  - against a spell, its own Form
- **Schools of magical combat.** House Flambeau names six ways of fighting
  with magic, each with the Virtue that suits it (Houses of Hermes:
  Societates pp. 25-30). The Cast a spell panel says which the magus's
  Virtues suit.
  - the Founder: fire, with Puissant Ignem
  - Apromor: direct Perdo, with Puissant Perdo
  - Boreas: cold, with Puissant Ignem or Perdo
  - Ramius: mundane weapons with magical defences, with Warrior
  - Sebastian: direct attacks with another Form, with a Magical Focus
  - Vilano: indirect spells, with Puissant Finesse or Cautious with
    Finesse

  Under the Variant House Benefits option a Flambeau may take the Ramius, Sebastian or Vilano Virtue as their House Virtue instead (p. 27).
- **Next Round** plays every turn left in the round. Each fighter strikes
  whoever attacked it last, or the first enemy in the order it may strike.
  A held fighter tries to break free. In a fight in a Session it plays
  only the storyguide's turns, and stops at the first turn a player
  acts for (see **Who acts** below).
- **Rolling your own dice.** With the saga's **Who rolls the dice** at
  **Entered dice allowed** (Saga Settings, Dice and Combat), Next Blow and
  Next Round ask **Roll for me** or **I'll roll it**; at **Every die
  entered** they ask for the dice with no choice. A new fight's first
  Next Blow asks once for Initiative, on a small form of its own, then
  again for the blow. I'll roll it asks for
  each d10 of the blow, or of the whole round, in turn, both sides': type
  the face it shows, 0 to 9, into the box. See
  [Who rolls the dice](help:entered-dice).
- **Restart the Fight** clears the order and the chronicle. Wounds already
  written onto sheets stay.

**A fight in a Session.** A fight whose first Next Blow (its Initiative)
comes while a Session is under way, on the host's computer, belongs to
that Session. If a Scene is playing, the fight is also that Scene's, and
takes its realm unless Edit Fight chose one, and its aura unless the fight has one of its own. Its turns then post to the Session's
[Chronicle](help:chronicle-pane): **Fight begun** with the order of blows,
a line for each blow (who struck whom, hit or miss, any wound and the
dice), and **Fight ended** with how it ended, which also goes in the
evening's account. What posts is what the players may read. A creature or
someone they don't know of is "a creature" or "someone". Only their own
fighters' Attack and Defence totals show, never a foe's figures or Might.
The fight's own chronicle still keeps every working. While the fight
posts, Next Blow asks **Who sees the blow**. **The storyguide alone
(Blind)** keeps that blow from the players; Next Round's blows always go
to the table. A fight begun outside a
Session never posts, even later in one. To start one on the Scene
playing, with its actors as combatants, use **Start a Fight** in
**Now playing** (see [Setting and ending a Scene](help:scenes-play)).

**Who acts.** In a fight in a Session, each turn is someone's to play.
This is how the table shares the fight, not a rule of the book:

- a character's turn, the Player who plays them tonight
- a shared grog's that no one plays (one with a Steward, or played by
  the whole troupe), the Player it's handed to for the fight, else its
  Steward
- a group's, its leader's while they stand, else its vanguard's
- every other turn, such as a creature's or a foe's, the Session's
  storyguide, who may also play any turn

A Player acts only while they're at the Session; otherwise the turn is
the storyguide's. **Edit Fight** hands the shared grogs over: **Shared
grogs fought by** names a Player coming tonight, for this fight only, as
a Roll request does. Next Round plays the storyguide's turns and stops
at a player's, saying whose it is. Outside a Session, Next Round plays
every turn.

**The action card.** In a fight in a Session, each turn posts a line to
the Chronicle, such as "At the ford, round 2: Aelfric to act.", for
whoever acts for that turn alone; the storyguide sees every one. While
the turn is still to be taken, its card has **Act**, which opens the
action card: the actions the fighter may take, the foes they can see
(by name only, never their figures), and their spells and devices, as
Next Blow asks. It opens Quick too, its Advanced pill remembered apart
from Next Blow's. **Act** on the card plays the turn on the host's
computer, every die rolled there (the defence too), the same from a
Remote seat or the host's own window. The blow posts, then the next
turn. Only whoever acts for the turn, or the storyguide, may take it.
The card starts on the foe Next Blow would choose; two foes the players
don't know read as "a creature" and "a creature (2)". The storyguide's
card also has **Blind**, which keeps the blow for the storyguide alone.
If the turn was taken meanwhile, from another seat or Next Blow, **Act**
says the turn has passed.

**Invisible fighters.** The signs that betray one are, clearest first:

- **Obvious**, such as a visible sword, mud or wading
- **Clear**, such as a shadow in sunlight or footprints in sand
- **Indistinct**, such as a shadow on a cloudy day or packed earth
- **Faint**, such as a shadow in moonlight or cobblestones
- **No signs**

In that order, they give the invisible fighter:

- +1, +3, +3, +6 or +9 to a melee Attack
- +3, +3, +6, +9 or +9 to Defence
- +3, +3, +6, +9 or +12 to Stealth

A foe must locate an invisible fighter before striking, shooting or
casting at it, unless the two are engaged hand to hand. Obvious signs need
no search, and No signs can be found by sound alone. An invisible fighter
nobody has found acts first in the first round, and adds +3 to its Attack
against a foe who hasn't located it.

Its weapon and its touch are magical too, so a target with Magic
Resistance keeps them out, whatever its signs. Tick **Weapon picked up
after turning invisible** for a non-magical weapon taken up once
invisible, which stays visible and gets through. Bare hands never do, so a
scuffle or grapple is still kept out. Obvious signs set the bonuses and
let foes find it without a search. They don't make its blow non-magical.

An invisible fighter can't fight in a trained group. An untrained group
rolls a botch die more for each invisible member, and nobody can defend
it (Houses of Hermes: Societates pp. 32-33; Errata p. 58; DE p. 223).

**The actions.** Next Blow offers these:

- **Attack**: Attack + stress die against Defence + stress die. A hit adds
  the Attack Advantage to Damage, and what passes Soak is read on the
  Damage Table for the defender's Size. Against a missile weapon only a
  shield's Defence counts. Against a hand-held Greek Fire siphon not even
  that counts. The fire splashes round the shield, and its Defence adds to
  the defender's Soak instead (The Sundered Eagle p. 47).
- **Attack with Exertion**: spends a Fatigue level, each member's in a
  group, for + the Combat Ability.
- **Charge**: moves and attacks for + the Combat Ability (Puissant
  counted, DE p. 105), never across difficult ground. It spends a Fatigue level: the charger's on foot, or
  mounted the horse's, which the app doesn't track. A mounted charge that
  hits a target smaller than **The horse's Size** tests its shock (Lords
  of Men pp. 123, 126-127).
  - The target rolls Dexterity + Ride + saddle if mounted, or Strength +
    Size + Combat Ability on foot, + a stress die. **The target's saddle**
    is +3 for cantled, -3 for no stirrups. Ride and the Combat Ability
    count Puissant (DE p. 105).
  - That's against the Damage Total before Soak + the horse's Size.
  - Failing, the target is unhorsed or knocked down, prone.

  Combat Options works the other mounted rules out.
- **Scuffle**: knocks out rather than kills. The wound becomes Fatigue by
  the Scuffle Effects table. With a real weapon it's at -3 to Attack and
  without the weapon's Damage. With the Bruises rule option on, a hit
  leaves a Bruise as severe as the Wound it would have been instead
  (Lords of Men pp. 131-132).
- **To bruise**: with the Bruises rule option on, an Attack, Exertion or
  Charge can be pulled to bruise. It's -3 to Attack, and a hit leaves a
  Bruise rather than a Wound. It's for a melee weapon, struck with the
  flat of the blade or the butt of the spear, so a bow or other missile
  weapon isn't offered it. A blunted weapon always bruises with no -3,
  so the tick isn't offered, and the panel names the weapon instead
  (Lords of Men p. 132). An Incapacitating or Fatal Bruise leaves the
  fighter unconscious, out of the fight. A seat's **Act** card has the
  same tick.
- **Disarm, Trip, Grab worn item, Take the weapon your opponent is
  using**: succeed with an Attack Advantage of 9, 3, 6 or 12, and deal no
  damage.
- **Grapple**: with bare hands and Brawl. Any Attack Advantage above 0
  takes hold, and becomes or adds to the Grapple Strength. The card says
  who holds whom (DE p. 398).
- **Break free**: offered to one held, who may otherwise only cast, use a
  device or wait. It's an attack on the one holding them, and its
  Advantage comes off the Grapple Strength. At 0 they're free and the
  holder takes a Light Wound. A grip lets go when either falls.
- **Split the group**: against an enemy group while another unit of your
  side presses it. An Advantage of 0 or more splits it rather than
  wounding it. It splits in half, or in thirds when three or more press it
  and a second split succeeds that round. A part of one fights alone (DE
  p. 398).
- **Locate the unseen**: offered while an invisible foe hasn't been found.
  A round spent searching rolls Perception + Awareness + stress die against its
  Dexterity + Stealth - Encumbrance + its Stealth bonus + stress die.
  Beating it locates the foe, who may then be struck, shot and targeted
  (Houses of Hermes: Societates p. 32). A typed fighter searches and hides
  with 0 besides the bonus.
- **Amid a battle**: in a battle event's fight, or one marked **Part of a
  battle** on Edit Fight, a magus must first pass a Concentration roll to
  cast (Lords of Men p. 109; DE p. 215). It's Stamina + Concentration + a
  stress die against 12, or 9 with **Standing off, not engaged** ticked.
  Concentration counts Puissant (DE p. 105). Failing it, the spell is
  lost. A Group target rarely fits a battle's mass of troops. A unit
  separated from the army is reached with one magnitude more (100
  people), and a Boundary a magnitude more covers about 300 paces.
- **Cast a spell**: a magus casts one of the spells they know, or
  spontaneous magic (its Arts and level, fatiguing or not), at their place
  in the order (DE pp. 214-215, 394, 397).
  - Formulaic: Casting Score + stress die, cast if no more than 10 short of
    the level. Falling short costs a Fatigue level.
  - Spontaneous: (score + stress die) / 2 for a Fatigue level, or score / 5.
    The spell fails if that falls short of the level asked for, unless
    Life-Linked Spontaneous Magic pays a Fatigue level more for each 5
    short.
  - A botch makes the Casting Total 0, read against the level as above for
    whether the spell goes off and its Fatigue. The line then says the
    storyguide decides what the spell does, and no Penetration or effect
    is rolled (DE pp. 213, 227), as when casting at the table. With
    Life-Linked Spontaneous Magic, a botch still pays a Fatigue level for
    each 5 short, and the spell fails (DE p. 116).
  - A botched casting also warps the caster: a Warping Point for each zero on
    the botch dice, written onto their sheet and its Diary (DE pp. 228,
    390). A magus is then asked whether to resist Wizard's Twilight when it
    is at risk, as when casting at the table (DE p. 148); on a player's
    action card the caster resists. A botched aim warps nothing (DE p. 223).
  - The caster's Fatigue Virtues and Flaws (Enfeebled, Withstand and
    Vulnerable Casting, Mythic Blood) change what a spell costs, as at the
    table.
  - A magus with a Magical Focus also has **Within my Focus** for a
    spontaneous spell, on Next Blow and on a player's action card: tick it
    when the spell is inside the Focus, and its lowest Art counts again in
    the Casting Score (DE p. 94). It's hidden for a magus without a Focus.
  - A Deficient Art halves the Casting Total after the die, Formulaic or
    Spontaneous (DE p. 125; Through the Aegis p. 78). The roll's line shows
    the × 1/2, as in "Casting Total (15 + stress die 6) × 1/2 = 10", and
    the panel gives the die the halved total needs.
  - Incompatible Arts forbid a spell, and Painful Magic brings a level of
    pain with each.
  - **Casting requisite** (a Technique, a Form, or both) adds the Arts this
    use of the spell needs. The spell is cast with the lowest Technique and
    Form among its Arts, its own requisites and these (DE p. 312).
  - Then Penetration (Casting Total - level + Penetration) against the
    target's Magic Resistance. Any damage is stress die + X against Soak,
    with the Form's Bonus, + stress die.
  - A magus who knows a Personal spell finds themself in **Against** too,
    as "(the caster)". Choosing a Personal spell aims it there, and
    choosing anything else aims back at a foe. Their own Magic Resistance
    doesn't stop it (DE p. 221; Errata p. 26). A Personal spell aimed at
    anyone else is refused, since it affects only its caster (DE p. 303).
  - What the spell does once it gets through is its **effects**: damage, a
    named wound, or Fatigue lost. **Damage** is filled in from the spell's
    own damage, and you can change it. With the house rule The storyguide
    confirms spell effects on, you confirm them before they land. See
    [Spell effects](help:spell-effects).
  - A mastered spell adds its Mastery score to the Casting Score, and takes
    that many botch dice off, to none. With the Penetration Mastery ability
    it adds to Penetration too. A target who mastered the same spell has
    their Magic Resistance doubled against it (DE pp. 225-226).
  - **Arcane Connection** multiplies Penetration by how long it lasts, +1
    for hours or days, +2 weeks or months, +3 years or decades, +4
    indefinitely. With one, **Knows the target's name** adds +1 and
    **Symbolic representation** +2 (DE pp. 219-220; Houses of Hermes:
    Societates p. 27).
  - **Indirect (aimed)**: a spell that moves or makes something mundane
    that then strikes isn't stopped by Magic Resistance, but must be aimed.
    The roll is Perception + Finesse + stress die, +6 for each **Size
    step** past a basic Individual, +1 for each Precise Casting. It's
    against the target's Defence as against a missile + stress die. A hit
    does the damage with no Attack Advantage (DE pp. 223, 226; Houses of
    Hermes: Societates pp. 30, 32).
  - The 18 spells Houses of Hermes: Societates p. 30 lists, such as Pit of
    the Gaping Earth and End of the Mighty Castle, are indirect without
    asking. So is the Invisible Sling of Vilano, one of its new spells
    (p. 38).
  - Several are only partly indirect, and the panel says how. The corpse
    spells (Awaken the Slumbering Corpse, Strings of the Unwilling
    Marionette, The Walking Corpse) get through only with a non-magical
    weapon the corpse wields. The Earth Split Asunder's fall isn't
    resisted, but its crush when it closes is. The waves capsize a boat or
    wash out a bridge rather than harm directly. The moving flames still
    burn.
  - Weaver's Trap of Webs, Footsteps of Slippery Oil, Trap of the
    Entwining Vines and Coils of the Entangling Plants hold or trap and do
    no harm themselves. A Damage typed for them is refused.
  - An invisible foe nobody has found can be reached only by an area spell
    (Group, Room, Structure, Boundary) or one cast through an Arcane
    Connection. Eye range works neither on nor by an invisible fighter
    (Houses of Hermes: Societates p. 32).
  - The panel also names the magus's school of magical combat (see
    **Schools of magical combat** above).
- **Use a device**: one effect of a device the character holds, with no
  Fatigue. Its Penetration is what it was enchanted with, 0 unless more,
  against Magic Resistance. Any damage is as for a spell (DE p. 259).
  Marked **Indirect (aimed)**, it isn't resisted but is aimed with the
  wielder's Perception + Finesse, as a spell is (DE p. 223).
- **Disengage**: a Defence Total against every attacker of the last round,
  +3 for each try after the first. A fighter unattacked since its last
  turn leaves freely.
- **Wait**: passes the turn.

A side with nobody standing loses. The fight then ends and its line says
who won. A line saying so is written in the Diary of every character who
fought, and of each side's covenant (the arms it fights under). A botch
says so in the chronicle, and the storyguide says what goes wrong.

**See also:** [How to run a fight](help:guide-fights), [Conflicts](help:conflicts)

# Spell effects
<!-- help: spell-effects -->

A spell in a fight does what its effects say once it gets through the
target's Magic Resistance, or hits when it is aimed (DE pp. 215, 223). It
does nothing if it doesn't penetrate.

- **Damage**: stress die + X against the target's Soak + its Form Bonus
  against the spell's Form + stress die. What gets through is a wound by
  the target's Size, as for any blow (DE p. 394). A spell with **No Soak**,
  such as most Perdo damage, rolls against no Soak at all (DE p. 318).
  One where **Armour doesn't count**, such as Wizard's Icy Grip or
  Parching Wind, leaves out only the armour's Protection: Stamina, the Form
  Bonus and every other bonus to Soak still count (DE pp. 323, 346). A
  fighter typed by hand keeps their whole Soak, since the app doesn't know
  their armour.
- **Wound**: a named wound, inflicted outright with no roll, such as the
  Light Wound of The Wound that Weeps (DE p. 335).
- **Fatigue**: the target loses that many Fatigue levels.
- **Healing**: either one wound of a named level is healed, or the worst
  lesser one if there is none of that level; or a bonus is added to the
  target's Recovery rolls (DE p. 331). The bonus is a Condition, Magical
  aid, that counts on a Recovery roll only when it has held for that
  roll's whole interval (DE p. 406). On the recovery clock a Sun spell
  lasts half a day, so it counts on one of an Incapacitating wound's or a
  Crisis's twice-daily rolls; a Moon spell lasts 28 days, so it counts on
  the weekly rolls it held a whole week for but never a month or a
  season; and a Ring or Year spell counts on every roll. A Sun or Moon one
  ends when its time runs out or with the season, a Year one after four. A caster
  who renews it before it ends, such as the Soothing Balm reapplied at
  each sunrise and sunset, keeps it
  up: the storyguide ticks **Kept up** with Edit in the
  [Conditions](help:section-char-conditions) section, and it then counts
  on every roll. Only the better of that bonus and any other magical aid,
  such as a Zenodochium's, counts (DE p. 406). A
  healed wound can be limited to where it came from: tick **Heals
  injury**, **Heals disease**, **Heals poison** or **Heals deprivation**
  on the effect, and only a wound from a ticked source is healed; with
  none ticked, any wound is (DE p. 332).
  Healing that isn't Momentary or Ritual only holds wounds off while it
  lasts: the storyguide keeps track of that.
- **Condition**: a named state, such as Slowed, with the changes it makes
  to the target's totals. It stays on the target's sheet, or on a typed
  fighter, and counts while it holds. A Diameter one ends by itself after
  20 rounds of the fight (DE p. 304), or when the fight is won or
  restarted; the storyguide ends the rest. On a sheet that's End in its
  [Conditions](help:section-char-conditions) section; on a typed fighter,
  untick the Condition in **Edit Combatant**. Cast again on the same
  target, a spell refreshes the Condition it left, starting it anew,
  rather than adding a second; a different spell's Condition still adds
  to it. Striking the second casting gives the first one back, if the
  Condition still holds and the first casting wasn't struck too. The
  books give no general rule on a spell cast twice; this follows spells
  that say so for themselves. A Virtue's state, such as the Ríastradh, is
  a Condition too, which its player enters and leaves with **Enter or
  Leave a State** (see [Virtues in a state](help:virtue-states)).

**Which catalog spells carry effects.** Each is read from the spell's own
text, so check one against the source and page the spell shows. They are
the spells that:

- do a set damage to their target, such as Pilum of Fire (+15) or Arc of
  Fiery Ribbons (+10 to each of the group), or damage armour doesn't stop,
  such as Wizard's Icy Grip (+20), Parching Wind (+10) or Curse of the
  Desert (+15, with a Condition reminding the storyguide that the target
  dies unless they drink within minutes; the storyguide ends it once they
  drink). Parching Wind and Curse of the Desert harm a person or an animal
  only when cast with a Corpus or Animal requisite (DE p. 323): the
  storyguide checks it;
- name a wound, such as The Wound that Weeps or The Wound that Wails;
- take Fatigue levels, such as Invocation of Weariness;
- heal one wound or add to Recovery rolls, such as The Chirurgeon's Healing
  Touch (a Light Wound from injury or deprivation, never poison or
  disease), Gentle Touch of the Purified Body (a Light Wound from poison or
  disease only), Purification of the Festering Wounds (+9, Moon) or the
  Soothing Balm of Telesphorus (+15, Sun, for wounds as well as disease:
  Dies Irae p. 95 and its errata);
- leave a lasting change to Soak, Size, Initiative, Attack, Defense, a
  Casting Total, a Lab Total, Certamen or botch dice, such as Gift of the
  Bear's Fortitude (Soak +3), Blessing of Mercury (+3 to Casting and Lab
  Totals), Curse of the Unruly Tongue (−6 to cast) or Hornet
  Fire (−3 to Initiative, Attack, Defense, casting and Certamen, and two
  more botch dice). A Condition is named after its spell, the longest
  names shortened.

Curse of the Unruly Tongue, Befuddled Speaker and Face of Molded Clay only
hinder a spoken spell, so their Condition counts on a Casting Total with
words and not on one cast with none. The first two also add a botch die to
a spoken casting. Shape of the Siren hinders every Casting Total.

Others are left for the storyguide to judge: damage that varies, comes each
round or only after a roll of the target's own (Tower of Whirling Water,
Grip of the Choking Hand, Curse of the Leprous Flesh); a wind or chill that
lingers over an area (Talons of the Winds, Conjuration of the Indubitable
Cold); a trap that waits for its victim (Trap for the Thief in the Night);
an aimed blast the app doesn't roll to hit (The Fall); healing of every
wound at once; harm
that only heals like a wound, such as blindness; and changes to rolls the
app doesn't total, such as Communication or Stealth.

**The troupe's own spells.** A catalog spell's effects come with it. The
saga's own spells and a magus's own spells have an **Effects** list
instead: on the spell's form on [Spells](help:tab-content-spells), and on
the Edit form of a magus's [Known Spells](help:section-known-spells).
**Add** opens one effect's form: choose its **Kind**, and only that kind's
fields show. A Condition's **Changes** is a list of its own, each a total
and how much it adds or takes off. An effect the catalog would refuse,
such as Fatigue of no levels or a Condition with no name, can't be saved,
and the form says why.

A spell's effects land on a character's own sheet, or on a typed fighter
in the fight. A spell cast outside a fight, with
[Cast a Spell](help:cast-spell), does the same to a character's sheet.

**The storyguide confirms spell effects.** This house rule of the app's
own is on by default. When a spell gets through, Next Blow shows what it
would do, each effect ticked. Untick any you don't want and click
**Confirm**, and the ticked ones land. If they leave one side with nobody
standing, the fight ends there. Cancel, and none land: at a Session they
wait on the blow (below), and elsewhere they're gone. With the rule
off in [Saga Settings](help:saga-settings), they land at once and the
blow's line says what they did.

**From an action card.** A player who casts from their turn's action card
has the Damage filled in from the spell, as Next Blow does. Its effects
wait on the blow in the Chronicle: the storyguide clicks **Confirm** on the
blow's card and chooses, as above. So does a blow whose effects the
storyguide cancelled at a Session. Untick them all and the Chronicle says
no effects land, and Confirm comes off the card. Confirm also comes off
once the Session ends, the fight is restarted or deleted, or the target
has left it: those effects never land.

**In the Chronicle.** At a Session, the blow is written in the Chronicle,
and what the storyguide confirmed follows it. The storyguide can **Strike**
a spell's blow, with a reason, from its card. The wounds, Fatigue,
healing and Conditions its effects caused are then taken back, and effects not yet confirmed can't
be. The effects' own line then reads as struck too. A fight the blow
ended stays over, with its Diary lines: **Restart** it to fight again. A
blow without spell effects can't be struck.

**A blow on one who cannot be harmed by mundane means.** Some creatures
fight with a line whose Defense the book prints as n/a, such as the Air
Elemental's Jupiter's Touch or Baal-Peor's Noxious Vomit (DE pp.
455-456, 466, 479); the fighter shows **Dfn n/a**. Our interpretation of
the text: it cannot be harmed by mundane means (DE pp. 454-455, 466), so
it makes no Defence roll. The Attack lands unless it botches, and its
whole Attack Total is the Advantage. The harm it would deal, a Bruise
for a pulled blow or a Scuffle with the Bruises option on, and a group's
hits spread over its members as any blow's, waits for the storyguide as
**Harm by Mundane Means**, each line unticked, whether or not
the storyguide confirms spell effects. Tick it and click **Confirm** if
this blow can harm the creature, or leave it unticked and none lands. At
a Session it waits on the blow's card in the Chronicle, like a spell's
effects; outside one, **Next Round** stops before the blow, to be played
with **Next Blow**. Such a fighter can't be grappled, split, disarmed or
tripped, nor have a worn item or its weapon taken, and a spell aimed at
it makes no Defence roll either.

**An Aegis of the Hearth from a seat.** A player's Aegis, cast with
[Cast a Ritual](help:cast-ritual), waits on its roll the same way. Its
**Confirm** shows the covenant, level and Penetration with **Raise the
Aegis** ticked: leave it ticked to raise it on the covenant, or untick it
and nothing changes. A Strike puts back the Aegis it replaced, unless
another has been raised on the covenant since.

**See also:** [Fights](help:fights), [Saga Settings](help:saga-settings), [How to cast a spell at the table](help:guide-cast-at-table)

# A siege
<!-- help: sieges -->

A siege's castle has a Garrison (combat groups), Defenses and Supplies,
each with an interval. Its events come at the shortest of the three: a
day, a week, a month or a season (Lords of Men pp. 111-112).

Each of the castle's four walls has damage levels equal to its Defense
Bonus x 3, or x 4 for a castle of Size +9 or more (p. 112). That measure
is fixed when the siege's first event is played. A mine that lowers the
Defenses lowers the Defense Bonus at every wall (p. 114), not the walls'
damage levels. So a wall's gauge always reads against the whole it had
when the siege began. A wall at 0 stays at 0 and no longer gives its
Defense Bonus.

**Next Siege Event** plays one event, then moves the siege on by the
castle's interval:

- **Undermine a wall**, if the besiegers have miners. Their sapper's
  Intelligence + Profession: Sapper + stress die is against the castle's
  counter-miner + the Defense Bonus + stress die. The Defense Bonus counts
  a step higher behind a moat. A success takes the Defenses a step down,
  two on a botched defence. A botched attack loses a unit of miners.
- **Bombard a wall**, with mangonels or trebuchets. The engines attack in
  groups of up to five. Each group rolls Intelligence + Siege Weapon + the
  engine's Attack + stress die. That's against the castle's engineer
  (Intelligence + Profession: Siege Engineer) + the Defense Bonus + stress
  die. A hit costs the wall a damage level for each engine in the group.
- **Escalade**: a probe of the walls, one battlefield event as in
  [Battles](help:section-nb-battles). Choose who leads it, the side they
  fight for, the Maneuver, Enemy and Size, and whether they give up the
  initiative. The line shows the Event Total against Ease Factor 9. Only
  the troops at that wall count for Weight of Numbers, and there is no
  ground (pp. 105, 114-115). The line says when no one holds the wall
  (an undefended escalade, p. 113), and while an outwork stands it names
  the outwork and counts no numbers. Play it out, then say who won. Each
  besiegers' win takes the Garrison a step down, and a win at a Shoddy
  wall breaches the castle (p. 115). A wall battered to 0 isn't by itself
  a breach (p. 114). To take the castle in one battle instead, see **An
  escalade as one battle** under [More on a siege](help:siege-more): only
  then do the garrison's Weight of Numbers and the Defense Bonus
  stand in for numbers and ground.
- **The garrison sallies out**: a battlefield event at Battle Ease Factor
  9, against the miners, a group of engines or a group of soldiers. Choose
  who leads it, as for an escalade; the line shows its Event Total, with
  neither ground nor numbers (p. 115). A garrison's win removes them.
- **The magi seal a breach**: the ritual Seal the Breach (CrTe 20, Lords
  of Men p. 116, its level from the errata) knits a wall back together. It
  restores up to five damage levels, never more than the wall had when the
  siege began.
- **Keep the stockade**: nothing but time passes.

For a garrison or besiegers with none of the saga's characters among
them, choose **(no player character)** to lead an escalade or a sally.
The Event Total is a player character's (p. 105), so the line shows
none: the storyguide decides who won (p. 104), and the siege's record
says no player character led it.

A castle with besiegers at three walls or more is in stockade. Each time
its Supplies interval passes it makes a supplies roll: the Siege
Conditions Bonus + stress die against 3 + the Garrison's Weight of Numbers
+ the years under siege (p. 112).

- A failure drops the Supplies a step. A failure at Shoddy means the
  castle surrenders.
- A botch means disease breaks out. It rolls 1 + the full seasons
  besieged in botch dice.
- The next roll comes one interval after the last, at the Supplies as they
  then stand. A failed roll at Standard brings the next a week later, not
  rolls for the weeks already past.
- An interval that ends with no stockade passes with no roll to make up
  later.

When a siege ends, by a surrender, a breach or Ended set by editing it, a
line saying how is written in the Diaries of the records it's linked to.
Those are the covenant it concerns, the castle as a lord, town or place of
the Region, and the besieging lord.

Edit a siege to change anything the story changes, such as a relief
force, a spell that repairs a wall, the experts' totals, or how it ended.
Living under siege costs Living Conditions (see **Life inside** under
[More on a siege](help:siege-more)).

**At the table.** While a Session is under way, the host rolls the dice and the roll goes to the [Chronicle](help:chronicle), seen as **Who sees the roll** says. Next Siege Event posts the event's dice and the supplies rolls it brings. Its Dice choice is still offered then: dice you type go to the Chronicle marked "(entered by" and who typed them (see [Who rolls the dice](help:entered-dice)). See [Table rolls](help:table-rolls).

The siege's page shows the seasons it has run as medallions, drawn in the
set the saga chooses (the saga's settings, Medallion style). The sets are
stained glass, an illuminated letter's adornment, a wax seal, Limoges
enamel, a Book of Hours roundel, or pen and wash. Its gauges are bound in
cord and read off the book's own steps: the Garrison's 10, 20 and 40
groups, the four qualities of Defenses and Supplies, and each wall's
damage levels.

**See also:** [How to run a siege](help:guide-sieges), [Conflicts](help:conflicts)

# Siege Actions
<!-- help: siege-actions -->

**Siege Actions**, a button on a siege, for what happens besides its events
(Lords of Men pp. 112-116):

- **Change Deployments** (p. 113): the units at each wall. A wall the besiegers hold and the garrison leaves
  empty is named, since they may escalade it unopposed.
- **A Supplies Story or Spell**:
  - A blockade drops the Supplies a step, and a relief raises them
    (p. 112).
  - Conjuration of Bread adds +7 to the next season's supplies rolls.
  - Raise the Siege has the commander roll Intelligence + Leadership + a
    simple die against 12 to resist it. The spell (ReMe 30, Duration Sun)
    only makes them take a pessimistic view until sunset, so failing
    doesn't end the siege. If the commander gives it up, set the siege's
    Ended on Edit (p. 116).
  - Seal the Breach is a Next Siege Event.
- **Run the Stockade**: the castle's intervals waited, as many as asked,
  each with the supplies rolls it brings, until the siege ends. These are
  p. 112's batch rolls. A failed roll reminds you that those inside make
  deprivation checks (ArM5 p. 180).
- **The Castle Taken** (p. 116): it's the besieger's now, with its
  governor and its fate, written in the Diaries.

A sally against the soldiers takes as many groups as you say (p. 115).

**At the table.** While a Session is under way, the host rolls the dice and the roll goes to the [Chronicle](help:chronicle), seen as **Who sees the roll** says. Run the Stockade posts the dice of the supplies rolls it makes; their totals
are in the siege's chronicle. See [Table rolls](help:table-rolls).

The app rolls the dice. While the saga allows entered dice, **Dice**
offers I'll roll it on A Supplies Story or Spell and Run the Stockade, at a
Session too, which asks for each die in turn (see [Who rolls the
dice](help:entered-dice)). The siege's chronicle marks the rolls as
entered.

## Discipline, Morale and rallying
<!-- help: group-morale -->

With **Morale and Discipline for combat groups** on, on Lords of Men's
sheet in Saga Content (on while the book is in play), a fight's groups have a spirit as well as wounds (Lords of Men
pp. 134-135). **Discipline or Morale**, a button on a fight, rolls the
group leader's Presence + Leadership + a stress die. It adds the lowest
Loyal (Discipline) or Brave (Morale) when every member has a positive one.
The roll is against the cause's Ease Factor:

- **Discipline**, when the group is tempted to break formation: difficult
  ground 3, running 6, the enemy disengaging 6, changing between melee and
  missiles 6, the enemy routing 9, disengaging 9.
- **Morale**, when bad things happen: missiles with none to answer 6, a
  charge by an equal force 6, by a superior one 9, an ambush 9, every
  member at -3 or worse 9, its leader or vanguard down 9.

A group with no leader standing fails.

Failing either disorders the group.

- A trained group disordered fights as an untrained one, with no group
  bonus.
- Failing a second Discipline check, it fights as a disordered untrained
  group, only half its attacks hitting (rounded up). An untrained group
  disordered does so at once.
- Only a failed Morale check routs a disordered group. A routed group
  won't attack, and tries to disengage and flee.

The fight's chronicle names the Morale check a blow brings on, when its
leader or vanguard is down or every member is at -3 or worse.

**Rally a Group** rolls the leader's Presence + Leadership + a stress die
against the group's situation: not engaged 3, under missile fire 6, in
melee 9, routed and hotly pursued 12. It's +1 with casualties, or +3 at
half or more. A routed group becomes disordered, and a disordered one
steady.

**At the table.** While a Session is under way, the host rolls the dice and the roll goes to the [Chronicle](help:chronicle), seen as **Who sees the roll** says. The roll still goes in the fight's chronicle. A fight begun outside the Session, whose blows don't post, rolls them as before. See [Table rolls](help:table-rolls).

The app rolls the die. While the saga allows entered dice, **Dice** offers
I'll roll it on both, at a Session too, which asks for the stress die in a
box (see [Who rolls the dice](help:entered-dice)).

A battle's army disordered or routed, by a failed rally at an event's
beginning, carries that into the fight the event is played as. Each of its
groups starts disordered or routed (Lords of Men p. 106).

## More on a siege
<!-- help: siege-more -->

**From a lord's castle.** A new siege can start **From a lord's castle**,
one on a lord's Castles list, where its Kind, Garrison groups, Supplies
quality and moat are set. It fills in the castle's name, Garrison,
Supplies and moat, and its Defenses by its kind (Lords of Men p. 111):

- a free choice: Standard
- a minor castle: Superior
- a great castle: Excellent

**Experts as characters.** Each expert may be a character, whether the
besiegers' sapper and engine master or the castle's counter-miner and
engineer. The
sheet's Intelligence + Profession: Sapper, Siege Weapon or Profession:
Siege Engineer is used in place of the total typed, the Ability counting
Puissant (DE p. 105). Profession: Sapper
can't be used untrained. A character with Profession: Miner may run a mine
with three botch dice (p. 114).

**The garrison's engines.** Type the garrison's mangonels and trebuchets,
and its engine master's Intelligence + Siege Weapon, on Edit Siege. The
event **The garrison's engines fire back** fires each group once at the
besiegers' engine it picks. Each group chooses its own, as the book
targets engines one by one (p. 116). The roll adds the engine's Attack and
a stress die, against 6, and each hit destroys the engine it strikes. The
book gives the counter-battery no Ease Factor, so 6, an engine's own
Defense (p. 113), is the app's. Ballistae don't destroy engines, so they
take no part.

**Several walls.** Bombarding, each group of up to five engines is set at
its own wall. Each makes its attack against the castle's defence there
(p. 114).

**Outworks.** Up to three outworks on Edit Siege, each with its Defense
Quality. That's Superior, a minor castle's, unless you say. While one
stands, mines, engines and escalades strike it before the castle. An
escalade won there, or its walls battered to nothing, takes it (p. 114,
optional). Its damage levels use the castle's Size.

**An escalade as one battle.** Tick **Take the castle in one battle** on
an escalade. It's a battle on Conflicts between the troops at that wall.
The garrison's side takes its Garrison row's Weight of Numbers and the
Defense Bonus there in place of the usual ones. Both count against the
besiegers, so they're subtracted from their Event Totals (pp. 114-115).

- The besiegers can't strike the baggage.
- Their wins step the Garrison down and breach a Shoddy wall, as an
  ordinary escalade's do. After a breach, Siege Actions offers only The
  Castle Taken.

**Life inside.** Tick who is inside the castle. Everyone of a besieged
covenant is ticked by default. A castle sends its children, sick and
elderly away, so untick them. Each takes -2 Living Conditions for a year
in which at least a season, 91 days, of the siege falls. That's counted
from its start and the days it has run (p. 112).

**Raise the Veronese Flag** (Siege Actions, CrIm 30) shows illusory
men-at-arms on every wall until sunset, so no wall looks undefended
(p. 116).

## Who rolls the dice
<!-- help: entered-dice -->

The saga's **Who rolls the dice** (Saga Settings, Dice and Combat) has
three settings, which only the host changes:

- **The app rolls**: every die is the app's, and nothing asks.
- **Entered dice allowed**: you can roll a roll's dice on the table and
  type them in, roll by roll, under **Dice**.
- **Every die entered**: every roll asks for its dice, with no Dice
  choice. A **Free roll**, the sheet's **Roll** and a typed `/roll` ask
  for the d10 too, and a `/roll` of other dice (`/roll 3d6`) asks for
  each die's face as you read it, 1 to its sides; the line is marked
  with who entered them. Wherever this help says "with Entered dice
  allowed on", Every die entered asks for the dice straight away.

At a Remote seat you roll and type your dice as at the host, and the
host writes the roll (see **At a Remote seat** below). Answering a
[Roll request](help:roll-requests) asks too: Roll for me or I'll roll
it, or the die straight away under Every die entered. A seeded roll
keeps its seed under any setting. A few rolls keep their own way under every setting for now: a
Battle Event's Morale, and the rally that begins the next event, for a
commander with no sheet are typed as totals. A Tribunal debate's dice
are each side's own roll, rolled or entered like any other. The
storyguide's die against [Invoke a Saint](help:devotion) or
[Invoke Baraka](help:baraka) is rolled in secret (RoP: The Divine
p. 87): only the storyguide is asked to type it, and a player entering
their dice types only their own.

Changing the setting while a Session is under way puts a line in the
Chronicle ("Who rolls the dice: Every die entered"). A Free roll or
`/roll` whose die was typed in says so on its line ("(entered by
Ana)").

These take entered dice:

- a fight's **Next Blow** and **Next Round**, every die of the blow or
  round, both sides'
- a siege's **Next Siege Event**, the event's dice and any supplies rolls
  it brings
- an agent's **Impress**, **Set a Task** and **Resolve the Task**
- **Cast** a spell (Known Spells) and **Cast a Ritual**
- a hedge wizard's **Cast a Power**; a galdraman's **Conjure a Spirit**,
  **Bargain with a Lord** and **Bind an Item**; **Certamen**, every die of
  the duel; and **Roll** on **Craft by Magic**, **Cast in a Lacuna** and
  **Ars Goetia**
- **Command the Beast**, **Open a Tunnel**, **Sell Finished Goods**, the
  **Disguise Roll**, **Turbulence** and a town's **Court Roll**
- a tomb's **Overcome It**, on a trap or a talisman or ward: each look
  for it and each character's roll, named for the one rolling
- a ship's **Stress Check** and **Ship Combat**, both captains' dice
- **The Hunt**, every die of the day, and **Area Lore**, on a manor or on
  the road
- a battle's **Raise Allies** and **Roll Deployment**; a **Battle
  Event**'s Morale, and the rally that begins the next event, the losing
  commander's or a player character's taking command, from their
  sheets; a fight's
  **Morale and Discipline** and **Rally**; a siege's **Supplies Story or
  Spell**, **Run the Stockade** and **Raise the Siege**
- a tournament's **Melee Event**; **House Acclaim** and the **Reputation
  Roll**
- the sheet's **Roll** on a Personality Trait, a familiar's too; **Take
  Harm** and **Recovery Roll**, each die named for whose roll it is
- a **Free roll** and the sheet's **Roll** on a Characteristic; a typed
  `/roll` only under Every die entered (a typed line has no Dice choice)
- **Ars Fabulosa**, **A Faerie Bargain** and **An Offer to Faerie**;
  **Spirits and Names**, **Divination**, **Astrology**, **Dream Working**
  and **Hubris**; the Byzantine **Hermetic Letter**, **Invoke a Broken
  Oath**, **Make Greek Fire** and **Venerate an Icon**; and the mystic
  paths' **Monistic Revelation**, **Invoke God's Aid** and **Font of
  Knowledge**
- rolls made away from the scene, which never go to the Chronicle: **Make
  a Ligature**, **Apothecary's Store**, a boom or a party in **Invest Time
  or Money**, **Test the Great Elixir**, **An Artist's Career**, **A
  Scholar's Career**, a rolled **Gauntlet**, **Draft the Charter** and
  **Seek a Loophole**; a tower's **Stress Check** and **Conjure Levels**,
  **Breed a Pair**, **Warning Bell**, **Lower an Aegis** and **Death
  Roll**; the **Winter Roll**, a fair's **Roll Income**, **Build a Ship**
  and **Search the Great Library**; Warping gained in **Edit Aging &
  Warping** and a powerful effect added among **Constant Effects**, shown
  only while the Warping they gain sets off a roll; and a Mystagogue's
  **Experiment on a Script**, its chart and validity dice

**Advance Season** asks once for the whole season instead: "Enter any
dice this season?", then a table of the season's rolls, each Roll for me
or I'll roll it. Under Every die entered it skips the question and every
row is I'll roll it, with **Let the app roll the rest this time** to hand
the season's dice still to come to the app, those dice marked "(rolled
by the app)" (see
[The season's dice](help:advance-season-dice)). A new character's
**Roll pre-play aging** and **Use the Grogs Aging Chart** ask Roll for
me or I'll roll it, and I'll roll it opens the same kind of table, a row
for each year's aging roll or each decade's apparent age (see
[Pre-play aging's dice](help:creation-worksheet-aging-dice)).

**Typing a roll.** I'll roll it asks for each die the roll needs, in a
window named for whose roll it is ("Bero's Defence"). Type the face your
d10 shows, 0 to 9, into the box: a face outside that is refused. The
boxes grow as you type, as the rules ask for more dice (DE p. 7):

- On a stress die, a **1** adds a box for the next die ("a 1: roll again
  and double"), and another 1 there adds one more.
- A **first 0** adds a box for each of the roll's botch dice ("a 0: botch
  die 1 of 2"). With no botch dice, the 0 is simply 0 and needs no more.
- Any other face ends the die.

A roll with more dice (a mine and the castle's defence, say) asks for each
in turn, and a very long run of 1s carries on in the next window. The app
works out the doublings and the botches from the faces; you never type a
total. A fight asks die by die instead, as its blows reveal what they
need. A roll that turns out to need no die (a power cast with none, a
lord who agrees in play) is simply made: nothing to type, nothing marked.

**Nothing changes until the last die is in.** The roll is first played on
a copy of the saga to learn which dice it needs, then played once for
real with your faces. Cancelling part way leaves the saga, the Chronicle
and every Diary as they were. If the saga changed while you typed, so
that the roll now takes fewer dice than you gave, nothing is rolled: make
the roll again.

**The mark.** Every line with a die you typed ends "(entered by" and your
name, or "the storyguide": the dice line under the result, the roll's line
in the Chronicle, and the Diary. On a cast's standard roll card the mark
sits under the die you typed.

**At a Session.** I'll roll it is offered while a Session is Under way too:
the roll goes to the Chronicle with your faces, marked. A **Blind** roll's
dice are the storyguide's alone to type, so a player is told to choose
Roll for me or ask the storyguide. A roll with another side's dice (a
Certamen rival, the other disputant, both captains) is made, either way,
only by someone who may roll for every side.

**At a Remote seat.** A player at their own computer gets the same
choice and the same boxes for their own rolls: a Free roll, the sheet's
Roll, a typed `/roll`, a Roll request's answer and the rolls of the
forms above. The seat sends only the faces you typed; the host checks
each one (0 to 9 for a d10, 1 to its sides for other dice) and that it
was asking that seat for that roll, then writes the roll with "(entered
by" and your name. Nothing new is saved at the seat. A Blind roll's
dice stay the storyguide's: a player's answer to a Blind Roll request is
rolled by the app at the host. A fight's Next Blow and Next Round, and
Advance Season, are still rolled by the app when made from a seat. A
seat on an older Armarius is told to update before it can join.

**See also:** [How to roll your own dice](help:guide-own-dice)
