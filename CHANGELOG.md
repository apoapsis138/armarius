# Changelog

What changed in Armarius (called Ars Magica Manager before 2.52.0), by
feature. Each feature has a plain name, such as Help, and a name of its
own that stays, such as Glossa; each finished round of work
on it is an edition of that feature, numbered as a book's editions are
(Peregrinatio I, II, III...), and work not yet finished is its next
edition, in progress. The Chronicle lists every version, newest first,
under the name of its major version, and the end of the page says where
the names and numbers come from.

The names come from the books and crafts of a medieval scriptorium and a
Hermetic covenant: a *pagina* is a page; the *computus* was the
reckoning of dates; a Book of Hours follows the labours of the seasons;
a *florilegium* gathers extracts from many books; the Gauntlet makes an
apprentice a magus; a *scriptorium* is where books are written; a
*glossa* is a note in the margin; *fundamenta* are foundations;
*sodales* are fellow magi of the Order, as the troupe's players are to
the storyguide; an *illuminatio* is the painted and gilded copy of a
manuscript; the *orbis* is the world; a *concilium* is a council;
*insignia* are marks of honour; a *peregrinatio* is a journey into
other lands; a *mappa mundi* is a medieval map of the world; a
*renovatio* is a renewal; and a
livery is the colours and badge a great household's people wore. Each major version has a name of its own: an *incipit* is
the opening words of a manuscript, a *folio* a sheet folded into leaves,
a *codex* the bound book, and a *nomen novum* a new name.

Versions are `MAJOR.MINOR.PATCH`: MAJOR marks a finished phase of the
plan (1.0.0: Phase 1, the core tracker; 2.0.0: Phase 4, creation by the
book; 3.0.0: Phase 5, the Saga World), a new or changed feature bumps MINOR, and a bug fix or
behind-the-scenes improvement bumps PATCH. The version is shown on the
desktop app's title page and on Help's About page; it is recorded in every saga file that
version saves, and tagged in git (`v0.2.0`, ...). Changes made since the
last release wait until the next release gives them a version and
lists them here; the version goes up once per release, by the largest
change in it.

## Features

| Feature | Plain name | What it is |
| --- | --- | --- |
| Pagina | Sheets | The sheets for characters, covenants, laboratories and familiars |
| Computus | Rules engine | The rules engine: scores, totals and the book's arithmetic |
| Book of Hours | Seasons | Seasons planned and played out: study, lab work, books and gifts |
| Florilegium | Catalogs | The catalogs and what a saga offers from them |
| Gauntlet | Creation | Creating covenants, laboratories and characters by the book |
| Scriptorum | Terminal version, removed | The terminal version: its keys, colours and readability. Removed, with browser and SSH hosting; the desktop is the one version |
| Glossa | Help | Help, its guides and this page |
| Fundamenta | Your data and upkeep | Your data, packaging, and the app's upkeep and checks |
| Sodales | Playing together | Sharing a saga with the troupe |
| Illuminatio | Desktop version | The desktop version, drawn rather than printed |
| Orbis | The saga's world | The saga's world: its region, people, places, threats and what lies ahead |
| Concilium | Tribunals | Tribunals, their customs and their meetings |
| Insignia | Heraldry and artwork | Heraldry and the app's artwork |
| Peregrinatio | Sourcebook packs | The Tribunal packs: each Tribunal book, ready to import |
| Extra Ordinem | Hedge Magic | The non-Hermetic traditions: their Arts, chapters and rules |
| Mappa Mundi | Atlas | The Atlas: the saga's maps and the records pinned on them |
| Vestes Domuum | House looks | The desktop drawn in a House's own look: its family's form, colours, paper and mark |
| Castellum | Self-hosting | Hosting a saga on a server or NAS, such as a Linux computer or a rented server, with no window |
| Renovatio | App updates | App updates: finding, checking and installing a newer Release |
| Folia | Printing and exports | Sheets and handouts printed from the saga for the troupe |

## Editions

| Edition | Title | Finished in | What it brought |
| --- | --- | --- | --- |
| Pagina I | The core tracker | 1.0.0 | Characters, covenants, laboratories and familiars kept in full, with enchanted devices |
| Computus I | The rules engine | 1.2.0 | Scores from experience, casting and lab totals, and the Virtues and Flaws that change them |
| Book of Hours I | The seasons | 1.8.0 | Seasons planned and played out: study, teaching, lab work, books, aging and apprentices |
| Book of Hours II | The library | 2.39.0 | Codices, palimpsests, commentaries, correspondence, casting tablets and library research |
| Book of Hours III | Gifts | 2.60.0 | Give vis, books, devices, gear and silver from one record to another |
| Book of Hours IV | The Labours of the Months | 2.122.0 | Seasons planned a year ahead and laid out on a calendar: paired plans, repeating work, defaults for empty seasons, and previews that count the seasons before them |
| Florilegium I | Checked against the books | 0.10.0 | The reference catalogs, checked entry by entry against the books |
| Florilegium II | The Definitive Edition | 2.30.0 | The spell catalog rebuilt from the Definitive Edition, and every picker showing its entry's rules |
| Florilegium III | Saga Content | 2.41.0 | What a saga offers, gathered in one place, with sources and catalogs it can switch off |
| Florilegium IV | Renamed choices | 2.100.0 | Edit changes what a Virtue, Flaw, Boon or Hook names, without taking it again |
| Gauntlet I | Creation by the book | 2.4.0 | Phase 4: creating covenants, laboratories and characters by the book, step by step |
| Gauntlet II | Exemplar | 2.6.0 | Character templates that fill in a whole sheet |
| Gauntlet III | The covenant worksheet | 2.34.0 | A covenant built from its Baseline, Resources and Build Points, with its checks |
| Scriptorum I | Highlights | 0.4.0 | Highlights in the theme's own colours |
| Scriptorum II | Verbum | 2.5.0 | The keyboard rework: one key per verb |
| Scriptorum III | Readability | 2.9.0 | The readability pass: fields, headings, warnings and columns |
| Glossa I | Help for what has focus | 2.8.0 | Help for whatever has focus |
| Glossa II | Summa | 2.13.0 | How-to guides in Help, and this page |
| Glossa III | Help for each version | 2.62.0 | Help written for the terminal or the desktop, whichever you use |
| Glossa IV | Each pack's assumptions | 2.102.0 | A page for each Tribunal pack saying what it assumed where its book is silent |
| Fundamenta I | Foundations | 2.11.0 | Your data in its own folder, safe saves, packaging and automatic checks |
| Fundamenta II | Your own folder | 2.43.0 | Choose where your sagas, backups, exports and settings are kept |
| Sodales I | The troupe | 2.18.0 | The saga hosted for players' browsers and SSH, with sign-in and safe saves |
| Sodales II | Salvus Conductus | 4.0.0 | Remote seats: players and troupe storyguides join from their own Armarius over the internet, reviewed end to end |
| Sodales III | Ad Mensam | 5.0.0 | The virtual tabletop: the troupe plays at one table online, rolling virtual dice |
| Illuminatio I | The desktop | 2.51.0 | The desktop version, with a page for every record and everything editable |
| Illuminatio II | The title page | 2.61.0 | The title page, the window's own title bar, chapters, gifts and printing to PDF |
| Illuminatio III | Gilt | 2.92.0 | Gilt initials, ruled ledgers, manuscript drop-downs and sounds |
| Illuminatio IV | Keys | 2.96.0 | The terminal's keys on the desktop |
| Orbis I | Lines and sketches | 2.65.0 | Characters and covenants kept as a line or a sketch, with attitudes and favours |
| Orbis II | The Region | 2.73.0 | The Region and its neighbours: lords, towns, churches, universities and factions |
| Orbis III | The world turns | 2.78.0 | Threats, places and regiones, triggers, Ahead, and the world turning each winter |
| Orbis IV | Ruins | 2.93.0 | Ruined covenants, and new covenants founded on them |
| Concilium I | Tribunals | 2.70.0 | Tribunals as records of their own, with each region's customs |
| Concilium II | Hold Tribunal | 2.83.0 | Tribunal meetings held step by step: debate, the vote, rulings and the Acta |
| Concilium III | Sigillum | 5.0.0 | Tribunals reworked: a Hall for each Tribunal, open sigils, and open or secret votes |
| Insignia I | Arms | 2.86.0 | Coats of arms for covenants, lords, towns and factions, and proxy sigils |
| Insignia II | New heraldry | 2.95.0 | New charges, furs and divisions, a proper lion, and clean artwork |
| Peregrinatio I | Guardians of the Forests | 2.88.0 | Content packs, and the Rhine Tribunal as the first, every magus statted |
| Peregrinatio II | The Lion and the Lily | 2.94.0 | The Normandy Tribunal pack |
| Peregrinatio III | Faith & Flame | 2.95.0 | The Provence Tribunal pack |
| Peregrinatio IV | The Sundered Eagle | 2.99.0 | The Bestiary in the packs, and the Theban Tribunal pack |
| Peregrinatio V | Against the Dark | 2.102.0 | The Transylvanian Tribunal pack, with its oppida and five legal covenants |
| Peregrinatio VI | The Contested Isle | 2.105.0 | The Hibernian Tribunal pack |
| Peregrinatio VII | Blood and Sand | 2.127.0 | The Levant Tribunal pack, with its web companion Secrets in Sand |
| Peregrinatio VIII | The Cradle and the Crescent | 3.0.0 | The first region pack, outside any Tribunal |
| Peregrinatio IX | Sanctuary of Ice | 3.41.0 | The Greater Alps Tribunal pack |
| Peregrinatio X | Heirs to Merlin | 3.41.0 | The Stonehenge Tribunal pack |
| Peregrinatio XI | The Dragon and the Bear | 3.41.0 | The Novgorod Tribunal pack |
| Peregrinatio XII | Through the Aegis | 3.59.0 | Developed covenants, laid over the Tribunal packs a saga holds |
| Peregrinatio XIII | Magi of Hermes | 3.59.0 | Its magi at every age, to join a Tribunal if it is loaded |
| Peregrinatio XIV | Legends of Hermes | 3.59.0 | Its magi and their lost legacies |
| Peregrinatio XV | Lands of the Nile | 3.60.0 | Egypt, Nubia and Ethiopia as a region pack, with its tombs |
| Peregrinatio XVI | Between Sand and Sea | 3.60.0 | Mythic Africa as a region pack |
| Peregrinatio XVII | Land of Fire and Ice | 3.61.0 | Iceland as a region pack, with The Icelandic Wars |
| Peregrinatio XVIII | Antagonists | 3.61.0 | Ten recurring opponents for any saga, and templates from them |
| Extra Ordinem I | Hedge traditions | 5.3.0 | The non-Hermetic traditions, with their Arts, chapters and rules, joined and left by the book |
| Vestes Domuum I | The Houses' colours | 5.0.0 | The desktop drawn in a House's own look: its family's form, colours, paper and mark |
| Castellum I | Vigilo Confido | 4.13.0 | A saga hosted day and night on your own NAS or server: the admin word, nightly backups and a container image |

## Major versions

| Major | Name | What it marked |
| --- | --- | --- |
| 0 | Incipit | the first sheets, catalogs and checks |
| 1 | Folio | Phase 1 finished: the core tracker, the rules and the seasons |
| 2 | Codex | Phase 4, creation by the book, and the app that became Armarius |
| 3 | Nomen Novum | Phase 5, the Saga World, and the desktop at parity with the terminal |
| 4 | Sodalis | Remote seats: players and troupe storyguides join from their own Armarius, over the internet |
| 5 | Tribunal | The virtual tabletop introduced and Tribunals reworked: virtual dice, new Tribunal halls, sigils and votes, and many fixes and small improvements |

## Milestones

| Milestone | Version | What it marked |
| --- | --- | --- |
| Armarius | 2.52.0 | the app's new name |

<!-- towncrier release notes start -->

## 5.4.0 — 2026-12-21

### Pagina

- **Edit Aging & Warping now corrects Aging Points and the Longevity Ritual.** Before, neither could be changed by hand, nor could apparent age. Each Characteristic now has its own box, and Decrepitude moves with the points (DE p. 392). Thanks to kilgs for reporting it.
- **Refinements and the Anima inner heartbeast.** A Bjornaer with an inner heartbeast can record Refinements (Size, Characteristics, Qualities, Virtues, Powers) in the new **Refinements** section, updating the inner figures and Refinement Initiation Ease Factors (HoH:MC pp. 32–33). An Anima magus can choose Stone, Fire, Air, Water or a homebrew element with its affecting Form (HoH:MC p. 32; DE p. 335).
- **The numbers in the Lab Totals and Casting Scores grids now read in every theme.** Before, the middle cells set light numbers on a mid-coloured fill, hard to read in every theme. Each number's colour is now chosen against its own cell, so it reads at the contrast the app keeps for text.
- **Every death now goes in the Diary.** Marking Dead, a killing blow or spell, a disease, a failed Recovery roll, a botched surgery, the fustuarium or a terminal Aging Crisis writes a dated "Died" entry with its cause, which Edit Wounds asks. Clearing Dead, a Strike or a surgeon's revival takes it out. Before, only the Dead mark showed it.
- **Mystery of the Chimera inner heartbeast.** A Chimera Bjornaer's inner heartbeast card now opens a form to write down the added creature from the Bestiary, pick which parent gives each Characteristic and tick what each keeps. The chimera's Size, temperament Minor Virtue and reprinted weapons follow, and the sheet names it the Wolf-Bear Chimera (HoH:MC pp. 31–32).
- **Companions and grogs now carry raw vis.** Before, only a magus had Raw Vis in Inventory, and Give offered vis only to magi and places. Now any character with a full sheet keeps raw vis in Inventory, gives it and receives it. Their printed sheet lists it while they hold some. Thanks to @kilgs for asking for it.
- **A negative Condition sum now rounds down.** Before, Conditions that added fractions to the same total were cut toward zero, so -1.5 counted as -1. Now it counts as -2 (DE p. 6).
- **A Longevity Ritual can now be renewed during pre-play aging.** Before, the rolls carried on without it after a Crisis ended it. Now **Roll pre-play aging** stops after that year and offers **Renew the ritual** or **Carry on without it** (DE p. 261). Thanks to kilgs for reporting it.
- **Give a character their Longevity Ritual during creation.** A new **Longevity Ritual…** button in the Creation Worksheet's **Pre-play Aging** section takes the Lab Total or the agreed bonus, and the pre-play aging rolls are made under it from the age it was made, with its Warping Point each year (DE pp. 261, 390-391). Thanks to kilgs for reporting it.
- **Mystery of the Epitome inner heartbeast and Mythic Feats.** Epitome Bjornaer magi can now pick their raised Characteristic on the inner heartbeast card for +3 in inner form, a derived +1 in human form (adjusting a previously entered +1 once), Physical Flaws dropped in inner form, and **Mythic Feat** to spend 1 Confidence in the Chronicle (HoH:MC pp. 30–31).
- **The Grogs Aging Chart now raises the Ability cap only for harsh aging.** Before, mild aging could lower the cap by 1, a number the book doesn't give, and the Aging Score cut fractions toward zero. Now mild aging leaves the cap, the form says why, and the score rounds down (Grogs pp. 65-66, DE p. 6).
- **A Heartbeast section for Bjornaer magi.** Add heartbeast, on the House Bjornaer chapter, stats up the animal. Such a magus is no longer offered Bind Familiar (DE pp. 234, 441). In the shape, fights, the cast sheet and certamen use the animal's natural weapons and scores, and Personal Gear is marked unavailable. Thanks to kilgs for reporting it.
- **Taking the inner heartbeast.** A Bjornaer initiated into the Epitome, Chimera or Anima has an inner heartbeast card beside the animal's. From the animal's shape, Take Inner Heartbeast Form rolls Stamina + Heartbeast against 9; Return or Leave brings the magus back without a roll (HoH:MC p. 32). Each card's banner now takes or leaves its own form.
- **The Laboratory page now narrows with the window.** Before, its fixed-size compass rose and single-line Characteristic cards kept the page wide. Now the compass rose scales down with the window (dropping its rim names when narrow, while keeping them in its tooltip) and each card's working line wraps onto two lines.
- **Long record subtitles now fit narrow windows.** Before, a long subtitle could keep a Laboratory, covenant, or other record page from narrowing. When the line runs out of room, it now ends in an ellipsis. Hover over it to read the full subtitle.
- **A Virtue's state and a heartbeast's shape now share one band that keeps its place.** Before, the heartbeast's banner pushed the Characteristics down. Now a band over the Characteristics names each state or shape held, with its Leave or Return. Health's button enters a state by name ("Enter Ríastradh"), or "Enter a State" for a choice.

### Computus

- **Animal Aging now rounds its figures down and puts spare rolls in Winter.** Before, figures rounded to the nearest year, two rolls a year fell in Summer and Winter, and a dog with Strong Faerie Blood started aging at 50. Now figures round down, extra rolls fall in Winter, and that start age scales (Grogs p. 138, DE p. 6).
- **Book-sheet switches for Infernal recovery, volcano hazards and the Grog Aging Chart.** Realms of Power: The Infernal (p. 12), Hermetic Projects (pp. 13-14) and Grogs (pp. 65-66) each gain their Body rule switch on their book sheet. Homunculus Wizard and The False Gift keep Faerie Calling and Vituperation when those books leave play.
- **A warning and backup before a book or rule change affects the saga.** Changing a book or rule now warns when it affects characters, planned seasons, same-book alternatives, or rule clashes. Go ahead takes a separate backup first; planned seasons keep their rule, and Disabled or Content only cards note who still holds content.
- **Carried weapons and armor now count toward the covenant's Weapons cost.** Before, the Points of Weapons and Armor counted only the covenant's stores. Now they add the gear on its characters' sheets, and the Treasury sets them out as a ledger of Stores and Carried (DE p. 191; Covenants p. 64). Thanks to kilgs for reporting it.
- **Vituperation now awards Confidence after Aging.** Before, the app gave the points when the ordeal began. Now the award waits on the Aging section until the storyguide completes Vituperation and confirms its Aging roll. The app applies the Confidence Points and any Confidence Score increase together (RoP: The Infernal p. 95).
- **Deprivation now worsens one wound.** Before, each failed check after unconsciousness added a new wound, so the penalties piled up. Now the first failure is a Light Wound that gets one step worse with each later failure (DE p. 407).
- **Every half a rule doesn't settle now rounds down.** Before, totals mostly cut toward zero, so a Mastered Rune halving a -3 wound penalty gave -1, and living conditions of -0.5 counted as 0. Now they give -2 and -1, for every total built from Virtues, Flaws and Conditions (DE p. 6).
- **Aging now warns what Decrepitude costs.** Before, the sheet showed the score with no word on what it meant. Now Aging leads with ☞ at Decrepitude 4 (a long journey or a fight means a Crisis roll) and ✘ at 5 and above (bedridden, dying), and Add Combatant warns at 4. Neither blocks a roll (DE p. 392).
- **Guardian Angel can now be withdrawn and recalled.** Before, Guardian Angel always added +5 Soak and Magic Resistance 15. Taking the Virtue now enters its Guardian Angel state; **Withdraw** on the state band drops both bonuses while the character acts against God's will, and **Recall Angel** in Health restores them (DE p. 84).
- **Take Harm's Stamina checks now take the Wound and Fatigue Penalties.** Before, the checks against poison, disease and deprivation ignored them, though the penalties apply to all rolls (DE pp. 403-404).
- **A hindered helper now never lowers a patient's Prognosis.** Before, a covenant-mate whose Apothecary or Chirurgy fell below 0 under a Condition took that from the Prognosis Total, and a hindered apothecary deepened the no-herbs penalty. Now a helper adds up to +3 or nothing (Art & Academe pp. 54, 58).
- **Kept up is now offered on any recastable spell Condition.** Before, **Edit** in Conditions allowed **Kept up** only on a healing spell's Recovery aid. Any Condition from a Diameter, Sun, Moon or Year spell can now be marked **Kept up**, holding past its Duration and a fight's twenty rounds until ended (DE p. 304).
- **Laboratory Health now counts for any inhabitant's Living Conditions.** Before, only magi gained half their laboratory's Health (rounded down) toward Living Conditions. Any inhabitant assigned to a laboratory now gains it unless they spent more than two seasons campaigning that year (DE p. 289).
- **A halved Lab Total now shows its working.** Before, the Laboratory's inspector listed each halving as "x0.5" among the terms. Now the terms are followed by their Subtotal and one Halve line, such as "Halve (Deficient Form) ×½ → 5, rounded down"; two halvings show as ×¼, rounded once (DE pp. 6, 125).
- **Lasting damage is now its own Art & Academe switch, for crushing wounds.** Before, with Art & Academe medicine on, every Incapacitating injury rolled for lasting damage. Now the switch starts off, and the roll comes only after a crushing wound, with the Wound and Fatigue Penalties (A&A p. 43).
- **Characters can now take more than one Incapacitating wound.** Before, a second wound was lost. The Damage Table shows the count, and each twice-daily Recovery roll applies to every Incapacitating wound (DE pp. 404–405).
- **Burden and Encumbrance now count Primitive Equipment and four-footed Strength.** Before, Primitive Equipment added nothing to Burden and four-footed beasts used plain Strength for Encumbrance. Non-Inexpensive weapons and armour each add 1 to Burden (DE p. 141), and with *Grogs* in play four-footed beasts use Strength × 1.5 (rounded down) for Encumbrance (Grogs p. 48).
- **Realm Warping now follows the character's tradition and rank.** Before, Faerie Calling could follow from a Faerie tradition alone, and some holy hedge magicians couldn't choose the Divine Ascent. Now Faerie Calling accounts for Faerie Rank and other realms, and hedge magic permits the same Ascent choice as Hermetic Arts (RoP: Faerie p. 120, RoP: The Divine p. 63).
- **Turning off Art & Academe medicine or Bruises now stops barring actions.** Before, a stored Critical disease or knockout bruise still blocked rolls and fights after its option or book was switched off mid-saga; now those bars apply only while their option is on (Art & Academe p. 46; Lords of Men p. 131).
- **Surgical intervention now asks which Characteristic a Medium wound's surgery hurt.** Before, Place Aging Points always offered the place's first Characteristic. Now Recovery Roll has a Characteristic hurt choice under the wound's place, and Place Aging Points offers it first (Art & Academe p. 62).
- **Transforming Mythic Europe's two Lab Text rules are one or neither.** The book offers No magical copying of Lab Texts (p. 104) as an alternative to Hazardous Laboratory Texts (p. 103), so ticking one now turns the other off. A saga saved with both on applies neither until one is unticked.
- **A total's working shows the stages it ran:** a cast halved and then raised records each step ("× ½ × 3/2") rather than one combined factor, and the Laboratory's Lab Total working shows its Subtotal before a halving. A Galdor conjuring's total now applies the halvings its score carries, as its roll card already said.
- **Every total finishes in the same order:** divided, added to, halved, increased, then capped, each step rounded once. A divided hedge total rounded up, then halved, now rounds down after the halving (Ice harvesting at 7 with a Deficiency: 1, not 2). An effect with both an amount and a multiplier is no longer halved twice.
- **Treatment, disease and surgery now match Art & Academe.** Before, first aid lasted past one roll, Recovery Roll lacked no-instruments and self-treatment penalties, surgery could worsen a disease, Critical diseases gave -5, and preserving or ill-suited places chose defaults. Now they follow Art & Academe, Faerie Lore treats Sap the Life, and extra regimen clients lower the bonus for all.
- **Resolve Twilight now takes several lost spells.** Before, each resolution could remove only one spell, and 10 Warping Points gave a Major Flaw. Now the storyguide can choose spells whose magnitudes add up to the points, and a Major Flaw starts at 11. Virtues and Flaws can take a Choice (DE p. 230).

### Book of Hours

- **Pass Days in the saga's Seasons chapter.** Play part of a season to roll for wounds and diseases, rest Fatigue and end expired Conditions. Advance Season plays the remaining days, and each wound or disease carries its unfinished Recovery interval into the next season. Set Season moves the saga to a different season or year.
- **Entered season dice now pause for the Twilight choice.** Before, Advance Season with entered dice treated a held Twilight as resisted. Now the storyguide can choose to Resist or Enter before the follow-up dice, and canceling those dice leaves the season unplayed (DE p. 228).

### Glossa

- **Heartbeast's Help now shows every paragraph on Windows.** Before, the three Inner Mystery subheadings were level-5 headings drawn smaller than body text, and paragraphs after them could appear blank on Windows. Now they are level-4 subheadings and every paragraph renders visibly.
- **Help pages now show `<city>` and silver purity prices as written.** Before, `<city>` in Plan Season was hidden as HTML and silver purity prices in Goods turned text italic. Now both show in the data face.
- **Help sections now appear under their own sheet or tab.** Before, Hermetic Background's Tremere, Road Magic and Renounced notes sat at the end of Heartbeast, and sections of Religion and Familiar Identity & Cords sat under dialog pages. Now each sits under its own topic.

### Fundamenta

- **Clearing a number box now leaves a form's running total working.** Before, emptying a whole-number box, such as an instilled effect's Effect level or Penetration, made the form's live line throw an error on every keystroke until the box held a number again. Now a blank box counts as 0 while typing, and Save still asks for a number.
- **A botched roll now totals 0 at most, or its modifiers when below 0.** Before, some rolls counted a botch as 0 and lost a negative modifier, and a Disguise, Faerie Calling, disputatio or Recovery roll could succeed on a botch. In the Divine Ascension only the character's roll botches (DE p. 7; RoP: The Divine p. 63).
- **A botched damage roll now does no damage.** Before, a botched fall, fire or other harm counted as 0 and could still wound a character whose Soak was below 0. A Fatal poison or disease now says the character is killed, not that they took a Dead Wound (DE pp. 404, 407).
- **Entries the Definitive Edition prints are now offered with no supplement in play.** Before, 54 laboratory Virtues and Flaws, 45 animal Qualities, Hermetic taming, two Ex Miscellanea traditions and eight other Virtues and Flaws needed their supplement. Now they cite the Definitive Edition (pp. 235-246, 293-297, 384-385, 438-440, 486-487), which adds Eyes of the Bat and Fins.
- **Tidier Tribunal meeting code.** Under the hood, the Tribunal meeting module is now a package with one file per step, keeping meetings running unchanged and ready for further work.
- **More mundane beasts in the Bestiary.** Start from the book now also offers the fish, the grey seal, the beasts of Africa, the Nile and the desert, Lords of Men's prey, and the badger, crow, otter, weasel and others, each while its book is in play.
- **A new saga now starts with the core book only, and offers Start or Set up.** Before, a new saga had every supplement in play. Now it has only the Definitive Edition, plus a pack's book when made from one, and Set up opens it on Saga Content's Books to choose more. Existing sagas keep every book.
- **Running from the source.** The README now says to check out the latest release's tag rather than run `main`, which can hold work not yet released, as the install guide already does.
- **The Recovery Roll now shows its working.** Before, each wound's result gave only its total in brackets. Now what became of the wound is in bold, with the bonus or penalty it carries, and its Recovery Total sits below it: the die first, then each thing added.

### Sodales

- **Roll from the sheet now offers an untrained Craft or Profession.** Before, Untrained… left out every Craft and Profession, so a character with none couldn't try one. Now Craft and Profession are on the list, with a box to name which, rolled at 0 with three more botch dice (DE pp. 157, 159).

### Illuminatio

- **A book's rules are switched on its sheet.** Each rule card and family heading has a switch; Saga Settings keeps the core book's options. A book's rules start on when it goes into play; older sagas keep their choices. Cards say when they replace or extend a core rule. Infernal auras now erode under The Infernal's own switch.
- **A sheet for each book.** A book's card on Saga Content's Books chapter opens its sheet: its state, its rules by family with their pages, and its content lists, each of which can be switched off for that book alone. Each card counts its options in play, and "Out of play" now reads "Disabled".
- **Content only, a third state for each book.** Each supplement's card on Saga Content's Books chapter has a three-stop switch: Out of play, Content only or In play. Content only offers a book's Virtues, Flaws, spells and other entries without its rules. Each book line has a switch for its books, and All books, replacing Edit, sets them all.
- **A form with many drop-downs now opens without timer warnings on Windows.** Before, opening one with more than sixteen drop-downs filled the console with "Failed to create a precise timer" lines. Now drop-downs keep the same widths without asking Windows for those timers.
- **Rule clashes are shown until they're settled.** While two rules on one subject are both on, neither applies. The Books page counts the clashes and can show only the marked books; a book's sheet shows the clashing rules side by side, and Settings says one waits. A new how-to, How to settle a rule clash.
- **Saved Saga Settings for new sagas.** Saga Settings' new card saves a saga's books, their content and rules, the optional rules and the general settings on this computer. A new saga starts from them, and Load Saved Settings puts them on a saga you already have. The card counts what's saved, and the Inspector lists it.
- **Season pills show their kind by icon as well as colour.** Each season on a character's Diary, a laboratory's calendar and the covenant's timeline now carries its kind's icon, such as a flask for Laboratory or a sword for Adventure & Travel, and the key shows the same icons. Seasons can now be told apart without telling the colours apart.

## 5.3.0 — 2026-12-13

### Pagina
- **A bound familiar now gains human intelligence.** Before, binding an animal kept its Cunning score as Intelligence. Now a familiar with only Cunning gets Intelligence -3, and a tick marks one that already thinks like a person. Older sagas' familiars keep theirs (DE p. 267).
- **A Magical Focus now refuses words that aren't Arts.** Before, "Auram, Animl" saved without a word and counted as Auram alone. Now the closest Art is suggested, and a saved focus with such a word shows ✘ until it's fixed.

### Computus
- **The aging roll now cites the right pages.** Before, its Diary line cited pp. 391-393. Now it cites DE pp. 391-392. Entries already written keep their text.
- **An aligned aura now counts in every Casting Score.** Before, many screens left it out, and a Scene's cast could use the caster's last Place. Now every screen matches the Table and uses the Scene's own Place. A hand-typed aura with no Place counts none (RoP: Magic p. 16).
- **A bond power's uses a day now come from the Effect Frequency Table.** Before, Uses/Day was any number, and unlimited read "0 a day". Now you pick a row, which shows the levels it adds. An older count opens at its row, or the next one up (DE p. 256).
- **A spell botched in a fight now plays as at the Table.** Before, it showed no total, cost no Fatigue and gave no Warping. Now its Casting Total is 0, Fatigue applies, the caster gains Warping Points and Twilight is asked (DE pp. 213, 227, 390).
- **A botched Ritual now warps its caster.** Before, Cast a Ritual gave no Warping and left Twilight to the storyguide. Now it works as Cast a Spell does, for Casting Tablets and a Wizard's Vigil too (DE pp. 228, 390).
- **Cast a Spell now rolls a regio's and a boundary's botch dice.** Before, Cast a Spell and the Known Spells line could roll one botch die where the Place adds four (DE p. 422; RoP: Magic p. 22).
- **Conditions and Puissant now count in more rolls.** Before, Conditions counted in casting and little else. Now they count in fights, Twilight, Magic Resistance, certamen, and covenant, craft and season rolls. Season work counts only season-long ones. Guild rank, moving a lab and Area Lore now count Puissant (DE p. 105).
- **Conjure Levels now checks the caster can cast the tower's Ritual.** Before, **Cast** raised the levels even when the caster didn't know the spell. Now the form shows the Casting Total, vis and time, and says why Cast is off (DE p. 213).
- **Decrepitude now rises past 5.** Before, 6 was refused and Aging Points stopped at 75. Needs You now lists the dying first, and a Terminal Crisis without a Longevity Ritual marks them dead (DE p. 392).
- **A creature with a Defense of n/a now can't be harmed by mundane means.** Before, it rolled a Defence and took the wound at once. Now a hit waits unticked for the storyguide to Confirm, as does a blow on a fighter with a blank Defence (DE pp. 454-456, 466, 479).
- **An enchantment's requisites now count.** Before, a MuAn(Ig) effect used Animal even when the magus's Ignem was lower. Now the lower Art goes into the Lab Total, and a Focus may count it again. Lab Texts keep requisites (DE pp. 258, 311-312).
- **A familiar now counts among the assistants Leadership allows.** Before, it was extra, so a season could count twice the allowed help. At Leadership 2 or more it's now inside that limit. It also helps empower its own bond (DE p. 265).
- **A spell's Magical Focus can now be Always, Never or Depends on the target.** Before, a spell was inside the Focus always or never. Now casts, Rituals, Vigils and tunnels ask about a Depends spell. Once saved, older versions read every spell as outside the Focus (DE pp. 94, 98-99).
- **Casting at the Table now counts the familiar's Golden Cord.** Before, Cast a Spell and Wizard's Vigil rolled more botch dice than the Known Spells line showed (DE pp. 227, 267).
- **Independent Study now adds once to a split Practice.** Before, the bonus applied to each share. Now it adds 2 to the season's Source Quality before you divide it (DE pp. 86, 377).
- **Inventive Genius and Creative Block now apply to vis extraction but not to being taught.** Before, both showed on a taught spell's Lab Total, neither changed vis extraction, and a total could miss a pawn (DE pp. 87, 124).
- **The arts grid now counts a Magic Theory specialty.** Before, the grid could read one lower than the same magus's inventing season (DE p. 249).
- **Open a Tunnel now counts a target's True Faith, office or relic.** Before, only Parma counted. Now the higher applies, as in a fight and at the Table.
- **Cast in a Lacuna now offers a calm cast.** Before, every known spell rolled a stress die with botch dice. Calm casting now works as on Cast a Spell (DE pp. 213, 225).
- **A Magical Focus is now named beside the arts grid.** Before, the grid added it to every total in its Arts, so a bird focus raised all of Animal. A ticked season plan or spell still counts it (DE pp. 94, 99).
- **A mastered Wizard's Vigil cast calmly now rolls a stress die.** Before, a calm Vigil always took a simple die. There are no botch dice (DE p. 225).
- **Teaching and reading can now give zero experience.** Before, a zero total still gave 1. Only Poor Student keeps that minimum (DE p. 141).
- **Puissant now counts in every limit.** Before, vis limits and prerequisites ignored it, such as a House Lore for an Initiation. Learning, teaching and writing still ignore it. Puissant in Limits now offers Counts and Never (DE p. 105).
- **A roll from the sheet now reads the aura by the Ability's own realm.** Before, Faerie, Infernal, Divine and hedge Abilities took Magic's. The roll now names a Condition on the Ability. Certamen Initiative and Twilight rolls now take Wound and Fatigue penalties (DE pp. 403-404, 410-411).
- **A tie now comprehends Twilight.** Before, the magus had to beat the Twilight's total (DE p. 7).
- **A Philosophic Alchemy digestion now survives an unplanned season.** Before, Advance Season spoiled it when a magus had nothing planned. A journey, experimenting or more than 20 days out still spoils it (TMRE p. 41).
- **Aging, recovery and the Winter Roll now count only lasting Conditions.** Before, an aging roll counted a Condition gone in a day. A medic counts one that lasts until the next recovery roll.

### Book of Hours
- **Adventure and Story experience now go to any number of subjects.** Before, the forms stopped at three or four. Plan Season and Close the Chapter now have an **Experience in** list, each subject taking 1 to 5 of its Source Quality (DE p. 376).
- **An apprentice with opened Arts can now read books on them.** Before, only magi could. A summa, a tractatus or the Large Library all work (DE pp. 270-271).
- **The storyguide now says when Faerie Magic helps lab work.** Before, the app guessed from the work. Tick **Faerie work** on the lab form, including for seasons already planned.
- **A Verditius's sacrificed item is now checked.** Before, a device with no powers still earned the +6. It now needs 4th or 7th magnitude powers, or to be a talisman for the greater (HoH: Mystery Cults p. 117).

### Gauntlet
- **Covenant Upbringing now opens Latin throughout creation.** Before, Later Life didn't offer it. The Native Language field refuses Latin.
- **A form for Ex Miscellanea's House Virtues and Flaw.** A magus with no tradition picks all three on the Concept step, each row offering only what fits.
- **Wealthy no longer counts as the free Major Virtue with Societates in play.** Before, an Ex Miscellanea magus could take it that way.
- **Joining the Fectores now follows the book.** Before, only magi could join. Now companions and magi each join with their own requirements. A Practice Art gives its Art, and the first one adds a free (Foe) Art (Against the Dark pp. 43-44).
- **Virtues and Flaws now open the Abilities the book gives.** Before, a Custos opened every group, a Brother Sergeant none and an Outsider two Lores.

### Fundamenta
- **Five book creatures can now be saved.** Before, picking the Air or Fire Elemental, Zwergenstimme, Baal-Peor or the Great Lezi stopped the saga saving. An attack's Defense can now be n/a (DE pp. 454-456).
- **Wrong values and impossible numbers in a saga file are now refused by name.** Before, "3" or True could load as a number, and a Tribunal or library record could break a tab later.
- **Unknown words in a saga file are now reset or dropped, with a note.** Before, some were saved back unnoticed and others stopped the saga opening.
- **Exports now say which format they're in.** Before, a file from a newer Armarius could import wrong. Now you're told to update. Older exports import as before.
- **Lists in forms now show every row.** Before, a long row added a sideways scroll bar. Rows now wrap and the list grows.
- **Gather the Essence of the Beast now has its level.** Before, the spell picker showed none. It's Rego Vim 15.
- **Optional form sections.** **Add a section…** lists the hidden ones. A section that holds something always shows, and its **×** empties and hides it.
- **A filter bar on the Tribunal's Diary.** Search entries, or pick a Season or span of years.
- **An Aegis of the Hearth below level 20 is now refused.** Before, a level 15 Aegis could be saved or cast. An Aegis already held is kept (DE p. 311).

### Sodales
- **A note now stays while a picture goes to the host.** Before, "Sending the picture to the host…" could replace it.

### Orbis
- **A fight's aura now takes its realm.** Before, it counted as Magic unless a Scene was playing, so a spell in a Divine aura gained instead of losing (DE pp. 410-411).

### Concilium
- **Roll the debate and End debate now finish cleanly.** Before, their last step raised an error. With entered dice, a debate now says if some went unused.

### Peregrinatio
- **Generated pack magi now pass the creation rules.** Before, many broke them. Opening a saga with the old copies offers, once, to convert them. Thanks to @Rokkantparaszt for reporting it.

### Extra Ordinem

- **A hedge casting now takes Wound and Fatigue penalties.** Before, a wounded caster rolled as if unhurt. It also counts Conditions, and Cautious and Careless Sorcerer change botch dice (DE pp. 403-404).
- **A hedge effect's botch dice now read the aura by the power's realm.** Before, a sahir with Faerie-aligned Sihr in a Faerie aura rolled extra dice (DE p. 411).
- **Choose tradition now shows what the book requires and suggests.** Before, required Flaws looked like suggestions and choose-one groups ran together (HoH: Societates pp. 123, 125; Lands of the Nile p. 114).
- **A vitki's Magical Deficiency now halves a script or bars its rune.** Before, the script cast at its full total (HMRE pp. 122-123).

### Castellum
- **Security:** **Undo Last Season now keeps to each storyguide's stories.** Before, one storyguide could put back another's records and see hidden records' names.

## 5.2.0 — 2026-12-10

### Pagina

- **A row that names someone opens them.** A sketch covenant's Magi, a Tribunal's covenants and Magi of Note, a covenant's Covenfolk, Guests, Seasons and Invited, a region's members, citizens and masters, a Tribunal book's lists and every Links table now have Open, and a double-click opens the row too. A sketch covenant's Magi sit above In the Saga.
- **The Troupe from every page.** Every page's chapters end in a row for The Troupe, above the Advance Season card. It opens The Troupe as a jump, and Esc comes back, so another person is two clicks away. Pin The Troupe, under Pages in Settings, turns the row off.

### Computus

- **Attuned items show where their capacity comes from.** A Verditius attuned item's Capacity line now names its maker's highest Technique + Form + Philosophiae and Craft, not its material and size, which don't limit it. With no maker in the saga, it asks you to choose one or type a capacity.
- **A botched casting totals 0.** A spell botched at the table gave no total and cost no Fatigue. Its total is now 0, read against the level for whether it is cast and the Fatigue it costs, and it says "Botched: the storyguide decides what the spell does" (DE pp. 213, 227). A botched Ritual says the same.
- **Cast a Spell can be cast calmly.** A Formulaic spell cast at the table always rolled a stress die. Tick **Cast calmly** and it rolls a simple die, which can't botch; a mastered spell still rolls a stress die, with no botch dice when calm (DE pp. 213, 225). The roll's line names the die it took.
- **Casting, Penetration and Certamen totals now count Conditions.** A Condition on an Art, on Penetration or on Certamen counts on its own named line, and its botch dice count too. Curse of the Unruly Tongue, Befuddled Speaker and Face of Molded Clay now hinder only spells cast with words, and Hornet Fire and Despair of the Quivering Manacles reach Certamen.
- **Lab, study, recovery, aging and Warping totals now count Conditions.** A Condition on an Art or Magic Theory counts on the Lab Total on its own named line. Blessing of Mercury now adds +3 to Lab Totals, and a Condition's Recovery Modifier counts on each roll whose interval it lasts through.
- **Digestion counts the specialty.** A Philosophic Alchemy digestion now offers the Magic Theory tick when the specialty is Creo or Vim, and adds 1 to each season's Lab Total.
- **Spontaneous spells within the Magical Focus.** When the caster has a Magical Focus, a Spontaneous spell has a Within my Focus tick in Cast a Spell, on Next Blow and a player's action card, and in Cast in a Lacuna and Dream Working. Ticked, the lowest Art counts again in the Casting Score, divided with the rest (DE p. 94).
- **Printed Focus spells carry a † mark.** On the play sheet, in the Grimoire and in the Markdown export, a spell ticked as within the Magical Focus shows a † beside its Casting Total, with a footnote naming the rule (DE p. 94). A halved Focus spell shows both marks, ½†.
- **A House's Lore needs count the plain score.** Puissant's +2 no longer meets the Lore that House Bjornaer's Inner Heartbeast or Merinita's and Verditius's Inner Mysteries need, nor Verditius's advised Lore 5 before a Major one. It still counts in the Initiation Total and a Clan Mystagogue's Presence + Lore (DE p. 105).
- **Tied Initiatives are re-rolled.** Fighters who tie on Initiative now re-roll among themselves until the tie breaks, as the book says, instead of being ordered by a hidden roll. Each re-roll shows in the fight's chronicle, and when you enter your own dice the app asks for each one. A botched Initiative now counts 0, not the fighter's Init.
- **A Longevity Ritual takes mixed vis.** Creo, Corpus and Vim can pay for one ritual together, planned or performed again: **Vis** pays the rest and **Also paid in** lists the other Arts (DE p. 261). A new saga setting, **Substitute vis for Longevity Rituals**, lets any Art pay, and the season's record names the substitutes.
- **A manor short of land says so.** The manor's panel now warns when its peasant families' holdings come to more than its villein and rented land.
- **Puissant in Limits.** A new saga setting says whether a Puissant Ability or Art counts in the limits its score sets, from students and agents to the lab's Magic Theory and Leadership caps: Shape and Material, Names of Power, elixirs, talisman components and assistants. As ruled, the default, it counts everywhere except the vis a magus handles, in rituals and lab seasons alike.

### Book of Hours

- **Advance Time says what it will do.** Before a season is played, Advance Time lists everyone it moves by name: who to look at first, who is planned, and the storyguide's characters given the default, each with Show. Through plays several seasons with one go. Afterwards the page you were on stays, and a notice offers See the season.
- **Aging Points wait in Needs You.** A character with Aging Points still to place has a row on the Seasons page's Needs You, saying how many and why: aging rolls, disease Crises survived or surgical interventions. Its Open opens Place Aging Points for that character, and the row goes once they're placed.
- **Lab seasons roll their botch dice.** A lab or enchanting season could botch on a 0 without rolling botch dice. Every die a lab, enchanting or experimenting season needs is now rolled, or entered, when the season is played: a 0 rolls its botch dice and counts as 0 when none shows a 0. Simple dice only never botches.
- **Plan Season's title follows its Season.** Choosing another season in the Plan Season form's **Season** field now changes the form's title to name it, as the plan is for that season.

### Gauntlet

- **Abilities typed in one table on the Creation Worksheet's xp steps.** Early Childhood, Later Life, Apprenticeship and the years past Gauntlet list a character's Abilities with the xp each earlier step gave them and a box for this step's. Type the figures and Specialties, watch the scores, bars and points left change, then Save keeps them all at once.
- **Fixes to the Creation Worksheet.** A changing Art Score too wide for its column shows the new Score alone, in bold, instead of "11 …". The Native Language takes a Specialty on Early Childhood, as every other xp row does, and keeps it when renamed. The Abilities table's stage columns are headed short, with the whole name on hover, so the Specialty box shows whole at 1366 x 768.
- **The Arts as a grid on the Creation Worksheet's xp steps.** Apprenticeship and the years past Gauntlet show the fifteen Arts in three groups, each with a box for this step's xp and the Score it gives; the years past Gauntlet add what each Art had Before. One Save keeps the Arts with the Abilities.
- **A template priest is ordained.** A new character made from The Priest template, or any template with the Priest Social Status, now holds the grade of Priest in the Holy Orders, instead of showing as a layman. Older characters keep the grade they have.
- **Spells on the worksheet.** Add and remove spells alongside Arts and Abilities on Apprenticeship and Years past Gauntlet. The picker opens on spells within the magus’s creation Lab Total. Points update before Save, including the shared (Gild) Trained pool when chosen.
- **The Creation Worksheet tells broken from not done yet.** A rule with nothing entered reads "not done yet" (○), not broken (✘); Next step goes to broken rules first. Concept advises the House's free Virtue and names the one chosen. Move to In Play lists Against the rules apart from Not yet done (fine), naming Abilities without a specialty.
- **Worksheet Virtues and Flaws can be edited in place.** The Virtues and Flaws tables on the Creation Worksheet now have **Edit…** beside **Add Virtues…** and **Add Flaws…**, and double-clicking a row does the same. It changes what an entry names, such as Educated's school, without leaving for the character's sheet. The House's free Virtue keeps what it names.
- **Add several Virtues and Flaws together.** The Creation Worksheet gives Virtues and Flaws their own tables. Tick several in either chooser to see the running points and creation checks, then add them all at once.

### Glossa

- **The walkthrough guides by candlelight.** Every guide and the master tome now come in a Scriptorum Dark edition too, for reading on a phone or tablet. On the website each guide's PDF and cover follow the site's light or dark look, with the other edition linked beside it.
- **The Hidden Arts counts Leandro's specialty.** Guide 7 now ticks Magic Theory (Creo) on Philosophic Alchemy, so the digestion reads Lab Total 27, as in *A Year at Rabenstein*, and its screenshot shows the tick.

### Fundamenta

- **Filter and group the Bestiary.** The Compendium's Bestiary now has the filter bar: search a creature's name, kind or source, or pick a Realm, Form or Region. Its cards sit under the book's realm headings, each with its count, or in one grid with Group by None. The filters and Group by stay as you left them.
- **Build a Ship charges her cost.** A new ship now goes onto the Treasury's The Year's Purchases in the season she is built, at the book's price for her type or the pounds you type. Enter 0 for a ship salvaged or given.
- **A damaged saga file or a seat's change is refused by the field at fault.** Words where a number belongs, or a number where words belong, are named instead of stopping the open. A season's Characteristic that isn't one of the eight is cleared on opening. Old saves with negative Decrepitude, Aging Points or Warping open at zero.
- **Filter the Diaries.** A character's, a laboratory's and the covenant's Diary now share one filter bar: search the entries, pick an Activity or Category, a Season, or narrow to a span of years. Their buttons act on the entry clicked, and the filters stay as you left them.
- **Fixed a freeze on huge experience totals.** A saga file, pack or seat change holding an enormous Art, Ability or Warping total no longer freezes the app or the host. Scores are now worked out at once, the same as before for every normal total.
- **Fixed saves in a shared saga.** Saving could overwrite another copy's changes if the saga file was briefly unreadable or the other copy took too long to save. Armarius now tells you when the save failed so you can try again.
- **Search long lists in forms.** Fields with more than 15 choices open a searchable picker. Find a spell's target by name or look up a laboratory Feature without scrolling through the whole list.
- **Build a Ship asks for a captain and home port.** Build a Ship now asks for her captain and home port, as Add a Ship does. On both forms the home port is one of the saga's Places. A port typed in an older save becomes the Place it names, when only one Place has that name.
- **Steadier filters on page lists.** A list hidden only by your search now says "Nothing matches." instead of asking you to clear filters. In the Armarium and Custodia, holders of one name keep their numbers when items move, and a number never repeats another holder's name. A filter saved before records kept ids is updated, so renaming keeps it.
- **Tidier filter code.** The filters behind every picker and page list were reorganised with no change to what they do. Find on a character's Spells, the Armarium or Custodia now redraws the list once, not twice, when it clears a search to show the row you asked for.

### Sodales

- **A seat's change the host couldn't save is refused, not dropped.** When the saga was busy in another copy, the disk refused, or the change was too big, the seat's connection dropped unlogged. Now the seat is told it wasn't saved, stays connected, and the refusal is logged. The host also copes better with a flood of connections.
- **A written Handout's picture says why it can't be drawn.** Its Preview and PDF tell the Handout's author why (missing, too large, damaged or unsupported) and what to do; a player's copy says only that the picture can't be shown, in a box where it would stand.
- **Next Blow says whose blow it is.** Its title names the fighter acting, as in "Next Blow: Murion", and a new fight's Initiative is rolled before the form opens. A creature's or typed foe's turn asks no Action or Against: one line says whom it strikes, the turn Next Round would play.
- **A portrait that won't load says why.** Choosing a picture the app can't draw is refused before it replaces the old portrait or goes to the host. A chosen portrait that later can't be drawn shows a ✘ on its frame, and the Inspector says so; whoever may change the portrait is also told why and how to choose another.
- **A quicker Cast a Spell.** The form opens Quick, with the caster, the spell and its target, and Cast calmly below them with a one-line hint. The Advanced pill adds Aimed, Arcane Connection, Aura and Aura realm, and is remembered; while it is off the spell is cast unaimed, with no Arcane Connection, in the aura it starts on.
- **A quicker Next Blow and action card.** Both open Quick, with the action, the foe, the spell or device and its Damage. The Advanced pill adds the casting requisites, Indirect and its Size steps, the Arcane Connection and Standing off, and each form remembers its own choice; while it is off those rows don't count.
- **A quicker Take Harm.** An injury opens Quick, with its kind, the Heat and Corrosion and Impact tables and the damage bonus. The Advanced pill adds What it comes from, How much it covers and Armour protects, and is remembered; while it is off the harm comes from what the table names, covers a hand or foot, and armour protects.
- **Fixed saves from Remote seats.** A player's save could undo the storyguide's edits made on the desktop at the same time. Both edits now survive when they change different parts of the saga.
- **Show a shared picture by name.** Maps and portraits that share a picture each appear by name in the Show picker. The Handout keeps the map or character you chose.
- **A shown picture says why it won't open.** The picture window explains when the picture is missing, too large, damaged or unsupported.

### Illuminatio

- **Picker fields look like dropdowns.** A dotted line and bookmark show where to choose a value in a form. Optional picker fields have a Clear button beside them.
- **Pickers keep their text off the scroll bar.** In every picker, such as Choose tradition, a row's text now ends a little short of the list's scroll bar, and the description beside the list starts a little past it.
- **A long pop-up title shows whole.** A pop-up whose title runs onto two lines, such as Hide the Secret Again on a screen scaled to 150%, now grows to hold both lines, where the second used to be cut off.

### Orbis

- **The World Turns counts one change in good English.** With a single line ticked, the line under The World Turns (and The World This Season) read "1 change go into the saga's record … to undo them". It now reads "1 change goes … to undo it"; none or several still read "go … them".

### Concilium

- **War's End waits for the war.** A Wizard's War can no longer be closed before it has been fought: peace waits for the declaration, a slaying for the war to begin, and the month of war running out for its last full moon. A choice made too early says when it can be saved.

### Extra Ordinem

- **Leaving a tradition takes back what it gave.** Leaving one, by unticking it under Traditions or choosing (no tradition) or another tradition on the worksheet, first lists the Virtues and Flaws it gave, all ticked. Untick any to keep; Leave takes the rest off and says what went. Cancel changes nothing.
- **Tradition eligibility fixed.** The worksheet and sheet show traditions the character can join. Existing memberships can still be unticked on the sheet. House Criamon membership adds The Enigma, and its Path Virtues are gained through Initiation.
- **Choose tradition shows what joining adds, and joining adds only what the book requires.** The picker lists the Virtues joining will add and any the book only suggests, which are never added. The Bouda, Children of Olympos, Debterah, and Imhergi and Ngagef now add only what their books require.

### Mappa Mundi

- **The Atlas says why a map picture won't load.** A missing, damaged, unsupported or oversized picture leaves the pins on a placeholder with an explanation. New Map and Edit Map leave the map as it was if the chosen picture can't be drawn. For an oversized picture, they give its dimensions and a size limit for a smaller copy.

### Castellum

- **The threat models match the app again.** The security write-ups for Remote seats and a headless host now cover the storyguide joining their own headless host as a seat, Scenes and Undo Last Season from a seat, the backup taken before an upgrade, and tidying pictures, and name one gap: undoing a season from a seat with several storyguides.

### Folia

- **Panels on dark paper.** A sheet printed on a dark theme's paper washes its ruled panels like the app's own cards, instead of in a pale cream that greyed the page.

## 5.1.0 — 2026-12-06

### Pagina

- **A header's seals are named in words.** The aura, Loyalty, season and attitude seals in a covenant's or laboratory's header now carry their figure as text too ("Magic Aura 4", "Toward Arnhaven: ..."), so a screen reader, or anything reading the page as text, finds the covenant's aura on its own page.

### Computus

- **Bruises heal by Recovery rolls, and a knockout bruise means Unconscious.** With the Bruises option, Recovery Roll rolls each bruise against its Ease Factor, leaving its wound once, at its first improvement. An Incapacitating or Fatal Bruise shows Unconscious, stops table actions and ends a Ríastradh from Take Harm too. A bow can't pull a blow to bruise.
- **Combat, travel and battle rolls count Puissant Ability.** A battle's allies and deployment, the charge and its shock, Concentration amid a battle, a weapon's breakage rolls, a tournament season, forced travel, siege experts, Turbulence and tunnel Penetration, and a Great Tower's Finesse and mason now add Puissant's 2, shown as "3+2".
- **Crafts, animals and season work count Puissant.** Puissant's bonus now counts in workshop, labor and item totals, copying with Scribe, recording lectures, class size, patients, library research, works of art, taming, commanding and breeding animals, the Winter Roll and the hunt. A craft manual, which is writing about the Craft, keeps the plain score.
- **Elemental Magic and Magian Lineage share half the Source Quality.** As the book says, the other Arts or Abilities now get half the Source Quality, so a month lost, a wound, Poor Student or Savantism no longer shrinks their share. Book Learner and other Virtues that raise the Source Quality still count, and the gain line says what was halved.
- **A familiar's bond keeps off Acclimation.** A magic creature that a magus's Link names as their familiar now shows, under "Magic being" in its Nature section, that its bond keeps off Acclimation while it lasts (Realms of Power: Magic p. 53). A Link note saying the bond is former or broken leaves it out.
- **A Fight blow can bruise.** With the Bruises rule option on, a Scuffle leaves a Bruise, and Next Blow and a seat's Act card have a "To bruise" tick: -3 to Attack, and a hit leaves a Bruise, not a Wound. A weapon marked Blunted, such as a tournament lance, bruises with no -3, as does a fighter's Blunted weapon.
- **Magic saves as the worker it replaces.** Each covenant device on the treasury's Magic row does laborers' work, a craft's work or saves a category directly, and saves a pound a magnitude within that work's limit. A craft device shares its craft's cap with the craftspeople. Rituals save on a line of their own. Older saves' devices do laborers' work.
- **A beast born in the menagerie isn't captured.** Reputation Award no longer offers a young born in the menagerie as a beast captured this year (Hermetic Projects p. 138). A beast's Born field is now "Born here": leave it blank for one caught.
- **Puissant counts in an Ability with no score.** An Ability anyone may try, such as Stealth, Ride or a creature's Penetration, is used at 0 plus its Puissant bonus, in a roll from the sheet and in totals that count Puissant. An asterisked Ability with no score, such as Magic Theory or Chirurgy, still gives nothing (DE pp. 105, 157).
- **A scholar's rolls count Puissant Ability.** Seeking a teaching or clerkly post, seeking a place at a school and a university exam now add Puissant's 2 to the Ability rolled. A post also rolls the Ability that is highest once Puissant is counted.
- **A laboratory aboard takes a ship's cargo.** As the book says, a ship's laboratory costs her 25 tons of carrying weight, and 25 more for each point of the lab's Size above 0. Cargo left on Add or Edit Ship and her details now count it, and a ship too small for her laboratory can't take it aboard.
- **Social, agent and political rolls count Puissant Ability.** Invoking a saint, forbear or oath, selling goods, haggling, pleading in court, disguises, personae, agents' tasks and church exams now add Puissant's 2, and so do the limits a score sets, such as how many agents or assistants a character keeps. Their lines write the score as "Charm 3+2".
- **Supernatural and mystery totals count Puissant.** The Form Bonus now counts Puissant Art, for Soak and avoiding Twilight. Puissant Ability now counts in learned magic, folk charms, God's aid, infernalists' rolls, Font of Knowledge, the Gauntlet, the Divine Ascent, Faerie Calling, Enigmatic Wisdom and Initiation Totals. A Lore's prerequisite and a vis limit still take the plain score.
- **A talisman's capacity counts Puissant Art.** A talisman holds its magus's highest Technique + highest Form, and Puissant Art now adds its 3 both in finding the highest Art and in the sum. A Verditius attuned item's capacity counts it the same way, and Puissant Philosophiae or Craft too.
- **Taming must exceed the beast's Might.** A beast is tamed when its tamer's points exceed its Might, not when they reach it, and points shared among several beasts must exceed each one's Might (Definitive Edition p. 384). Lab seasons plan the extra season this can take. A taming already finished in a save stays finished.
- **Teamsters count the servants a covenant needs.** The teamsters needed now add the points of the servants needed, as the book's steps do, whether those servants are hired yet or not. A covenant short of servants no longer needs too few teamsters, and servants beyond those needed no longer raise it. The Inspector's working says so.
- **A Major Verditius Inner Mystery is no longer refused below Lore 5.** Houses of Hermes: Mystery Cults only advises Verditius Cult Lore 5 before a Major Inner Mystery, so the Initiation now goes ahead and its season notes the advice. The Lore 3 every Inner Mystery needs is still a must.

### Book of Hours

- **A short wound no longer halves a season's study.** As the book says, a Wound Penalty of -3 to -5 halves the season only when it lasts a month or more. Plan Season now asks with a tick, shown only for a character at that penalty and ticked to begin with: untick it when the wounds heal sooner.

### Gauntlet

- **A covenant's Review names the Covenfolk chapter.** The advice on servants and teamsters, and Add the baseline's people, now name the covenant page's Covenfolk chapter instead of an Inhabitants tab it doesn't have. Move to In Play's question cites Covenants p. 56 for its rate of one Build Point to 10 pounds.

### Glossa

- **A plainer front page for the docs.** The docs site's front page now says what it's for (installing, troubleshooting and the app's own Help) and is laid out like its other pages. A Website tab on every page leads to armarius.apoapsis.me. Install and the help on Remote seats now give the current major version.
- **The help has moved.** The help, the install guide and the FAQ on the web are now at docs.armarius.apoapsis.me, and the old address leads there. The new armarius.apoapsis.me shows what Armarius does and has the walkthrough guides, a page each.
- **The tutorials match the reworked walkthroughs.** Eight tutorial sagas now hold what their guides describe, so each step plays as written: the covenant's founding year, the Verditius brazier's power, the physician's laboratory, the hedge witch's Corpus vis, the woodward's hunting Abilities, the joust's blunted lances, the turb captain's Virtues and the Rhine Tribunal's covenants. The bundled Walkthroughs book is rebuilt.

### Fundamenta

- **Aging & Warping keeps Warping and Decrepitude in range.** The form now refuses Warping Points that would have raised the Warping Score, and a Decrepitude outside 0 to 5, saying why. A saga saved with either out of range opens with the Warping Score worked out from all its points and Decrepitude brought back within 0 to 5.
- **Arts are checked when a saga opens.** A Technique or Form that isn't one of the fifteen Arts, such as a misspelt one in an import or pack, is now reset as the saga opens and listed in the note with the other unknown words. An Art that may be left blank is cleared rather than guessed.
- **Confidence Points can't go below none.** Character info refuses negative Confidence Points, and spending more than a character holds leaves none rather than a debt. A saga saved with negative Confidence Points opens with none.
- **More fixed lists are checked when a saga opens.** A word outside its list in a covenant's Power Level, a place's or Scene's realm, a laboratory's research log, a marriage, a land-shaping project, a canon case or petition, a deep cover, a bound being's bond or a mystery cult now resets as the saga opens, and the note lists it.
- **A knight pays for Superior stables.** Lords of Men keeps a knight's Standard stables free and charges 2 pounds a horse for Superior ones. A landed noble's Superior stables used to cost nothing; now a landed noble, or a lord with no title, keeps only Standard free. Barons, counts and dukes still keep stables up to Excellent free.
- **Long-term Fatigue comes back with the level.** Setting a character's Fatigue from the Health chips or a form now brings their long-term Fatigue down with the levels regained, rather than leaving it behind. A saga saved with more long-term Fatigue than levels lost, or with vis below none, opens with them put right.
- **Seasons are checked when a saga opens.** A season that isn't Spring, Summer, Autumn or Winter, such as a misspelt one in an import or pack, is now reset as the saga opens and listed in the note with the other unknown words. A date that may be left blank is cleared rather than guessed.
- **A siege's escalade and sally show their Event Total.** Next Siege Event asks who leads one, with its Maneuver, Enemy, Size and initiative, and shows whether it can be won. A probing escalade counts only the troops at its wall; the garrison's numbers and walls count only when taking the castle in one battle (Lords of Men p. 114).
- **A siege's event needs no player character.** Next Siege Event's escalade and sally can be led by "(no player character)", for a garrison or besiegers with none of the saga's characters among them. The line then shows no Event Total, and the storyguide says who won.
- **A saga with a word the app doesn't know still opens.** A saga, import or pack holding a value outside a field's choices, such as a book type or an income kind, now opens with that value reset, and a note lists each one. Books that older packs gave the type "Summa" are now Art or Ability Summae.
- **The release steps include the website.** The release script and CONTRIBUTING now end with one more step: setting the new version on the website, whose home page shows it on the card a shared link displays.

### Sodales

- **A player's Atlas offers only what they can do.** At a player's Remote seat the Atlas no longer shows New Map, Edit Map, Place on Map, Set Scale or Remove Map, which only a storyguide may use. Their maps are still there to look over, zoom and, once the storyguide sets a scale, measure.
- **A backup before an upgrade.** A self-hosted saga's server now backs the saga up the first time a newer version opens it, before letting anyone in, named for the version it came from. A restart takes no second one, and if the backup can't be made the server stops and says why. "A newer version" says how to go back.
- **Casting and the lab show their working too.** Cast a Power, the galdor songs, Certamen, Craft by Magic, Cast in a Lacuna and the Ars Goetia draw the standard roll card. A certamen duel is one card for both sides, and its Initiative follows combat's: a botch counts as 0, a tie is rolled again.
- **Covenant, manor and town rolls show their working.** At a Session, Covers, Command the Beast, Sell Finished Goods, the Court Roll, Turbulence, a ship's Stress Check and Ship Combat, Open a Tunnel and the hunt get the standard roll card: each term, the die, the total against the Ease Factor or the other side's roll, and what it means.
- **The Divine and the Church show their working.** Holy and Infernal Influence, saints, baraka, exorcism, petitions, circulating a text and a disputatio's exchanges and Stamina rolls use the standard roll card. An influence roll's verdict is the trait it gives; an invocation says only whether it is heard. A botched disputatio Stamina roll totals no higher than 0.
- **A self-hosted saga's backup holds its pictures.** `admin backup` now puts the maps, portraits and Handout pictures the saga names into the zip, those players sent included, so restoring it brings them back, with no maps folder to copy by hand. A picture missing from the server is left out, and the backup says which.
- **A storyguide's new map reaches the whole troupe.** In a Joined game, a map a storyguide gives the Atlas from a Remote seat goes up to the host, who keeps it, so every seat sees it. If the host doesn't take it, the map stays as it was and you're told why. Players' seats can't add maps.
- **A portrait chosen at a Remote seat reaches the whole troupe.** In a Joined game, a portrait chosen for a character goes up to the host, who keeps it, so every seat sees it. Players choose their own characters' portraits, storyguides those they run. A new portrait is a PNG, JPEG or WebP of up to 5 MB.
- **Every roll shows its working.** A roll from the sheet, a Free roll and each answer to a Roll request get the standard roll card in the Chronicle: the terms, the die, the total against the Ease Factor and the verdict in words (Succeeds, 2 over; Fails by 3; Botch). A hidden Ease Factor's verdicts are the storyguide's alone.
- **Change Save Folder takes your Remote seats along.** Moving the saves now brings each hosted saga's Invites, seats, passcode records and Log, a written Handout's pictures and the crash log, so there's nothing left to copy by hand. While a saga is hosted for players, Change Save Folder asks you to Stop Hosting first.
- **Shared pictures keep their own names.** When two characters have the same portrait, or two maps the same picture, a Handout's Choose a Picture now lists each one under its own name, and the Handout names the picture after the one you chose.

### Illuminatio

- **Long notes no longer hide a creature's Characteristic cards.** What the books make of its kind (As a demon, Magic being...) now has a Nature section in the Traits chapter, so the header keeps to short facts. In a window too short for those, the cards keep their row and the facts are cut short.
- **A quiet close.** Closing Armarius after a sound has played no longer sends a burst of distorted noise through the speakers or headphones: the silence it keeps playing to keep Bluetooth devices awake now stops before the app quits.
- **Every chapter above the season card.** The Advance Season card at the foot of the chapters is slimmer and lies flat in a gilt frame, its medallion beside the date. The chapters always end above it: on a shorter window their rows sit closer together so they all show, and only past that do they scroll.
- **Each season's own sound when the season turns.** Birdsong for spring, wind chimes for summer, crows over a breeze for autumn and a howling wind for winter play as the dial turns, in place of the wax seal; Undo Season plays the season the saga is back in. With Reduce motion on, the sound alone marks the turn.
- **Dandelion seeds and petals on the season dial in spring.** Seeds float upright with a gentle rock among petals in pink, sky blue, buttercup yellow and lilac, the seeds outlined in grey on light themes.
- **A heat shimmer on the season dial in summer.** The gilt leaf, frame and all, ripples sideways in rising waves, strongest at the foot, over a faint warm haze. Nothing falls.
- **Leaves and snow on the season dial.** When the season turns, the dial first shows the season just ended with its weather: maple leaves tumbling in autumn, snowflakes in winter. As the wheel turns, the old weather gives way to the new season's, which keeps falling until the dial fades. Undo Season turns it back, from the undone season.
- **Season weather setting.** A new Season weather box in the Settings window, under Reduce motion, keeps the season dial turning but leaves out its leaves, snow, petals and shimmer when you untick it. It's on until you turn it off, and Armarius remembers your choice on this computer.

### Orbis

- **An ended marriage keeps the dead lord's name.** After End a Marriage and Settle an Inheritance, the Marriages tab named the heir as the husband. Now a lord keeps their name on a marriage once it ends. A marriage that ended before this update still shows the lordship's present ruler.
- **The world turns only the year's stages.** A Rhine pack saga's first Winter offered St Georgen's 1208 and 1214 stages as coming. Now only stages dated in the turning year are offered; an older Pending one waits in Needs You as overdue. The Rhine pack starts both as Happened, and the group and Ahead's chip are now **Stories**.

### Concilium

- **Hibernia's ring-fort Hall is round.** The Hall for a Hibernian Tribunal was drawn as a long oval. Now the covenants sit in rows all the way round the Lia Fáil, inside a round rampart, each covenant's banner on the bank behind its seats. Being taller, it is drawn a little smaller in a short window.
- **A Wizard's War or March on the Docket no longer stops the saga saving.** A Wizard's War or Wizard's March added to a Tribunal's Docket is saved with the rest of the saga, and keeps its kind when the saga is opened again.
- **A Wizard's War waits for its declaration.** A war filed for a later full moon now reads "to come: not yet declared" on the Docket, and says when it is to be declared, until the season of its declaring moon. The month to prepare runs only once the declaration has arrived.

### Peregrinatio

- **Covenants keep their site's aura.** In the Rhine, Provence and Iceland packs, Irencillia, Roznov, the Coenobium Rhodanien and Wormhout had an aura of 0. Imported now, they take their site's: Faerie 1, Magic 4, Magic 3 and Magic 5. A saga that already holds them keeps 0 until you set the aura on the covenant.
- **The Dammërstein starter's stories carry their Tied lines.** Each of its stories now ties the Secrets it uncovers, and more of them have stages, Hildegund's peace with the Court among them. The Serpent Under the Watchtower's Might is Mentem, and a saga started from the starter no longer opens with values reset.
- **Magic Resistance moves with the magus.** It counts the aura where they are, as their casting does: a Divine aura of 4 takes 12. The cast at a glance, Open a Tunnel's target and a blight now count it, the playing Scene's while present, else Current Location's or home's, where before they counted no aura at all.

### Extra Ordinem

- **A folk witch's healing spends its vis.** Cast a Power now takes Healing's Corpus vis, or Animal vis for Animal Healing or a familiar, from the witch's chosen stores, and won't cast without it. Animal Healer, when taken, gives Animal Healing at 1, and the kitchen's Seasons lines count Expert Potion Brewer and use Animal Ken to bind a familiar.

### Castellum

- **Self-hosted updates in one click.** A self-hosted server now follows the newest release, and a UGREEN NAS's Docker app shows it as Updatable. A server set up with a version number keeps it until it takes this release's `compose.yaml` once (Help's "A newer version" has the steps, and how to hold a major). Each image is now signed.
- **Told when your server is behind.** A storyguide joined to a self-hosted saga from a Remote seat now sees a line under who may join, such as "The server runs 5.3.0, and 5.4.0 is out.", with a link to the help on updating it. It needs update checks on, since the server never checks itself.
- **Tidy pictures nothing shows.** `admin pictures tidy` lists the maps, portraits and Handout pictures in the data folder that no saga, saga backup, export or Chronicle names, such as one a player sent whose change never came, with their sizes, and removes them only once you say yes. A picture from the last day is left alone.

## 5.0.0 — 2026-12-05

### Pagina

- **Release no longer asks for an Initiative.** In Ars Fabulosa, ticking Deflecting and then choosing Release left the being's Initiative Total on the form and a Deflecting line beneath it. Deflecting goes with cancelling an effect, so Release now hides both.
- **A canon case names its court properly.** On the Church tab, the words beside a case's heading said "a canon court court" for a case with no court named, "the papal curia court" and "the bishop's (appeal) court"; they now say "a canon court", "the papal curia" and "the bishop's court, on appeal".
- **Hubris and Sympathy Traits show their experience.** Hubris and lasting faerie Sympathy Traits now gain experience by themselves, so their experience shows beside the score; a Sympathy Trait below 0 shows its progress toward the next step. Hubris written with its flavour, such as Hubris (Arrogant), now counts as Hubris on every Lab Total and in More's Hubris.
- **Fewer wounds leave nothing behind.** Lowering a wound count in the Wounds form now takes away plain injuries first and forgets the removed wound's source, stable-roll bonus and first aid, so a wound added later starts as a plain injury. Clearing Incapacitated forgets its rolls' penalties too. This holds for characters, familiars and creatures.
- **Verbosity pass and gender normalization on helper text.** The app keeps no gender for a character, so its labels, hints, descriptions and results now say "they" and "their" instead of "he" or "his", and many say it in fewer words. Rules text summarised from the books keeps the books' wording.
- **Shape the Land in the desktop app.** The covenant's Sources of Income, on its Treasury, now has a Shape the Land button while Transforming Mythic Europe is in play, so a land project can be planned. Before, nothing in the desktop app offered it.
- **Shorter helper text.** The Deeds chapter's descriptions fit one line beside their buttons, and long field labels and hints across the forms say the same in fewer words, keeping their page references.
- **Personality Traits that gain experience.** Tick Gains experience on a Personality Trait and it grows like an Ability, as a Verditius's Hubris does: its XP takes the place of its Score, and the list shows its experience quietly beside the score, as the Abilities list does.
- **Tidier wording.** Titles and wounds take "an" before a vowel ("Add an Armor"), points count as "1 point" and "2 points", numbers you enter say "entered" rather than "typed", templated Abilities read "Area Lore: (Region)", a magic item's fields read "Points for Specialization 1", and asides are set off with a dash.

### Computus

- **Deficient Technique halves for Through the Aegis magi.** The Through the Aegis pack's magi with Deficient Technique now have every total in that Technique halved, Casting, Spontaneous and Lab. A saga that imported them before is repaired when it opens.
- **Brawl specialties and shields by the book.** A Brawl specialty worded "dodging", "kicking" or "punching" now counts. Only a Single Weapon is fought with a shield, so Fist, Kick, Dodge, a dagger, a crossbow or a thrown weapon no longer add one. A specialty naming a shield counts with any weapon fought with it, and against missiles.
- **A Deficient Art halves every Casting Total after the die.** Spells cast in a fight, Open a Tunnel, lacuna casting, Casting Tablets and Bind the Mystical Structure now halve the whole total, die included, and show the × 1/2. The die a spell needs, on the details and fight panels, comes from the halved total.
- **Halved Casting Scores carry a ½ mark.** A Deficient Art's cells show ½ (¼ for both Deficiencies) on the desktop grid, the sheet text, the printed sheet and its Markdown, with a note under the grid naming each halved Art. Before, the note missed most Deficiencies. A halved cell's Formulaic line reads "(score + die) × 1/2".
- **The lab's Magical Focus names the Art it counts.** A Lab Total within the Focus shows which Art counts again, the lowest in the total, which can be a requisite: "Ignem again" for a MuAn(Ig) spell with Ignem lowest. A spell learned from a teacher now finds a Focus by its Arts through its requisites too.
- **The lance on foot and in the saddle.** A lance's main Combat totals row, on the sheet and in print, now says "Lance (on foot, as Long Spear)", as it's wielded on foot. With Ride, the Mounted line adds Initiative and Damage to Attack and Defence, and names the shield fought with.
- **What a pack's Virtues and Flaws name.** A creature's Improved Attack now counts for its natural weapon, and a Flawed Parma Magica halves against its Form, in the packs and in sagas saved from them. A Power Quality names its power, and a Flaw such as Fear asks what it is and shows it as typed: "Fear (spiders)".
- **Printed spells give their own Casting Total.** The play sheet's spell lines, the Grimoire and the Markdown export now show the total the details panel does: a Ritual adds Artes Liberales and Philosophiae, a lower requisite is used, and a halved total carries its ½ mark.
- **Spells within the Magical Focus.** A known spell's Mastery form has a Within the Magical Focus tick for a magus with a Focus, Mythic Blood's included. A ticked spell counts its lowest applicable Art again, a requisite's if lower, wherever it's cast. Mythic Blood's Focus counts in the lab too. The Ex Miscellanea template's stone spells come ticked.

### Book of Hours

- **Accept Vituperation without the roll.** Warping that sets off an infernalist's Vituperation now asks, as Wizard's Twilight does, whether to resist it or accept it without the roll. A hedge tradition's own answer is still rolled at once, and only a magus entering Twilight willingly escapes a Disaster's wounds.
- **Invitations into the Aegis.** Hermetic Works lists those invited into a covenant's Aegis of the Hearth, with who gave each a token. Invite has a participating magus give someone a token, and Revoke takes it back; each writes the Diary. Edit Aegis sets the invited by hand. Recasting, losing the Aegis or setting it to 0 ends every invitation.
- **Players invite into the Aegis as their own magus.** A player who plays a participating magus of a covenant's Aegis has Invite and Revoke on its Hermetic Works without covenant rights, at the host's window or from a Remote seat; the host checks and saves each. A seat no longer sees invitations of characters its player doesn't know of.
- **The Aegis lapses after a Year.** A cast Aegis of the Hearth now ends when the saga reaches the season it was cast, a year on: Advance Season warns the season before, then drops it to 0 with a line in the covenant's Diary. Recasting before then starts a new Year. A typed Aegis with no date never lapses.
- **Cast a Ritual.** A magus casts a Ritual spell they know now, from Known Spells or their laboratory, and the season stays free. The form shows the Casting Total, botch dice and vis before the roll. Casting pays the vis from the magus, laboratory or covenant, takes the long-term Fatigue and any wound, and writes the Diary.
- **Cast a Ritual from a Casting Tablet.** Cast a Ritual also casts from a Ritual tablet the magus, their laboratory or their covenant holds, if they can read it. The tablet fixes the vis, rolls Stamina + Technique + Form + aura, and its own table takes long-term Fatigue and any Warping Points, noting a Twilight check for the storyguide.
- **Cast the Aegis of the Hearth.** Cast a Ritual now casts the Aegis for a covenant, with who takes part. A success sets the covenant's Aegis level and Penetration, and the sheet shows when it was cast and its natives. A new casting replaces the last; a failure leaves it. A new how-to covers recasting it each Winter.
- **Enter Twilight willingly after a botched spell.** When a botched spell risks Wizard's Twilight, Cast a Spell now asks whether to resist it or enter it willingly, showing the new Warping Score. Resist is the default, and closing the question resists too. At a Session the Twilight is a Table roll of its own, after the casting's.
- **Gain Warping Points asks about Twilight after saving.** The Aging & Warping form no longer has an "Enter Twilight willingly" box. Saving points that risk Wizard's Twilight asks the same question as a botched spell: resist, or enter it willingly. At a Session the Twilight is a Table roll with the host's dice.
- **A General spell arrives with its level.** Adding Aegis of the Hearth or another General spell on Known Spells now asks the level, and the magus knows their own version at it. So does a spell learned at creation or from a Twilight, and the book's magi and templates, such as the Criamon, now know theirs at the printed level.
- **Set a General spell's level.** A General spell added from the catalog shows "level not set" on Known Spells, and its Edit sets the level, making the magus's own version at it. Until then it can't be cast, taught or written as a Casting Tablet (once a runaway number of level 1 tablets), nor its Lab Texts copied.
- **Hermetic Works.** A covenant's Projects chapter is now Hermetic Works, on every covenant, between Covenfolk and Laboratories. Its Aegis of the Hearth sits on top with its date, lapse and participants. **Edit Aegis** sets these by hand, and **Cast** opens Cast a Ritual with the Aegis chosen. Edit Covenant no longer sets the Aegis.
- **A character In Creation waits for play.** Advancing the saga no longer gives a grog still In Creation its yearly update, or rolls aging, charges business upkeep or asks after the season of anyone still being made. Advance Season names who is waiting, and their seasons start once they're moved to In Play.
- **Piercing the Magical, Divine and Infernal Veil are in the spell list.** The three related spells the book names beside Piercing the Faerie Veil can now be learned like any catalog spell. The Criamon template and the magi of Through the Aegis know the list's Magical Veil. A saga's own earlier copy stays, with its Mastery.
- **Extra vis for a Ritual.** Cast a Ritual offers extra pawns of the Form's and the Technique's vis beyond the Ritual's own, +2 to the Casting Score and a botch die each. Each Art's pawns, the Ritual's own included, stay within the caster's score in it. A Casting Tablet still fixes its vis.
- **Shaping the land costs its Fatigue.** A season of Shape the land takes each Ritual's long-term Fatigue from the magus, rested away before the next Ritual. Fatigue past unconsciousness leaves a lasting wound. Botch dice count the caster's Virtues and a foreign aura, and a botch never casts but still costs Fatigue.
- **A botched spell warps its caster.** When Cast a Spell botches, the caster gains a Warping Point for each zero on the botch dice, and two or more (one for a Twilight Prone magus) roll for Wizard's Twilight straight away, with the Diary keeping both. No more typing them in by hand.
- **Enter Twilight willingly after a botched season.** When a lab Disaster, a vis study botch or a stabilized Discovery risks Wizard's Twilight, Advance Season asks, a row per magus, before the rest of the season: Resist or Enter. Entering spares a Disaster's wounds; closing resists. A Twilight through Winter spares that year's aging.
- **Cast a Ritual through a Wizard's Vigil.** Cast a Ritual can join other magi in a Wizard's Vigil. Their Vigils must reach twice the Ritual's level; then the caster rolls against its level shared by the members, with a botch die more for each. A botch warps them all, and the casting goes in every member's Diary.

### Florilegium

- **Fixed: broken words in Virtue and Flaw text.** Sixty-two descriptions no longer show words split by the book's typesetting ("specifi c", "refl exes") or stray underscores, and their paragraph and list breaks are back where the book has them.
- **More Virtues and Flaws read like the book.** The long entries from the Realms of Power, True Lineages, Against the Dark and other supplements now have the book's paragraphs and wording, their lists one item to a line, Initiation Scripts set apart, and the Gigantic, Miniature, Figurine Magic and Elysian Ecstasy charts as real tables.
- **Read long Abilities and Boons and Hooks in full.** Hex, Corpse Magic, Chase and the other long entries now show a short summary on the sheet and in the Add lists, and Read in full opens the whole of each, as for a long Virtue or Flaw.
- **Read in full.** A long Virtue or Flaw, such as an Inner Mystery with its Initiation Script, now shows its one-line summary beside the list instead of a wall of text. Read in full opens the whole entry on its own page, from a button in the inspector.
- **Read in full before you choose.** The Add Virtue or Flaw list shows a long entry's summary beside the list, and opens the whole entry to read before you take it, with a Read in full button under the preview.
- **Twelve more Mysteries laid out like the book.** Hermetic Architecture, Geometry, Numerology, Theurgy, Empowerment, Synthemata, Sacrifice, Dream Interpreter, Inscription on the Soul, Invocation Magic, The Lesser Elixir and Living Ghost now read in the book's paragraphs, with headings, spell blocks, examples and tables (the Elixir Levels, Distance Levels and Extended Material and Size), and the published errata applied.
- **Tables in Virtues and Flaws.** Read in full now draws a Virtue or Flaw's table as a real table, starting with Verditius Elder Runes: its runes, trees and Arts in rows, its text in the book's paragraphs, and its Initiation Script set apart. A House Rules entry can hold a table too.
- **More Virtues read like the book.** Sixty-seven long Virtues, from Academic Concentration to Potent Magic, now have the Definitive Edition's wording and paragraphs, with their sidebars set apart under headings, the sample magical foci as lists and Mythic Blood's invocation table as a real table.
- **More Definitive Edition Virtues and Flaws read like the book.** Long Virtues from Priest to Withstand Casting and Flaws from Abandoned Apprentice to Waster of Vis now have the Definitive Edition's wording and paragraphs, with sidebars and examples set apart and Study Bonus's and (Form) Monstrosity's examples as real tables. Sufi asks for a Minor Story Flaw such as Mentor.
- **More Mysteries Virtues read like the book.** Fifteen long Virtues and Flaws from The Mysteries, Revised Edition, among them Names of Power, Spirit Familiar, Vulgar Alchemy and Spell Binding, now come in the book's own words and paragraphs, with headings set apart and Vulgar Alchemy's new Shape and Material Bonuses as a table.
- **Mystery Cults entries read like the book.** Seventeen long Virtues from Houses of Hermes: Mystery Cults, such as Automata, Animae Magic and Bind Curse, now read in full in the book's paragraphs and wording, with their headings, guidelines, Initiation Scripts and tables (Arcadian Travel's trods, Awakening's area sizes, Enchant Casting Tools' effects) set out as printed.
- **Mystery Cults Virtues and Flaws laid out as printed.** Thirty-three more long Mysteries, among them the Criamon Stations, Hubris, Nature Lore, Spell Timing and Reforging Enchanted Items, now read in the book's own words and paragraphs, with their tables, lists and Initiation Scripts.
- **The Mysteries' long Virtues read like the book.** Twelve, among them Dream Magic, Divination and Augury, Celestial Magic and Ascendancy to the Hall of Heroes, now have the book's paragraphs, headings, spells and lists, their wording checked against the page. Divination and Augury's Ceremonial Augury Phenomena is a real table.

### Gauntlet

- **New characters start with interests that fit them.** A new character takes up what its type, House and Virtues and Flaws suggest, such as Dealings with Faerie for a Merinita magus. They follow the character until you save Edit Interests; Restore the defaults hands them back. Saved characters keep theirs. Each walkthrough shows only what it uses.
- **Fixed: the Legendary Power Level's range.** A new covenant's Power Level list showed Legendary as "2500-+ BP"; it now reads "2500+ BP".
- **Personality Flaws give their trait's score.** Finishing Touches now reads a character's Personality Flaws: a Major Flaw's trait of +6 passes, a trait that isn't its Flaw's ±3 or ±6 gets advice, and a Flaw such as Wrathful with no trait is noted. The walkthroughs' Adelheid now has Wrathful +6.
- **Change or remove a Personality Trait or Reputation while creating a character.** The worksheet's Finishing Touches step now lists the character's Personality Traits and Reputations under their headings. Choose one to Edit or Delete it, as on the character sheet; before, the step could only add them.

### Scriptorum

- **`armarius-terminal` is now `armarius-host`.** A Build's console program only hosts now: `armarius-host seats` and `armarius-host admin` work as before, so a script that starts `armarius-terminal` needs the new name. Started with no word it points to the desktop app, and a word it doesn't know, such as `play`, is refused by name.
- **The terminal version is removed.** The desktop is now the one way to use Armarius. Browser and SSH hosting, which served the terminal version to players, go with it: players join through Remote seats. A saved browser host is forgotten on the next start, and saves need no change.

### Glossa

- **How to cast a spell at the table.** A new guide takes a player from a Known Spells row's Cast to the verdict in the Chronicle: the target, who sees the roll, an effect the storyguide confirms, the Condition it leaves, a Ritual, and a botch. It joins the At the Virtual Tabletop guides.
- **How to run an evening online.** A new guide follows the storyguide through a whole evening with Remote seats: plan the Session, host, Begin Session and who's at the table, set a Scene, ask for a roll, Show a letter, then End Session and After the Session. It heads the website's At the Virtual Tabletop guides.
- **How to write and show a Handout.** A new guide takes the storyguide from a letter on its Stationery to the table: Preview it, Show or Share it, let a player write their own, Withdraw a Show, Hide a record shown, and Save it as a PDF. It joins the At the Virtual Tabletop guides.
- **Help catches up.** The Aegis's Invited says a Remote seat sees Invite and Revoke when its player may invite. The Chronicle and Roll from the sheet say a die may be typed in. How to choose a theme has a Light or Dark step. Links say when a link goes, and Tremere's light look is grey limestone with iron-blue headings.
- **How to roll your own dice.** A new guide shows a troupe with real dice how to type them in, from the saga's Who Rolls the Dice to a Free roll, a form and Advance Season's table, with each typed roll's mark and what a Remote seat still leaves to the app. It joins the At the Virtual Tabletop guides.
- **How to read back an evening.** A new guide takes the storyguide from a played Session's evening and Chronicle to Previously On: star what goes in Last time, read it as the Player view or print it, check What Changed on a sheet, and catch up a player at a Remote seat. It joins the At the Virtual Tabletop guides.
- **How to play from a Remote seat.** A new guide follows a player through an evening from their own computer, from speaking and whispering to rolling, acting in a fight and finding what they were shown in their Handouts. It's linked from joining a saga as a player and sits with the website's At the Virtual Tabletop guides.
- **How to set and play a Scene.** A new guide takes the storyguide from a Scene in the library to the end of the evening: load it into a Session, say who's there, set it with or without telling the table its aura, See the map, load another, and end it. It joins the At the Virtual Tabletop guides.
- **A shorter README.** The README is half its old length and says what Armarius does now, including the Virtual Tabletop preview, Handouts, Ritual spells and the Aegis of the Hearth. The step-by-step install guide is now only on the website.
- **The Virtual Tabletop has its own help page.** At the Virtual Tabletop holds the Sessions with the Chronicle and its rolls, the Scenes library and the written Handouts, moved from Saga Content, and a Session's page. On the website it is a part of the help, and How to roll at the table joins its new group of guides.
- **The Tribunal guides follow the Hall.** *Hermetic Politics* and Help's How to hold a Tribunal now answer the roll call in the Hall, hear and vote on each case in The Case, and set the gilds' stances with Blocs. Help also covers grogs In Creation, a goal with no year, exports refusing a folder, and Remote seats and sigils.
- **The tutorials take the guides' dice.** Every tutorial saga now starts with Who rolls the dice set to Entered dice allowed, so you can type the dice a walkthrough gives and get its results.
- **The Covenfolk's scholar goes In Play with no crosses.** Albrecht's steps now set his native language and Confidence, so Move to In Play shows only advice. Making a Magus pictures Creo topped up with **Change its xp**, one row at 28 xp.
- **The Walkthroughs give every die they rely on.** Every roll a guide quotes or builds on has its dice in the text: choose **I'll roll it** and type them in. Rolls whose result doesn't matter say "Roll for me; your result may differ". The tutorial sagas start with Entered dice allowed. The guides also show the current forms and screens.
- **Walkthroughs give a Major Personality Flaw its +6.** In The Walkthroughs PDF, Adelheid's Wrathful and Grete's Compassionate are now +6, as a Major Personality Flaw's trait should be, and both guides cite the rule (Definitive Edition pp. 44, 52). Guide 1's Turbulence and Guide 8's Holy Influence steps also quote the forms' current wording, with new pictures of both.
- **Making a Magus and The Covenfolk say what the screen says.** They name list entries as shown (Affinity with (Art), then Ignem), top up an Art with **Change its xp**, explain a new character's red "Rules broken", and say where a reward and a staffing shortfall show.

### Fundamenta

- **Whole-suite test runs show their progress.** A check of the whole code, which takes several minutes, now prints a short line every 30 seconds while its tests run: how many tests are done of the total, and the time so far. A slow run can be told from a stuck one. Nothing you see in the app changes.
- **Leftover commands cleared out.** Go To, Give, Instill Effect, Use Charge and Use an Effect, which only the old terminal app could offer, are gone from the code. Nothing you see in the app changes.
- **Simpler More menu rules.** The check each More command made for whether you were looking at a record or one of its sections, which only the old terminal app needed, is gone. Every command is offered exactly where it was before.
- **No more hints to press a key.** Notes left over from the old terminal app told you to press e or a. The Planning tab, a grog's yearly update, income, spells, a laboratory's Specialization, the Tribunal meeting and empty lists (petitions, cults, stigmata, marriages, players, scenes and others) now name the button to click, or say nothing.
- **A tidier start.** The private key SSH hosting left in your save folder is deleted as Armarius starts, as nothing uses it now. Moving an older version's saves out of the app's own folder now runs on the first start only, so a save it couldn't move is reported once, not on every start.
- **Test runs share the computer.** Checks of the code on one computer no longer take turns one at a time: each test run uses a fixed share of the processor's cores (four workers for the tests of a change, half the cores for the whole suite), so several can run at once, up to two of the whole suite.

### Sodales

- **A big map reaches a Remote seat over a slow connection.** A seat now waits for a picture in proportion to its size, so a large hand-drawn map arrives instead of being given up after a few seconds. A picture that still runs out of time no longer garbles the seat's connection: the seat connects again by itself.
- **A failed Morale's rally waits for the next Battle Event.** As Lords of Men has it, the losing commander's rally begins the next event, not the one their Morale failed in. It opens that event: the commander's, rolled or typed, or a player character's who takes command, by a roll or a story. A failed rally disorders or routs them.
- **A rally that holds restores a disordered army.** The rally a failed Morale leaves for the next Battle Event, the commander's or a player character's who takes command, now restores a disordered army to steady when it holds, as Lords of Men p. 135 has it; it used to leave the army disordered.
- **A magus can lower their Parma.** In Cast a Spell and Cast a Ritual, a magus who is the target can lower their Parma to receive a friendly spell, which leaves them no Magic Resistance at all. An unconscious magus can't (DE p. 221).
- **Open a Player's Handouts.** With the Virtual Tabletop preview on, the Players list in the Chronicle chapter has a Handouts button: choose a player and it opens their Handouts, their own and everything shown or Shared with them.
- **A rally by in a Battle Event played out as a fight counts as the fight is made.** A player character's rally of a disordered army is rolled or played as the event's fight is made, so the fight starts with the army as the rally left it.
- **A Ritual at the table.** Cast a Ritual posts to the Chronicle at a Session, and a seat casts the same way, paying only vis its player may change. A player's Aegis of the Hearth waits on its roll for the storyguide's Confirm; the storyguide's own is raised at once, and a Strike puts back the Aegis it replaced.
- **Security:** a Remote seat may ask for 40 portraits and maps a minute. Past that the host tells it to wait; the rest appear when the page is opened again after a minute, with no need to reconnect.
- **Fixed: a written Handout saves as a PDF.** A written Handout opened from the Handouts list, a player's own or the storyguide's Preview, now has Save as PDF beside Close, printed on its Stationery as a Show card's copy is.
- **A player acts from an action card.** When it is a fighter's turn, the Chronicle shows the turn to that fighter's player (and to the storyguide), with an Act mark. Act opens the action card: the action, the target, and any spell or magic, and the host rolls and posts the blow. A remote seat acts the same way.
- **Spells from an action card.** A spell cast from a turn's action card fills in its Damage and lands its effects as Next Blow's does. With confirming on, they wait on the blow in the Chronicle until the storyguide clicks Confirm.
- **Advance Season asks for the season's dice.** With entered dice allowed, it lists every roll the season will make, whose and why, each Roll for me or I'll roll it. A Crisis or a lab botch's Twilight follows in a further table. Plan Season's Stress die box is gone, and a saved one is dropped.
- **End Session wraps up the evening.** Once the Session is saved, it offers Close the Chapter for each chapter played, then Confidence for the Evening (a character's More action, once End of Session) for each character cast, one at a time, each with Skip. Played much of it starts ticked for whoever was in a Scene played.
- **An animal's roll says Cunning.** When an animal rolls from its sheet with its Cunning, the roll's card in the Chronicle and its Diary line now say Cunning, as the Roll form does, not Intelligence. The form still remembers which Characteristic it last rolled with each Ability.
- **Damage armour doesn't stop.** A spell's damage can say armour doesn't count: Soak then leaves out the armour's Protection and keeps Stamina, the Form Bonus and the rest. Wizard's Icy Grip, Parching Wind and Curse of the Desert now roll their damage, and the troupe's own spells can tick it on their Effects.
- **Cast a spell at the table.** Cast a Spell, beside Known Spells, rolls a Formulaic or Spontaneous spell with the Scene's aura, Casting Total and Penetration, and posts it to the Chronicle; a seat casts the same way. Its effects land once it penetrates, or wait on its card for the storyguide's Confirm, and a Strike takes them back.
- **Casts show their working.** A spell or Ritual cast at the table gets a standard roll card in the Chronicle, drawn like a sheet roll: the spell and its level, each term of the Casting Score, the die (or "no die"), the total against the level, and the verdict in words (Cast, Cast short, Failed or Botch) with its Fatigue.
- **Catalog spells carry their effects.** 50 published spells now do what their text says when they land: set damage such as Pilum of Fire's +15, named wounds, Fatigue, healing, and lasting Conditions on Soak, Size, combat or Casting Totals. Help's Spell effects page says which spells carry effects and why others don't.
- **Certamen, battles and sieges at the table.** In the Virtual Tabletop preview, certamen, a battle's muster rolls, a siege's events and actions, and a fight's Discipline, Morale and Rally go to the Chronicle while a Session is under way: the host rolls, and each asks who sees the roll. A certamen duel is one roll.
- **A Chronicle chapter, and the evening run from Now playing.** With the Virtual Tabletop preview on, the saga page gains a Chronicle chapter before Saga Management, with the Sessions, Scenes, Handouts, Players and Host for Players. Now playing, atop the Chronicle pane, gives the Session's storyguide Set Scene, Load another…, Show, End Scene and End Session, in the evening's order.
- **The Chronicle line runs the whole width of the pane.** Speaking as and the die now sit above it, Speaking as shows whole names, and the line is set in the same type as a Message. The die's ▾ holds Link a record and Roll Request; with no character to roll for, the die is drawn faint and says why.
- **Type at the table.** The Chronicle pane's foot is one row: Speaking as, a line to type in, a die to Roll, and a ▾ menu for the rest. Enter sends a Message to the Table; `/w Ben: words` whispers, and `/as Aelfric` changes who you speak as. Type `/` for the commands; a mistyped one sends nothing.
- **The Chronicle keeps your clock.** Each entry's time, and the date beside a Handout, are now shown in your computer's own time, not in UTC, so a Session begun at seven in the evening says so.
- **A damaged Chronicle entry no longer breaks the Chronicle.** In the Virtual Tabletop preview, an entry whose contents can't be read, in the Chronicle's file or sent by a host, is passed over: the pane, Read the Chronicle, Handouts and Remote seats show the rest. Entries arriving together no longer draw a card twice in the desktop's Chronicle pane.
- **Entering dice at a Remote seat.** Where the saga lets dice be entered, a player at a Remote seat types their own d10's face for a Free roll, a form's roll or a Roll request answer. The host checks it and marks the roll as entered by them. Blind rolls stay the storyguide's; fights and Advance Season stay the app's.
- **A battle's Morale and rally rolled from the sheet, with your own dice.** A Battle Event names the losing commander and rolls their Morale; their rally and a player character's are rolled too. Each is rolled or entered, and posted to the Chronicle at a Session. A commander with no sheet still has their totals typed.
- **Your own dice for hedge magic, galdor and Certamen.** Cast a Power, the galdor songs, Certamen, Craft by Magic, Cast in a Lacuna and Ars Goetia now offer I'll roll it, at a Session too, and nothing changes until the last die is in. Cast a Power and the galdor songs lose their own Die field.
- **Your own dice for the covenant, manors and town.** Command the Beast, Open a Tunnel, selling goods, the Disguise and Court Rolls, Turbulence, ships, The Hunt and Area Lore now offer I'll roll it, at a Session too. Selling and the Disguise Roll lose their own die fields.
- **Your own dice for Faerie, the Byzantine customs and the mysteries.** Ars Fabulosa and the faerie bargains, Spirits and Names, Divination, Astrology, Dream Working, Hubris, the Byzantine customs and the mystic paths now offer I'll roll it, at a Session too, and nothing changes until the last die is in. Dream Working loses its own die fields.
- **Your own dice for gaining Warping.** Warping Points gained in Edit Aging & Warping, and a powerful effect added among Constant Effects, now offer I'll roll it for the Wizard's Twilight or Divine Ascent they set off, the Dice choice showing only while the Warping sets off a roll. The Diary marks Twilight's entered dice wherever they were typed.
- **Your own dice for pre-play aging.** A new character's Roll pre-play aging and Use the Grogs Aging Chart now offer I'll roll it, opening a table like Advance Season's: a row for each year's aging roll, any Crisis following on, or for each decade's apparent age. The Diary marks each die you typed.
- **Your own dice for an experimental Script.** Experiment on a Script now offers I'll roll it for the Extraordinary Results and validity dice, marking the dice line with who entered them. A result that already denies the Virtue skips the validity roll, and at a Session the roller must be able to roll for both Mystagogue and Initiate.
- **Your own dice for the faiths and the schools.** Invoking saints and baraka, Holy and Infernal Influence, Confidence through Sin, exorcism, petitions, Disputatio and Circulate a Text offer I'll roll it, at a Session too. An Ordination plan loses its die box, and a die typed there is dropped on load: Advance Season's dice table asks for it.
- **Your own dice for a tomb's Overcome It.** On a trap, talisman or ward, each look for it and each character's roll now offer I'll roll it. At a Session each roll goes to the Chronicle naming the character and the trap or ward; the diary marks a typed die, and the last step shows the whole account.
- **A Tribunal debate played round by round, with your own dice.** Each round, each side chooses its Attack, Defense and testimony, and the storyguide may set modifiers; each side's dice are rolled or entered, then posted to the Chronicle at a Session. Nothing is drawn by lot. Next round and End debate carry it on, also from the Meeting chapter.
- **Your own dice for war, tournaments and the sheet.** Raise Allies, Roll Deployment, Morale and Rally, a siege's actions, Melee Events, House Acclaim, Reputation Rolls, the sheet's trait Roll, Take Harm and Recovery Roll now offer I'll roll it, at a Session too, and lose their own die fields. Each Recovery and Stamina die says whose roll it is.
- **Every die entered.** Who rolls the dice, in Saga Settings, is The app rolls, Entered dice allowed or Every die entered. Under Every die entered each roll asks for its dice: Advance Season's table opens at once, with Let the app roll the rest this time, and Free roll and `/roll` ask too. A change mid-Session is noted.
- **Security:** every message a Remote seat can send now has its own limit a minute, or the host records why it needs none. A Remote seat that names a Session, an open record or a Show's picture by a malformed name is now refused rather than taken as naming nothing.
- **Fights in the Chronicle.** In the Virtual Tabletop preview, a fight begun during a Session posts to its Chronicle: the order of blows, each blow, how it ended. Players read a creature they don't know as "a creature" and see no foe's figures. Start a Fight sets one on the Scene playing; a Blind blow is the storyguide's alone.
- **A goal's year can be left blank.** A goal of a score to reach in Notes & Goals saves with its "By the end of" box empty, and emptying the box on an edit clears the year, instead of asking for a whole number.
- **A plain page, and links in a Handout.** A written Handout can be drawn on a fourth Stationery, a plain page for notes. It can also link up to 20 records: each one's name goes into its text, and Preview from the Handouts list draws that name as a link to the record, for a reader who may open it.
- **Handouts drawn on their Stationery.** The Handout form's Preview shows a written Handout as players will get it, unsaved. It is drawn on its Stationery: ruled vellum, a folded letter under a wax seal, or a proclamation in a gilt frame, with its illuminated initial, flourishes and pictures.
- **Share a Handout.** A written Handout now has an owner and stays a live page. Its owner gives each Player Reads or Edits, from Share or the Handout's form; others aren't told it exists. A player's Handouts list starts with those they own or are given. During a Session, the Chronicle tells Players newly given one.
- **Healing by where a wound came from.** A healing effect can name the wounds it reaches: injury, disease, poison or deprivation. The Chirurgeon's Healing Touch no longer heals a wound from poison or disease, Gentle Touch of the Purified Body now heals one, and the troupe's own spells can tick theirs on their Effects.
- **Hide withdraws the Handouts a Show made.** In the Virtual Tabletop preview, Hide from the Players on a record you have shown names the players who hold it as a Handout, with "Withdraw their Handouts too" ticked. Ticked, they no longer read it.
- **Previously On starts with Last time.** It reads the last played Session's Scenes, outcomes noted and Shows, as the players saw them. On that Session's page, the storyguide stars a line in The evening to add it, such as a roll that turned the night, or unstars one to leave it out.
- **Other dice on the line.** `/roll 3d6+2`, `/roll d100` or `/roll d%` rolls dice as other tabletop games write them, for a quick number the rules don't give. The host draws every face, and the card shows each one and the total. Anyone may roll them, in character or out.
- **The troupe's own spells carry effects.** The saga's own spells and a magus's invented spells have an Effects list: Damage, a Wound, Fatigue, Healing or a Condition with its changes to totals, each on its own form. They land in a fight or at the table as a catalog spell's do.
- **Past Sessions at a seat.** A Remote seat reads any played Session's Chronicle from Sessions or the Session's page, with no Session under way: the host sends what that player may see of it, as on the evening itself.
- **A Personal spell in a fight lands on its caster.** A fight's Cast a Spell offers the caster as a target for a Personal spell and aims it there, so it no longer rolls against a foe's Magic Resistance. The caster's own Parma doesn't stop it, and one aimed at anyone else is refused (DE pp. 221, 303).
- **A Remote seat's pictures and its sync no longer cross.** A portrait or map arriving while the seat checks for changes now waits its turn, so the check no longer finds the saga unreadable, or loses the connection, because the two read each other's replies.
- **A big picture no longer freezes a Remote seat.** Portraits and maps now come from the host while you go on playing: the page shows a placeholder and draws the picture once it arrives, and a picture Handout opens at once saying its picture is on its way.
- **Fixed: saving in Play as.** A player's own change saved while playing as them no longer warns that only the storyguide can change "saved_by". When a save does take something back, the warning names it in words, such as the character or "the saga's own settings".
- **Played follows the Chronicle.** Once a Session has been begun, End Session decides whether it was played: its Edit shows Played without a tick box while it's under way and after it ends. In the Virtual Tabletop preview, ticking Played on a Session never begun asks first, since it has no Chronicle.
- **Players write their own Handouts.** A player's Handouts list starts with Write a Handout. From the list a player edits, Shares or deletes their own, and edits one they were given Edits on. The list also filters by About and Owner.
- **Preview a saved Handout.** Choose a written Handout in Saga Content's Handouts and click Preview to read it as the players will get it, without opening Edit, on its Stationery. It shows it to no one and changes nothing, with or without a Session under way.
- **Print any Handout.** In the Virtual Tabletop preview, any Handout you open on the desktop, from your Handouts or a Show card, has Save as PDF. A written Handout prints on its Stationery, sealed on its last page; a record on the printed sheet's page; a picture under its title. Choose US Letter or A4, then where.
- **A quicker Roll from the sheet.** The Roll form opens Quick; the Advanced pill adds Other modifiers, For and Who sees it, and is remembered. Untrained Abilities sit under Untrained…, the Specialty shows for the chosen Ability, the Die is two tiles, and The roll at the foot adds it up as you choose.
- **Security:** A Remote seat is no longer sent the season-record lines of characters, covenants, laboratories or places it may not read. Previously On's chapter casts leave out characters the players don't know of yet, and with more than one storyguide, a storyguide's recap leaves out the seasons of another storyguide's hidden characters.
- **A healing spell's aid lasts its Duration.** Purification of the Festering Wounds and the Soothing Balm of Telesphorus leave a Magical aid Condition that counts only on the Recovery rolls their Duration lasts through, and ends with the season. The storyguide can mark one Kept up when its caster renews it.
- **A spell cast again refreshes its Condition.** Casting the same spell on a target that already holds its Condition now starts that Condition anew instead of adding a second, so two castings of Gift of the Bear's Fortitude no longer give Soak +6. Different spells still add up, and striking the second casting gives the first back.
- **The Ríastradh ends at Unconscious.** A character in the warp-spasm whose Fatigue falls to Unconscious leaves it, and the app says so, whatever took the Fatigue: a fight, a spell, a Ritual, the Health chips or a season's work. Wounds alone, even Incapacitating, keep it, and taking the Fatigue back doesn't bring it back.
- **A confirmed Ritual's Diary line says what landed.** With the storyguide confirming spell effects and no Session under way, a Ritual cast at a target used to keep "for the storyguide to confirm" in its Diary for good; once confirmed, the line now says what landed, or that nothing did.
- **A Ritual's Diary no longer heals too soon.** With the storyguide confirming spell effects and no Session under way, Cast a Ritual's Diary line said its target was already healed before the storyguide confirmed it. It now says the effects are for the storyguide to confirm, as a fight's do, and so does Cast a Spell's result.
- **A Ritual's effects, and Personal spells.** Cast a Ritual asks for the target of a Ritual with effects, so The Chirurgeon's Healing Touch heals, once it penetrates. A Personal spell starts aimed at its caster, is refused at anyone else, and their own Parma no longer stops it.
- **Roll from the line.** `/roll stress +7 ef 9 for climbing the wall` makes a Free roll for the character you speak as, and the line says who will see it first. The storyguide's `/request`, `/show` and `/scene` open Roll Request, Show and Set Scene.
- **Roll from the desktop sheet.** Roll wasn't offered on the desktop's character sheet. While a Session is under way, a d10 now follows Traditions by Abilities, sits beside the chosen Ability's score, and sits in the chosen Characteristic card's corner (R rolls it too), each opening Roll on what's chosen.
- **Find a Scene's Place and Regulars faster.** A Scene's Place is now chosen from a list by name, filtered by covenant, Place or regio level, each level under its Place; choosing one still fills in its aura and realm. Its Regulars are listed by name too, and filtered by kind, and a character by type or covenant.
- **Security:** a Remote seat's spell or Ritual leaves a Condition or aid only from a spell one of its Player's characters can cast: a Formulaic spell they know, or a Ritual they know or have on a tablet to hand.
- **Security:** a Remote seat's spell or Ritual effects aimed at a character its Player can't see are refused exactly as for one that isn't there, so the reply no longer tells them the character exists.
- **Security:** a Remote seat leading a Session Shows only a record, story, written Handout or picture its Player may read. Anything else is refused exactly as something that isn't there, so the reply no longer tells them it exists, and a record a seat was only shown stays its storyguide's to Show.
- **The storyguide's die for invoking a saint stays secret.** Invoke a Saint and Invoke Baraka roll the storyguide's die in secret again, as the book has it: a player is asked only for their own die and sees only whether the saint or forbear answers. The storyguide rolling sees both dice.
- **Fixed: a Remote seat reaches a played Session.** The Troupe's Session cards now open the Session's page, so a player at a Remote seat can read a played evening's Chronicle back.
- **Fixed: a Session's page follows Now playing.** A Scene set or ended from the Chronicle pane's Now playing now shows on the Session's page at once, instead of still reading as Prepared.
- **Shared files wait their turn on Windows.** When the host and the Storyguide's window could reach a Remote seats file at once, Windows might refuse one of them for an instant, and the action, a backup included, failed instead of waiting. It now waits as it should, and gives up only on a folder it truly can't write in.
- **A Show gives live Handouts.** In the Virtual Tabletop preview, a Show gives the players shown Reads on a Handout, read as it stands, so a later fix reaches them. A record or picture shown gets a Handout of its own, with the Secrets ticked shown beneath it. Withdraw takes back that Show's Reads. Older Shows keep only their titles.
- **Show a written Handout.** In the Virtual Tabletop preview, choose a Handout in Saga Content's Handouts and Show it to the Table or chosen Players. They keep it in their Handouts, drawn on its Stationery on the desktop, and the kind filter offers Written.
- **Shown windows are let go once closed.** A Show's Handout or picture, and a Scene's map, are now cleared away when you close them, instead of staying behind for the rest of the session. Withdrawing a Show closes only that Show's own window, and leaving the table closes any still open.
- **Who you play tonight, playing solo.** A solo saga's Session form has a second step, Who You Play Tonight: tick any of the saga's characters you play that evening. Cast at a Glance, Print the Cast and a loaded Scene's Present start from them, and your rolls for them start Public instead of Blind.
- **Speak as your character.** Speaking as, at the foot of the Chronicle pane, chooses who your Messages are spoken as: a character you play tonight, a shared grog you look after, or yourself, out of character. The storyguide may speak as any character or creature. It follows the sheet you open, and the card shows the character's name.
- **Conditions and healing spells.** A spell can leave a Condition, such as Slowed, whose changes count on the target's totals while it holds; the storyguide ends it, or its Duration does. A Diameter one ends after 20 rounds of its fight, or when the fight ends. A spell can also heal a wound or add to Recovery rolls.
- **Spell effects.** A spell's damage, named wound or Fatigue lands in a fight once it penetrates or hits. The new house rule The storyguide confirms spell effects, on by default, offers them for confirming first. Next Blow fills in the spell's Damage, and striking a spell's blow from the Chronicle takes its effects back.
- **Stop Hosting lets the port go.** On Windows, a stopped host's port could stay taken for a moment after Stop Hosting finished, so Host for Players straight after might say the port was in use. Stop Hosting now waits, two seconds at most, until the port is free.
- **Take Harm on anyone at a Session.** Harm falls on a character whatever state they're in, so at a Session Take Harm is no longer refused for an Incapacitated or Unconscious character. The storyguide may Take Harm on any character, and a player on a character they play tonight, but never on one someone else plays.
- **The evening.** In the Virtual Tabletop preview, End Session keeps an account of the evening on the Session: each Scene set, Roll request, roll, Confidence spent, outcome and Show, by Scene. A Session's page shows it as The evening, each reader seeing only the lines they could see on the night. Struck rolls, withdrawn Shows and Messages leave no line.
- **Type the dice you threw.** I'll roll it asks for a whole die at once: type its face, and a 1 opens a box for the next throw, a first 0 one per botch die. It's offered during a Session too, and lines with typed dice end "(entered by" and who typed them. A fight's die is typed too.
- **Your own dice everywhere else.** Ligatures, the apothecary, investments, the Great Elixir, careers, the Gauntlet, charters, Hermetic projects, the Winter Roll, fair income, ships and the Great Library offer I'll roll it instead of die fields. Lab Planning's Die and Horoscope die go to Advance Season. At a Session, Roll for me checks every character a roll draws for.
- **The Ríastradh, Dream Magic and the Living Ghost as states.** Enter or Leave a State, beside Health's buttons, holds the Virtue's state as a Condition. While it holds, the sheet and every roll drop the penalties the Virtue ignores: Fatigue, and the body's wounds too for a Living Ghost or a dream traveller.
- **Players act for their own fighters.** In a fight at a Session, each turn belongs to the player of that character, a shared grog's Steward, or the storyguide. Next Round plays the storyguide's turns and stops at a player's. Edit Fight can hand the shared grogs to another player for that fight.
- **Begin Session shows who is at the table.** It lists each Player coming, with their Remote seat connected, not connected, or no seat, and offers Host now when the saga isn't hosted and someone coming has a seat. A warning only: Begin still starts the Session.

### Illuminatio

- **Filter Abilities, Boons, Hooks and Shape & Material bonuses.** Adding an Ability offers Category and Book filters; adding a Boon or Hook, Tier, Category and Book; choosing a Shape & Material bonus, Book, and typing a bonus's words, such as "heat", finds it. Each list runs A to Z.
- **Add and heal wounds with one click.** On the desktop, clicking the Light, Medium or Heavy box on a character's, familiar's or creature's Health section adds one wound and saves it. Hover over a box with wounds and click its small −, or right-click the box, to heal one. The penalties follow each click.
- **Who takes part in an Aegis.** The Aegis' Who Takes Part picker, in Cast a Ritual and Edit Aegis, now filters by Covenant and, while a Scene plays, by those In this Scene. It opens on the covenant being protected and, when any of its own are there, on those present; clear either to pick anyone.
- **Find the saga's own spells by their source.** The Book filter on Saga Content's Spells, Known Spells and every spell picker offers each of the saga's own sources by its title, beside the books, so choosing one lists the spells that cite it.
- **Cards, Help and pages that read more easily.** A card's facts are short label and value pairs that wrap whole. Help keeps its lines to a readable width, centred, with keys and code in the data face. Short text loses its drop cap, Looking Ahead spreads across the page, spine titles are larger, and tooltips are in italics.
- **Cast from a spell's row.** Each Known Spells row has its own Cast, in the column that held Shared, opening Cast a Ritual or Cast a Spell with the caster and spell already chosen. The inspector now says whether an invented spell is shared with the saga.
- **A character's header lines up with the page.** The portrait is much larger, over the list of chapters. The Characteristic cards run from there to the window's right edge, their Characteristics button and the bookmark ending the name's row. Choose one row or two rows in Manage; a narrow card shows the books' abbreviations.
- **Creation points beside the card you're editing.** While an In Creation character's Characteristic card is edited, the inspector shows the points spent and left as the score changes, with any warning, never refusing the score. A character's all-in-one Edit beside the cards now shows only In Creation; In Play, change one card at a time.
- **Edit a Characteristic on its card.** Double-click a Characteristic card on a character's, familiar's or creature's sheet, or press Enter or F2 on it, and type the new score there: Enter or clicking away saves, Esc cancels, Tab moves to the next card. An In Play character's or a familiar's change asks first.
- **Click a Characteristic to read it.** On a character's, familiar's or creature's sheet, clicking a Characteristic card shows it in the inspector: what the book says it is for, its score and page, and on a character the Aging Points in it and the point that will lower it. An animal's Cunning card describes Cunning.
- **Chosen, disabled and status look different.** The filter chip on show is filled, not only recoloured. A greyed-out Edit or Delete is plainly faint, its icon too. A status such as Unhurt or Always is a soft label that can't be clicked, and a Saga Setting's value is a dropdown under its name, which no longer squeezes it.
- **Clearer rules, season words and setting values.** In every theme and House, the Diary timeline's words read clearly on each season's colour, a Saga Setting's chosen value is no longer faint in Tremere or Flambeau, rules under headings and around tables show on dark pages, and the Warping and Decrepitude dials' empty track is visible.
- **Pages fit a short screen.** On a window under about 800 pixels tall, a page's header shrinks: the name has its line beside it, the portrait is 48 pixels, the Characteristic cards sit in one row and Advance Season is one line. The chapter rail is as wide as its longest label; a longer one ends in "…".
- **Delete several books at once.** A covenant's Library and the Armarium have a Delete Several button beside Change Owner: tick the books, and one confirmation names each with what deleting it alone would warn of.
- **Dialog titles and buttons that agree.** A list's Add opens a form titled "Add a Clause" or "Add an Effect or Item", whose button says Add; an Edit's button says Save; a refused Add reads "Can't add a Work", with the reason below. What an empty field means ("Rolled", "n/a") shows inside the field, not in its label.
- **Empty sections say what goes there.** An empty section names what it holds and, where you may add, what adds the first, as in "No Favours yet: Add adds the first." Every section's heading looks the same, Battles, Fights, Sieges and the Laboratory's Seasons included.
- **Familiars and creatures share the character's header.** Their symbol sits in a frame over the list of chapters, the Characteristic cards run from there to the window's right edge, and their Characteristics button sits at the end of the name's row, staying lined up on resizing. Their Manage chapter offers the same one row or two rows.
- **Filter chips stay where you clicked.** Clicking one filter chip after another, such as a story's kind in the saga's Stories, only filters the list: it no longer opens the first story in it, and the chip you clicked keeps the focus.
- **Filter chips wrap instead of widening the page.** A row of Show chips too long for the window, such as a covenant's History on a laptop, now goes on to a second line under the first chip, so the chapter no longer scrolls sideways.
- **Filters say what's wrong and keep what they can.** A Level from above its to lists nothing and says so. A remembered book only Show everything offers returns when ticked, spell page included. "Clear the filters" appears once one is chosen.
- **Fold the Inspector away.** On the desktop, the Inspector's **›** folds it to a thin strip on the right edge, as the Chronicle pane folds, and the page widens. Click the strip to open it again; it pulses when something is shown in it while folded. It stays as you left it on every record's page, on this computer.
- **Lists in forms make room for each entry.** Adding to a list in a form, such as a Scene's Regulars or who goes on a journey, gives the new entry a row of its own and grows the window to hold it, until the fields scroll; the entries no longer pile up under the Add, Edit and Delete buttons.
- **Filter guidelines, activities and spell templates like the rest.** Choosing a spell guideline offers Technique, Form and Book, still headed by Form; one the Definitive Edition prints too is found under either book. The activity list keeps Type, Book and Recent, Book now a drop-down. Start from, when inventing a spell, adds Add a spell's filters after From.
- **The Inspector says something before you click.** On the desktop, the Inspector no longer sits on a stock line until you choose something: it shows a short summary of the page, such as a character's age and laboratory, a covenant's aura and people, or the season and how many are recorded on the Seasons page.
- **Cast from Known Spells.** Cast a Spell and Cast a Ritual now sit side by side on their own row under Known Spells' Add, Edit and Delete, each opening on the chosen spell when it's the kind it casts. Share Spell has gone: the Shared tick in an invented spell's Edit form still shares it.
- **A laboratory's books get Add, Edit and Delete.** The Books section in a laboratory's Stores works like its Lab Texts: a book added there is kept in the lab, and Edit and Delete act on the card clicked.
- **Search Lab Texts, the Armarium and the Custodia.** Each has the spell pages' filter bar, on both front-ends: a search box, a count, Clear filters, and its own filters (Kind, Arts, Level and Readable only; Holder and Type, such as Talisman). Two holders of one name are two choices. The filters come back the next time the app opens.
- **Filter a laboratory's Virtues and Flaws; Shape & Material from books in play.** Adding a laboratory Virtue or Flaw offers Type, Tier, Category and Book filters. Shape & Material lists bonuses from books in play, each with its book and page. Show everything lists the rest, marked with why, for these and for Abilities.
- **Smaller legibility fixes.** Focus rings sit outside a card's edge; "New" cards take Tab, Enter and Space; a card's status no longer blocks its click. Players see locked switches as they stand. Summaries skip what their header shows. "Write a Handout" is "Add a Handout". Enter presses Save after clicking a card. Players' Seasons Recorded shows what they know of.
- **A long name no longer squeezes the portrait.** On a character's or familiar's sheet the portrait always keeps the rail's width. When the name row runs short of room the buttons beside the name wrap first; after that the line under the name, and then a long name itself, end in "…", and hovering over them shows the whole.
- **Mark Incapacitated or Dead with one click.** On the desktop, clicking the Incapacitating or Dead box on a character's, familiar's or creature's Health section marks it, and clicking again clears it. Marking Dead asks first, in case of a misclick; clearing it doesn't. A click changes nothing else.
- **Menus drop from their button.** A short choice of what to do next, such as Add's Weapon, Armor or Item, drops from its own button, even when asked by a key. Import's duplicates, Emergency Savings, deleting a story with chapters and changing a portrait ask a plain question; Enter on a duplicate takes Skip, not Cancel.
- **Steadier type on the desktop.** Field labels, buttons, captions and column titles share one size in the book face, so captions, buttons and column titles are a little larger, hints are easier to read, and figures in tables share one plain face so they line up. Cards and pages keep even spacing.
- **Every page and dialog sets its type from one scale.** Small captions and labels are larger and easier to read, figures in tables, the Laboratory's Arts grid, typed numbers and drop-down choices share one clear face, and gaps and margins come in a few even steps. Dialogs open at one of three widths.
- **Pickers that fit and find.** Filters wrap when they don't fit; one with a single value is left off. A search lists names first. Show everything heads what's not offered, saying why, also for a Mythic Companion's status or House Virtue. "Any" capitalises only game terms ("Any Form", "Any type"); Start from says "Any source".
- **Every list to choose from works the same way.** It opens in its search box, saying what it searches ("Search spells by name or Arts…"). Up, Down, PgUp and PgDn move while you type, F3 shows everything, and one key clears the search. Pickers share one size. Books' None is F4.
- **Spell pickers name the saga's own sources.** In Add a spell and the other spell pickers, a saga spell that cites one of the saga's own sources ends its row with that source's abbreviation, as Saga Content's Source column does, instead of "Saga".
- **Pickers remember their filters.** A picker opens with the filters it had last time while the app is open, so adding a second Ignem spell needs no filtering again. The search starts empty each time, nothing is saved, and each player's seat remembers its own.
- **Every portrait is the same shape.** The frame over the rail is now always 4 wide to 5 high, a painted portrait's shape, on characters, familiars and creatures, full or compact. A picture of another shape is cropped to fit, a tall one keeping its top so the face stays in view.
- **A character's portrait keeps its width.** On a laptop the portrait over the rail was squeezed to a strip, most of all in the Houses' themes. The buttons beside the name now wrap when the row is short of room, **Characteristics** sits after **Edit**, and the portrait is never under 120 pixels wide.
- **Questions and Find, tidied.** Hide an Entry offers its catalog's own filters. An empty list says what to do: tick Show everything, clear the filters, or what is missing.
- **Record pages open faster.** Every page with chapters now builds only the chapter it opens at, and each other chapter the first time it is turned to: a large covenant opens in about a tenth of the time and comes back after an edit in a seventh, and a character's page comes back in about a quarter.
- **Filter a list of mixed records by kind.** A picker of records of several kinds lists them A to Z with a Kind filter: Who Goes narrows to Magi, Companions or Grogs, and Edit Combatant to Creatures or Other figures too. Entries such as Type a name... stay on top, in italic, under any Recent ones and a thin line.
- **Filter neighbours and Handouts on the same bar.** The Region's neighbours and Saga Content's Handouts have the spell pages' filter bar on both front-ends: search, count and Clear filters, with Tribunal, Region, Kind and Story. The search and filters survive a save; the filters come back next launch. Two records of one name are two choices.
- **The Region stays put when you switch views.** Choosing By place or By kind in the Region no longer throws the page far down to the New Neighbour card; it stays where it was, with the chip you clicked still chosen.
- **The Region chapter fits the window.** On a laptop the saga's Region chapter no longer scrolls sideways or cuts off the New Tribunal card: Neighbour cards now sit two across, and each Open Story has a row of its own.
- **Spell pickers leave out saga spells whose source is out of play.** Add a spell, the worksheet, the library, a lab plan's Start from and Learn a Cantation no longer offer a spell of the saga's own citing a saga source that is out of play, as Saga Content already did. Show everything lists it, marked "(source not in play)".
- **Set Fatigue with one click.** On the desktop, clicking a Fatigue level on a character's, familiar's or creature's Health section sets it at once, with no form, and saves it. The Fatigue button has gone from the character's and familiar's Health sections.
- **Spell lists that keep what you look for.** Find shows a known spell the filters hid; with none left, the details clear. General spells stay listed at any Level; known ones go by their learnt level. No spell is learnt twice. A search finds each word typed, names first. Show everything appears only when needed.
- **Filter the spell pages too.** Saga Content's Spells and a magus's Known Spells have the same filter bar as Add a spell: search, Technique, Form, Level, Type (Ritual or Formulaic), Book, a count and Clear filters. The filters you choose come back the next time the app opens.
- **Filter the spells you add.** Add a spell has a filter bar: Technique, Form, Level from and to, Type (Ritual or Formulaic) and Book, a count and Clear filters. Spells are headed by Form in the book's order. Show everything adds spells from books out of play, never one already known; a search finding nothing says how to widen it.
- **Tables keep drawing after a page changes.** Going back to a saga from a Session's page, or closing the Chronicle, could leave a table unable to draw its rows and fill the terminal with errors. Each table's ruling now goes with its table.
- **Tooltips you can read again.** Hovering a record link on a page, a form's fixed value or many other labels showed the tooltip in a black box with dark text. Every tooltip is now drawn on the theme's own paper and ink, in every theme.
- **Every viewer wears the app's frame.** A shown picture, a shown record and a Handout open with the app's title bar on the theme's paper. A picture or record has its title as a heading, once; a Handout's stays on its Stationery. Each has **Close** at the bottom, and a large picture shrinks to fit a short screen.
- **Filter the Virtues and Flaws you add.** Every Virtue and Flaw picker has the same filters, listed A to Z: Type, Tier, Category and Book, each finding an entry under every category or book it's printed in. In the Add list, Show everything lists what's not allowed or out of play, saying why.
- **You can see where Tab is.** Whatever Tab lands on, cards too, wears a ring in the theme's heading ink until the next click. Tab goes through a page's chapters, the chapter, the Inspector, then the header and the window's buttons. Enter or Space opens a card. In a form, Alt and a label's underlined letter jump to its field.
- **The Creation Worksheet looks like the sheet.** On the desktop each step's rail entry shows its whole name with a coloured mark, its buttons sit beside its heading, budgets read as the sheet's labelled fields, and checks are set in the book's face. The Inspector names the next step to work on.

### Orbis

- **A story opens on its Overview.** Its Summary and latest chapter sit beside Where it stands (lead, movement, clock, stage reached, next), with the records it involves as cards under them, the lead first; Open or a double-click goes to one. The latest chapter's season opens the Diary. Stages keeps only its list.
- **A story's lead.** Edit Story's Lead picks a record the story involves, or a typed name, and the story's page links to it; an older threat's antagonist becomes the record of that name. Who a story concerns it now involves, so Connections list it under In stories. Changing a story's kind keeps what its stages say.
- **Edit what a story involves from its Overview.** Click a card to choose it and see it in the Inspector; Add Link, Edit, Delete and Open sit on the Involves heading. A story has no Links chapter now, and its favours, when it has any, show on the Overview.
- **Bookmarked stories under Stories.** On The Troupe, a bookmarked story is kept under a Stories group of its own, after Neighbours, drawn with the Stories chapter's card, where it used to be filed among the neighbours. Stories you've already bookmarked move there with nothing to redo.
- **Every neighbour opens on its Overview.** A lord, town, church, faction, place or custom shows its Summary and Arms beside what its kind works out, then its links as cards, with Add Link, Edit, Delete and Open. What links to it and its stories follow as cards. Found Here is gone: Standing holds its Attitude, if any, and Favours.
- **Links go with their record.** A vis store spent or moved to nothing, a base covenant's replaced placeholders, and a book, familiar or possession an update leaves out or brings back under another id now take the Links to them off, as Delete does, so no Overview keeps a Link it can't show.
- **Old Links to nothing are mended.** Opening a saga now drops any Link whose record is gone, left by an older save, and the next save keeps it that way. Links to records still there, and Links of no kind, stay.
- **The Region's filter keeps hidden places hidden.** A player is offered a region or a Tribunal's lands on the Neighbours' bar only where they know of every place on the way there, so a known lord at a hidden glade no longer gives away where it lies. A region holding only a story isn't offered there either.
- **Open stories become Stories.** A Story Event in a covenant's Diary, an experiment's story, a Disaster and Suggest a Story each start a Story in the saga's Stories, saying who it concerns. Take Up the Tale and Resolve work on any story; a told story leaves the list. A Diary line opens its story. Older open stories load as Tales.
- **A player never learns how a story moves.** To a player every open story shows as Waiting, with no next stage, no search by its lead and no count of stories not yet begun, and a Remote seat's copy no longer carries how a story moves, its delay or whether it has begun.
- **Secrets Part of a story.** A Secret can be Part of one or more stories, chosen on its form. A story's page gathers them as **Tied lines**, by record under its In the Saga words, with **Reveal** for that record's storyguide. Players see only revealed lines; another storyguide's hidden lines show as a count.
- **Stages give away Secrets.** A stage's Gives away picks Secrets of the records its story involves, tying each to the story. Recording the stage's outcome offers those not yet revealed, ticked, to reveal on Save, with a line in the troupe's Diary. The players never see what a stage gives away.
- **Stories as cards.** The Stories chapter shows each story as a card, two across, in place of the table: its kind and state, its lead and its next stage, and its kind's icon (a feather for a Tale, a skull for a Threat, an open door for an Opportunity). Twelve are drawn, then Show n more draws the rest.
- **Stories get a chapter of their own.** The saga page's Stories chapter, after The Region, holds Story due (the story whose next stage comes soonest, whatever the filters) and the stories' list with its filter bar and New Story card. The Region keeps its Tribunals and neighbours. Filters you kept on the stories stay kept.
- **A story's Involves.** A story's links are headed Involves, and Add Link offers a neighbour, a place or a laboratory as well as the other records. Every record it involves lists the story under **In stories** in its Connections. Linked from finds links to factions and places however made. An older threat's place becomes a link to it.
- **Find stories by region and by what they involve.** The Stories chapter's filter bar adds Region (where anything a story Involves lies, such as the Black Forest) and Involves (any one record a story Involves, such as a lord or a covenant), and Clear filters clears them too.
- **Threats become Stories.** The Region lists its Stories apart from the neighbours. Each is a Tale, a Threat or an Opportunity, and waits for the troupe or moves on its own by dates, along a track or by omens. Filter them by kind and state, or add one with New Story. Older threats load as Threat stories.

### Concilium

- **A Hall for each Tribunal.** The Meeting's Hall is drawn as its book describes: the Rhine's arches, Transylvania's horseshoes round a dais, the Levant's ring in a walled courtyard, Stonehenge's tables before the Praeco's and Quaesitor's platform, and Hibernia's ring-fort round the Lia Fáil. A Tribunal on the core rules chooses its Hall in Edit Tribunal.
- **A seat for every sigil.** The Hall seats each voting sigil. A sigil another magus holds (**Sigil held by**, **Sigils held**) sits with its holder. A seat the customs bar from the vote stays, faded, and says why. Hibernia's ambassadors and Stonehenge's Redcaps sit together, and the Grand Tribunal's delegates by their Tribunal.
- **Security:** A Remote seat can no longer give its magus a voting sigil they didn't cast before, whether by ticking "Holds own voting sigil", clearing "Has challenged for their sigil", or changing their House, parens or sigils held. The host's saga decides, so a Tremere's sigil comes back only by a certamen won or a parens dead.
- **Each sigil is cast on its own.** A Tribunal vote follows each magus's proxy directions, standing view, bloc (such as a Rhine gild) and covenant; set a proxy in a magus's Tribunal section. The storyguide can flip a seat, set a covenant's counts or a bloc's stance, and mark a betrayed proxy. Owners may disown a free proxy's vote.
- **A botched debate roll scores no higher than zero.** At a Tribunal debate, a botched Initiative, Attack or Defense die now cancels the speaker's scores, testimony and the storyguide's modifier, as the book says, instead of adding them to a die of 0. Penalties below zero still count. The round's line marks the botched total.
- **One section per case.** The case in hand has its own section on the Meeting: its debate, an attack to a row with each hit in bold and its speaker swelling, then its vote. **Roll the debate** plays it out. At a case, **Hold** opens no form: it rolls the debate or holds the vote as it stands.
- **Quick hold, and Hold unattended.** Quick hold takes every Meeting step that needs no choice as it stands and stops at the first that does. Hold unattended holds a whole Meeting no player magus attends, saving each step, with the book's defaults where a step changes who votes, and says how each case ended.
- **Secret ballots and sherds.** A Tribunal on the core rules may tick Secret ballot in Edit Tribunal: the Hall then shows only the tally, and players' Remote seats get the counts alone. The Greater Alps' ostracism is now held at the meeting, and the Theban ostrakismos counts its sherds and votes again on a draw.
- **The Hall, redrawn.** The Meeting's Hall is an amphitheatre: one wedge per covenant, gold For, crimson Against, dashed while undecided. Point at a wedge for its covenant; click a seat or wedge to see it in the inspector. The Praeco and speakers stand on the floor, a tally bar counts the vote, and a swayed shield turns over.
- **The roll call plays in the Hall.** Each covenant answers in turn, its arms and the hall's count shown below (Skip ends it). Click a seat to mark its magus absent, or a wedge to set its proxies, the Quaesitor's ruling and any credential; seats out of the vote fade. With nothing chosen, the inspector shows what's in hand.
- **A step bar over the Meeting.** The step in hand stays on top with Hold and Abandon; the Order of Business is set out by day, each step held, in hand or to come. Forms and the case in the inspector open in one line, with **What happens** for the rest. The vote table lists each covenant once.
- **Transylvania elects its Praeco.** With the seat vacant, a Transylvanian Tribunal's meeting now holds an election on its first day, as Against the Dark has it, rather than leaving the seat empty. A socius or a colona may not stand, and the one elected becomes Praeco only with the Prima of Tremere's approval. The minutes say who was elected.
- **Hold unattended says the Alps sherds weren't counted.** At a Greater Alps meeting, Hold unattended counts no sherds, so no one is ostracised; its closing lines, and the Chronicle during a Session, now say so, so you know to enter any exile your story calls for in the Tribunal's Ostracism list.

### Peregrinatio

- **The Dammërstein starter's stories, retold.** Each of its nine stories is now a Tale, Threat or Opportunity, led by its record and Involving the places and people it touches. The two threats' Secrets live on their records, and each stage Gives away what it uncovers. No story or Diary line tells the players a Secret any more.
- **Book creatures and characters name their Choices.** A Quality or Virtue from a book pack now names its power, weapon, group or focus as the stat block prints it: the Drac's Greater Power is Gift of the Drac. The walkthroughs and the Dammërstein starter do too. Optional Choices, such as a Magical Focus's Arts, come later.
- **The packs' stories arrive linked.** A story imported from a book pack now Involves the place it plays out in and the faction behind it, and its antagonist is the record of that name where the pack has exactly one, so the story's page and the In stories list on each record show the links straight away.
- **The Rhine Tribunal's stories, retold.** Each Guardians of the Forests story is now a Tale, Threat or Opportunity, led by the record the book names and Involving every record tied to it. Secrets about a covenant, magus or place live on that record, Part of the story, and where a stage's clues lead to one, that stage Gives it away.

### Vestes Domuum

- **Badge words that read on their badge.** The words on a solid badge, such as a Free tier, a familiar power's Level or the current Fatigue level, now read clearly in every theme, light and dark. Where the page colour was faint on the badge, the words take a shade that reads; the badge keeps its colour.
- **Bjornaer, Ex Miscellanea and Jerbiton by night.** With the switch on Dark, these three Houses keep their own colours: a bear's pelt by night in pale pine and deep ochre, the lake at dusk in pale mist and dark lichen ochre, and a Byzantine hall by candle in pale lilac and deep mosaic teal.
- **Bonisagus, Guernicus and Mercere by night.** With the switch on Dark, these three Houses keep their own colours: Durenmar's library after dark in pale lapis and dark gold, the court by lamplight in pale indigo and bronze, and a Redcap waystation at night in rose-red and deep woad.
- **Ex Miscellanea by night: an initial that stands off the page.** In the dark Ex Miscellanea theme, a name's illuminated initial is now quartered in a lighter lake slate and a grey-green lichen, so its ground shows plainly on the dark page and the gold letter stands clear of both. The light theme is unchanged.
- **Ex Miscellanea by night: mist in long streaks.** The dark Ex Miscellanea theme's lake mist now lies over the patchwork in long, faint streaks of fog, not the round glows that showed as stray ovals. The light theme is unchanged.
- **Flambeau, Tytalus and Diedne by day.** With the switch on Light, these three Houses are drawn in their own light colours: Flambeau on pale parchment smudged with soot and charred at its edges, Tytalus on sea-washed slate after the storm, Diedne's palimpsest on scraped pale vellum. Each keeps its texture and mark, and prints in these colours on plain white.
- **Tremere, Criamon, Merinita and Verditius by day.** With the switch on Light, these four Houses are drawn in their own light colours: Tremere's war room on pale limestone, Criamon's cave mouth in sunlit sandstone, Merinita's wood at midday on birch, Verditius's workshop on ash and clay. Each keeps its texture and mark, and prints in these colours on plain white.
- **Headings and gilding told apart in four Houses.** In dark Criamon and light Bonisagus, Mercere and Bjornaer, headings and the accent (rules, frames and marks) now differ in lightness as well as hue: Criamon's frames and rules deepen from lamp amber to bronze, Bonisagus's gold and Mercere's woad lighten, and the headings of those two and Bjornaer darken a touch.
- **Light or dark, for every theme.** A Light | Dark switch beside the theme in the Settings window draws the whole app light or dark, and Scriptorum and Scriptorum Dark are now one Scriptorum. Your saved theme opens as before. A sheet printed on the theme's paper follows the switch; on plain white every theme prints in its light colours.
- **Marks that stand out in every theme.** Mastery stars, Confidence and Fatigue pips, wound boxes, filled bars, map pins, the hall's called seats and scales, and lit borders now stand out on every page and card in every theme, light and dark. They take the theme's frame colour, a shade deeper or lighter where faint; frames are unchanged.
- **Mercere by night: a dusky blue and faint folds.** The dark Mercere theme's blue frames and rules are a softer slate blue that sits on the warm dark page, a chosen row is a quieter slate to match, and the letter's folds are faint creases that no longer rule the page like a grid. The light theme is unchanged.
- **Illuminated initials across the Societates.** Ex Miscellanea and Jerbiton now open a name or a passage on the same small illuminated initial as Flambeau and Tytalus, light and dark: a gold letter on a ground quartered in the House's pigments. Every House of the family sets its initials alike, and no initial is cut off at its edges.
- **Switched-off controls look switched off.** A drop-down, check box, option, text field or spin box that can't be changed is now drawn faint, as a disabled button is. So are the die beside Speaking as while you may not roll, and the Host for Players window's page names while it can't be used.
- **Tremere by day on grey stone.** Tremere's light page is now a grey limestone with a hint of blue, a shade darker, with iron-blue headings, so it reads less like the pale drafting paper of a record In Creation.
- **Tremere by day's rust reads on its stone.** Tremere's light rust is a touch deeper, the same rust, so its words stay readable on a panel or a chosen row, and its marks still show on a card, In Play and In Creation.
- **Tytalus by night: a sea-slate page and flat mist bands.** The dark Tytalus theme's page is the same sea-washed slate as by day, darkened, and its sea mist drifts in long, flat, pale bands instead of round dark and pale smudges. The light theme is unchanged.
- **Hints readable in every theme.** Labels, grey hints and rust-coloured words now read clearly on panels, cards and chosen rows as well as the page, in every theme, light and dark, In Play and In Creation. Only faint colours moved, a shade darker on a light page or lighter on a dark one, each in its own hue.

### Castellum

- **The self-hosting guide's test command works.** In "How to self-host a saga", the command for testing as the app's user now runs the image the compose file pulled, instead of an image name no host has.

### Folia

- **A file name alone goes in the exports folder.** Export, Export Saga, Export a Cult, Export Pack and Export as Markdown now write a name that isn't a full path, such as `notes`, to the exports folder, where each form's own file starts, not the folder the app was started in. Each refuses a folder alike.
- **Export a Cult names its file after the cult you pick.** With File left blank, the file is named after the cult chosen, not always the first one, so exporting a second cult no longer replaces the first cult's file. A name you type is kept whichever cult you pick.
- **A drive in an export's File no longer crashes the form.** Typing just a drive or a root, such as `C:`, `C:\` or `/`, into the File of Export, Export Saga, Export Pack, Export a Cult or Export as Markdown is now refused as a folder, asking for a file name, instead of stopping the form part-way through typing.
- **An export warns before replacing a zip.** When Export, Export Saga or Export Pack carries pictures, the line above Export now warns when the `.amm.zip` it writes will be replaced, and Export and Export Saga name that zip. None warns about a `.amm.json` of the same name, which such an export leaves alone.
- **Export as Markdown asks for a file name.** Giving a folder as the file to write now says "That is a folder: add a file name." instead of writing a file named after the folder beside it.
- **Printed bold text is truly bold.** Bold headings and figures in a printed PDF now use the real bold face of the app's fonts. Before, on Windows they printed in the plain weight, and elsewhere they were faked by printing each line twice, so text copied from them came out with doubled letters ("Whhaatt hhaappppeenneedd").

## 4.16.0 — 2026-11-25

### Pagina

- **Fixed: a blank Covenant Role broke Covenfolk.** Saving a companion or specialist with Covenant Role left at "(none)" made the covenant's Covenfolk chapter fail to open, and the saga couldn't be saved. A blank role, Gift or Linked Ability is now kept as empty, and a saga that already holds one opens as it should.

### Computus

- **Fixed: Certamen's "whichever Art is better" now chooses.** It always attacked with the Technique. Now, each round, it compares the magus's Attack with each Art, less the rival's Defense against it, vis counted, and attacks with the Art that comes out higher, the Technique on a tie.

### Book of Hours

- **An apprentice can serve in the laboratory before learning Magic Theory.** A helper without The Gift and Magic Theory serves as a servant: that season the lab gains half their Intelligence (rounded up) in Safety, +1 Aesthetics and +1 Mentem Specialization, and they still gain Exposure in Magic Theory. The Assistant list marks them "(servant)".
- **Fixed: reinventing the Lesser Elixir no longer spoils a digestion.** A season reinventing the Lesser Elixir is laboratory work, so a Philosophic Alchemy digestion settled in the same laboratory now runs on beside it instead of being spoilt as if the alchemist had left.
- **Deficiencies warned of before an Opening.** Planning to open an apprentice's Arts now names, in warning colour, every Art where the master's score is under 5 and the Deficiency it will give, with the master's score. The sheet's This Season and the Advance Time question say the same, and the Diary lists them once the season is played.
- **Fixed: a parens teaching his own apprentice no longer pays the Gift's penalty.** A magus with Parma Magica, at any score, extends it over his apprentice, so a season he teaches or trains them loses nothing to his Gift. The season's working shows the waived line and cites the rule (DE p. 270; Apprentices p. 43).
- **Fixed: Philosophic Alchemy was missing on the desktop.** A magus with Philosophic Alchemy now finds it under A Season's Work on his Planning chapter, to settle or abandon a digestion.

### Gauntlet

- **Fixed: a Craftsman grog from the template passes the worksheet.** Grogs gives the Craftsman Single Weapon, but none of his Virtues lets him learn Martial Abilities at creation. The template now puts that xp into Brawl instead, and its text says where it differs from the book. He can still learn Single Weapon in play.
- **Fixed: a Gifted child's one Supernatural Ability passes the worksheet.** A Gifted companion who spends Later Life or Tradition Training xp on one Supernatural Ability, without the Virtue for it, is no longer told it's an Ability they may not learn. The check that The Gift allows only one still warns when there are two.

### Glossa

- **Walkthroughs that match the app.** Every step of the Walkthroughs PDF was played through in the app and corrected where the two disagreed, with new pictures. It names every amount to spend, gives Kaspar's childhood its own section, and walks A Knight's Life's joust and melee step by step. Bold and red text copies cleanly, and pictures are sharper on a phone.
- **Fixed: tutorial sagas that didn't match their guides.** Each tutorial saga holds what its guide asks. Leandro has every Art at 5, his House and a single-Art Magic Theory specialty. Sir Aimery can joust, Adelheid's wand is her talisman, Scintilla's Soak is -2, and every tutorial magus has The Gift, Parma Magica and a House Virtue.
- **A lordship renamed with its heir.** Settle an Inheritance suggests the record's new name when it carries the dead lord's: Sir Gauthier of Montbrun becomes Aymar of Montbrun, and the Diary notes it. Keep the name, change it, or blank it to keep the old one. The new lord leaves the Household's Heirs, and the rest stay in order.

### Sodales

- **Roll a fight's dice yourself.** Turn on Entered dice allowed in Saga Settings, and Next Blow and Next Round ask Roll for me or I'll roll it. I'll roll it asks for each d10 in turn, both sides', saying whose roll it is and why. Nothing changes until the last die is in, and the dice are marked entered.
- **Roll a siege's and an agent's dice yourself.** With Entered dice allowed on, Next Siege Event, Impress, Set a Task and Resolve the Task offer I'll roll it too, asking for each die by name, supplies rolls included. Help has a new page, Rolling your own dice.

### Illuminatio

- **Fixed: a fight's result reads right for any side.** It used to say a side "win the fight" even when the side was one knight. Now it reads "The fight goes to Sir Aimery of Vaux", which suits a side named for one person or for many, on the fight's page, in The Blow, in its chronicle and in the Diaries.

### Concilium

- **Fixed: Hold works with no step chosen.** On a Tribunal's Meeting chapter, Hold was greyed out until a step was chosen in the Order of Business. It now holds the step in hand when none is chosen: the roll call before the meeting opens, then each step in turn.

### Peregrinatio

- **Fixed: pack characters built to the creation rules.** Converted Fourth Edition magi now take their House's free Virtue and a native language at 5, generated Jerbitons their free Virtue, and un-Gifted Redcaps are companions with the Redcap Status. Grogs' Flaws are Minor. People the books print only in part are sketches. Each pack's Assumptions page names any printed block kept short.

## 4.15.0 — 2026-11-22

### Computus

- **No Fatigue means no Fatigue penalty.** A creature with the No Fatigue Quality now takes no Fatigue penalty on its totals, as Realms of Power: Magic says, and the Ability catalog now knows which Abilities can't be used without experience.

### Book of Hours

- **Harvest vis by hand.** A new saga setting, off by default, stops vis sources filling the stores by themselves. In its season, each source has Harvest: say who went, the pawns and what happened, and the Diary keeps it. A source left ungathered is lost for the year. The terminal can now settle a contested vis source too.
- **A book's library, in one block.** A summa's or tractatus's details end with its covenant's library in that subject: the research bonus and, with the Large Library rule, the Holding (its Level and Quality) and what this book adds to it, or why it adds nothing. A book a magus keeps says it isn't in the shared library.
- **The Library by subject.** The Library can list its books a subject at a time: each Art and Ability with its Holding, best summa, books and research bonus, greyed where there's no summa. Choosing one shows what studying it gives, what each book adds, and each magus's season of reading. The desktop remembers which view you chose.
- **Research counts the shared library only.** A covenant's research bonus, its encyclopedias and its research aids now come only from the books the covenant itself owns. A book a magus keeps, or keeps in a laboratory, still shows in the Library but no longer adds a research subject, an encyclopedia tractatus or a research aid.
- **Vis sources waiting.** With Harvest vis by hand on, advancing the season lists each vis source nobody has gathered yet. Tick the ones the covenfolk gather now; the rest are lost for the year, and Cancel leaves the date so you can harvest by hand first. A downtime run gathers them all itself.

### Scriptorum

- **Closing a window while it fills in.** Closing a picker, Help or the creation worksheet while it is still filling in no longer crashes.
- **The key bar keeps up after a window closes.** In the terminal version, closing a window quickly, such as a new record's creation worksheet or a dialog, could leave the bar of keys at the bottom stuck on the wrong keys until you reopened the saga. It now always follows where you are.

### Glossa

- **Reporting a bug.** New issues on GitHub open as a Bug report or a Feature request form. A bug report asks only what happened, the steps and the version, with one Anything else box for where it runs, error text or a rules page; security problems go to a private report, and questions and ideas to Discussions.
- **The README lists every feature.** Its table now has Self-hosting, Printing and exports, Your data and upkeep, and App updates, each feature headed by its plain name as What's New is, and it says where to find the version you have.
- **How to report a bug.** Help has a new guide, How to report a bug, under Getting help on the website: where the version and `crash.log` are, and why to attach an Export of the records involved rather than the whole saga file, since issues are public.
- **Where the version shows.** The README and the security policy now say where the version really shows: the desktop app's title page, the terminal app's title bar, and Help's About page.

### Fundamenta

- **The changelog from fragments.** Each change now adds a short note of its own, and a release gathers them into this page. What's New shows released versions only, without an Unreleased section.
- **Form checks cover the Chronicle.** The checks that drive every form now count a Session's Chronicle as well as the saga, so a form that rolls must write nothing when cancelled or refused; rolling from the sheet is checked this way.
- **The Chronicle pane keeps its own wiring.** What feeds the desktop's Chronicle pane (the host's file watched for a seat's rolls, a seat's entries from its host, a damaged Chronicle said once) now lives beside the pane rather than in the main window, and is tested on its own. Nothing changes in how it works.
- **Flaky tests in CI.** The checks on GitHub run a failed test once more on its own; one that passes then is flagged as a flaky test on the pull request instead of failing it.
- **Every Delete says what else it changes.** Deleting a character, Familiar, laboratory, covenant, creature, neighbour, Tribunal, book, Session or Player now ends its confirmation with counts of what goes, what is emptied and what keeps the name, such as "Goes: 1 charter seal, 2 map pins". It shows no names, and leaves history out.
- **Deleting a record leaves nothing pointing at it.** Whatever named a deleted record lets it go: charter seals, ships' crews, links, map pins, season plans, a faction's roster and the rest. Favours, a neighbour's ruler, a marriage, a device's maker and a book's author keep its name, and played Sessions keep who was there.
- **Each kind of Chronicle entry is described once.** Its line, its typed words, whether it can be struck and how the pane draws it live in one place. On the desktop, a Roll request's answer or outcome that comes while the pane is collapsed now counts on its strip like any new entry.
- **Flaky tests fail the checks.** The checks rerun a failed test alone, by its exact name, even one with spaces; a test that fails and then passes alone now fails the checks too, and is listed to be fixed.
- **Form checks catch a form that saves on opening.** The checks that drive every form again confirm that merely opening one changes nothing in the saga.
- **Security:** Ids in files coming in must be plain names (lowercase letters, digits, `_` and `-`). A saga file whose ids aren't plain is refused when it's opened, so a file can no longer name a saga or portrait outside its folder. An import gives a record with an odd id a fresh one, with its links kept.
- **Security:** Supplements that add to a Tribunal pack, and Mystery Cult files, are now checked as they're read, like every other file coming in. One of the wrong shape is refused, naming what is wrong, before any of it is applied. A saga that couldn't be opened again is never saved: its file stays as it was.
- **Security:** Files coming in are read within limits. A saga file, export, content pack or Mystery Cult file over 50 MB, or nested too deeply, is refused with a message instead of filling the memory or stopping the app, and so is a zip that would unpack past that. A picture over its limit in an export is left out.
- **Lab work, family by family.** Enchanting, familiar work, building a laboratory, taming and decoding Lab Texts are each worked out and applied by one entry of their own, and unfinished work is carried into next season in one place. Nothing a season of lab work does changes.
- **Steadier line endings.** The repository now says its files keep Unix line endings on every computer (Windows scripts keep their own), so a change no longer shows up as a different file on another machine.
- **Every More action in one place.** Each action the More and New menus offer is now written down once, with where it appears, when it's offered and what it does first, and the menus and pages of both front-ends read it from there.
- **One answer to what's on show.** The desktop and the terminal now work out the record you have open the same way, so its name, what More offers on it and who else has it open can't disagree between them.
- **One reading of the Chronicle.** Which entries you read, which call a collapsed pane, whether you may answer a Roll request and how an answer shows are now worked out in one place, the same on the host's computer and at a Remote seat, and tested to agree. Nothing changes in how it looks.
- **One way to act at the table.** Rolls, Confidence, answers to a Roll request, Messages and form rolls now go through one interface, whether made on the host's computer or from a Remote seat, and the host handles a seat's requests in one place. Nothing changes in how they work; tests check both sides give the same answers.
- **One command to prepare a release.** `tools/release.py` checks that `main` is ready, gathers the changelog's entries into the new version, sets the version and runs the release's tests, then says what to commit, push and tag. Releases come weekly, on Sunday.
- **The terminal and the desktop act alike.** New records, exports, Set Up Research Library, Found a Covenant Here and about thirty other actions now run the same steps in both. In the terminal, a new covenant gets its Tribunal and package fields, and Set Up Research Library walks through the subjects one at a time.
- **Saves that can't be written are said, not a crash.** In the terminal, a change the saga's checks refuse (in the library, or when the date moves) now says it wasn't saved and keeps your copy, as everywhere else. When another copy moves the season, the terminal says so too.
- **Test runs take turns.** When several copies of the code are being checked on one computer, each run's tests wait for the one before to finish instead of competing for the processor, which made them stop at their time limit or fail at random.
- **One main branch.** Development now happens on `main` alone: changes go straight into it through pull requests, each release is a version tag, and the help website is rebuilt only when a version is released, so it always matches the latest release. A change to the docs alone gets a quicker set of checks.

### Sodales

- **Arrange your Handouts.** In the Virtual Tabletop preview, give a Handout your own title, pin it to the top, or file it in a folder. Filter your Handouts by folder, Session, kind or Story, and search their titles and words. Your arrangement is yours alone: no one else sees it.
- **Preview (off by default): Messages and Whispers.** While a Session is under way, anyone at it can send the table a Message, or Whisper to people they choose, from the Chronicle pane or the terminal. The storyguide sees every Whisper, a record named can be linked for those who may open it, and nothing sent can be taken back.
- **Preview (off by default): the Chronicle at Remote seats.** With Virtual Tabletop (Preview) on at the host, each seat is sent the Chronicle of the Session under way, only what its player may see, and rolls through the host. A seat on an older version is asked to update. A Blind roll for your character pulses your collapsed pane.
- **Preview (off by default): Show.** While a Session is under way, its storyguide can Show a record or a saga picture to the Table or chosen Players, from the host or a Remote seat. Each gets a Show card that opens a copy made as the players read it then, which never changes.
- **Every roll shows its dice.** Every roll the app makes now shows its dice in one wording: a stress die's doublings worked out and its botch dice, a typed die marked as typed. Rolling forms, Advance Season, aging and Twilight, fights, Certamen and sieges all use it, contested rolls show both sides, and the Chronicle shares it.
- **Handouts you keep.** In the Virtual Tabletop preview, every Show leaves a Handout with each Player shown, kept across Sessions, newest first; showing the same thing again adds a dated copy. Players open theirs from any character they play, and the storyguide reads any Player's from Players. A withdrawn Show leaves every list.
- **One rule for who rolls.** Every roll at the table now keeps to the same rule: a player rolls only for the characters they play tonight, only the storyguide rolls Blind, and a character who can't act rolls nothing, Table roll forms included. A storyguide's Free roll now starts at Blind, as their other rolls do.
- **Scenes.** Build Scenes once and reuse them: a place whose aura fills in, the actors usually there, a story, a map and what to show. Load them into a Session's page in order, before you begin or on the night, each time with its own list of who is present. A Prepared Scene can move to another Session.
- **Preview (off by default): rolling from the sheet.** While a Session is under way, a character's Abilities and Characteristics offer Roll: the host adds the scores, a Specialty and the wound and Fatigue penalties, and shows how. Spend Confidence after a roll, and the storyguide Strikes a roll rather than cancelling it.
- **Preview (off by default): Roll requests.** The storyguide calls for chosen characters to roll, Blind by default and with an Ease Factor they may keep to themselves. Each player answers with one click, rolled at the host from their sheet, and the answers gather on the request's card with room for what came of it.
- **The Scene's aura and who is present.** While a Scene plays, its aura starts casting forms, and Roll from the sheet or a Roll request on a Supernatural Ability, with a foreign realm's botch dice. Players' forms use it only if you told them. Those present start a Roll request's ticks and a Show's recipients.
- **Your pane pulses on the host's word.** At a Remote seat, the collapsed Chronicle pulses for an entry because the host says it's for you, not because your copy guesses, so a seat and the host's computer always agree. A Roll request offered to your character now pulses it too.
- **Preview (off by default): a Session's Chronicle.** With Virtual Tabletop (Preview) on in Settings, a storyguide can Begin and End a Session. Its Chronicle records every roll with each die face, Public, Private or Blind, and is kept beside the saga and in its backups, to read from the Session's row.
- **A page for each Session.** Open a Session from the Sessions list to see it on a page of its own: when it is, whether it's planned, under way or played, its storyguide, who's coming and who plays whom, with Edit, Cast at a Glance and, with the Virtual Tabletop on, Begin Session, End Session and its Chronicle.
- **Set and end a Scene.** While a Session is under way, its storyguide sets a Scene from the host or a Remote seat: everyone gets a banner with its title, its place as they know it and its map, and the aura only if you tell them. Now playing tops the Chronicle pane. Players' copies no longer hold the Scenes.
- **Show what they found, and reveal it.** In the Virtual Tabletop preview, the Show form lists the record's Secrets not yet revealed: the ones you tick go into the players' copy. Tick **Also reveal** to make the record known and reveal those Secrets this season, each with its Diary line, as Reveal does. Unticked, only the copy carries them.
- **SSH players' copies end cleanly.** The host keeps track of each player's copy of the app reached over SSH. When it shuts down, it ends each one and waits for it to stop, instead of leaving them to stop on their own after it has gone.
- **Preview (off by default): Table rolls.** While a Session is under way, the rolling forms a scene calls for, from a Personality Trait roll to Cast a Power and faerie bargains, roll on the host and post every die and their result to the Chronicle. You choose who sees each, and a Remote seat draws its dice from the host.
- **Less travels with a Whisper.** A Whisper sent to Remote seats now carries only its recipients' names, which its card shows, never their Player ids. Your computer holds no more about who a Whisper is to than you can read on it. The host keeps the whole record, as before.
- **Take a Show back.** In the Virtual Tabletop preview, the Session's storyguide can Withdraw a Show, from its card or from More on the Session. Its card then reads Withdrawn, no player can open its copy again, and a copy open now closes. On the desktop a Show's copy opens in a window of its own, as a picture does.
- **Written Handouts.** Write letters, proclamations and pages ahead of play, in Saga Content's Handouts: a title, a Stationery, text with headings, centred lines, an illuminated initial, a flourish and up to four pictures, who found it, where and its story. The list narrows to one story. They're yours until shown and travel in a saga's export and a Content Pack.
- **Large maps reach the troupe.** A map's picture may now be up to 25 MB in an export and on the troupe's Remote seats, so a hand-drawn regional map is no longer left out as missing. Portraits keep their 5 MB limit.

### Illuminatio

- **Preview (off by default): the Chronicle pane.** With Virtual Tabletop (Preview) on, the desktop docks a Session's Chronicle on the right while it's under way: a card per roll with each die face as a tile, a Free Roll, and a strip it collapses to that counts what came and pulses once for a Blind result.
- **Deleting fights and sieges.** On the desktop, each fight and siege card on Conflicts now has Edit and Delete, as battle cards do, and a fight's or siege's own page has Delete beside Edit. A player's seat sees Conflicts without the buttons that play or change them.
- **What a player can change on the desktop.** A player opening a creature's page no longer crashes. A player no longer sees Edit and Characteristics on another player's familiar, or Begin Project and Choose the Sources on a covenant they may not change.

### Castellum

- **Seeing it in UGOS's Docker app.** The self-hosting guide's UGREEN NAS steps say how to add a saga started from the command line to the Docker app's Projects, so you can start, stop and watch it there, and why it never shows as Updatable.

### Folia

- **A Player copy keeps unknown records' names to itself.** Print to PDF and Export as Markdown on a Player copy no longer name a record the players don't know of, such as a character's covenant, a familiar's master or a laboratory's owner: the sheet reads "(unknown)" instead. Player view's pages do the same; the Storyguide copy still names them.

## 4.14.0 — 2026-11-15

### Folia

- **Player and Storyguide copies.** Printing a character asks the host or a storyguide whether it's a Player copy or a Storyguide copy, starting at the Player copy each time. A Player copy leaves off every Secret not yet revealed and anything the players don't know of; a player always gets the Player copy, with their own character's notes and goals. The full record now prints the character's Secrets, each marked revealed or not, and the player's notes and goals.
- **A new order for the full record.** Page 1 is the Characteristics, Personality Traits, Abilities and Combat & Condition; the Virtues and Flaws follow; then a magus's Hermetic Background and Arts, the story and diary, and last the Grimoire, each spell in full and never split between pages. The Spells in the Grimoire option is gone: the full record always gives each spell's description, and the play sheet a line each.
- **A play sheet.** A character can print as a play sheet, about a page for a companion or grog and two for a magus: Characteristics, Virtues and Flaws by name, traits, Abilities, Combat & Condition, then the Arts, Casting Scores, Raw Vis and the spells a line each.
- **Less empty paper.** Sections now run on to the next page instead of moving whole: tables between their rows, the Virtues and Flaws down their columns. The Abilities are set in two columns, the Arts in three, and the Arts start a new page only when little of the page is left. The Combat box stays with Weapons and Equipment. Raw Vis keeps lines to pencil in, and the familiar's box is short and points to its own sheet. A magus's full record takes about half the pages it did.
- **Covenants, laboratories and familiars laid out for paper.** They now print as a record laid out for the page, like a character, instead of a picture of the screen: real text you can search, nothing cut off at the edge or shortened with "…", and every history entry, diary entry and book. Each asks for a Player or Storyguide copy and a background like a character. Colour no longer carries meaning on paper: the Lab Totals are numbers with the best in bold, and a turned-off Specialization is struck through. A table's long words now wrap onto a second line instead of shrinking.
- **Printing in a theme.** Print options have a Theme: each magus (with their laboratory and familiar) in their House's colours, or any theme by name. The page takes the theme's colours and paper, with the House's mark beside the title and in the running head, and large and faint behind the first page's title. On plain white a dark theme prints in light colours, so there's never pale ink on white.
- **Print the Troupe.** The Troupe chapter has Print the Troupe: every player character's sheet in one PDF, each from a fresh page and in its own House's colours (or one theme for everyone), with a bookmark for each.
- **Export as Markdown.** A character's, covenant's, laboratory's or familiar's sheet can be written as a Markdown file, on the terminal (More) and the desktop (Manage): the same copy and sheet as printing, with tables a wiki or notes app shows. Help has a how-to.

### Castellum

- **A threat model of its own for hosting on a box.** What can go wrong when a NAS or server hosts the saga (the container image, the tunnel, the key kept in a file, the `admin` command and the backups), what guards against each, and what is left to you, now has its own document, with a worked example for a UGREEN NAS. The Remote seats threat model, for hosting from your desktop, points to it.
- **Clearer advice on where to keep the host key.** The guide and the example settings no longer send the key to a NAS's encrypted shared folder without a caveat: keep it in a private folder of its own, encrypted where the box can (try the NAS's encrypted folder first, since UGOS's can't be used), and know that a plain folder doesn't protect it if the drives are stolen. Back the key and the tunnel token up apart from the nightly backups.

### Illuminatio

- **My sheet.** While Playing, your name on the Playing button (or `c`) opens your character's sheet from any page; the trail, Esc or `c` again takes you back.
- **The trail's switcher.** The last crumb of the trail lists the other people, laboratories or covenants at its level.

### Book of Hours

- **General spells from a Lab Text.** A Lab Text for a General spell, such as Aegis of the Hearth, now teaches the level written on it instead of refusing with "has no level" (#16). The magus learns a version of their own at that level, with the text named as its source, and the Lab Text they write teaches that version; two magi learning from the same text each get their own. A General spell's text with no level asks for one, and the Lab Work window gives its reason once, not twice.

### Renovatio

- **Told when a newer version is out.** Once a day at most, when it starts, the app asks GitHub for the latest Release, sending only its own version, and never holding up the start. When a newer one is out, the desktop's title page says "! Armarius X.Y.Z is available" beside the version, and the settings gear wears a small "!" seal; the terminal's title page lists **Update** last, and the first saga you open shows the same line once. Nothing is downloaded or installed: getting the new version is done as before.
- **The Update row.** At the top of the desktop's Settings window, or on the terminal's new Update screen: the new version, its date and the first lines of its notes, with **What's new** for all of them, **Download page** (a copy run from the source says to pull main instead) and **Skip this version**. **Check now** asks at once and says what it found, or that GitHub couldn't be reached and why. **Check for updates when Armarius starts** turns the daily check off, and `ARMARIUS_UPDATES=off` turns every check off.
- **Security fixes stand out.** A new version whose notes have a bullet marked **Security:** is shown in the theme's warning colour, "with security fixes", and can't be skipped. A new major version says that players who join by Remote seat must move to it too.
- **Never on a host.** A copy a host runs for a player, the hosts themselves, the admin command and the container image never check.
- **Version mismatches told plainly.** Joining a host on another major version still stops, and now offers **Update** when yours is the older, or says "Your storyguide's Armarius is older" when theirs is. On another minor version you can play, and the gear's seal and the Settings window say the two versions haven't been tested together. The storyguide's Players list notes a player who last joined on another version.

### Fundamenta

- **Sagas saved on this computer by default.** A new install keeps its sagas in your app data folder (`C:\Users\you\AppData\Local\Armarius` on Windows, `~/.local/share/Armarius` on Linux), not in OneDrive, where a sync could catch a save half-written. If you already use Armarius, nothing moves: it goes on saving where it always has, now shown as a folder you chose. Change save folder on the saga picker moves it.

### Glossa

- **Host for Players help** names the two ways players join as the window does (Remote seats; Browser or terminal) and links each to its guide, and the unplanned-seasons help gives the idle non-player setting's name for each version of the app.
- **What's New in plain words.** Each feature is headed by what it is first, then its name: Help (Glossa), Self-hosting (Castellum), Sourcebook packs (Peregrinatio). Its editions read Self-hosting I: Vigilo Confido, and the Chronicle's major versions Version 4.x: Sodalis. A Release's notes on GitHub are headed the same way.
- **Every Help page rewritten.** The pages for each sheet, chapter, form and season step read like the how-to guides: short sentences, lists instead of long catalogues, "they" for any character, and each version's labels apart. Headings name the place without "tab", since the desktop has chapters. A few slips are fixed on the way: the familiar's Bond Powers say the level is worked out when ticked, a deep cover's Disguise roll is the one the app rolls (Houses of Hermes: Societates p. 87), Notes & Goals are on the Description, and Lands of the Nile's tomb curses, wards and traps are working records.
- **The web help's menu by topic.** The how-to guides are grouped by what you're doing (Start here, Characters and magic, Seasons and the laboratory, The covenant, The saga's world, Tribunals and conflict, Playing together, Your data) instead of one long list. A screen whose name doesn't say what it holds has a few plain words after it (The Armarium: the saga's books), and each sourcebook pack is listed by its book's name.
- **The web pages read like the guides.** The site's front page, install guide and FAQ give one action per step and plainer sentences, and point to the new guides for updating and for hosting browsers and SSH.

## 4.13.1 — 2026-11-15

### Glossa

- **Help checked against the books.** The how-to guides' rules and page references were checked against the Definitive Edition, its errata and the supplements they cite. A few page references are corrected, and where the app makes its own call on something the book leaves open or reads differently (three subjects for an Adventure, Elemental Magic's share, a Presiding Quaesitor prosecuting any charge, galdramen without Twilight), the help now says so.
- **Help matches the app.** The desktop's Advance Season card, the New Magus, New Companion and New Grog cards, chapters rather than tabs, the full list of optional rules, every pack's assumptions page, and moving (not renaming) a saga file once it's hosted on a server are now described as they are.
- **Your save folder, wherever it is.** The how-to guides now say "your save folder" and point to the Sagas page, which shows where it is, instead of assuming it's in OneDrive.
- **Guides that read more easily.** Every how-to guide opens on what you want to do and gives one action per step, with the book's rules kept on the reference pages they link to. Hosting is now a short page to choose a way, with a guide for browsers and SSH and one for Remote seats; "How to host on your own box" is now How to self-host a saga, and the faith guide is How to see what a character's faith allows. The sourcebook guide lists each pack in a line or two, and each pack's assumptions page now opens with what the pack brings.
- **New guides.** How to join a saga as a player, invite a player, change or reset a passcode, update to a new version, change the save folder, restore a saga from a backup, and keep a player character's notes and goals.
- **Remote seats need the same major version** as the host, not the very same version, as the guides now say.

## 4.13.0 — 2026-11-14

### Castellum

- **Host a saga on a server or NAS.** Run Remote seats from an always-on box, such as a Linux computer, a UGREEN NAS or a small rented server, instead of your desktop. Each release now publishes a container image, `ghcr.io/apoapsis138/armarius` (Intel/AMD and ARM), with a locked-down compose file that runs it beside a Cloudflare Tunnel. A new guide in Help walks through the whole setup, from moving the saga over to joining it from your desktop as storyguide. Hosting for browsers and SSH stays on the desktop.
- **Keys without a keychain.** On a box with no keychain, the host key and SSH host key live in a private folder you choose. Armarius refuses a folder that's missing, readable by others, or inside the data folder, so keys never travel with the saga or its backups.
- **Run it from a terminal.** The new `admin` command does everything the Host for Players window does: players, roles and passcodes, invites and approvals, seats, the Log, rotating the host key, and bringing a saga in.
- **Nightly backups.** `admin backup` zips the saga and its seat files safely while players are saving, keeps the newest 30, and never includes the host key. The compose file runs it every night.

### Glossa

- **The help on the web.** [apoapsis138.github.io/armarius](https://apoapsis138.github.io/armarius/) has the desktop's help and how-to guides, a step-by-step install guide, and answers to common setup questions. It's rebuilt with each release.

### Fundamenta

- **No busy cursor on GNOME.** On Linux under GNOME, the app no longer shows a busy cursor for about 15 seconds at start and when switching windows. Set `QT_QPA_PLATFORM=wayland` if you'd rather it used Wayland.

### Scriptorum

- **Smoother tab switching.** Switching a sheet's tab now redraws the footer once, even on a slow computer.

## 4.12.0 — 2026-11-12

### Fundamenta

- **Download the app.** Each Release now has a download for Windows and one for Linux that runs without Python: unzip it and start Armarius (the desktop) or armarius-terminal (the terminal version). Help's new guide, How to download and run the app, covers Windows' "Windows protected your PC" warning and moving to a newer version.
- **Hosting from a download.** A downloaded copy can host a saga for players, in a browser, over SSH or with Remote seats, just as a copy run from the source can.
- **Releases.** Changes now gather on a development branch and are listed here under Unreleased; a release gives them one version together, instead of a new version for every change. The repository checks every change on Windows and Linux, and each tagged release is published on GitHub with its notes from this page.
- **How Armarius is made.** The README now says plainly that Armarius is built with Claude Code as a coding assistant, what the maintainer designed and does, and that none of its art is generative AI.
- **Steadier checks.** The tests no longer touch the computer's own keychain, so they run the same on a machine without one, and three tests that sometimes failed on a busy machine wait for the screen they act on.

### Scriptorum

- **No crash closing a window as it opens.** A window closed, or the app quit, at the very moment the season's results, a menu, a yes/no question, a books chooser or a file chooser opened could crash while choosing what to focus.

### Glossa

- **Where the source is.** Help's About page links the source of the version you're running.
- **What's New in reach.** Help lists its REFERENCE pages (About this App, What's New and Keys) before the long list of how-to guides, and the filter box finds About and What's New by name.
- **Unreleased work on What's New.** What's New shows changes not yet in a release first, as Unreleased (in development).

## 4.11.2 — 2026-11-12

### Illuminatio

- **A charter's seals wrap.** On the covenant's Charter, a covenant with many magi pushed its row of seals past the edge of the page; the seals now run left to right and wrap onto further rows, so the page never needs scrolling sideways.

### Fundamenta

- **Tidier code notes.** Comments in the code no longer point to old reference notes that aren't part of the app.

## 4.11.1 — 2026-11-11

### Illuminatio

- **The window fits the screen.** It opened 1400 by 900 whatever the screen, so on a 4K screen at a large display scale it ran off the edges, where its drawn title bar couldn't be reached to move it back, and maximising couldn't make it smaller than its title page. It now opens no larger than nine tenths of the screen's free space, centred, or maximised if even its smallest won't fit, and every form opens inside the screen, shrunk to fit if it must.
- **The title page shrinks to fit.** On a small or highly scaled screen its margins, illuminated initial, name and buttons are drawn smaller, so the window can be made as small as about 680 by 550 (880 wide with four buttons) instead of 950 by 790 (1,230 wide). Where there is room it looks as it did.

### Glossa

- **How to fit the window to your screen**, a new how-to: the window fitting itself, maximising by double-clicking the top strip, and Windows's display scale. The title page and Moving around help say how the window fits.

## 4.11.0 — 2026-11-11

### Glossa

- **Tutorials.** The seventeen walkthrough guides now ship with the app, each with its own ready-made saga: **Start a Tutorial** on the Sagas page (and in More on the terminal's saga list) makes a fresh copy of the saga a guide begins from and opens it, so you can follow every step yourself. Start one again any time for a clean copy. The guides themselves come as one book sized for a phone, *The Walkthroughs*, in the app's `data/tutorials` folder. A new how-to, How to learn with the tutorials, lists them.
- **Learn on the title page.** Help's card on the title page is now **Learn**, which opens onto **Tutorials** and **General Help** (with Back), so the page stays four cards wide.

## 4.10.1 — 2026-11-11

### Pagina

- **Wording fixed.** "an Infernal aura", not "a Infernal"; a familiar's species written as a description ("A falcon of the Swabian Alb, its feathers...") reads as "a falcon of the Swabian Alb" in the suggested-familiars note; a Certamen loser is named rather than called "him".
- **Opening the Arts in the Diary** says where the experience went: "Kaspar; Teaching +2 xp".
- **Magic Theory in a Lab Total** shows a Puissant bonus apart, "Magic Theory (3+2)", as an Art's line does.

### Book of Hours

- **Bind a New Familiar** starts with Bound already ticked only for a magus still In Creation; a magus in play binds by a season's lab work (DE p. 267).
- **Dream Working** asks whose dream it is: the Dreamer starts blank, and the +3 for a magus follows the dreamer chosen, not the traveler (The Mysteries Revised Edition p. 105).
- **Undergo an Initiation** says to leave a Verditius's first Inner Mystery's Hubris Ordeal out of a typed Script bonus: the app adds its +3 itself.

### Florilegium

- **A House Rule with a placeholder** is named "Saint's Blessing (Ability)" where Saga Content lists what cites a source, not "Saint's Blessing ({ability})".

### Concilium

- **A Tribunal with more covenants than its book counts** reads "12 (book: 10)", not "12 recorded of 10".
- **The meeting not yet opened** says holding the first step calls the roll, on either front-end, not the terminal's "Edit (e)".

### Peregrinatio

- **The Rhine's Wild Hunt** rides through Winter 1220 and is beaten on Walpurgis Night in Spring 1221 (Guardians of the Forests p. 81), instead of all three stages coming at once.

### Illuminatio

- **Tables keep to their page.** A column grows at most 320 pixels, a longer cell ending in an ellipsis (the inspector shows the row in full), and a sideways scroll bar no longer hides a table's last row: the Rhine's Gilds show all six.

### Glossa

- **Covenant help** names the desktop's Inventory chapter and lists the chapters in their order.

## 4.10.0 — 2026-11-11

### Illuminatio

- **The Compendium.** The saga page's Bestiary chapter is now the Compendium, in the same place after The Atlas. The storyguide finds the Armarium's and the Custodia Mirabilium's cards at its top, then the Bestiary's creatures and New Creature card. A player, or anyone in Player view, finds Saga Content's card there instead, then the Bestiary.
- **Saga Content moves to Saga Settings.** The Rules and Content chapter is gone: Saga Content's card is now in Saga Settings, under a new heading, Content in Play, between Seasons and Optional Rules. The saga page has nine chapters.

## 4.9.0 — 2026-11-11

### Vestes Domuum

- **House Diedne.** A dark theme for the Renounced House, listed on its own under Renounced: a forbidden book read by a covered lamp. Its page is a palimpsest, the ghost of older writing in an invented hand scraped off the vellum and showing through, fine-scratched by the knife and almost gone behind the text. It belongs to no family, so it keeps Scriptorum's frame and ornaments, worn: its frames (the Inspector's too), its rules and the band over the page are broken off in places, and two corner flourishes are gone. Uncial headings in a pale ash-grey like faded chalk, oak-gall brown for frame and rules, plain initials, and, closing each chapter in the watermark's dark, the last traces of a triskelion gouged out of the page. The books give Diedne no symbol (its own was struck from the records), so this one is invented (Definitive Edition p. 12).
- **The Order's sigil in Scriptorum.** Scriptorum and Scriptorum Dark, which belong to no House, show the Order of Hermes's sigil faintly at the foot of the Inspector, as the House themes show their signs: pale on Scriptorum, dark on Scriptorum Dark.
- **The theme selector.** The Settings window's long list of themes is now a drop-down: closed, it shows the theme in use with a small sample of its page, its name and a few words on it; open, every theme so, under its family's heading. Choosing one applies it at once, and with the drop-down closed the arrow keys step from theme to theme, each drawn as you reach it. The window is much shorter for it.

## 4.8.0 — 2026-11-11

### Sodales

- **Hosting for browsers and SSH, hardened.** Host for Players refuses an address the whole internet can reach (or every address at once) unless you tick "I know this is reachable from the internet"; the tick is never remembered, and the server run from a terminal needs `--allow-public` for the same. The host answers only requests made to the address you chose, and opens a copy of the app only for its own page, so a web page from another site can't reach it.
- **Wrong passcodes wait.** Signing in from a browser or over SSH now follows the same rule as Remote seats: three wrong passcodes for a name are free, then each try waits longer (30 seconds, 2 minutes, 10 minutes, then an hour), in every tab at once.
- **Short passcodes are changed.** A passcode under 14 characters signs in once more and asks the player for a new one; they may put it off that once, and after that it is refused until they choose a new one or the storyguide sets one.
- **A hosted copy keeps to its own.** A copy opened in a browser or over SSH has no command palette and never changes your settings, and its file chooser (Import, for a storyguide signed in that way) shows only your exports folder, named from there, never the rest of your computer.
- **No data read with pickle.** A test now fails if the app ever reads data with Python's pickle, marshal or shelve, which run code hidden in what they read.

## 4.7.0 — 2026-11-11

### Vestes Domuum

- **Nine more House themes.** Guernicus (a law tablet's marble with incised capitals, indigo and bronze), Mercere (folded letters on road-dust parchment, the cap's deep red and the triangle's deep blue), Tremere (worn flagstones on iron, steel and rust), Bjornaer (a stitched pale hide, pine and ochre, with fur and feathers), Merinita (the shadows of oak leaves at twilight, green-silver and heather), Verditius (hammered soot-dark metal, ring-gold and copper), Ex Miscellanea (a patchwork of pages on warm linen, lake slate and lichen, pennants in a colour for each tradition), Flambeau (a scorched page with the heat still in it, flame and crimson) and Jerbiton (cream vellum with a tapestry's faint weave, imperial purple and teal). Each has its own In Creation page, cooler and ruled, and each House's two main colours are set apart in lightness, so they part for red-green colourblind eyes.
- **Backgrounds woven into the page.** Every House's texture is now part of its surface, faint and quiet, rather than things lying on it: Criamon's marks and Tremere's flagstones are fainter, Bjornaer's thread has faded into the hide, Tytalus's spirals have given way to banks of sea mist through its rain, Verditius's tools to soft glints on the metal, Flambeau's flames to scorch and ember glow, and Jerbiton's mosaics to a tapestry's weave. The ornaments at a frame's corners stay in its margin, clear of the boxes on the page.
- **The House's sign closes each page.** The seal at the foot of the window and of every dialog is gone; instead each chapter of a page ends on the House's sign in its heading colour, between its family's rules, where Scriptorum has its three leaves. Mercere's keeps the coin and triangle in their own colours. The faint watermark at the foot of the Inspector stays.
- **A person's picture everywhere.** A person's card on The Troupe, a covenant's People and the Unassigned Characters, and the button naming a laboratory's owner now show their portrait, or, without one, their House's or tradition's symbol, and only then the figure of a person.

## 4.6.2 — 2026-11-10

### Sodales

- **Security fixes from an outside review.** The SSH host key is now kept in your computer's keychain (Windows Credential Manager, macOS Keychain or a Linux Secret Service) instead of the data folder, which a cloud folder may sync; a key an older version left there is moved in and its file deleted, so players' SSH clients still know your computer. An imported saga can only bring in pictures under plain picture file names: a name with a drive letter in it could have written a file outside the maps folder on Windows, and a file that isn't a picture is now left behind. A player's app accepts only Invites to a secure `wss://` address. The picture library the catalog-building tools use is updated past its known security flaws.

## 4.6.1 — 2026-11-10

### Sodales

- **A player's Creation Worksheet has all its buttons.** A player working on their own character in creation was missing each step's list buttons: Add a Virtue and Add a Flaw, Spend xp, Learn a spell, Add an item, Add a Personality Trait and Add a Reputation. They now see the same buttons the storyguide does on their own character, and still none on anyone else's.

## 4.6.0 — 2026-11-10

### Sodales

- **Join before you have a character.** A player can join a saga with no character yet and make their own: **New Character** is offered to them, on a card under Your Characters on The Troupe and in the usual places. They can make a magus or a companion, and a grog too if they have covenant rights, since a new grog joins the covenant's household. The character is theirs from the start, named in its Biographical Detail as played by them, and opens on its Creation Worksheet. The storyguide sees it at once and can change or delete it. A player still can't make a character for someone else or for the whole troupe. Help has a new page, Joining with no character yet.

## 4.5.0 — 2026-11-10

### Vestes Domuum

- **The Settings window.** The gear at the right of the top bar now opens a Settings window instead of a menu. It stays open beside the page while you work, and holds the theme, the sounds and Reduce motion. Each theme is a row with a small sample of its page and a few words on it; click one and the whole app is drawn in it at once, the window too.
- **House themes, more than colours.** A theme now chooses the paper, the frame, the ornaments and the heading type as well as the colours. The Houses fall into three families (Definitive Edition p. 12), and each family has its own form: the True Lineages square-cut and Roman, with a double rule, key patterns and inscriptional capitals; the Mystery Cults round, with ringed corners, chains of rings and uncials; the Societates angular, with cut corners, chevrons, a row of pennants across the band over the page and blackletter titles. A House's mark is a seal at the foot of the frame and a faint watermark at the foot of the Inspector, and an illuminated initial takes its pigments. Text stays as easy to read as in Scriptorum, a record In Creation is drawn on the theme's own drafting page, and the colours that mean something (a realm, a season's kind, Loyalty, a warning) and coats of arms keep their colours in every theme. Printed pages stay in Scriptorum.
- **Bonisagus.** A light True Lineage theme: clean vellum faintly ruled with compass-drawn circles, lapis ink and the crossed keys (Definitive Edition p. 13; Houses of Hermes: True Lineages p. 4).
- **Criamon.** A dark Mystery Cult theme: the violet dark of the Cave of Twisting Shadows, marked with loops, rings within rings and spirals, bone-pale ink, lamp-amber headings and the Loop of the Infinite in the Eye of Time (Definitive Edition p. 13; Houses of Hermes: Mystery Cults pp. 44, 51).
- **Tytalus.** A dark Societas theme: Fudarus's storm-slate sky with rain across it and the House's spira struck again and again, headings in Buliste's violet and frame and rules in Harpax's green, set apart in lightness as well as hue so they part for red-green colourblind eyes; a name opens on a gold initial on a ground quartered violet and green (Definitive Edition p. 17; Houses of Hermes: Societates p. 71).

## 4.4.0 — 2026-11-10

### Book of Hours

- **The Armarium and the Custodia Mirabilium.** Every book in the saga in one list, the Armarium (an armarius is a book closet, Covenants p. 92), and every enchanted device in another, the Custodia Mirabilium, "the keeping of wonders": each row says who holds it, or Unassigned, and a filter narrows them to one holder, the unassigned ones, or one type. Only the storyguide sees them: two cards beside Saga Content in Rules and Content on the desktop, two entries beside it in the terminal's tree. Add makes a book or device nobody holds, for the players to find; Give hands it to a covenant, laboratory or character, and only the receiver's Diary records a find. Delete names the holder of what it deletes. A book bound in a codex takes its whole codex with it, and a talisman keeps its mark wherever it goes. They replace the terminal's Unassigned Books, marking several books to give them one owner included.
- **A device can be set down.** The enchanted device form offers "(none - unassigned)" as its holder, as the book form does.
- **Find opens the stores.** The storyguide's Find opens every book and device at its row in the Armarium or the Custodia, held or not. A player's Find still opens the holder's page and lists nothing nobody holds.

## 4.3.1 — 2026-11-10

### Fundamenta

- **Development housekeeping.** Working practices for test-first work (expected values for a rule come from the books, not from the app), writing specs and splitting them into stories. They change nothing in the app.

## 4.3.0 — 2026-11-10

### Pagina

- **Animals counted by Size.** A covenant's Horses, Hounds and Livestock now each have a Size and a Carnivore box, and count towards the points of inhabitants as the book counts a menagerie's beasts (Hermetic Projects p. 123; Errata p. 82): a Size +3 horse is 1 point, each Size smaller halves it, each larger doubles it, and a carnivore counts double. The shares of every animal row are added and rounded up once, the same in every season, so twelve Size 0 wolves cost 3 points; they now count towards the servants and teamsters the covenant needs. A new horse starts at Size +3, a hound at −2 and a carnivore, and livestock asks for its Size; an animal grog uses its sheet's Size. Each row shows its Size and share, and the desktop's Household ledger lists the animals together.

## 4.2.0 — 2026-11-09

### Gauntlet

- **Characteristic arrays, placed where you choose.** The worksheet's Characteristics step offers Fill from an array to every character, magus, companion or grog, whatever books are in play, while the budget is the standard 7 points. After choosing an array you place each of its scores on the Characteristic you want: the highest start on the Characteristics that are highest now, and Save names any value used twice or left out. With Improved or Weak Characteristics the arrays aren't offered, and the step says why.

## 4.1.0 — 2026-11-09

### Sodales

- **A storyguide for each story.** With a second storyguide in the saga, a character, covenant, place, lord, faction, threat, creature or Tribunal can have its own storyguide (Its Storyguide, in More or the record's Manage). Its storyguide reads it whole; any other storyguide, the host too, reads it as a player would and can't change it, on every page, in Find, Looking Ahead, Needs You, the Atlas, a Remote seat and an export. Any storyguide takes a record with none; only its own storyguide releases it or hands it on. Deleting a storyguide, or making them a player again, asks first and leaves their stories with no storyguide.
- **Playing and Storyguide.** With a second storyguide, Player view becomes a switch between Playing and your storyguide role; every storyguide's window opens Playing, and each switch is noted in the host's Remote seats log. From a Remote seat, while another storyguide runs stories, the season is advanced on the host's computer.
- **A player's Notes & Goals.** A new section on a played character's Personality tab (Description on the desktop): the player's private notes and the goals they set the character. Only its players, its Steward and its storyguide read them; a goal ticked Share with the troupe is read by all. A goal of a score to reach ("Creo 15 by 1230") opens Plan the Study Path filled in.

## 4.0.0 — 2026-11-09

### Sodales

- **Sodalis: Remote seats, reviewed.** Every threat in the Remote seats threat model now has a control, a test and a line in Help, and the encryption and handshake had an independent review. Its fixes: changing a passcode is taken only straight after signing in with the old one, and a changed or reset passcode ends every seat still signed in with the old one; a connection must sign in within ten minutes; and a player's app checks the host's sign-in challenge more strictly.
- **Hosting safely**: a new guide for the storyguide on choosing and setting up a tunnel (Cloudflare Tunnel, Tailscale Funnel, ngrok, your own server), issuing and revoking seats, and what the Log records.
- **What keeps you safe**: a new page for players on what protects them when they join, in plain words; both ask that all six words be compared.

## 3.100.0 — 2026-11-09

### Book of Hours

- **Undo Last Season**: beside Set Date (and in More on the saga), it puts the whole saga back as it was before the last Advance Season: the date, Wealth, Diaries and every result. It asks first and names the records anyone changed since, as those go too; each undo goes back one more advance, up to five, and a downtime run undoes as one. The saga as it stood is kept in the backups folder first. Every advance is now backed up, not only one with plans. The season's dial turns back, and every other window says who undid the season.

### Sodales

- **Undo from a storyguide's seat**: a storyguide joined from their own computer can undo a season too; the host's computer, which keeps the backups, does it, and the Log notes it.

## 3.99.0 — 2026-11-09

### Sodales

- **Players in Saga Management**: on the desktop the Players list moves from Saga Content to the saga page's Saga Management, beside Host for Players and the Sessions. It shows whether each player can join from a Remote seat (ready, no passcode, or a passcode to set again), and Issue Invite on the chosen player opens Host for Players with their Invite. Host for Players keeps Requests, Seats and Log. The terminal's Players tab stays where it was.

## 3.98.3 — 2026-11-09

### Sodales

- **Teaching asks from a Remote seat**: asking another player's character to teach yours, and accepting or declining an ask, now reach the host from a player's own computer (they were kept only on that computer).
- **Stewards from a Remote seat**: a player always sees the characters they are Steward of, even one the storyguide hasn't revealed, so they can plan its seasons.

## 3.98.2 — 2026-11-09

### Illuminatio

- **Saga Management opens when you turn to it**: the saga page draws its Saga Management chapter, with the Sessions list, only when it is first opened, as The Region is. Nothing else changes.

## 3.98.1 — 2026-11-09

### Fundamenta

- **Checks after the 3.98.0 retro**: one test names every place a new More action still has to be registered; a test run stopped at its time limit says which tests it was in; both golden files regenerate with one command; the edit-tools guard also catches a script that rewrites a file with `write_text`; and the per-change test run includes the button-list tests when the menus change. Nothing the app does changes.

## 3.98.0 — 2026-11-09

### Sodales

- **Sessions**: the evenings of play, kept on the saga, with a real date, a game date, whether it was played, its storyguide (any Player), who is coming and who is Away, and who played whom (one person per character each evening, filled in from who usually plays them). On the desktop they live in Saga Management, and The Troupe shows the next Session and the recent ones; in the terminal they are a tab of Saga Content. A saga with no players records no attendance.
- **Table-only Players**: a Player added with no passcode sits at the table and on Sessions but can't sign in until given one.
- **Stewards**: a character with no Players named (a pooled grog, even one everyone plays) can have a Steward, who keeps them between Sessions and plans their seasons from their own seat. The Troupe lists each Player's stewarded characters and whether they have a plan.
- **Cast at a Glance**: each cast member's Initiative, Attack, Defence, Soak, Magic Resistance, Wounds, Fatigue, Confidence, traits and chosen spells (mastered, or marked Favourite) on one page, printable in the Scriptorum style.
- **Previously On**: a page to read aloud before the next Session: its chapters, the seasons since, what the world did, the threats' stages and what changed in each character. Players see it without what they may not know.
- **Teaching requests**: being taught by another Player's character asks that Player, who accepts (both seasons are planned) or declines with a note.

### Orbis

- **A story's cast and its aftermath**: a chapter records who went and the days it took; closing it asks once for the Adventure's Source Quality and who takes it (a magus may keep his lab work with the days away), then each one's subjects, written as Adventure plans (a second chapter in the season updates them) or, for a grog, as story experience (DE pp. 376-377; Grogs p. 67).
- **Story Flaw spotlight**: Needs You names a player character whose Story or Major Personality Flaw no told story has concerned in three years (a saga setting; DE p. 66). Needs You also lists an open story whose character's Players are all Away from the next Session, chapters still to close, and open teaching requests.

### Book of Hours

- **What changed**: after Advance Season, each player character's new scores, spells, Virtues and Flaws, Warping, wounds, Confidence, traits and holdings; and on a character, What Changed Since the Last Session.
- **Downtime runs**: Run Downtime plays seasons to a chosen one or the next Tribunal, each kept as it goes; questions stop it at their season, Winter's World Turns reviews wait for the end, and a player character whose plans run out is asked for new ones (DE p. 528).
- **Study path**: the way to a score by a year, season by season, from books, vis, practice and teachers, planned in one go.
- **Book holds**: a book another character has planned that season is refused, naming who holds it and until when.

## 3.97.0 — 2026-11-09

### Sodales

- **Storyguides in troupe-style play**: give a player the Storyguide role and they can join from their own computer as a storyguide: they see the whole saga, Secrets included, change any record, advance the season and change Saga Settings. Who may join, and as what, stays the host's (the Players, their roles and Host for Players). Making someone a storyguide whose devices already have seats asks first, naming the devices; approving a storyguide's device says it will see everything; the change reaches their seat within seconds, and the Log notes it.
- **A season advanced from a storyguide's seat**: the host's computer backs the saga up first, then takes it in without losing a player's change made meanwhile. If two storyguides advance at once, the first wins and the second is told who advanced.
- **"Is also viewing"**: the note beside the trail (and in the terminal) now reads "◉ Bruno is also viewing", with storyguides marked "Bruno (storyguide)".
- **Host for Players while playing**: playing a character with Play as, its menu keeps Host for Players one click away; hosting goes on.

## 3.96.0 — 2026-11-09

### Sodales

- **Change your own passcode**: Change Passcode on a joined saga's card asks for your passcode now and the new one twice (at least 14 characters). Only its scrambled form goes to the host, never the passcode, and you stay signed in.
- **Forgotten passcode**: "I've forgotten my passcode" on the Rejoin window asks your storyguide, from a computer that already has a seat. The ask shows in their Requests; they check it's really you, set a new passcode with Set New Passcode, and your computer keeps its seat. The Log notes both, never the passcode.

### Fundamenta

- **Tests never hang on a window**: a window left waiting for an answer in a test gives up after a few seconds and fails the test by name, and a test run that goes on too long is stopped with all its workers. Each test also starts with no one signed in.

## 3.95.0 — 2026-11-09

### Sodales

- **Open a joined saga from the title page**: when the saga you played last is one you joined, Open Saga on the title page opens it, as it does a saga of your own.
- **Stay signed in**: going back to the Sagas shelf no longer signs you out of a joined saga, so opening it again doesn't ask for your passcode. You're signed out when you close the app, leave the saga, or your seat ends.
- **The cursor starts in the field**: each step of Join a Saga, and the passcode when you rejoin, opens with the cursor where you type.

## 3.94.0 — 2026-11-09

### Sodales

- **Manage players where you host**: Host for Players has a rail at its left, as a record's chapters do (Players, Requests, Seats, Log). Players comes first: each player's role, the characters they play, and whether they can sign in from a Remote seat yet. Add, edit or delete players there, tick the characters each plays, and invite the one chosen.
- **Passcodes as a few words**: the passcode hint suggests a few words a player will remember, such as "grey owl over the mill" (still at least 14 characters).

## 3.93.0 — 2026-11-09

### Sodales

- **Characters played by more than one player**: in troupe-style play a character can be played by several players, or by everyone in the troupe (a shared grog, say). Biographical Detail has a "Played by" tick for each player and one for everyone. Any of a character's players may change it, and only the storyguide says who plays it. Older saves' one player is moved over when they are opened.
- **See who else is on a record**: when someone else has open the record you're looking at, "◉ Bruno is here too" shows beside the trail, on the desktop as in the terminal, whether they're in a browser, at the storyguide's window or in a Remote seat. A player is only ever told about records they can see.

## 3.92.0 — 2026-11-09

### Sodales

- **A joined saga never freezes when the connection drops**: everything a player's copy says to the host now happens in the background. If the host is slow the window says so, and if the connection drops it says "Connection lost; trying again…" within seconds and keeps trying, while you go on working. What you change meanwhile is kept and sent once the host answers again. A picture the host can't send in time is simply left out until it can.
- **A player's window turns the season's dial too**: when the storyguide advances the season, every player's window turns the dial and says who advanced it, as the storyguide's own does.

## 3.91.1 — 2026-11-08

### Sodales

- **Host for Players looks like the rest of the app**: how players join is now two cards, the chosen one framed and marked "✓ Chosen" (so it never rests on colour alone, and is clear in the dark theme too), and the chosen tab of Requests, Seats and Log is in bold as well as underlined. Rejoining a saga asks for "your passcode for this saga".

## 3.91.0 — 2026-11-08

### Sodales

- **Join a saga from the desktop**: a player with Armarius on their own computer clicks **Join a Saga** on the title page or the Sagas shelf, pastes the invite their storyguide sent, checks the host's six words on the call (if they differ, nothing is sent), names their computer, reads its three words back while the storyguide approves, and types their passcode. The saga opens on their own desktop, showing what they may see. It stays on their shelf as hosted elsewhere, and rejoining takes only the passcode.
- **Playing a joined saga**: every change a player makes goes back to the host record by record, and every few seconds their pages pick up what others saved. If the connection drops, the app connects again by itself and sends what was changed meanwhile; closing before then asks first. An ended seat says so, and **Leave Saga** forgets it. The saga and its pictures stay in memory only.
- **Help for players**: Join a Saga, and what a host can and can't see or do; the hosting guide points to them.
- **Everything a player sends, and everything a host sends back, is checked field by field** before it is used, and refused by name if it isn't what the app's records hold.

### Fundamenta

- **Damaged saga files are named, not opened**: every saga file, export and pack is checked as it is read. A field holding the wrong kind of thing (a file edited by hand, or cut short) is named, the saga isn't opened or changed, and the app says where its backups are. A damaged file no longer stops the desktop's shelf from showing the others.

## 3.90.1 — 2026-11-08

### Fundamenta

- **Sturdier checks, nothing new to see.** A test that hangs now fails after five minutes and shows where every part of it was waiting, instead of holding up the whole run. Two tests that sometimes failed for no reason now wait for what they check. The checks sort imports themselves, and a failure says why in full.
- **A player's change is saved in their name, whatever else is open.** The host's listener now names who each change is saved for, instead of borrowing the window's own setting, so the two can never mix.
- **Pictures of the desktop drawn for checking match the app**, in either theme.

## 3.90.0 — 2026-11-08

### Sodales

- **Reading the saga from a Remote seat, without what's hidden**: a player connected over the internet reads the saga as they may see it. Everything the screens hide from a player is now taken out of what leaves your computer, not just hidden when drawn: records they don't know of, Secrets not revealed, a threat's stages still to come, Roll Tables, Diary lines about unknown records, and a hidden research target. Their copy stays in memory only, checked on arrival, and they learn of a change only when it is something they can see. Portraits and maps are sent only if their copy names them.
- **Changing their own records from a Remote seat**: a player changes one record at a time, and the change is merged onto your full record, so nothing hidden from them is lost and Secrets they send are ignored. Where you both changed the same thing, the later save is kept and they are told. Changes they may not make are refused and logged; every saved change is logged by record.
- **Your window shows the players' changes**: while the saga has players, the desktop picks up what other copies save every few seconds and says so at its foot ("Anna changed Leandro; reloaded."), waiting while you have a form open.
- **Season plans are each player's own**: a player now changes only their own characters' season plans and lab projects, from a browser too.
- **A player's export carries only what they may see**.
- **Fixed**: the covenant History showed players Diary lines about records they don't know of; a Diary's count counted hidden lines; links to places showed as gone; the Host for Players window kept the colours it was first opened in after the theme changed.

## 3.89.0 — 2026-11-08

### Sodales

- **Host for Players is one window**: on the desktop, Saga Management's Host for Players opens a window that stays open beside the game. Choose how players join, with Armarius on their own computers over the internet (Remote seats) or in a browser on your private network, then Host or Stop Hosting. Closing the app while hosting now asks first.
- **Remote seats, managed by the storyguide**: issue a player a one-time invite (a line to paste into a chat, shown once with a Copy button, and six words to read on the call); approve or reject each device that uses one after checking its three words; see every seat, revoke one (it is cut off within a second), set how long an unused seat lasts (90 days unless changed), and give the host a new key, which ends every invite and seat. A log shows who signed in, failed or was revoked, and when; it never holds a passcode or code.
- **Signing in from a Remote seat**: a device the storyguide approved signs in with the player's passcode, which never crosses the connection; repeated wrong passcodes slow that device down, from 30 seconds up to an hour. A passcode now needs at least 14 characters; older shorter ones still work at the table and in a browser, and must be set again before a Remote seat can use them.
- **Your tunnel, your choice**: the window asks for your tunnel's address (Cloudflare Tunnel or another) and says what to point it at. The part of the app that answers players runs on its own, apart from the window you play in.
- **Players stay in the saga**: no export or pack carries the saga's Players, nor which player plays a character.
- **Fixed**: a yes-or-no window now grows to fit its question; long ones used to cut off their last paragraph.

## 3.88.0 — 2026-11-08

### Sodales

- **Invites for players joining from the internet, built but not yet on a screen**: the storyguide can make a one-time invite for one player, good for a day and usable once. The host keeps only a scrambled copy, so a copied file gives nothing away. The invite is one line of plain text that is safe to paste into a chat, because chat apps cannot turn it into a link and fetch it. When a player uses it, the storyguide must approve the request before anything opens, after checking that three words on the storyguide's screen match the three on the player's.
- **Checking you have the right host**: a host's key fingerprint can now be shown as six short words, to read out on the voice call the group is already using, so an invite changed on its way is noticed. The word list is the 2,048 words of BIP-39's English list, used under its MIT licence and credited in the notices.
- **Nothing secret in the web address**: the code a player redeems is sent only inside the private connection, so the tunnel's logs never see it. Wrong, used and expired codes all get the same answer.

## 3.87.0 — 2026-11-08

### Sodales

- **The door for players joining from the internet, built but not yet opened**: the part of the app that will let players connect over the internet now exists, with nothing in the app turning it on yet. It listens only on the storyguide's own computer, so only the storyguide's tunnel can reach it. Everything that passes through is sealed in a second layer that the tunnel provider cannot read, and a player's app refuses a host whose key is not the one on their invite. The host's key is kept in the computer's keychain, and with no keychain the app declines to offer internet play. The host answers only a short list of known messages and refuses anything else the same way, closes connections that send too many bad messages, too many messages, or go quiet, and limits how many can connect at once.
- **Notes on the design**: the threat model now covers invites passed along by chat, why the host's key fingerprint is not a secret, and what must never be put in a link.

## 3.86.1 — 2026-11-07

### Sodales

- **Planning how players will join from the internet**: a written threat model and a design for letting players connect their desktop app to a storyguide's game without extra software. Players only ever connect out to the host, never to each other. Each player gets a one-time invite that the storyguide approves, and the traffic stays private even from the tunnel carrying it. Nothing in the app changes yet.

## 3.86.0 — 2026-11-07

### Sodales

- **A player's desktop**: a player seated at the desktop opens on **Your Characters**, then the troupe's other characters, the troupe's covenants and what the players know. Their own characters have every button; any other record is read only, with no Add, Edit or Delete. New records, Advance Season, Give, Player view and the other storyguide-only actions are not offered to them.
- **Play as**: once a saga has players, a two-people icon beside Find lets the storyguide sit in a player's seat to see their desktop, and choose Storyguide to come back. It stands in for signing in on the desktop, which comes next.
- A change a player's seat may not make is still taken back before it is saved, and they are told.

## 3.85.10 — 2026-11-07

### Fundamenta

- **A season's effects describe themselves**: what lab work and book work say in the plan preview, the Diary entry and the season record now comes from one table beside the one that applies them, instead of being rebuilt in each place. Nothing changes on screen.

## 3.85.9 — 2026-11-07

### Fundamenta

- **One way a run of steps ends**: whether a form, list or question is shown in the terminal or on the desktop, the rules for how it ends are now written once: backing out, an empty list, a refusal and opening another record change nothing and save nothing; finishing or going on to a next step saves. Both front-ends only draw the dialogs. Nothing changes on screen.

## 3.85.8 — 2026-11-07

### Fundamenta

- **One policy for who may do what**: the lists of actions a signed-in player may not do, and of those anyone may do, now live with the rest of the reading rules instead of inside the terminal. The pickers in forms (owners, holders, covenants, spouses, rivals, hosts, authors and kinds of neighbour) no longer name people, covenants or lords the players don't know of; an edit form still shows the value it already holds.

## 3.85.7 — 2026-11-07

### Fundamenta

- **Why the app is built as it is**: the reasons behind its lasting design choices are now written down, one short note each: one shared core behind both the terminal and the desktop, effects kept as data, scores worked out rather than stored, records linked rather than nested, how a hosted saga merges everyone's saves, one table for every Add, Edit, Delete and More action, Tribunal books imported as packs, and the look each app keeps for itself. Nothing changes on screen.

## 3.85.6 — 2026-11-07

### Fundamenta

- **More actions share one registry, part three**: Traditions, Promote, Demote, Interests, Share a Spell and Perform a Ritual now run through the same registry as the rest. When the chosen row is on one of your own invented spells, Share a Spell asks about that one straight away, and Perform a Ritual does the same for the chosen Lab Text, on the desktop as well as in the terminal.

## 3.85.5 — 2026-11-07

### Fundamenta

- **More actions share one registry, part two**: sixty-two more of the terminal's More handlers are replaced by registry entries, including the Byzantine customs, the covenfolk, apothecary and apprentice commands, the faith and devotion actions, and an agent's Impress, Spend, Task and Resolve. They work as before; the calculators (Craft by Magic, Ars Goetia, Cast in a Lacuna) now show the notes their steps end with.

## 3.85.4 — 2026-11-07

### Fundamenta

- **More actions share one registry**: for each More action the terminal and the desktop's core table now agree on what the action changes, so the terminal runs the core's first step and redraws the sections it names, instead of having a handler of its own for each. Twenty-five of the terminal's handlers are gone (Take Harm, Cast a Power, End of Session, Build a Ship and others); they work as before, and any notes a step ends with are now shown.

## 3.85.3 — 2026-11-07

### Fundamenta

- **Laboratory work joins the other season effects**: a season's lab work is applied the same way as its book work, supplement and other effects, so advancing a season is one flat sequence of steps. Seasons advance exactly as before.

## 3.85.2 — 2026-11-07

### Fundamenta

- **A season's side effects are applied one kind at a time**: what a planned season does besides experience (Faith Points, an insight, Warping, the Opening of a hedge tradition, a found apprentice, the Arts opened, a book read or glossed, vis spent, book work, a supplement's work, and the laboratory set up by a new one) is now worked out as a list of small effects and applied by one function each, in a fixed order. Seasons advance exactly as before; the first part of a larger cleanup, with lab work still to move.

## 3.85.1 — 2026-11-07

### Fundamenta

- **One place decides what a section's Add, Edit and Delete do**: the terminal and the desktop now both read the same table, so the same key or button does the same thing in each. Most of the terminal's own copies of those actions are gone.
- In the terminal, adding an Ability, Spell, Virtue, Flaw, Boon, Hook, Item kind, Shape & Material bonus or Covenfolk person now opens the same searchable list the desktop uses, and drawing from Wealth to cover a deficit is a choice in that list too.
- `e` or `d` on an empty list does nothing instead of showing a notice, and `e` on a Hold Tribunal vote with a single row opens its form. In a Seasons list, `a` plans the person chosen.
- A list you have focused keeps a row chosen when it gains its first row, so `e` and `d` work straight after the first Add.

## 3.85.0 — 2026-11-07

### Peregrinatio

- **Titled secrets in every pack**: the Tribunal, region and book packs and the Dammërstein saga starter now bring each record's secrets as a list of titled secrets, each one thing the players could learn on its own and worded to make sense when revealed by itself.
- Each record's table notes (auras and Might, rolls, where a stat block is, the rules' names for a trait, story seeds and what the book says happens after 1220) are gathered in its last secret, **Storyguide Notes**, which is for the storyguide and not meant to be revealed.
- A place's or covenant's vis and books are a secret for each kind, such as "Vis at Durenmar".
- In Dammërstein, the Spinner's Court keeps only the secrets of its pact with the house; the Spinner's own are on her Bestiary card.

## 3.84.0 — 2026-11-07

### Sodales

- **Who may read what**: one rule now decides what a player sees, everywhere: on every page and list, in Find, on the Atlas, in Looking Ahead and in what they export. The storyguide sees everything.
- **Known to the players**: a record of the world beyond the troupe (a neighbour or place, a creature, a covenant the troupe doesn't play, a character no player plays) is known to the players or hidden from them. A hidden record is left out of everything they read, and a page that names it shows neither its name nor a link. Older sagas keep everything known; a pack brings its records known, except any it marks secret.
- **Reveal to the Players** and **Hide from the Players** on a record's page: revealing writes a dated line in each troupe covenant's Diary, and hiding it again takes that line out. **Hide from the Players** on the Region hides a whole list at once, or only what lies in one Tribunal's lands.
- On the desktop a **seal** under a record's bookmark ribbon shows which it is: an eye in a ring, struck through while the record is hidden. Hover to read Hidden or Known, and click to reveal or hide it. In the terminal the name at the top of the sheet ends in 👁 or 🚫.
- **Player view**: an eye beside Find on the desktop (Player View in More on the saga in the terminal) shows the saga as the players see it, for a screen they can watch. It is remembered for each saga, says "Player view" in words while it is on, and leaves off what only the storyguide does: rolling on a table, Reveal and Hide, hosting, Import, Export Pack and a threat's story actions.
- For the players, a threat shows only the stages that have come, never its clock or what is still to come. Looking Ahead shows only the dates anyone could know: Tribunal meetings and terms, fairs, aging rolls and the storyguide's calendar. A Diary line the app wrote about a hidden record waits until the record is revealed.
- **Secrets as a list**: each record's Secrets are a list of secrets, each with a short title, revealed one by one. Each is added, edited and deleted on its own and marked "Revealed" with its season and year, or "Not revealed". **Reveal** writes a dated line in the troupe's Diary. Players see the revealed ones in the record's **Known** section. **Split by Paragraph** breaks a long secret into one for each paragraph, after showing the parts. Older saves and the packs bring their secrets in as one untitled secret.
- The storyguide's **Find** also searches every secret, a match there marked "secret"; a player's Find never does. A player's export carries only the revealed secrets.

### Mappa Mundi

- The Atlas's Table view is now **Player view**: it leaves off the secret pins, the records shown at them and every record the players don't know of, and pins can't be moved while it is on.

## 3.83.0 — 2026-11-07

### Peregrinatio

- **Saga starters**: ready-made covenants and sagas now ship with the app, and **Start from a pack** lists them after the Tribunal books and before your own exports. The first is **Dammërstein**, the Stone House in the Rhine's Black Forest, made neutral so any troupe can start there.
- A pack whose name doesn't name its Tribunal is listed by its own name first, "Dammërstein (Rhine Tribunal): 1 covenant, ...", so it isn't mistaken for the Tribunal's book.
- A pack can carry an **introduction**: choose it in Start from a pack and a few paragraphs on what it sets up and where the saga begins appear under the choice. **Export Pack** has an Introduction box for it.
- A saga starter can be **built on a Tribunal pack**: choosing Dammërstein starts the saga from the Rhine Tribunal pack first, its stories and supplements asked about too, then brings Dammërstein in over it. Importing Dammërstein into a saga without the Rhine (a Transylvanian saga growing west) offers to bring the Rhine in first, with its own choices so it can come in lightly; untick it and Dammërstein comes in alone.
- Importing a pack over a saga that already has one of its places, threats, factions or lords now adds the pack's **roll tables** to the saga's copy, those it hasn't one of the same name of; nothing else on the record changes, and the preview lists them ("1 roll table to The valley of Durenmar").
- Dammërstein comes with **53 roll tables**: what the valley, the shepherds, the carters and the Tribunal say; nights on the ridge and in the Echoing Halls; the harvests at the Well, the firs, the tarn and the tower; the baron's moods and his men at the gate; the Spinner's Court at night; and rumours of the Stone House at Durenmar and on the Black Forest Road, which land on the Rhine Tribunal's own places.

## 3.82.0 — 2026-11-06

### Orbis

- Threats, factions and lords have **Roll Tables**, as places do: what a faction or a lord is up to this season, how a threat's stage shows itself, rumours by who's telling. A record can hold several tables; **Roll** rolls the chosen one and writes the result in the record's Diary. A lord's tables sit after Standing, beside his Diary.
- A roll on a threat's table names the stage it colours, in the roll and in the Diary; it never moves the threat's clock.
- Roll Tables are the storyguide's alone: a player signed in to a hosted copy doesn't see the tab, on a place or anywhere else, and can't roll. Played solo, you see everything as before.
- A table's row may end with a note for the storyguide, written "(SG: ...)". The roll shows it; the line written in the Diary leaves it out, so players reading the Diary see only what happened. Botch rows can take notes too.

## 3.81.0 — 2026-11-06

### Orbis

- A covenant's vis source can name the **Place** it is gathered at, or one of its regio levels; Location stays a free note. A source whose Location is exactly one Place's name is placed there when an older saga opens.
- A place has a **Vis Sources** list: the sources covenants hold there, each with its covenant, and sources no covenant holds yet, added and edited on the place. Choosing a covenant in **Claimed by** gives one to it. A place's **Vis** says what its sources give a year by Art, and what the places inside it give, so a region shows all the vis in its lands.
- A source gathered in an aura not of Magic shows its taint, such as "Faerie vis" (Definitive Edition p. 422).
- The Region by place lists each vis source under its place.

## 3.80.1 — 2026-11-06

### Illuminatio

- The Advance Season card stands clear of the rule beside the chapters, on every page, instead of running up against it.

## 3.80.0 — 2026-11-06

### Illuminatio

- **Advance Season** has moved from the title bar to a card at the foot of the chapters on every page of a saga, with the present season's medallion, its name and year. Click anywhere on the card (or press Space or Enter on it) to end the season; it still asks first. Creation Worksheets, Fights and Sieges have none: finish or leave them first.
- Once you say Advance, a dial of the four seasons turns in the middle of the window to bring the new season to the top, then shows its medallion large with its name and year, and fades. A click or a key skips it, and Reduce motion leaves it out. It takes the place of the wax seal pressed after Advance Season.
- The title bar is now Find, Help, a thin rule and a **gear**, whose menu holds the theme, the sounds and Reduce motion, each ticked while it is on.
- Tooltips are drawn on the page's own parchment, in the serif with a thin gilt edge, in both themes; in the dark theme they no longer show as a grey box.
- A chapter list too long for its page scrolls up and down only; a long chapter name is cut short beside its scroll bar instead of the list scrolling sideways.

## 3.79.0 — 2026-11-06

### Illuminatio

- **Find** searches the whole saga: press Ctrl+F, or click the Find button (a magnifier) to the right of Help, and a panel drops under it with a field and the matches. Type part of a name and pick a match with the arrows and Enter, or a click, to open it; Esc or a click outside closes it.
- Find looks through characters, covenants, laboratories, familiars, Tribunals, places, factions, customs and lore, creatures, books, spells and enchanted devices. Each match shows its name, kind and place. Names that are exactly what you typed come first, then names that start with it or have it as a word, then records found through it: a faction's members, the place a record is in or who holds it, and the Tribunal whose lands it lies in. A leading The, A or An and accents don't get in the way.
- A book or device opens its holder's page at the chapter that lists it, with its row chosen, and a spell opens its magus's Known Spells. Books nobody owns, devices nobody holds and spells nobody knows aren't found yet.
- The title bar now starts with Advance Season, set apart from the rest by a thin upright rule, then Help, Find and the other buttons, so reaching for Find no longer lands on Advance Season.
- The finder's matches are spaced so each row reads clearly.

### Scriptorum

- **Find** in the terminal: Ctrl+F (shown as ^f Find in the footer, beside Help, Back and Quit) opens a finder like the pickers, a field over the matches, searching and ranking as the desktop does. A book, device or spell opens at its row on its holder's page. Players on a hosted copy may use it too, as it only reads.

## 3.78.1 — 2026-11-06

### Florilegium

- The Vast and Labyrinthine Boon no longer carries the Writ of Crenellation's text at the end of its description; Writ of Crenellation keeps its own entry (Covenants p. 15).

## 3.78.0 — 2026-11-06

### Orbis

- Characters and creatures hold an **attitude** toward each troupe covenant and the **favours** owed, as neighbours do, so a person or being is one record with its stat block and its stance. A character shows them unless he lives at a covenant the troupe plays.
- A faction has a **Members** list: characters, covenants, creatures or other neighbours, each with a role in it. A record can belong to several factions, and its page lists each one under **Member of**. Answers to is now only a liege, bishop or master; in older saves a faction that answered to another faction moves onto its roster. A faction's links stay links, shown under Linked from.
- **Merge Doubled Records** finds each faction that shares its name with exactly one character or creature (someone entered twice, once to carry an attitude and once for the stat block) and, for each pair ticked, moves its attitudes, favours, links, words and memberships onto the character or creature and removes the faction.
- A place can say whose **Tribunal's lands** it is, and everything inside it takes that unless a place nearer in names another. This is where a record lies, kept apart from which Tribunal a covenant belongs to: a covenant in the Rhine's lands that hasn't joined shows "Rhine (not a member)". The Region's filter can narrow its lists to one Tribunal's lands.
- The Region can be read **By Place**: each place, what rests on it (its neighbours, covenants and creatures) and the places inside it, every name a link. It is a tab in the terminal and a By kind / By place choice on the desktop.
- **Customs and Lore**: a new kind of neighbour for how a land lives (its honour and kin, its tongues and manners, its law, trade and roads, a treaty or a legend), with the rules it brings and the place it belongs to, and no attitude. The Region lists them in a section of their own.
- A faction's kind can now be a Hermetic group, a people or tribe, spirits and beings, a faith or sect, a council or assembly, a military order, brigands and mercenaries, a religious community or an estate or rank, beside the hedge coven, faerie court, gild and family. Older labels (Tribe, People, Dynasty, Nobility, Church, Holy societas, False gods) are moved to the list when a saga opens.

### Peregrinatio

- Every faction in the Tribunal and book packs now has its kind, where 304 of 477 were Other; magicians' traditions are hedge covens, and the background chapters filed as factions (Iceland's customs, the Nile's tongues and manners, the Baqt, the Flemish cloth fairs and more) are customs. The Great Hunger and the Hope are Bestiary creatures, each one vast spirit. Importing a pack again doesn't change the factions a saga already has.

## 3.77.0 — 2026-11-05

### Mappa Mundi

- Content packs carry their Tribunals' maps and the pins of their records. Importing a pack adds its pins only where the saga has none of that record on that map, so importing it again never moves a pin you placed or brings back one you took off; a pack's map of a Tribunal the saga already has joins it, or is matched to its map of the same name.

### Peregrinatio

- The Tribunal packs can ship a map with a pin for each covenant and place, placed by clicking on the Atlas and written into the pack, on a placeholder until the map is drawn. No pack has one yet.

## 3.76.0 — 2026-11-04

### Illuminatio

- The title page has a **New Saga** button, between All Sagas and Help: it goes to the sagas and opens the New Saga form at once, and the new saga opens when you save it. Cancel and you stay on the sagas. The terminal's title page offers it too.
- The title page matches Sortilegus's: All Sagas now reads "Choose one to open" ("None saved yet" before the first).

## 3.75.0 — 2026-11-04

### Orbis

- **Needs You** gathers what is waiting on the storyguide: open stories (those whose Revisit year has come first), experimental effects not yet described, and a threat's dated stages still Pending after their season. It is a section above Looking Ahead in the terminal, a chapter after Ahead on the desktop, and the Seasons panel counts it. Edit (on the desktop, Open) goes to the record where each is dealt with, and a row leaves the list as soon as it is.
- **Take Up the Tale** writes a chapter of a story: the season, and what the troupe did, met or avoided, as an entry of its own in the covenant's Diary. It is offered on an open story in the Diary, on the Region's Open Stories and on Needs You. A story lists its chapters, oldest first, and resolving one asks for its last chapter, how it ended.
- A threat takes up the tale too: its chapters go in its Diary and each troupe covenant's, and recording a stage's outcome can take one (What the troupe did). A story grown into a threat now names it (and the covenant's Connections link to it), and the threat shows the story it grew from with that story's chapters.
- Deleting a story that has chapters asks whether to keep them in the Diary or delete them too.
- A special result's change, or a modified effect that changes nothing the app works out, is now marked "not yet described" until its words are given, as a side effect was.

## 3.74.0 — 2026-11-03

### Mappa Mundi

- Exports carry their pictures. A character's export takes their portrait, and Export Saga and Export Pack take the maps (and portraits) their records have: such an export is written as a zip, `.amm.zip`, holding the same file and the pictures. An export with no pictures is still a plain `.amm.json`.
- Import reads a `.amm.zip` as it reads a `.amm.json`: its maps are copied into the maps folder (one already there is kept) and each portrait under its character's new name, so a map made on one computer shows on another. Imported maps get ids of their own, never one of this saga's.

### Scriptorum

- The terminal's file list for Import and Update from a File shows `.zip` exports beside `.json` ones.

## 3.73.0 — 2026-11-03

### Mappa Mundi

- **Set Scale** on the Atlas: click the two ends of a map's scale bar and say how long it is, in leagues or miles. A league is three miles (Grand Grimoire of Hermetic Spells p. 48; Transforming Mythic Europe p. 108).
- **Measure**, once a map has a scale: click two pins or points to see how far apart they are, in leagues and miles, in a straight line.
- The **Travel** calculator fills in the miles, as the crow flies, when From and To are both on a map with a scale, and measures them as a direct distance so the winding way is allowed for.

## 3.72.0 — 2026-11-03

### Illuminatio

- The app's icon is now the title page's illuminated A, gilded on its quartered ground, on the Windows taskbar and in Alt-Tab, as Sortilegus shows its S. It is drawn by the app itself, sharp at every size.
- `run-gui.bat` opens Armarius with no console window left behind it, so the taskbar shows Armarius alone rather than a Command Prompt beside it.

## 3.71.0 — 2026-11-03

### Mappa Mundi

- The desktop's saga page has a new chapter, **The Atlas**: the saga's maps, each with a pin for the covenants, places, towns, lords and creatures on it. Scroll to zoom and drag to look around. Hovering a pin shows the record in the Inspector, clicking it opens the record's page, and Back returns to the map where you left it.
- A map belongs to its Tribunal (a Tribunal can have several, such as the whole region and a city drawn larger), or to the saga for a region with none. **New Map** takes its name, Tribunal, picture (PNG, WebP or JPEG, copied into a maps folder beside the saga files) and a credit line; **Edit Map** swaps in a new picture and every pin keeps its place.
- A map not drawn yet shows a placeholder: parchment with a lettered and numbered grid, a compass rose and the map's name, in the shape of the map to come, so pins placed now land close when the picture arrives.
- **Place on Map** puts a covenant, neighbour or creature where you click; drag a pin to move it; right-click it to open it, make it secret or take it off the map. Anything without a pin of its own shows at the pin of what it sits in (a laboratory at its covenant, a covenant in a forest at the forest), and a mobile covenant follows its stop as the seasons pass.
- **Table view** leaves the secret pins off, for a screen your players can see. A secret pin has a dashed ring.
- A covenant's, laboratory's, neighbour's or creature's **Manage** chapter has **Show on Map**, which opens the Atlas on its pin.

## 3.70.3 — 2026-11-03

### Illuminatio

- Deleting a saga no longer closes the app. A window that had just closed could be tidied away at the wrong moment and take the app with it; closed windows are now kept until they are safely gone. This may also be what closed the app once after saving a form.

## 3.70.2 — 2026-11-03

### Fundamenta

- The terminal's screen tests no longer fail now and then when the whole suite runs in parallel: after a tab switch they wait for its focus to arrive, and a test that ends on a form waits for the form to finish opening.

### Scriptorum

- Switching a sheet's tab redraws the terminal's key bar once, not twice when the computer is busy.

## 3.70.1 — 2026-11-02

### Pagina

- Add a Stop is offered only to a covenant on the move: one with Constantly or Erratically Mobile, attached or named in a sketch's What Matters. On the desktop, Whereabouts' Add does it, so the spare button beside Edit Description is gone.

### Glossa

- Help on Whereabouts and the mobile covenant how-to say Add a Stop needs a Mobile Hook.

## 3.70.0 — 2026-11-02

### Illuminatio

- Every list of people, magi and companions too, has a Year Arrived column. A line whose people came in different years shows Varies, with an indented row under it for each group: how many and when. A year in italics is newcomers still growing used to the Gift.
- Edit on a covenfolk line has a year for each group of its people, so they can be re-dated; groups given the same year merge. Magi and companions take a Year arrived on their Edit.
- Someone added in play arrives in the saga's current year unless you change it; while a covenant is being created its people start as here since the founding.

### Glossa

- Help covers the Year Arrived column, re-dating, and that recruits and departures go into the covenant's Diary.

## 3.69.0 — 2026-11-02

### Computus

- New covenfolk dilute Familiarity. Each covenfolk line remembers when its people came; Familiarity is the average across the covenfolk, each group growing used to the Gift at 2 points a year from when it arrived, so recruits pull it down and it climbs back to its most. Companions and animals don't count.

### Illuminatio

- Recruit and Depart sit beside Add, Edit and Delete on the Specialists, Craftspeople, Turb and Other Covenfolk lists. Recruit adds people to a line with the year they came; Depart takes people away from the group you choose (those here since the founding, or a year's arrivals), with why. Both write the Diary, and a line everyone has left is removed. Click a line to see in the Inspector when each group came and how used to the Gift they are.

### Glossa

- Help describes newcomers, Recruit and Depart.

## 3.68.0 — 2026-11-02

### Illuminatio

- A covenant's chapters run in a new order: Overview, Charter, People, Covenfolk, Laboratories, Library, Treasury, Inventory, Manors, Projects, Seasons, Diary, History, Secrets, Build, Manage. Possessions is now called Inventory on the desktop.
- The Treasury shows its working. Yearly Expenditure gives each row's cap per craft, its total after savings and how it is reckoned; Craft by Craft sets what each craft is worth against its cap; Wealth adds what the covenant can afford and next year's Inflation, and the points it is all reckoned on sit under their own heading.
- When Wealth can't cover a deficit, Covering the Deficit lists the book's ways out with the covenant's own figures, in place of the old warning.
- Contested income and vis sources carry a red ! with the figure struck through and the 0 they give beside it, and say what contests them or how long they are secured. Settle records the story that settled one: it is secured for five years and the Diary says so.
- The Year's Purchases lists what the covenant buys, from the Goods catalog (Buy from Goods) or entered by hand, and adds it to Sundry with the Pound of Enumerus. When the year closes each purchase goes into the Diary under Purchases & Sales.
- The Covenfolk chapter is redrawn. Loyalty shows its four figures in a row, what the score means and how far the next one is, then the situational modifiers as a ledger. Household has a Staffing ledger, reading Met, Shortfall of 2 or Excess of 1 in words, and an Inhabitants ledger with what each group costs a year, closed by its total. Click any figure or line to see its working and rule in the Inspector. Craftspeople show what each one saves.

### Computus

- Magic Servants and Magic Teamsters now lower the servants and teamsters a covenant needs, one each.
- The most one craft may save on a cost is rounded down, as the book's worked example does, so a single craftsman can no longer save more than his share.

### Glossa

- Help and the covenant how-tos describe the new Treasury, Inventory, Settle, The Year's Purchases and the Covenfolk ledgers.

## 3.67.0 — 2026-11-01

### Illuminatio

- Boons and Hooks line up again. Suggest a Story moves to the line under the Hooks' title, beside their points, so the title row no longer wraps.
- Add a Stop moves beside The Covenant's Edit Description (beside What Matters on a sketch), and goes away once Whereabouts shows, as its Add does the same.
- The Minor, Major and Free pills are one fixed size on every card, however long the card's name runs.

## 3.66.0 — 2026-11-01

### Illuminatio

- The saga has a new Saga Settings chapter, drawn as cards under headings like Books in Play: Saga Details, Seasons, Optional Rules (sorted by what they touch, each naming its book) and Tribunal. A card says briefly what it does and has its switch at the upper right, which takes effect at once; click the card to read it in full in the Inspector. A rule whose book is out of play is greyed out. Edit Saga now changes only the name, storyguide and description.
- Season medallions is now Medallion Style, as it draws every medallion, an aura's and a Loyalty's too. Clicking it shows an example of each set in the Inspector.
- Ruling Templates opens wider and longer, and the small lists in forms are ruled as a ledger; rows written as a title and words show the title in red in a column of its own.

### Glossa

- Help no longer says a book is put in play in Edit Saga: that is Saga Content.

## 3.65.5 — 2026-11-01

### Illuminatio

- Bluetooth speakers and headphones no longer swallow the sounds: while the sounds are on and Armarius is the active window, it keeps the audio device awake with silence, so a page turn is heard every time.

## 3.65.4 — 2026-11-01

### Fundamenta

- The app's look lives inside the app again rather than in a package of its own. The solo assistant keeps its own copy from now on, so the two can go their own ways. Nothing changes on screen.

## 3.65.3 — 2026-11-01

### Illuminatio

- The title page's name and every illuminated letter are now in Manufacturing Consent, a blackletter face. Other headings keep their lettering.

## 3.65.2 — 2026-11-01

### Florilegium

- (Form) Resistance as ten Abilities, one per Form, from *Realms of Power: Magic*.

### Peregrinatio

- The Great Desert's scorpion has its Ignem Resistance as a real Ability, and Liam and Damhan-Allaidh have the Arcane Pictish, not a living language.

## 3.65.1 — 2026-11-01

### Fundamenta

- The app's look (its colours, ornaments, page pieces and fonts) now lives in a small package of its own, so Armarius's solo assistant can share it. Nothing changes on screen.

## 3.65.0 — 2026-11-01

### Extra Ordinem

- **Galdramen**: a new tradition from *Land of Fire & Ice*, with ten Songs and three new actions: Conjure a Spirit, Bargain with a Lord (with an optional roll) and Bind an Item. Its Virtues show the Galdor chapter even for someone without the full tradition.
- **Trollsynir**: a new tradition on the Gruagach Arts, with the Jotnar language, as *Hedge Magic* describes them.
- Mighty Fylgja and Large Fylgja can be taken as many times as you like, and the sheet shows the Might, powers and Size they reach.

### Florilegium

- Iceland's ranks, from Bondi to Storgodi, as Social Status Virtues, with new Abilities and Virtues for galdor and (Magic) Summoning.

### Peregrinatio

- Einar and Vifil have working sheets, and the Iceland pack's magic now points to these rules.

### Glossa

- A new guide: **How to play a galdraman**.

## 3.64.2 — 2026-10-31

### Glossa

- What's New lists the finished rounds of book packs as Peregrinatio XII to XVIII.

## 3.64.1 — 2026-10-31

### Peregrinatio

- The Iceland pack now agrees with the other packs: Ebroin's office in the Icelandic Wars, Pralix as founder of House Ex Miscellanea, the spelling Damhan-Allaidh, Durenmar as the Rhine's covenant, and Sinus Wodinis as *Mythic Seas* gives it. The Gray Bull follows *Land of Fire & Ice*, and Blood of Innocence ends with Vindolanda registered in Normandy.
- Corrected the Hibernia pack: Pralix hunted Damhan-Allaidh's supporters.

## 3.64.0 — 2026-10-31

### Pagina

- A covenant's Aura Boons now raise its own Place: its home, or a Place travelling with it. At a stop with neither, they stay behind, and Whereabouts says how to give the aura an anchor.
- A stop logged ahead now drops the Aegis when it comes due.

### Orbis

- **Overcome It**: a Fast-Cast spell that works now clears the magus of the trap.

### Peregrinatio

- Ticking a story when importing a pack now begins it, and dormant stories come in unticked.
- The import form's choices now reach the import: "Use this book's..." and leaving a magus out.

### Gauntlet

- Antagonist templates now ask for the languages and lores they leave open.

### Scriptorum

- The terminal now shows the notes a section's action ends with, such as an Overcome It outcome or the Aegis dropping.

### Illuminatio

- A long confirmation now scrolls, on both front-ends, so its button stays in reach.

## 3.63.0 — 2026-10-31

### Peregrinatio

- The packs now mark where ships can go: 112 ports, 9 anchorages and 12 seas, straits and working rivers, so a ship covenant has somewhere to stop.
- Each port town has a harbour Place beside it, linked from the town, since a stop must be a Place. Ports the books only name, such as Varna and Collioure, have one too.
- A harbour holds its own aura: Divine 3 for a town or city and 2 for a village, as the Definitive Edition gives them, or the book's figure where it prints one. Stopping at a port puts a ship's magi inside the Dominion, and the harbours of Andros and Barfleur now do the same.

## 3.62.1 — 2026-10-31

### Pagina

- Advance Season no longer offers to move a covenant to the place it is already at: it offers the next leg of the route that is a real move.
- Whereabouts shows the aura a covenant really has at each stop, with its Boons, its own travelling aura and its regio counted.
- A ship apart from the fleet says so on Possessions, with where she is and who is aboard.

## 3.62.0 — 2026-10-31

### Peregrinatio

- Every Fourth Edition creature, in the Greater Alps, Land of Fire & Ice, the Levant and Novgorod, is converted to the Definitive Edition, so the unconverted notices are gone. Each record's notes keep what the book printed.
- Might now follows a creature's role in a campaign: unique beings keep theirs, a creature with a 5e relative takes the relative's, and others use the Realms of Power charts. The Barbegazi drop to Might 5, with their snowstorm a fixed power.
- Combat and Soak are worked out again from the Definitive Edition's weapons, calibrated on beasts printed in both editions, and powers are priced by the Realms of Power tables. Giants take their clan's Form, and demons their order and Hierarchy.
- The packs' Fourth Edition characters are converted again: removed Abilities now pass on all their experience (Certamen to Penetration, Disputatio to Teaching, Legend Lore to Area Lore, Storytelling to a Living Language, an Affinity to its Art), and Talents become their Virtues and Abilities.
- A spell the catalog lacks now stays the magus's own, designed by the Definitive Edition's guidelines, in place of being swapped for an unrelated one. Only magic that is impossible now is swapped.

## 3.61.1 — 2026-10-31

### Peregrinatio

- Every pack now keeps its vis and books in secrets, not in a place's or covenant's public text.
- A final read of *Lands of the Nile*, *Between Sand and Sea*, *Land of Fire & Ice*, *The Icelandic Wars* and *Antagonists* against their packs: missing details added, errata for the Baboon and Elephant applied, spoilers moved to secrets, and Gizeh and the Sabeans each merged into one record.
- Galerius and Ingrid's talisman attunements now show on their sheets, and Galerius's spells are the Definitive Edition's, with the book's figures noted.
- Creatures in the Alps and Iceland packs now say their stats are unconverted Fourth Edition figures. Iceland's Fourth Edition Abilities with no counterpart have their experience spent on current ones.

### Pagina

- Editing a sunk or taken ship no longer loses her fate.

### Glossa

- A new guide: **How to build a tomb**.

## 3.61.0 — 2026-10-31

### Peregrinatio

- **Land of Fire and Ice**: Iceland as a region pack, with *The Icelandic Wars*: the island's quarters, law and Church, its people, giants, trolls and landvaettir, the galdramen and trollsynir, Vindolanda and Wormhout as covenants with no Tribunal, and the book's long stories, dormant until you begin one.
- **Antagonists**: a pack of the book's ten recurring opponents, for any saga, with their plots in secrets and their stories dormant.
- *Lands of the Nile* now holds real tomb records: Cleopatra's and Arrakkamani's tombs, and the book's example curses, wards, talismans and traps.
- The Northern Seas and Favonius now travel: the Northern Seas opens at sea, and Favonius's fleet and ships are travelling places.

### Gauntlet

- With *Antagonists* in play, New Character offers its people with printed stats as templates, named **Antagonist -**.

### Orbis

- **Overcome It** now walks a trap from start to finish: who is in danger and who is with them, a look for the trap by the light there, each character's action in turn, and the trap last. It can leave the trap sprung or reset, and it goes in the diary. Talismans and wards can be overcome the same way.
- A trap can be several traps' cost, say how it is spotted, and fire only once; an enchantment can be one that no one can overcome.
- A place can say what waters it has (Open water, Anchorage or Port), and what travels with it.

### Pagina

- **Mobile covenants**: a covenant now has Whereabouts: a log of its stops, each a place in The Region, and a planned route, which can be a circuit. Advance Season asks whether it moves on, stays or goes elsewhere. A move drops the Aegis, its aura follows the stop, and a ship holds an Aegis only at a Port.
- A ship can leave the fleet with the magi you choose, keep its own stops, and rejoin. Its laboratory and magi take their aura from where it is.

### Florilegium

- New Virtues, Flaws and Qualities from *Lands of the Nile*, *Between Sand and Sea* and *Antagonists*, among them Child of the House, Favored Slave, 'Abid, Crushing Jaws, Swallow Whole and Gift of Thumbs, plus Church Lore.
- Corrected a misprint: Ominous Levitation of the Weighty Stone.

## 3.60.0 — 2026-10-31

### Peregrinatio

- **Lands of the Nile.** Egypt, Nubia and Ethiopia as a region pack: their towns, churches, peoples, monuments, creatures and stories, the Cult of Dedun, and Siwa Oasis, Ikhmindi and Adulis as sites for a covenant.
- **Between Sand and Sea.** Mythic Africa from the Atlantic to Siwa: its peoples, coasts and desert, the Tuareg and settuten, the monstrous races and jnun, Carthage's gods and a bestiary. The two packs import together and share one Great Hunger, Hope and pact of 1225.
- **A choice over stories told differently.** If a saga already has a story from a pack, told another way, as the Fifth Crusade is, the import asks which to keep.

## 3.59.0 — 2026-10-31

### Peregrinatio

- **Through the Aegis on top of the Tribunal packs.** The Northern Seas, Jardin, Didyma, Longmist and Collem Leonis, with every magus, book, ship and vis source they print. It's a file of its own: a saga without it matches the Tribunal book exactly, and turning it on adds the covenants and takes its version where the books differ. It stays on, so a Tribunal pack imported later takes its part too.
- **Magi of Hermes.** Fifteen magi at every age the book prints. The import asks for a base year and an age for each, or leave them out, and works out the year of birth. Conscientia joins Durenmar, and the printed Marcus replaces the Theban pack's.
- **Legends of Hermes.** Conciatta, Fortunata, Hérisson, Hermanus and Thomae: their sites, guardians, treasures and stories, the stories dormant until you begin them.
- **Faeborchless,** the Dancing Shield Feat, joins the Virtues.

## 3.58.1 — 2026-10-30

### Peregrinatio

- **The shipped packs reviewed.** Every pack was rebuilt and compared with
  the one shipped, and nothing was added, removed or renamed. The Cradle
  and the Crescent's Mongol Conquest now carries the stages in Russia and
  Poland it shares with the Novgorod pack, and The Sundered Eagle's Sibyl
  has Divination as a Supernatural Ability. Sagas you already have are
  unchanged: a pack is a copy.
- **Help on importing a pack again.** The book packs guide says what a
  newer copy of a pack adds and what it leaves alone.
- **Editions VI to XI.** The six packs since Against the Dark now have
  their editions on this page.

## 3.58.0 — 2026-10-30

### Pagina

- **More Interests for a character.** Agents and Research are cards that
  take their chapters off the sheet, and an agent on record or research
  under way keeps them on. Hermetic Mysteries gathers The Mysteries' spirits,
  dreams, sacrifice and alchemy. Research and Hermetic Mysteries are for
  magi, so other characters don't see them. Learn a Cantation joins
  Apprenticeship.
- **A covenant has Interests too**, on its Manage chapter: Manors takes the
  Manors chapter off its sheet and Ships its list of ships, and a manor or
  a ship on record keeps them on.

### Gauntlet

- **A covenant's Creation Worksheet has a Review Interests step**, before
  its Review. Both worksheets remind you that interests can change at any
  time, as the character or covenant grows.

### Illuminatio

- The Interests window scrolls its cards when there are many, keeping the
  Inspector beside them.

### Glossa

- Help for Interests, the creation guides and the worksheets follow these
  changes.

## 3.57.0 — 2026-10-30

### Illuminatio

- On the desktop, the saga's chapter The World is now **The Covenants**: the
  covenants, then the characters and laboratories that belong to none.
- **The Tribunals moved to the top of The Region**, with their New Tribunal
  card, above the Region's facts and neighbours.
- The help says so, counts the saga page's eight chapters, and the Tribunal
  choice on a covenant's form no longer points to a New menu the desktop
  doesn't have.

## 3.56.0 — 2026-10-30

### Extra Ordinem

- **Yatu Magic works.** All of a sahir's magic reads the aura as Magic or
  Faerie, whichever suits it best, for its total and botch dice, and an
  aligned Sihr may use its own realm too; they gain no Warping from living
  in Magic or Faerie auras.
- A sahir can summon with another summoning art in place of Sihr: (Faerie)
  Summoning, as most yatus do, the Goetic Summoning or Elementalist
  Summoning, each read by its own realm.

## 3.55.0 — 2026-10-30

### Extra Ordinem

- **A sahir's Sihr can belong to another realm.** One with the Sihr Ability
  chooses its realm on the Traditions form: Magic, as most are, or Faerie,
  Divine or Infernal. Their summoning then reads the aura by that realm,
  for its total and its botch dice, and the Summoning rule says what that
  version changes in the bargain. The Solomonic arts stay Magic.

## 3.54.1 — 2026-10-30

### Fundamenta

- **A crash now leaves a trace.** If the desktop app closes itself without a word, `crash.log` in your data folder records where it was, and `tools/read_crash.py` reads the Windows crash report in plain words beside it. The crash seen after saving a Specialty couldn't be reproduced and is not fixed.

## 3.54.0 — 2026-10-30

### Illuminatio

- **Interests cards fade when turned off**, and lift again when turned on.

### Pagina

- **Religion is an interest.** Turn it off and the Religion chapter leaves
  the sheet, for a character whose faith will never come up. Its card
  counts what the books and the character's own faith offer, and the
  Inspector lists what belongs to other faiths. A Church career keeps it
  on, and brings the chapter back if one begins.

### Fundamenta

- **Every form asks before losing unsaved changes**, on the desktop and in
  the terminal: Cancel, the close button or Esc asks first if anything has
  changed. A form with Close instead of Cancel doesn't ask.

### Glossa

- Help for Interests, the Religion chapter and how windows work follows
  these changes.

## 3.53.0 — 2026-10-30

### Illuminatio

- **Interests is a window of cards.** Each interest has a card saying what
  it is and how many actions it adds in this saga, counting those whose
  book is in play. Click a card and the Inspector says who it is for, what
  each action does, whether it is on the Deeds chapter or on Planning, and
  which book the others wait for. A card whose books aren't in play is
  faded and locked, and keeps the character's choice. Session & Reputation
  has a card too, always on.
- **Every popup has the app's title bar** in place of the Windows one:
  forms, lists, questions and notices alike. Forms and lists can maximise
  and resize; questions and notices just close. Choosing a file or folder
  still uses the Windows window.

### Scriptorum

- The Interests form says in a line what each interest is.

### Glossa

- Help for Interests and for how windows work follows these changes.

## 3.52.0 — 2026-10-30

### Illuminatio

- **Traditions have a chapter of their own on Saga Content, as cards.** Each
  book has a heading with a switch for all its traditions, and each
  tradition is a card with its name, a switch and what kind of tradition
  it is. Click a card for what it is and what it adds, with a switch at
  the Inspector's top right. Saga Content opens faster for it: the chapter
  is drawn when first turned to.
- **The Books inspector says what a book is.** Click a book for a short
  overview, how much it holds and its special rules: optional rules,
  seasons, kinds of book and traditions. A saga source shows what cites it.

### Extra Ordinem

- Every tradition has a kind: Ex Miscellanea, Hedge, Mystery Cult, Faerie,
  Holy, Infernal, Rival or Ancient. Its realm follows only when that is
  new information, as in "Ancient Tradition · Faerie"; one whose magic can
  belong to several realms lists them.
- Corrections from the books: Céli Dé and Caerfloron's Line are House Ex
  Miscellanea traditions, the Heronic Mechanicians have their book's name,
  and six traditions now cite only the book they are in, so they no longer
  stay offered through a book that merely lends them rules.

### Florilegium

- A spell's Source column shows the saga source it cites, not just "Saga".

### Glossa

- The help for Books in Play and Traditions Offered says what changed.

## 3.51.0 — 2026-10-30

### Extra Ordinem

- **Every tradition of a book in play is offered until you turn it off.**
  A book put in play brings its traditions with it; sagas saved before
  now offer every tradition of their books in play too.
- Traditions Offered lists every tradition by book, in the order of
  Books in Play; one whose book is out of play is greyed out (dimmed on
  the terminal), and a tradition from two books sits under the one in
  play.

### Illuminatio

- On the desktop, Traditions Offered has a heading per book with a chip
  that offers all of its traditions or none, and each tradition is a
  chip of its own, filled while offered: click it to switch that one.
  Hover over a tradition for its details. The section has no Edit
  button any more; the terminal keeps its tick list.
- House Rules has a **Move to Source** button.

### Florilegium

- **Saga Sources for everything of the saga's own.** Spells, goods and
  Mystery Cults can cite one of the saga's sources, as House Rules do,
  chosen from the same drop-down: a spell citing a source out of play
  leaves the spell lists, a cult's Scripts leave Initiation, and a good
  is marked "(not in play)".
- Renaming a source carries to everything citing it, Delete refuses a
  source anything still cites, and the source's counts include them all.
- **Move to Source** (More on the terminal) makes several House Rules
  cite one source, or none, at once.

### Glossa

- A new how-to, How to keep homebrew in a source; the help for
  Traditions Offered, Saga Sources, House Rules, goods, spells and cults
  says what changed.

## 3.50.0 — 2026-10-30

### Illuminatio

- **Undertakings.** A covenant's Seasons chapter has a section of what
  the troupe sets out to do besides the seasons' plans, each button
  beside a line saying what it does: Begin Project (no longer beside the
  covenant's description), Travel, and The Hunt and Area Lore on the road
  (no longer on the Ahead header). The saga's Seasons page has the same
  for Travel and the road.
- **A Season's Work on the laboratory.** Bind Familiar and Perform Ritual
  leave the Planning header for their own section under it, each with its
  line.
- **Edit at the top of the page.** A Tribunal's and a neighbour's Edit sits
  beside the name at the top of the page, as a character's and a
  covenant's do, instead of on two of their sections.

### Pagina

- **Experiment on a Script is the Mystagogue's.** It moves from Saga
  Content's cult degrees to the Mystagogue's own Deeds chapter, under a new
  interest, Mystery Cults, as The Mysteries has the experiment played out
  with her rolls (pp. 18-20). With several cults it asks which first.

### Glossa

- Help for Undertakings and the moved buttons.

## 3.49.0 — 2026-10-30

### Illuminatio

- **Every desktop form opens in a window.** A character's sheet and the
  Creation Worksheet now open their forms, lists to choose from and
  "Are you sure?" questions in a window of their own over the page, as
  every other page does since 3.43.0-3.48.0. No form takes the place of
  a section any more.
- With a form open, its window takes the keys: Esc cancels it, and
  pressing a page's button brings the open form forward instead of
  opening a second one.

## 3.48.0 — 2026-10-30

### Illuminatio

- **The saga's pages open their forms in windows.** The saga's own page
  (The Region, Conflicts, Seasons and Saga Management), the Seasons
  page, Saga Content, a Tribunal's page, and a fight's and a siege's
  pages now open every form, list to choose from and "Are you sure?"
  question in a window of its own over the page. Only a character's
  sheet and the Creation Worksheet still open forms in place.
- A long form such as Export Pack's list of ticks scrolls inside its
  window, with its Export button always in sight.

## 3.47.0 — 2026-10-30

### Illuminatio

- **Laboratory, familiar, creature and neighbour forms open in windows.**
  As on a covenant's page, every form, list to choose from and "Are you
  sure?" question on these pages now opens in a window of its own over
  the page, instead of taking the place of the section.
- A form in a window grows when a choice shows more of its fields: Lab
  Work starts with only the Lab work to choose, and its window grows to
  fit what that work asks for. A window you have widened by hand keeps
  its size.

## 3.46.0 — 2026-10-29

### Pagina

- **Interests: leave off what a character won't do.** A person's Manage
  chapter (More on the record in the terminal) has Interests, a tick for
  each kind of deed the books bring: Knightly, Scholarly, Insight, Craft &
  Trade, Tribunal & Order, Dealings with Faerie, The Infernal,
  Apprenticeship and Covenfolk. Untick one, a magus's Knightly or a
  blacksmith's Scholarly, and its actions leave the Deeds chapter, A
  Season's Work and More. Everything starts ticked, saves made before
  this included, and Session & Reputation is always there.

### Gauntlet

- **Review Interests** is a new step of a character's Creation Worksheet,
  before Finishing Touches, for unticking the interests a new character
  won't take up.

### Glossa

- Help for Interests, and the creation guide, the Deeds help and How to
  find an action say where to change them.

## 3.45.0 — 2026-10-29

### Pagina

- **A Deeds chapter on the character sheet.** What a character can do in
  play that the saga's books bring now has its own chapter instead of a
  row of buttons on whichever section it touched. Each action sits under
  an interest, beside a line saying what it does: Session & Reputation
  (End of Session, Reputation Roll, House Acclaim), Knightly, Scholarly,
  Insight (Font of Knowledge, Divination, Astrology), Tribunal & Order,
  Dealings with Faerie, The Infernal, Apprenticeship and Covenfolk. A
  heading with nothing to offer the character is left out, and while a
  character is In Creation the chapter says its deeds wait until they are
  In Play.
- **A Season's Work** on the Planning chapter, under This Season, gathers
  the season-long work the books bring the same way: a season on the
  tourney circuit, Labor Points, investing and selling, an apothecary's
  store, Greek Fire, careers, Turbulence, a grog's story experience, a
  pilgrimage and Philosophic Alchemy. This Season's own buttons keep to
  planning the season.
- The Reputations, Abilities and Personality Traits sections keep their
  own Add, Edit and Delete and the Definitive Edition's actions. The
  Sundered Eagle's icons and A Mother's Curse join the saints in the
  Religion chapter.

### Scriptorum

- **More groups what it offers.** The terminal's More lists the
  Definitive Edition's actions first, then each interest's under its
  name, as the desktop's Deeds chapter does.

### Glossa

- Help for the Deeds chapter and A Season's Work, the moved actions' help
  saying where they are now, and a new guide, How to find an action.

## 3.44.0 — 2026-10-29

### Florilegium

- **A supplement's actions leave with its book.** When a book is out of
  play in Saga Content, the character sheet no longer offers the actions
  it brings, on the desktop's section buttons or in the terminal's More
  menu. Tournament and Melee Event now need Lords of Men. Labor Points and
  selling goods need City & Guild, sin and Ars Goetia Realms of Power: The
  Infernal, covers Houses of Hermes: Societates, spirits, dreams,
  divination, astrology and alchemy The Mysteries, a Wizard's War tunnel
  Hermetic Projects, and rewards, punishments and pensions for grogs
  Grogs. Definitive Edition actions, Hubris among them, are always
  offered.

## 3.43.0 — 2026-10-29

### Illuminatio

- **A covenant's forms open in windows.** On the desktop, every form,
  list to choose from and "Are you sure?" question on a covenant's page
  now opens in a window of its own over the page, instead of taking the
  place of the section. A button that asks several things opens its
  windows one after another, and clicking another New while one is open
  brings the open one forward. The other pages follow, one at a time.
- Forms that open in a window are sized to fit what they hold: wide
  enough for long labels with their fields beside them (Edit Loyalty's
  fields no longer run off the right edge), and tall enough for text
  boxes, hints and the summary under the fields (Travel, Use a Template
  and Area Lore no longer scroll or cut off their hints).

## 3.42.0 — 2026-10-29

### Illuminatio

- **Books in Play cards say what each book brings.** On Saga Content's
  Books chapter, each card counts what its book adds to the saga: its
  Virtues & Flaws, Laboratory Virtues & Flaws, Boons & Hooks, Abilities,
  spells, Shapes & Materials and Goods, and its optional rules, season
  activities, kinds of book and traditions ("29 Virtues & Flaws, 45
  spells, 1 kind of book"). A book the app has nothing from yet says so.
- The books are grouped by book line: the core book first, then The
  Order (Houses of Hermes, then The Order at Large), Realms of Power,
  Tribunals, Mythic Europe, The Lands Beyond, Non-Hermetic Magic,
  Scenarios and Transforming Mythic Europe, then the saga's own sources.
- A book out of play is drawn faded.
- Click a supplement's In play / Not in play chip to put it in or out of
  play; the chapter's count follows and the saga is saved. Edit still
  ticks many books at once.

### Glossa

- The House Rules help's paragraph on what the app works out for a
  Virtue, Flaw, Boon or Hook had lost its opening words; it reads whole
  again.

## 3.41.9 — 2026-10-29

### Illuminatio

- A covenant's History chapter has a quill for its icon, so it no longer
  looks like the Diary's calendar beside it.

## 3.41.8 — 2026-10-29

### Fundamenta

- **The last of the sprawling functions are broken up, nothing new to see.**
  The fight's odds, copying and translating books, importing books from a
  file, the Bestiary's creature builder, the later-life checks, the casting
  reminders and spell lines, the lab plan, Acclaim, work-of-art, study,
  fight-magic and Normandy Library forms, the Description tab and the saga
  page are each split into smaller pieces that do one thing. The guard
  against sprawling functions now has nothing on its list. The app looks and
  works exactly as it did.

## 3.41.7 — 2026-10-29

### Glossa

- **A shorter, up-to-date design document.** DESIGN.md now sets out how
  Armarius is built today: one shared core with the terminal and desktop
  on top, the design patterns the code uses and why each fits, how a saga
  is saved and merged, seasons and the world's turn, creation, and which
  screen conventions belong to both versions, to the terminal or to the
  desktop. The old plan's out-of-date limits and pointers are gone.

## 3.41.6 — 2026-10-29

### Glossa

- **A shorter, up-to-date README.** The project's front page now says in a
  few lines what Armarius does today (the sheets, the seasons, creation by
  the book, the Saga World, the Tribunal packs and sharing), shows the
  character and covenant sheets on the desktop and in the terminal, and
  keeps the developer's commands apart from getting started.

## 3.41.5 — 2026-10-29

### Fundamenta

- **The most tangled functions are broken up, nothing new to see.**
  Enchanting an effect, the casting and botch-dice sums, the lab total, the
  covenant's yearly accounts, a Tribunal hearing's form, familiar work and
  the lab's one-season jobs are each split into smaller pieces that do one
  thing. The app works exactly as it did, and the guard against sprawling
  functions now lists nine fewer.

## 3.41.4 — 2026-10-29

### Fundamenta

- **A guard against sprawling functions.** A new check fails when a function
  grows past 120 lines, 30 branches or 12 parameters (long flat lists of
  form fields are not counted for length). The 26 that are already past a
  limit are listed, and the check also fails when one on the list has been
  fixed, so the list can only shrink. The app works exactly as it did.

## 3.41.3 — 2026-10-29

### Fundamenta

- **Less repeated code, nothing new to see.** Thirteen functions and a
  dialog that nothing used are gone. Copies of the same code now share one
  version: the pass/advice/warn line in the creation steps, the familiar's
  ability form, the ritual-again form (in both front-ends), the diary
  writer, and the click, paint and selection code of the six ledger entries
  on the desktop. The app works exactly as it did.

## 3.41.2 — 2026-10-29

### Fundamenta

- The checks that compare every screen's text and keys with a saved copy
  now include the Greater Alps Tribunal's sheet and the three new books.

## 3.41.1 — 2026-10-29

### Fundamenta

- **Tidier code, nothing new to see.** The remaining workarounds that hid
  problems from the checks are gone: all but one of the notes telling the
  type checker to look away were stale or fixed at their cause, and the
  enchanting, familiar and laboratory seasons no longer reach back into the
  lab work they feed. Imports tucked inside functions to dodge a loop are
  now at the top of their files or the shared code is moved down, and the
  few that must stay say why. New checks fail if either habit comes back.
  The app works exactly as it did.

## 3.41.0 — 2026-10-29

### Peregrinatio

- Three more Tribunal packs from the Fourth Edition books, each converted
  by the Definitive Edition's guide, with an assumptions page listing
  every judgement call:
  - **Sanctuary of Ice: the Greater Alps Tribunal**: six covenants with
    their Boons, Hooks and chapters, about fifty magi (four converted
    from their stat blocks, the rest generated), Cymena the Redcap and
    Andru's familiar Crucifixo, the Tribunal of 1221 at the Icy North,
    the lords, Church and towns of the Alps, its ghosts and barbegazi,
    and eleven stories.
  - **Heirs to Merlin: the Stonehenge Tribunal**: nine covenants and 49
    magi with generated stats, the Redcaps of Mercer House, twenty
    fallen covenants in the Diary, the places of legend, England and
    Wales in 1220, and eleven stories.
  - **The Dragon and the Bear: the Novgorod Tribunal**: four covenants
    and 30 magi (nine converted), the trial of Pripet Maior on the
    docket for 1221, the Russian princes, the Polish dukes and the
    Baltic, the Slavic faeries and dragons with their powers repriced by
    Realms of Power: Faerie, and ten stories. The Mongols' stages in
    Russia and Poland are added to the record other packs share.
- The Levant's converted magi now follow the same readings: their
  printed ages, and Confidence at the Definitive Edition's baseline
  rather than the old score.

### Concilium

- The Greater Alps Tribunal's customs: a Chairs column on the roster,
  set on each covenant's form, and an Ostracism tab (twenty-one years'
  exile, needing one sherd in four). Stonehenge and Novgorod have notes
  on their customs.

### Florilegium

- Public Vis Source, a Minor Hermetic Virtue from Sanctuary of Ice.

## 3.40.0 — 2026-10-28

### Book of Hours

- Recreating a flawed creation is chosen, not typed: Invent Spell, the
  enchanting work and a Longevity Ritual list the magus's own creations
  an experiment changed in an earlier season, with their chart results,
  and the Magic Theory he experimented with is added to the Lab Total
  again (DE p. 274). For an experiment over several seasons it is the
  last season's score.
- A recreated spell is a new spell, and both stay known; when it is
  finished, Advance Season asks whether to retire the flawed one. A
  recreated item effect is a new effect beside the flawed one, and a
  second Longevity Ritual overrides the flawed ritual, the bonus
  included.
- A new how-to, "How to recreate a flawed creation".

## 3.39.0 — 2026-10-28

### Florilegium

- Lords of Men's animals are in the Bestiary while that book is in play,
  marked with their page: the pets (magpie, monkey, squirrel), the
  hunting dogs (lymer, alaunt, greyhound, running dog, mastiff), the
  horses (destrier, courser or rouncey, palfrey or jennet, hackney,
  working pony) and the hawks (the gyrfalcon, with the Errata's Com -2,
  and the peregrine, goshawk, merlin, lanner and sparrowhawk the book
  makes from it).
- The Church's Brother-Priest is the Definitive Edition's Brother
  Chaplain, so the catalog now has only the Definitive Edition's. A
  character saved with Brother-Priest opens with Brother Chaplain, and a
  Brother Chaplain now counts as clergy wherever Brother-Priest did (Holy
  Orders, a town's clerics, a holy man's standing).
- The catalog's Virtues and Flaws from Art & Academe, Lords of Men, The
  Church and City & Guild were checked against the Definitive Edition
  (and the Errata), which they all now follow.

### Gauntlet

- Twelve more of the books' characters can start a new character: Art
  & Academe's Leonardo Fibonacci, Gilles de Corbeil and Brogo the Dwarf;
  City & Guild's Obano and Doolin; and The Church's Clare of Assisi, the
  diabolist abbot Father Tino of Gradara, and its grog templates (the
  Anchoress, the Beguine, the Priest's Wife, and a Franciscan Nun and
  Friar), which are on a grog's list.
- A book's named character is listed by its role, then its name, such
  as "Guild Master Clothier - Doolin", so you can tell what it is for.
- A saint or an antagonist the book prints for the storyguide (Francis
  and Clare of Assisi, Father Tino) is marked "for the storyguide" and
  taken as printed, without its type's limits.

## 3.38.1 — 2026-10-28

### Fundamenta

- An exported character or laboratory carries its covenant's name, aura
  and realm. Imported into a saga with no covenant of that name, it
  brings a covenant with just those, so it keeps its aura; the preview
  lists it as having only its name and aura. A saga with one covenant of
  that name links to it as before, and one with two drops the link.

## 3.38.0 — 2026-10-28

### Pagina

- A covenant has a History chapter (a tab in the terminal, after the
  Diary): everything dated that is written about it in one timeline,
  oldest first. It reads the covenant's Diary, the diaries of its place,
  of the places inside it and of the people and factions placed there,
  and Ahead's one-off entries for it, without copying any of them. The
  same event written in the same words in two records is one row naming
  both.
- The history is told in eras you name, each with the year it begins;
  with none, it is told before and after the founding. What comes from
  the current season on is listed last, under Now and ahead.
- Edit changes an entry where it is written. Delete leaves an entry out
  of the history (it stays where it is written); left-out entries are
  hidden unless you choose to show them, and can be put back.
- Chips above the history (a tick for each in the terminal) hide or show
  each record's entries, to read one record's story on its own.
- The covenant's Attributes chapter is now called Overview, and a Sketch
  covenant's main tab in the terminal is called Sketch, as on the
  desktop.

### Insignia

- The History chapters of covenants and Tribunals have a scroll for
  their icon, so they no longer look like the Diary beside them.

## 3.37.0 — 2026-10-28

### Illuminatio

- On the desktop, a covenant's header shows its aura, Loyalty and
  Covenant Season as a row of medallions in the saga's set, the same
  size and level with each other, each named under it. The aura's
  medallion is in its realm's colour and Loyalty's is teal above zero
  and rose below, so their colour says what they are, never the season.
  A laboratory's aura is drawn the same way.

## 3.36.1 — 2026-10-28

### Illuminatio

- A covenant's card on the saga page shows its aura with its Boons and
  Hooks counted, as its own page does: each Aura Boon adds 1. A
  laboratory's card likewise shows the aura its Lab Totals use.

## 3.36.0 — 2026-10-28

### Pagina

- A covenant's charter has its Official Seal: whether a Quaesitor
  notarized it, who and when. The Charter tab says what the law makes of
  it: notarized, breaking it can be charged as a Low Crime; otherwise it
  is the covenant's own affair.
- Start a charter from a template: the Charter of Arae Flaviae from
  Covenants, given in full under the charter's sections, with the
  covenant's and its Tribunal's names filled in. Used unaltered, it
  counts as ratified at once. Save any charter as a template of your
  own, for any Tribunal or one Tribunal's customs, and forget one you no
  longer want.
- Each seal has a standing: full, associate or probationary member,
  Protected Guest, or expelled (struck through, and kept on the
  charter). A charter sets how many seasons its probation lasts, and
  says when one has run.
- Censure a broken clause: privileges withheld (with a warning when it
  is the magus's laboratory or his food and shelter, which may break the
  Oath of Hermes), his standing lowered, or expulsion. An expelled magus
  can be taken off the covenant's lists at once or later with End
  Membership, and Advance Season asks again each season while he is
  still there.
- The amended clause's note now says that several Tribunals, not all,
  make changing a member's obligation against his will a High Crime.
- A new how-to: How to draw up and keep a charter.

### Concilium

- Tribunals' own charter customs: in Provence a sworn charter is a
  legal obligation, breakable as a Low Crime even before it is
  notarized; in Thebes the Conciliatory Board reviews a new covenant's
  charter, ticked on Edit Charter.
- Charge at Tribunal on a broken clause of a binding charter puts a
  charge of a Low Crime on the covenant's Tribunal's docket.

## 3.35.0 — 2026-10-28

### Pagina

- A magus can stay as a guest at another covenant of the saga: Stay as
  Guest, beside Current Location, says where, since when and until when,
  the yearly fee (pawns of vis, pounds of silver, seasons of service or
  none), whether he may use its library and has a laboratory there, and
  the conditions of his hospitality. Arriving and leaving are written in
  his Diary and the host's.
- A host of a Rhine Tribunal fills in its Peripheral Code's terms: three
  to seven years, three pawns of vis a year, no laboratory owed.
- The host lists its guests (on Inhabitants, or a sketch covenant's
  Overview while it has any), with whether this year's fee is due; Pay
  the Fee hands the vis or silver over as Give does, or records the
  service, in both Diaries.
- While he stays, his casting counts the host's aura, and, with the use
  of its library, its books are his to study and copy. Deleting the host
  ends the stay, and importing him finds his host by name.

### Glossa

- Help for Stay as Guest (with House Jerbiton's code of hospitality) and
  the Guests list, and a how-to: How to stay at another covenant.

## 3.34.1 — 2026-10-28

### Fundamenta

- Importing a covenant, a pack or a saga export keeps its Charter of
  Covenant's seals when its magi are given new ids: each seal follows its
  magus. A seal whose magus isn't brought in and isn't already in the
  saga is left off, as the import's preview already says that magus is
  missing.

## 3.34.0 — 2026-10-28

### Orbis

- Threats have clocks: a row of squares filled as each stage comes (a
  dated threat) or as it moves along its track, on the threat's page,
  its card on the Region, the Region's Threats list (now with each
  threat's next stage) and Ahead.
- A place's trigger can move a threat along its track. When the
  trigger's season is played, Advance Season asks whether the troupe
  failed it (the threat moves on, and you're told which stage it
  reaches) or kept it, and writes the answer in the threat's and the
  place's Diary. Outside Winter this is its own short review, *The
  World This Season*, undone by deleting its entry like the yearly one.
- Delay or Hasten, in a threat's More, pushes it later or brings it
  sooner: a dated threat's stages still to come all move by the seasons
  you give, without retyping their dates, and a track's position moves
  back or on. The reason goes in the threat's new Diary tab.
- Open stories: a covenant's Story Event can say what it concerns (a
  character, a laboratory, the covenant or the Region). An experiment's
  story event names the magus, and a Disaster's covenant story the
  covenant. The Region lists every open story of the troupe's covenants
  under Open Stories, and a character's or laboratory's Connections
  names its own.
- Grow into a Threat makes an open story a threat of the Region, from
  its words, and marks the story Grown into a threat.

### Glossa

- Help for threat clocks, Delay or Hasten, Open Stories and Grow into a
  Threat, and two new how-tos: setting up a threat's clock, and
  following a story from its start to a threat.

## 3.33.0 — 2026-10-28

### Illuminatio

- The desktop's pages move a little, never in the way: the Inspector's
  new item inks in on its gilt leaf as a sheen crosses it, a chosen
  row's gold wash spreads from the left with its leaf after it, a
  chapter fades in with a small slide, and an experience line that has
  moved since you last saw it grows to its new length.
- A wax seal is pressed on the page for a moment when the season
  advances, and when a character, covenant or laboratory is moved to
  In Play.
- Reduce motion, the sparkle beside the speaker, stills every movement
  (the title page, the opening card and the dials too). Until you
  choose, it follows Windows' Animation effects setting.

### Glossa

- Help says what moves and how to reduce motion.

## 3.32.0 — 2026-10-28

### Pagina

- A Muslim's Faith section offers Invoke Baraka: a holy forbear's
  blessing, asked as a saint is invoked, at his shrine (the Qur'an
  anywhere), with the book's Muslim modifiers and its eight forbears,
  their Might, shrines and powers. A forbear is never threatened.
- The Hajj gives a Muslim Pious +3 and 3 Faith Points; made again, it
  restores them, never raising Pious above +3.

### Glossa

- Help pages for Invoke Baraka and the Hajj, and the faith how-to says
  what a Muslim may do.

## 3.31.0 — 2026-10-28

### Pagina

- A character's Church chapter is now the Religion chapter, right after
  Virtues & Flaws, in both versions. It opens with Faith: his religion,
  patron saint, Devotions, mystic path and the saints who have refused
  him, with Edit Religion.
- The saints, the mystic paths, God's aid and holy influence left the
  Personality Traits heading for Faith, and each is offered only to
  those the books allow: Threaten a Saint only after a saint has
  refused him, Devotion Points only with a Devotion or a positive Pious
  trait, Mystic Path only when Pious and tied to the Divine, God's aid
  not to a grog or one with Low Self-Esteem unless he has True Faith.
- Patron Saint is its own action, open to any Christian.
- A Christian has Petitions and the Canon Court; Holy Orders and
  Ordinations show only for one with a clerical Social Status or a
  grade, Perform an Exorcism only for a clergyman, and only a Christian
  may plan an Ordination season. Petition the Church, Add Canon Case and
  Holy Orders left More: Add on each list and Edit Holy Orders do them.
- Religion is chosen from a list (Christian, Muslim, Jewish, Mazdean,
  Pagan, Other); a blank one counts as Christian, and religions typed
  before are read into the list. A Jew or a Muslim is offered God's aid
  and holy influence, a Mazdean the yazata.

### Insignia

- The Religion chapter's icon is his faith's: a church, a Star of David,
  a crescent and star, a fire altar or a sacred tree, the last four
  drawn by the app in the manner of its other icons.

### Glossa

- A help topic for the Religion tab and its Faith section, Edit Religion
  and Patron Saint, and a how-to: "Which faith actions can he take?"

## 3.30.0 — 2026-10-28

### Illuminatio

- Gain or Lose in Play has its own "During the Saga" strip under the
  Virtues and Flaws, above Powers, so the two columns' headings match.
  Each change it saves is still kept in the Diary.
- Hermetic Magic opens with a Current Location section: where the
  character is and the aura their casting counts.
- Craft by Magic, Certamen, Cast in a Lacuna and the Mystery buttons
  moved from the Known Spells heading to a new "Magic Outside the Lab"
  section under Raw Vis, and each opens in its own window.

## 3.29.2 — 2026-10-28

### Concilium

- War's End is offered only with a case chosen on the docket.

### Book of Hours

- Hermetic Sacrifice saves with "Not now (pay it by hand)" chosen.

### Fundamenta

- The goldens regenerated for the walkthrough rounds' new commands, and
  the tests brought up to date with them.

## 3.29.1 — 2026-10-27

### Illuminatio

- The desktop's Reputations, Health and Aging show their own buttons
  again: House Acclaim, Reputation Roll, Melee Event, Tournament, Take
  Harm, Recovery Roll and the Aging actions.

## 3.29.0 — 2026-10-27

### Gauntlet

- A season searching for an apprentice that finds a Gifted child adds
  him as a companion of seven, in creation. A Bonisagus who takes one by
  right takes another magus's apprentice, whom the storyguide names.
- Opening the Arts makes the child the master's apprentice, and converts
  each Supernatural Ability into one of the master's Hermetic Virtues of
  its own size (DE p. 271).
- Educated can name its school, and the school caps the subjects it
  teaches (Art & Academe p. 79). A municipal school is chosen for
  Medicine or for Civil Law.
- Ticking a tradition in play brings the Virtues its members need; a
  Gifted member's Gift is still Opened by a master's season.
- A new grog joins the covenant's Turb.

### Pagina

- A magus's sheet shows his lineage.
- The desktop gains the buttons for Reputations, Health, Aging and
  Covers, and End of Session.
- Where He Is sets where a character is, and casting counts that aura.
- A deep cover's Disguise roll is Intelligence + Guile against 9 and its
  modifiers, and talking in disguise Presence + Guile against
  Intelligence + Folk Ken (HoH: Societates p. 87).
- The Silver Cord adds to trait rolls and offers its rescue; the Golden
  Cord lowers a hedge power's botch dice.
- Certamen plays a whole duel between two magi; a botch stops it for the
  storyguide.
- A vampire's precautions, limitations and death are on its form.

### Book of Hours

- Grogs earn Story Experience, and can plan seasons copying books and Lab
  Texts. Each award or copying season takes a season of the Grogs year
  in its order (Grogs p. 67).
- Lab work can recreate a flawed experiment, spend its season on a
  Hermetic Project's stage, attune a talisman, and fill a device's Shape
  and Material bonuses.
- A Magical Focus records the Arts it spans and applies by them,
  requisites included (DE p. 94).
- Quests performed are recorded, and a repeated Quest gives the Script
  nothing (TMRE p. 16). A vis sacrifice the initiate can't pay refuses
  the Initiation.
- An Invigorated Stirps breeds in its season, spring for animals and
  autumn for plants, up to its magus's Viresculture score (LoH p. 75).
- Hermetic Sacrifice pays its vis, a theriac takes the apothecary's
  Labor Points, and divination fills its ceremonial bonus from the
  question.

### Computus

- Base Loyalty rounds to the nearest, and a companion or specialist with
  a full council vote counts 0 in it (Covenants p. 38).
- Income that relies on the covenfolk is halved at Loyalty -6.
- Take Harm offers a volcano's hazards with Hermetic Projects in play.
- The Spirit and Rally rules, battle magic's Concentration and the
  mounted charge are played in battles and fights.

### Orbis

- Hermetic Projects: the Hermetic Shipyard's Build a Ship, a menagerie's
  Reputation Award, and the Burning City, the Intangible Assassin and the
  Living Corpse followed stage by stage, with their Warning Bell, Gather
  a Connection, Lower an Aegis and Death Roll.
- A covenant's Hooks suggest stories; the world turn suggests attitude
  changes from the year's favours; Cross the Threshold counts its points.
- Battles: a leader's groups, life on campaign and chevauchee. Sieges:
  the garrison's engines targeting the besiegers' one by one, several
  walls, outworks, who is inside (a season under siege counts), and an
  escalade breaching only at a Shoddy wall.
- Melee Events, a lord's coin for a manor, and the siege's dates fixed.

### Concilium

- The Grand Tribunal: a Tribunal with its delegates, quorate as any legal
  Tribunal, its Praeco and Presiding Quaesitor the Primi of Bonisagus and
  Guernicus.
- War's End records a Wizard's War's outcome and Flambeau's Acclaim; a
  war no meeting hears says so.
- A saga's Mystery Cults have agendas and attitudes, and lean at meetings.

### Glossa

- Help for all of it, a how-to for a staged Hermetic Project, and the
  Rhine's notice period corrected.

## 3.28.0 — 2026-10-27

### Gauntlet

- Edit type on the Creation Worksheet offers magus, companion, Mythic
  Companion and grog while the character is in creation.
- A Magic Theory specialty in inventing spells, or in the spell's
  Technique or Form, raises the creation spell cap by 1 (DE pp. 50, 168).
- A folk witch's apprenticeship years (from about ten, for ten years) are
  left out of Later Life, as are the sorginak's, the bouda's and the
  settuten's; Penetration is open to anyone with a tradition's Opening,
  and a Gifted witch's Opened powers need no Virtues (Hedge Magic RE p.
  34).
- A new Equipment step before Finishing Touches, and reminders of blank
  specialties on each experience step.
- The baseline's grogs and covenfolk go in as Inhabitants when a covenant
  goes into play (DE p. 179).

### Book of Hours

- Be taught counts its student once; varying a Script shows its new total
  before the season is played.
- With the Large Library rule, Read can study the library's whole holding
  of a subject (Transforming Mythic Europe p. 105).
- An Initiation's Sacrifice is chosen on the plan and made when the rite is
  carried out: a device, talisman, item, book, the familiar, an apprentice,
  mundane wealth, vis, or a season serving the cult.
- Binding a familiar can wait for its season to give True Friend and
  Loyal; the Suggested Familiars show once both Arts are chosen.

### Computus

- Debates choose each round's tactics by lot among a speaker's best
  Abilities, so equal speakers no longer stall at 0 to 0.
- Similar spells count when instilling an effect and empowering a bond.
- Living Conditions follow the covenant's season when left blank, and a
  noble uses the magi's (DE p. 190).
- Deep covers and personae (Houses of Hermes: Societates pp. 87-90): a
  Covers section, each cover's Reputation kept up at Advance, and a
  persona's Reputation growing with Persona.

### Pagina

- Resolve Twilight applies the storyguide's choice of effects, and
  Twilight Scars have their own field.
- Cast a Power rolls a hedge tradition's casting; Boost a Spell works out
  a boost's pawns and botch dice.
- A character's Marriages and a covenant's Land Works are shown on their
  sheets.
- A ship can be marked Sunk or Taken, and a taken one moves to its
  captor's Possessions.
- Placeholder names read "Affinity with (Art)" until chosen, and lists
  name only what a name doesn't show.

### Orbis

- Muster and Aftermath on a battle: Raise Allies, Hire Mercenaries or take
  a War Loan, the Deployment Total, and the End of the Day with its
  Confidence Points and Reputation (Lords of Men pp. 102-109).
- Each side's groups are kept by kind, and an event's losses fall on the
  kind its Enemy names; attacking the baggage earns a bad Reputation.
- A fight can take a standard combat group, and Combat Options works out a
  charge, a horse's gait, cover, crowding, interrupting and the saddle
  (Lords of Men ch. 9; Errata p. 75).
- Siege Actions: deployments with undefended walls, blockades, reliefs,
  Conjuration of Bread and Raise the Siege, running the stockade, and the
  castle taken (Lords of Men pp. 112-116).
- Marking a threat's stage writes its own text in the Diaries.

### Concilium

- A Rhine covenant leans with a party its members' gild shares (Guardians
  of the Forests pp. 27-28).
- Sentences no longer double "the" before a Tribunal's name.

### Florilegium

- Export a Cult, and Import's A Mystery Cult, move a saga's own Mystery
  Cult between sagas.

## 3.27.0 — 2026-10-27

### Concilium

- **Polemic** (Transforming Mythic Europe pp. 28-35): an Arguments tab on
  a Tribunal, with each case's polemic, diatribes and apologia written on
  any knowledge Ability, their circulation and Reputations, and one
  Argument Total for each side of a debate.
- **Charter Strength** (TME p. 36), a saga option: a charter's strength
  for its lord and his subjects, Draft the Charter and Seek a Loophole, by
  Civil and Canon Law, or Common Law in England.

### Pagina

- **The Menagerie** (Hermetic Projects pp. 122-142): a second kind of
  project, with its beasts, their animal and breed, taming, breeding by
  the book's optional rules, the young's Might, what the staff can tend,
  acclimation, upkeep and Realia.

### Orbis

- **Battles at sea** (Lords of Men pp. 105-106; Tales of Power pp.
  106-110): a battle fought by ships from a covenant's Possessions, with
  pilots, the Weight of Numbers by ships, and events at sea.
- **Marriages** (Lords of Men pp. 10-11, 81; City & Guild p. 113): a
  Marriages tab on a lord, with noble and merchant dowries and their
  terms by custom, and End a Marriage leading to Settle an Inheritance.
- A widow keeps the profit of a third of her husband's land until she
  remarries, and the daughters' inheritance gives both customs (DE pp.
  512-513).

### Computus

- **House Criamon's Enigma** (HoH: Mystery Cults pp. 50-73): The Enigma
  chapter for a Criamon magus, with his path, its stations and stigmata;
  Follow an Avenue and Change Path, with the House's guide at Presence +
  Lore 6, each station's Virtues and Ordeals, and the Path of the Mirror
  for the Primus.

## 3.26.0 — 2026-10-27

### Sodales

- **A cleric's career** (The Church pp. 25-38, 46-48): a Church tab for a
  character with a grade, a petition or a canon case: his Holy Orders and
  the ladder of grades, Ordinations with their examinations, Petitions to
  the Church and the Canon Court; an Ordination season that swaps his
  Social Status for the clergy's; Perform an Exorcism.
- **Virtues and Flaws gained and lost in play** (Grogs pp. 61-64), with
  temporary magical grants that end.

### Pagina

- **Ships** in a covenant's Possessions (Hermetic Projects pp. 53-62; City
  & Guild pp. 77, 86-87): their crew, cargo, quality and damage, stress
  checks and ship combat.
- **Hermetic Projects** (pp. 26-44, 78-95): a Projects tab once a project
  is begun, the Great Tower with its master mason, works and craft
  devices, Conjure Levels and the stress check, a Build the Great Tower
  season; Open a Tunnel; the Burning City's volcanic lab Features and
  Virtues.
- **Shape the Land** (Transforming Mythic Europe pp. 53-77): an island
  raised by Ritual, its wall, fill, acres and manors.

### Orbis

- **Egyptian tombs** (Lands of the Nile pp. 32-46): a Tomb tab on a place,
  with its curses, talismans and wards, traps and Overcome It.

### Concilium

- **The Great Library** of Durenmar (Guardians of the Forests pp. 55-58):
  credit, searches by the book's rolls, and books lent only while credit
  is paid.

### Florilegium

- **A saga's own Supernatural Abilities** in House Rules (HoH: Societates
  pp. 103-106), with their Virtue.
- **A saga's own Mystery Cults**, with degrees, Scripts and experiments
  (The Mysteries Revised pp. 13-19), in a tab of their own.
- **The spell-guideline catalog**: Societates' and Magi of Hermes'
  guidelines, offered on Invent Spell.

### Computus

- **House magic**: Mercere's Portals and Mutantum spells (HoH: True
  Lineages pp. 99-108); Tytalus disguises and personae (HoH: Societates
  pp. 86-91); Adaptive Casting on any similar spell (Errata p. 46).
- **Books by magic** and the covenant's savings by magic (Transforming
  Mythic Europe pp. 98-122), capped at half the Provisions.
- **Mythic Locations**' Mercurian rituals (pp. 96-101), with its other set
  pieces as help.

## 3.25.0 — 2026-10-27

### Computus

- **Philosophic Alchemy and the Elixirs** (The Mysteries Revised pp.
  39-46): a vis extraction left to digest beside other work, its spaces
  ready-opened or extra room; the Lesser Elixir off an alchemist's aging
  rolls; the Great Elixir's test, after which a magus is a being of Magic
  with a Might, no longer aging or gaining Warping. A Longevity Ritual's
  vis is capped per Art by the magus's score (DE p. 261).
- **Hermetic divination and astrology** (pp. 47-63): casual and
  ceremonial Divination Totals, horoscopes, Astrological Durations, the
  favourable hour, and Celestial Magic's discount on opening a device.
- **Spirit magic and theurgy** (pp. 64-88); **Dream Magic** and **Hermetic
  Sacrifice** (pp. 102-117); **Hermetic Numerology, Geometry and
  Architecture** (pp. 91-101).
- **The Magic Realm and the Faerie Threshold** (RoP: Magic pp. 20-28; RoP:
  Faerie pp. 16-24): a boundary's bonus and its botch dice on casting and
  lab work, travel and the Twilight Void; a Threshold's points.
- **Lunar**, Dies Irae's fifth realm, in every realm-interaction total
  while Dies Irae is in play (pp. 36-38).
- **House Bjornaer's Mysteries** (HoH: Mystery Cults pp. 18-33):
  temperaments and heartbeasts, changing form against magic, the
  Epitome, inner heartbeasts and refinements; Sensory Magic on the Lab
  Total.
- **House Merinita's Inner Mysteries** (pp. 82-106), with Symbolic
  Magic's Symbol Range, Duration and Target in spell design.
- **Learned magic** (RoP: The Divine pp. 97-100, 141-144): the Ars
  Notoria's Rings and its relief from a Divine aura when casting; Jewish
  mysticism's golems, Merkavah and Shinnui Shem; the Solomonic
  integrations (The Cradle & the Crescent pp. 44-45).
- **Vampires** of Against the Dark, and the kukudhi as a player character;
  a crowned king's free Shapeshifter (pp. 108-122).
- **House Acclaim** for Bonisagus and Flambeau, Flambeau's tournaments,
  and Jerbiton's league (HoH: True Lineages pp. 21-23; HoH: Societates pp.
  20-22, 31-32, 53-55).
- **Mythic Africa**: the Cult of Dedun and Corpse Magic, Ethiopia's
  calendar and church forests, the Aithiopian tribes and the Plinian races
  (Lands of the Nile pp. 95-126; Between Sand and Sea pp. 119-124).

### Book of Hours

- The Initiation season knows Houses Bjornaer's and Merinita's rules,
  reading each House's Lore by the books' names too.
- New seasons: Reinvent the Lesser Elixir, Make an armillary sphere,
  Invent Rotes, Bind an enchanted structure.

### Pagina

- More offers **Philosophic Alchemy**, **Test the Great Elixir**,
  **Divination**, **Astrology**, **Spirits and Names**, **Dream
  Working**, **Hermetic Sacrifice**, **House Acclaim** and **Reputation
  Roll**, each with an inspector.
- A place or regio level can lie in the Magic or Faerie Realm, or be
  Lunar; its facts show the Threshold and what the realm does.
- A vampire's sheet shows what its design lacks; a talisman says what
  Great or Consummate Talisman allows; a device can be a Numerologist's
  Book or an architecture component.

### Gauntlet

- New Character offers the dragon-born and varcolac templates (Against the
  Dark pp. 108, 122).

### Extra Ordinem

- **The Debterah** of Ethiopia, a holy societas of amulet makers (Lands of
  the Nile p. 114), with its symbol; the Cult of Dedun's Corpse Magic.

### Florilegium

- The House Bjornaer and House Merinita Mystery Cults and their Scripts;
  the Divination Ability (and its mark); four Solomonic Virtues and the
  Story Flaw Miles; the Aithiopian tribes' Virtues and Flaws.

## 3.24.0 — 2026-10-26

### Computus

- **Christian mysticism** (The Church pp. 19-24): the contemplative and
  monistic paths, who may follow them, and their Divine Ascent (the
  Divine Form at 2 Warping Points, the Divine Gloom at 1); the Divine
  Form's Magic Resistance and Soak on the sheet; a contemplative's
  Spiritual Path to a Revelation, its quests reaching the Path Total; a
  monist's Revelations.
- **Invoking God's aid** (RoP: The Divine pp. 41-42); Font of Knowledge
  (DE p. 165); a Commanding Aura withdrawn until penance (DE pp. 74, 420),
  and the other faiths' leaders among the offices (RoP: The Divine p. 43).
- **Magic in a fight**: a mastered spell's Mastery in the Casting Score and
  Penetration, and doubled resistance (DE pp. 225-226); Arcane
  Connections and sympathies multiplying Penetration (DE pp. 219-220);
  indirect spells aimed instead of resisted, each of the 18 with its
  limits (DE p. 223; HoH: Societates p. 30); invisible fighters, located
  before they can be struck, kept out by Magic Resistance unless they
  picked up a weapon after turning invisible (pp. 32-33).
- **Breakthroughs**: a fertile Longevity Ritual and Hermetic Metamorphosis
  (Magi of Hermes pp. 20, 82-84), Hermetic Viresculture and its Lesser
  Enchantment Vis (Legends of Hermes pp. 72-76); a Longevity Ritual says
  whether it leaves its subject sterile.
- House Verditius's prices to magi and to mundanes (HoH: Mystery Cults
  pp. 114-115), forge-companions and vendettas.

### Extra Ordinem

- **Folk witches**: Brew Potency, doses and the vis limit; two new
  kitchen seasons, extracting vis and fixing an Arcane Connection; the
  Witch Moon, potions, familiars and covens (Hedge Magic Revised pp.
  33-54).
- **Nightwalkers**: spirit travel's Ease Factors, leading a spirit
  astray, changing form, seeking a foe and questioning the dead (pp.
  103-119).
- **The clesrada**, the Ulster heroes' feats of arms, a new tradition with
  its eighteen feats and symbol (The Contested Isle pp. 101-105).
- Vitkir can hold the nine **Saxon runes**, with their guidelines and
  marks (Thrice-Told Tales pp. 139-143).

### Book of Hours

- An Initiation's **Script** can be written out as its components, its
  bonus worked out with the Ordeal's (The Mysteries Revised pp. 15-16).
- House Verditius's **Hubris** grows on the sheet with each Inner Mystery.
- New seasons: the Spiritual Path's service, devotion, preaching and
  mission (The Church p. 22); **Vitalize** and **Invigorate a Stirps**
  (Legends of Hermes pp. 72-75), several at once.

### Pagina

- More offers **Hubris** on a Verditius, and **Mystic Path**, **Spiritual
  Path**, **Monistic Revelation**, **Invoke God's Aid**, **Font of
  Knowledge** and **Commanding Aura** on a person, each with an
  inspector.
- A device made by a Verditius shows the House's prices; a fighter can be
  invisible; Cast a Spell asks for an Arcane Connection and whether the
  spell is indirect.

### Concilium

- A charge between two magi can be decided by **binding certamen**, or one
  point of it settled by certamen; a false or flawed thesis starts behind;
  a motion the Tribunal opposes is debated by the whole hall; a motion can
  go to the next Grand Tribunal (HoH: Societates pp. 91-93; DE p. 230).

### Peregrinatio

- **Normandy's Library** at each meeting: leases returned, books given for
  a lease, and the Tourney's book prizes by prize pawns (The Lion and the
  Lily pp. 22-23, 33).
- **Provence's roll of residents** (Faith and Flame p. 22).

### Florilegium

- The Hermetic Metamorphosis Virtue; the House Verditius Scripts'
  components; Thrice-Told Tales among the sourcebooks.

## 3.23.0 — 2026-10-26

### Computus

- **Dealing with faeries** (RoP: Faerie pp. 25-29, 102-103, 131-134): the
  Ars Fabulosa's totals (Summoning, Bonding, Captivating, Dismissing), the
  Might the Sympathy Traits reach, Penetration with the best Trait, and
  what each power does; Sympathy Traits gain and lose experience from
  bargains and from a 1 or a botch; an offer to the Faerie Realm with a
  fable point.
- **Devotion and the saints**: invoking a saint with every modifier the
  books give, and threatening one who refused (RoP: The Divine pp. 85-91);
  Devotions and Devotion Points (The Church pp. 12-15); a relic of the
  saint invoked adds +2 for each of its Faith Points with The Church in
  play, another saint's relic +1 (The Church p. 13); indulgences, vigils
  and fasts (pp. 11-12); the Mazdean yazdan (The Cradle and the Crescent
  p. 85).
- **Armour worn as pieces** (Lords of Men pp. 139-143): Protection and Load
  add together, rounded up at the end, wherever Soak, Load and harm are
  worked out; complex armour design is in the rules engine.
- **Lacunae** (HoH: Societates pp. 57-60): searching a city records it and
  the small lacunae known there; Mystical Choreography's reminder follows
  the DE (p. 99).
- **Angels** are checked against their Choir (RoP: The Divine pp. 16-26);
  a holy tradition's effects and an infernalist's maleficia work their
  levels out from the books' guidelines, with the Errata's corrections
  (RoP: The Divine pp. 46-56; RoP: The Infernal pp. 102-113).

### Concilium

- **Hermetic law**: a Tribunal's docket takes a declaration of **Wizard's
  War**, with its full moon and how it was served, and a **Wizard's
  March** a Quaesitor called (DE pp. 18-21; HoH: Societates pp. 22-25;
  HoH: True Lineages pp. 45-60). The Rulings ask whether a conviction
  Marched the accused; a case's details give the estate's shares (victim,
  prosecutor, heir) with the slayer's convention beside them, the
  Peripheral Code's low crimes, a spell trace's fading and the Acute
  Sense roll (p. 71), and an Intrigue roll with The Gift's penalty where
  Parma doesn't cover both sides (pp. 24-25).

### Pagina

- More offers **Cast in a Lacuna**, **Pilgrimage** (The Church pp.
  15-19), **Ars Fabulosa**, **A Faerie Bargain**, **An Offer to Faerie**,
  **Invoke a Saint**, **Threaten a Saint**, **Devotion Points**,
  **Indulgence, Vigil or Fast** and **Holy Influence**, each with an
  inspector, written to the Diary.
- A magus's Hermetic Background records a renunciation and any Wizard's
  War he is fighting.
- The armour form has a "Worn as" field with Lords of Men in play; a
  church's Relics show what each adds to invoking its saint; the Planning
  tab lists a patron saint and Devotions.

### Book of Hours

- A season of personal devotion at a saint's shrine earns 5 Devotion
  Points (The Church p. 14).

### Florilegium

- Lords of Men's weapons and armour pieces join the catalog with the book
  in play, with a Crossbow Ability (and its mark).
- The saints of RoP: The Divine, The Sundered Eagle and The Contested
  Isle, with their Might, feasts and powers.
- The holy Powers' and the maleficia's guidelines join the holy and
  infernal traditions.

### Fundamenta

- The Code of Hermes's crimes moved into the rules engine, beside
  Hermetic law.

## 3.22.0 — 2026-10-26

### Gauntlet

- **The Gauntlet**, from More on an apprentice: a story's verdict, a pass
  for one who has served his fifteen years, or the book's roll; three
  failures bring the Quaesitores, and an apprentice kept over 20 years is
  told of the low crime and the rook of vis a year past 15. Passing makes
  him a magus (Apprentices pp. 59-61).
- **Lose the Gift**: an apprentice's Gift lost for good (Failed Apprentice
  replaces Apprentice) or suppressed (pp. 58-59).
- An apprentice's Parma Magica gives no Magic Resistance until he has
  passed his Gauntlet and been given its final key (DE p. 169).

### Computus

- **Turbulence** (Apprentices pp. 12, 22-24): a Gifted character's Gift
  lashing out after a botched magical roll: the incurring roll against the
  storyguide's die and the character's age, the control roll, its
  magnitude and Penetration, rolled from More.
- New saga option, **Learning cantations** (Apprentices p. 46), off by
  default: a spontaneous spell cast as often as its level may be learned
  as a formulaic one for that many adventure xp, by apprentices and magi.
- **Faerie Sympathy Traits** (RoP: Faerie pp. 102-105): a Personality
  Trait can be a Sympathy Trait, or a temporary one; a character shows his
  Faerie Rank, the botch dice a negative Trait adds and how far experience
  may raise them, and a Faerie Calling says whether his Rank makes it a
  good one.
- **Faerie rites** are built by the book: the ollamhain, volkhvy and wise
  folk have their Powers' guidelines and the Faerie Ranges, Durations and
  Targets, so a rite's level is worked out, with the Sympathy it needs
  (pp. 121-131).
- **Ancient Magic**: a Grigori Secret's extra breakthrough point each
  season of research; the Secrets' vis and requisites; Heron's mechanica,
  animae, and Mutable and Awakened Devices; Adamic's Penetration bonus;
  Ptolemy's stellar observation (Ancient Magic pp. 10-11, 65-91).
- **The noble hunt** from Lords of Men: the quest with lymers, the
  assembly, the chase hour by hour with its relay and Terrain Bonus, and
  hawking with the book's flight table, hawks and prey (pp. 48-60); Area
  Lore's Ease Factors (City & Guild pp. 82-83).
- Translating needs Artes Liberales, loses the culture point only without
  the source culture's Area Lore 3 and never for a magus's Hermetic text,
  and loses less Quality with both languages at 6 (A&A p. 87).
- Good and Bad Academic Reputations are kept apart, each with its own
  score (A&A p. 103).

### Book of Hours

- **Create a work of art** works out its Aesthetic Quality with every
  bonus Art & Academe gives, and its time from the kind of piece,
  assistants and haste; it earns Artist Reputation experience, rolls its
  experiment, and lets a maestro instill magic as he works (pp. 123-135).
- New seasons: **Edit a lecture commentary**, **Seek a teaching or
  clerkly post** (A&A pp. 84, 89, 102) and **Learn to measure the fixed
  stars** (Ancient Magic p. 90).
- Recording a teacher's lectures gives him Academic Reputation experience
  for every second commentary (A&A p. 103).
- An apprentice assisting in a stressful laboratory season can check for a
  Turbulence midway through it: uncontrolled, his aid is halved
  (Apprentices p. 56).

### Pagina

- More offers **An Artist's Career** (a sponsor, trying conditions, a
  Reputation's deeds) and **A Scholar's Career** (a place at a school, an
  Academic Reputation's deeds) (A&A pp. 79-89, 103, 125-131).
- More offers **The Hunt** and **Area Lore** on a manor, and beside
  Travel on Ahead for a journey, each with an inspector; the outcome goes
  to the Diaries, with the chase's Long-Term Fatigue.
- A faerie creature notes its role in its stories and the story it wants
  (RoP: Faerie pp. 40, 140-142).
- A research goal's details name where its Insight is found; the Casting
  Scores notes remind of Adamic and the Grigori Secrets.
- A Reputation can be marked bad.

### Concilium

- A Transylvanian Tribunal's meeting holds **the Praeco's purse**: the
  Tribunal's projects for her, a levy on each oppidum the law obliges, her
  reserved vis source, the stipends and her promissory notes; and appoints
  **the Curantis** and his Notary, paid from the treasury, never two terms
  running (Against the Dark pp. 19, 97). The treasury shows levies unpaid
  and notes outstanding.

### Florilegium

- Ancient Magic's lost magics are catalog data, with two more integration
  choices on Add Research Goal (Awakened Device after Mutable Device;
  Mutable Device without the Virtue); errata to the fixed-stars spell and
  Azael's Secret.
- A Faerie God's blood can name its Olympian, and lists that god's
  Sympathy Traits (The Sundered Eagle p. 127).

## 3.21.0 — 2026-10-26

### Gauntlet

- Young characters, with Apprentices in play: the worksheet shows the Aging
  Chart's Characteristic Modifier and the Size a child should have for his
  age, with Grows Quickly, Late Bloomer and Deft (Characteristic) moving
  them (Apprentices pp. 7-12).
- Child Virtues and Flaws are checked against the character's age (20 and
  younger), Inherited ones are for magi and companions and must have
  manifested by 21, Virtues that grant xp are barred under 14, and
  Turbulence Prone needs The Gift (pp. 10-12; Errata p. 82).
- A young character may learn his parent's vocation from 6 to 14, but only
  to half the parent's score (p. 14).

### Computus

- New saga option, **Standard apprenticeship model** (Apprentices p. 14),
  off by default: an apprentice part way through has 19 xp a year for
  twelve years, then 6 xp and 40 spell levels a year, either spendable on
  the other, instead of the full 240 xp and 120 levels.
- **Aura kinds**: a Magic aura may be aligned, adding the aura again to
  the Casting Scores and Lab Totals of its Art, or half of it to Recovery
  Totals for Healing (RoP: Magic pp. 13-16); a Faerie aura may be tinted
  (RoP: Faerie p. 104); a Divine aura is the Dominion or Empyreal, both 1
  weaker at night and 1 stronger on Sundays and holy days (RoP: The
  Divine pp. 7-12). True Understanding and Insight of the Realms work on
  foreign auras and Rituals (Legends of Hermes pp. 14-16).
- **Sin**: Personality Traits and Personality Flaws are read against the
  seven deadly sins and their virtues; Confidence through sin, infernal
  influence, tarnish and what redemption costs (RoP: The Infernal pp.
  17-24, 89, 124).
- **The Goetic Arts'** own totals and targets: Summoning, Scouring,
  Ablating, Binding and Commanding, with Hierarchy on both sides against
  demons (pp. 114-119); the demon-hunter's spells show what they do at
  their level, with Apotropaic and Goetic Mastery (pp. 120-124, with the
  Errata's corrections).
- **The Theban customs** (The Sundered Eagle): the Hermetic letter's
  composing and reading rolls, the Oath Invocation roll with its
  maledictions, Greek Fire's dangerous batch, painting (by ordained clergy)
  and venerating icons, and a mother's curse (pp. 44-48, 133-136).
- **House Verditius's Inner Mysteries** in the laboratory: elder runes
  double their Art, raise each effect's level, take their pawn of vis and
  make the season's vis limit Magic Theory x Philosophiae; an attuned
  item's capacity; Hubris on an attuned item's and an automaton's Lab
  Totals; the rules for Items of Quality, reforging, automata and binding
  creatures and curses, ready for the season notes (HoH: Mystery Cults pp.
  123-135).
- **Art & Academe's apothecary**: medicinal degrees and simple poisons,
  the store's drains, searching for and preserving ingredients, formula
  levels and Lab Totals, ligatures and nativities (A&A pp. 63-78; Errata
  p. 61).
- **The Greek Fire siphon** joins the weapons, with The Sundered Eagle in
  play: used with Profession: Naffatun, and a shield's Defense goes to
  Soak against it in a fight (p. 47).

### Book of Hours

- At the year's end, a character turning 8, 15 or 21 is told of his
  transition of maturation, and what must change at 21.
- Initiations into House Verditius's Mysteries follow the House's rules:
  Cult Lore 3 for a Minor Inner Mystery and 5 for a Major, Hubris as the
  first one's Ordeal, the Hubris experience each earns, and each of the
  House's Ordeals suffered once (HoH: Mystery Cults pp. 116-121).
- Researching a philosophy formula records its kind and level, and its
  experience goes into the formula only; producing reagents, theriacs or
  inceptions works the season out, from a first concoction's points to
  doses by the Lab Total in his Personal Gear; a store pays 3 Labor Points
  a year for each physician whose regimens it supplies.

### Pagina

- A place's and a regio level's Edit asks for its aura's kind by its
  realm, and its facts say what each does.
- More on Personality Traits offers **Confidence through Sin** and
  **Infernal Influence**; More offers **Ars Goetia**, a calculator and roll
  of a Goetic Art.
- More offers the Byzantine customs (Hermetic Letter, Invoke a Broken
  Oath, Make Greek Fire, Paint an Icon, Venerate an Icon, A Mother's
  Curse), **Make a Ligature** and, on This Season, **Apothecary's Store**.
- Delusion, Obsessed, Compulsion and Weak-Willed take a detail naming the
  sin they lean to.
- An invested device a Verditius crafted records its elder runes and
  whether it is an attuned item or an automaton.
- The Plan Season form asks for a formula's level and Philosophic
  Bonuses; the Planning tab lists each formula with its kind, level and
  Laboratory Text.
- On the desktop, a chapter's buttons wrap by width, so none scrolls
  sideways.

### Florilegium

- Legends of Hermes's three realm-insight Virtues; RoP: Magic's Fine Aura
  and Favorable Aura Boons and Troublesome Aura Hook; Mythic Blood
  (Gigantes), The Sundered Eagle's six maledictions and a mother's curse;
  the House Verditius Mystery Cult and its sample Scripts.

### Orbis

- A church's Relics can hold its icons: an eikon's Aesthetic Quality and
  what venerating it adds to invoking its saint.

### Extra Ordinem

- The five Goetic traditions list their Arts' effects as guidelines, and
  their Goetic Art notes give each Art's target correctly.

## 3.20.0 — 2026-10-26

### Pagina

- A covenant has a true **Charter** chapter (tab 2 in the terminal): its
  Charter of Covenant with its name, preamble, when sworn and whether a
  Quaesitor ratified it, the members' wax seals, and its clauses grouped
  by the charter's sections; **Break a Clause** strikes one through with
  when and how (Covenants pp. 31-36). The old Charter chapter is now
  **Attributes**, and the Chartered Town Boon's charter lords and terms
  move to the new chapter.
- **Resolve the Task** rolls an agent's own total against the task's Ease
  Factor, with the risk's botch dice, and writes it in the Diary (Lords of
  Men p. 24); long notice titles wrap; "1 pound", not "1 pounds".
- **Sell Finished Goods** on a craftsman's This Season: Presence + Bargain
  against 9, or opposed against an important customer (City & Guild pp.
  74-76).
- A character's complexion, under the Art & Academe medicine option (A&A
  pp. 37-41), and a Tremere's school of certamen and sigil challenge.

### Computus

- **Warping by realm**: Warping Points are counted by the realm that gave
  them, and the main source sets what a Warping Score brings (DE p. 391;
  the Realms of Power). Two or more points at once bring Wizard's
  Twilight, the **Divine Ascent**, **Vituperation** or **Faerie Calling**,
  by what the character is; leaving Faerie and instant travel have their
  own Warping (RoP: Faerie pp. 29-30, 118-120; The Divine pp. 62-65; The
  Infernal pp. 17, 95, 124; TME pp. 108-115).
- **Certamen styles**: the fifteen schools of True Lineages (pp. 135-139)
  and Tremere Promotion by Force (pp. 123-125).
- **Magic beings** are checked against Realms of Power: Magic:
  advancement, Beasts of Virtue, transformed animals, awakened trees and
  elementals (pp. 51-66, 78-80, 128-139; DE pp. 449-451).
- **Vis kinds**: dedicated, extraordinary and faerie vis, Herbs and
  Objects of Virtue, vis storage, and a creature's Might recovery in an
  aura (RoP: Magic pp. 30, 119-128; RoP: Faerie pp. 16-19).
- An Incapacitating wound may leave a lasting Flaw (A&A p. 43); the Great
  Pestilence's miasmas, from which Magic Resistance protects (Dies Irae
  pp. 86-98).
- Siege fixes: a mounted lance fights as a Single Weapon; supplies rolls
  no longer backdate after Supplies drop; walls keep the damage levels
  they began with when mines lower the Defenses; Seal the Breach is
  capped at a wall's whole (Lords of Men pp. 111-116, 126).
- Workshop exertion's results, its Aging roll, a craftsman's Reputation
  (both points for a wondrous item), and a laborer's Labor Total (C&G pp.
  73-76).

### Extra Ordinem

- The **Hyperborean Hymns**: the seven hymns' guidelines and Powers, a
  Power's level cost and Ease Factor, infusion, relics, choirs and
  Illumination (Ancient Magic pp. 103-120).

### Concilium

- The Theban meeting's **Apprentice Presentation** (token bids and the
  Bonisagus claim), the conduct of archai, common vis, and **Lend Vis** /
  **Repay a Loan**; Byzantine coins on the treasury (The Sundered Eagle
  pp. 28-35, 44-45, 77).
- The Rhine's **Mark of Approval**, the **Archmage's Challenge**, the
  apprentice limit, and the opening step's new magi and sigils by proxy
  (Guardians of the Forests pp. 22-27).

### Florilegium

- The Book of Mundane Beasts' beasts cite their pages, with the charger
  and palfrey added (RoP: Magic pp. 140-144); Herbalism and Siege Weapon
  join the Abilities, and five Church characters the templates.

### Fundamenta

- Season work from the supplements is now a registry, one module per
  book.

## 3.19.0 — 2026-10-26

### Computus

- A character's income band comes from their Social Status, and This
  Season shows what their Labor Points are worth in money: 9 Labor Points
  are a quarter of a year's income (City & Guild pp. 37-40, errata p. 56).
- A covenant's income can be improved by magic, with a warning past the
  Tribunals' limit of 2 pounds of silver a magus a year (Covenants pp.
  57-58).
- Craft magic's Finesse Ease Factors and roll (Definitive Edition pp.
  306-308), shown on the Hermetic Magic tab's casting notes.
- A year of improved or reduced rations changes a grog's Living
  Conditions on that year's aging roll (Grogs pp. 23-25).

### Pagina

- **Labor Points from a Story** (More on This Season) awards a craftsman
  or merchant the book's Labor Points for a story, by kind of merchant
  (C&G pp. 39, 111-130). **Invest Time or Money** puts money into a
  business, or makes a merchant's investments (charity, speculation,
  introductions, marriage brokering, legal action, a boom foreseen,
  smuggling, a lavish party...), whose returns come in each Winter (C&G
  pp. 40, 110-130).
- **Reward or Punish** on a grog: improved rations, Pay and a Half,
  equipment and promotion; castigation through flogging, whipping,
  dismissal and the fustuarium, with what each does to him and to the
  covenant's Loyalty (Grogs pp. 23-25; Covenants pp. 38-39). **Pension**
  retires a grog on half Wages, or pays a widow (Grogs p. 26; DE p. 186).
- **Craft by Magic** on a magus's Known Spells works out the Ease Factor
  and roll for crafting with Rego or Creo.

## 3.18.0 — 2026-10-25

### Florilegium

- A **Goods** catalog: every good in City & Guild's Prices of Goods table,
  with its class, how it is sold, its four prices as printed (none to be
  had, priced by purity, blank where the book is blank), where it is bought
  in bulk and the book's notes; and the Price List of common goods, each
  quality's price worked out (C&G pp. 134-144). Silver keeps the book's
  2,420 a ton, with the errata's 2,240-pound ton noted; goods priced by
  purity price a lesser purity by its metal content; gemstones and pearls
  show their price an ounce. A saga can switch it off or hide single goods.

### Pagina

- A **Goods** tab in Saga Content: the goods by class, the chosen good's
  details, Add, Edit and Hide, and Add a Purity.

### Orbis

- A town has three new tabs. **Charter**: its lords (noble, Church, faerie
  or demon, holding it alone, shared by paragium, as a rival claim or as a
  secret parallel charter), its terms and privileges, what it gives (the
  walls' Divine aura: a town's or city's 3, one higher under the Church,
  1 under a faerie lord; a demon's Might and services; the pawn of vis in
  the charter), its citizens after a year and a day, and its size,
  occupations and officials (C&G pp. 8-24; DE p. 418). **Guilds**: its
  guilds, now with their kind, Craft, hall and officials, and the saga's
  characters in them by rank (C&G pp. 41-50). **Court**: its cases,
  verdicts and sentences, and a Court Roll with a live inspector (C&G pp.
  28-30).
- A covenant with the Chartered Town Boon shows its own charter; one with
  the Charter Lord Hook lists the towns it charters (C&G p. 11).
- A lord and a covenant have a **Manors** tab: manors with their land,
  peasants, flock, crops, customary mill or bakery (inside its 20 pounds)
  and manor-court dues as ticks and notes; kennels, mews and stables with
  the book's capacity, upkeep, staff and the Winter Roll; household,
  heirs and hunting rights; Buy a Manor, Assart and Settle an Inheritance
  (Lords of Men pp. 9-12, 48, 58-61, 71-87; errata p. 74). Unpaid
  establishments fall a class and lose 15% of their animals a season.
- A lord's Fief counts his manors from the Manors tab and shows his
  surplus (LoM pp. 31-32). A covenant's manors are shown beside its
  Agriculture (and Livestock) income as a check, never added to it.
- **Travel**, on Ahead: a journey's days (from the distance as the crow
  flies or along the route, or between named ports), what passage costs
  and the Long-Term Fatigue of travelling quickly, with the Definitive
  Edition's rough guide (C&G pp. 80-90, errata p. 57; DE pp. 404, 408).
  Close leaves it a what-if; Set Out writes it in each traveller's Diary,
  takes the forced march's Fatigue and puts the arrival on Ahead.

## 3.17.0 — 2026-10-25

### Illuminatio

- The season medallions now mark the seasons across the desktop, in the
  saga's chosen set: the present season at the centre of the band under
  the title bar, the Seasons page's title and each past season's heading,
  each season in Ahead, the title of a covenant's Seasons chapter, a
  character's This Season, and the column heads of a character's and a
  laboratory's calendar. The present season glows.
- A covenant's header shows its own Covenant Season as a medallion beside
  its Magic Aura and Loyalty, with no words, and Edit Covenant is now the
  header's Edit button.

### Pagina

- Every character has an Agents tab, after Inventory: the people they
  control through personal bonds (Lords of Men pp. 22-25). It shows how
  many agents they can keep (twice Presence plus the higher of Intrigue or
  Leadership, less the Gift's penalty, at least one), counting only those
  won, with those still being won and the unspent Agency experience beside
  it.
- Each agent shows his social status, Bond, resistance ("agent" once won)
  and what he brings; choosing one shows how his resistance was set and,
  for an agent, the Tasks for Agents table. An agent held by coercion is
  marked.
- New actions on an agent: Impress, Spend Agency Experience (wearing his
  resistance down, or raising his Bond with experience or with money at 5
  points a pound) and Set a Task (choose Charm, Intrigue or Leadership; the
  form shows the Ease Factor, persuasion total and botch dice).

### Book of Hours

- An Adventure season also gives as much Agency experience as the
  Adventure experience it gave.

## 3.16.0 — 2026-10-25

### Computus

- **Holy Magic** halves the Lab Total from a Hermetic Lab Text, and a season
  reading a Hermetic book on an Art or an Arcane Ability; a book can be
  marked **Holy (not Hermetic)**, and a holy magus's own texts are holy
  (Realms of Power: The Divine p. 67). Chthonic Magic stands in for Magic
  Theory on a dark or sinister lab plan.
- A Raw Vis Store can be marked Infernal, and a Ritual shows what its vis
  would do; a Hermetic rite may take the Faerie column for its aura.
- The Arma Magica folds, Parmulae and realm-aligned spells say what they
  give; Lab Mastery adds the similar spell's Mastery; Fenicil's rituals,
  Vulgar Alchemy, Performance Magic and Spell Binding are worked out or
  noted.
- Covenants' extended book Quality follows the errata (a tractatus author
  gives Communication + 3; no +3 for mundane subjects).
- A realia and an expert correspondence add one to a library's research
  between them, unless the new **Research aids stack** rule option is on
  (Covenants pp. 90, 102).
- Useful correspondence's and a folio's 1 xp are set points.
- A demon-blooded character is warned against Virtues of another realm (a
  Supernatural Virtue that names none is Magic, Hex Infernal; DE pp. 64,
  85).

### Book of Hours

- Hedge Initiations follow a tradition's own Script: its Ease Factor,
  Characteristic, Lore and bonus, +3 or +9 when the Mystagogue doesn't know
  the power, the Initiate's required scores (the elementalists' minimums,
  the learned magicians' tests), and a gruagach's harder Ease when he
  initiates himself (Hedge Magic RE pp. 13-14, 30-31, 61, 88-89).
- UnGifted Initiates must suffer an Ordeal and gain nothing from past ones;
  a failed Initiation spends no step of a past Ordeal's help.
- Experimental Initiation Scripts roll the Extraordinary Results chart and
  the rite's validity; an overlapping Script's component can be replaced
  (Ease 15).
- Magi can spend a season on Good Works (The Church).
- A realia **exhibit** of hundreds of objects counts as an Art's presence
  for Study Requirement and Study Bonus; a smaller collection doesn't
  (Against the Dark p. 61). Studying another artist's work gives half its
  Aesthetic Quality, once per work.
- A wondrous item takes the aura where the craftsman works and its one
  assistant's help; Touched by (Realm) and Mythic Farrier must name their
  realm (City & Guild pp. 71-72; Grogs p. 76).
- A regimen raises its patients' Inhabitant points; eucrasia is lost to
  convalescence, travel, disease or Twilight.

### Extra Ordinem

- A tradition's effects can be built on its book's guideline table, with
  its own Ranges, Durations and Targets: the gruagachan, the learned
  magicians and imhergi, the vitkir, the folk witches, the Amazons, the
  Augustans, the Muspelli, Soqotra, the Solomonic arts, the Ex Miscellanea
  traditions, the hunters and the Nemthengacha.
- Hedge castings show their botch dice; the Opening Ease Factor counts
  Hermetic Arts; a folk witches' sabbat Opening asks the Magic aura at its
  site, which caps its helpers.
- Elementalist Refining shows what its total makes, rounding down where the
  book gives no rounding.
- The lector priests' transitory items, the hunters' Foe Arts, the
  gruagach's flexible casting and the Muspelli etin-mod follow their books.
- The Franciscans and four Mystery Cults join the traditions; an infernal
  tradition's Vituperation is worked out, with the local aura.

### Florilegium

- Spells, Virtues and labs corrected by Atlas Games' errata (Sight of the
  Lazy Parens keeps its invented-spell clause); Replenishing the Fount of
  the Magus added.
- Demons, magic spirits, ghosts and jinni are checked against their books.

### Pagina

- A Faerie Blood's details give its variety, Legacy and Sympathies; the
  charm Flaws, the Ríastradh and the hero's light explain themselves.
- Faith won in play is written in the Diary and brings True Faith.
- A Reputation can replace a bad one, its deeds counted the book's way, and
  editing it keeps its deeds; the Grogs Aging Chart is offered to
  companions.
- **Tournament** (More on Reputations) counts a season on the tourney
  circuit toward Prudhomme, which starts at 1 only as his first Noble
  Reputation (Lords of Men pp. 25, 64-69).

### Orbis

- A lord's Gratitude can be redeemed for a reward; his Fief shows his
  Affinity (a baron +2 unless chosen higher; Lords of Men p. 21) and his
  Mercenary Budget.
- Regio levels can be terrestrial, celestial, Tartaran or Abyssal; a relic's
  Faith raises its church's Dominion; with Auras change on, a faerie aura
  follows its faerie's glamour.
- Battles ask whether each army fights at home, and the losing commander's
  Morale; a vampire's Sap the Life is a disease.

### Concilium

- Charges say whether they are high crimes; new ruling templates for the
  Code's penalties; Theban contrition, Transylvanian Decorations, the
  Normandy Tourney's points and seven-day Hibernian meetings.

### Peregrinatio

- The packs take the errata (the Rhine's forest spirits' Might, stat block
  spell levels, smaller fixes in Normandy, the Cradle, Thebes and
  Transylvania); Lycaneon's oppidum is at aura 5 below the mountain's 9,
  and Hedyosmos's aura follows the Aura Boon (DE p. 184).

## 3.15.0 — 2026-10-25

### Computus

- Merinita's **Faerie Magic** opens its own Range, Durations and Target when
  inventing a spell: Road, Bargain, Fire, Until (Condition), Year + 1 and
  Bloodline; **Spell Timing** adds If (Condition) and recurring spells (a
  new "Recurs each" choice, +1 to +5 magnitudes and a Ritual); Sensory
  Magic adds Spectacle (DE pp. 236-240; HoH:MC p. 28).
- A spell with a Mystery's own Range, Duration or Target is learned only by
  a magus with that Mystery. A Mercurian magus has Road and Road Network
  once he has learned Road Magic (**Has learned Road Magic** in his
  Hermetic Background; every Mercurian of an older save has it) (TMRE p.
  116).
- Casting reminders for Faerie Magic, Spell Timing and Secret Name; against
  a magus with Secret Name, sympathetic connections add nothing to
  Penetration (DE p. 235).
- A related language reads at the books' penalty: Classical Greek through
  Romaic Greek at -2, and the other Tribunal books' tables.

### Book of Hours

- Faerie Magic stands in for Magic Theory when experimenting or inventing a
  faerie-parameter spell (DE p. 238).
- The **free House Virtue**: ten seasons of one-to-one work with the parens
  give an apprentice his House Virtue (DE p. 272).
- Initiation checks: Secret Name fails for a magus with a talisman or a
  familiar; Faerie Magic needs one touched by the fay.
- With the Art & Academe medicine option, an injury heals with **first aid**
  and **palliative care**, half a chirurgeon's Chirurgy each (together at
  most the nurse's); Recovery Roll gives first aid, operates on a disease
  (nine procedures, each leaving its wound), and can have a chirurgeon try
  a **surgical intervention** when a wound's roll fails, with its lasting
  cost (Art & Academe pp. 59-62).

### Pagina

- **Tremere voting sigils**: the Hermetic Background says who holds a
  Tremere magus's sigil, and "Holds own voting sigil" records winning it
  (DE p. 16).
- Prevailing **Loyalty** follows the advancement table past 6; an Autocrat
  adds the points of both roles; only one person counts for each of the
  three tasks; at -6 the laborers' and craftspeople's savings are halved
  (DE pp. 185-186; Covenants pp. 36-38).
- Scribes kept as specialists count for Writing Materials (DE p. 190).
- Covenant **Reputations** have no cap: a Major Prestige Boon's is 9 (DE
  pp. 28, 184).

### Gauntlet

- Bought specialists are held to the age cap, and a bought teacher can't
  be Gifted or teach a Hermetic Art; the Unknown Hook can't be counted
  twice; a Prestige Boon asks for its Reputation; "Starting income by
  number of magi" adjusts the main source once, 15 a magus (DE pp.
  179-189).

### Florilegium

- The **Nemthengacha** join House Ex Miscellanea's traditions, with a
  symbol of their own (DE p. 244).

### Concilium

- A Theban meeting executes its sentences (shards and tokens), gives a
  shard to one who refused the sortition, places the new archai on the
  Boards and the Treasury Council and draws the tamias, and closes with the
  Ceremony of Propitiation; the Tokens list gains Neutralize and the
  Tribunal's yearly Longevity Ritual (The Sundered Eagle pp. 27-35).
- Transylvania checks offices against privileges, and the roster's
  Oppidum column says whether each oppidum keeps the Tribunal's rulings
  (Against the Dark pp. 15-18).
- Rhine gilds are factions of magi, with leaders and an agenda; a Tremere
  whose sigil his exarch casts no longer votes twice (Guardians of the
  Forests pp. 22-29, 84, 109).

### Peregrinatio

- The Theban pack gives its magi the book's apparent ages, its covenants
  their Boons and Hooks and patrons, and two shared laboratories; the
  Transylvania pack's Chronicle is an encyclopedia of eighteen tractatus,
  and Tablinum's laboratories and the zenodochium's items are records; the
  Rhine pack seats its gilds' magi, fills in its rulings, and (Gild)
  Trained gives 30 + 60 xp as two pools.

## 3.14.0 — 2026-10-25

### Florilegium

- **Start from the book** in New Creature: the Definitive Edition's 62
  creatures (DE pp. 428-492), from the bear and the wolf to the
  elementals, the faerie knight, Baal-Peor and the angel Gabriel, each
  copied whole into the saga to change as you like.

### Book of Hours

- A **Master of (Form) Creatures** tames with Magic Lore in place of
  Intelligence, and a taming season with points enough for one says how
  many more of the same kind they would tame (DE pp. 384-385).
- A tamed animal is **trained** by someone with Animal Handling; an
  Ability new to it asks a Loyalty test against 6 at the season's end
  (DE p. 385).

### Pagina

- **Command the Beast**, in More on a tamed animal's Personality Traits:
  Presence + Animal Handling (Ride, Magic Lore) + stress die against the
  task's Ease Factor, with the Loyalty tests a feared or suicidal task
  asks (DE p. 386).
- A faerie built by Realms of Power: Faerie shows a **Faerie design**
  fact: the Might its Virtues give it, the choices every faerie makes
  that it lacks, and what a faerie can't have (RoP: Faerie pp. 45-64).

### Orbis

- In a fight, a group of tamed animals is led by its leader's **Animal
  Handling**, not his Leadership (DE p. 385).

## 3.13.0 — 2026-10-25

### Book of Hours

- A season working from a **Lab Text** counts the Spells Specialization and
  a similar spell known, as inventing does; anyone who assisted, and a
  Longevity Ritual's subject, can read the texts the season writes (DE pp.
  262-263).
- The laboratory's **Teaching Specialization** adds up to +3 to teaching and
  training, and its **Texts Specialization** a point for every 3 to copying
  and writing, when the season is spent in the laboratory: **In the
  laboratory** on the season, ticked unless you untick it (DE p. 291).
- **Refining** a laboratory reminds you of the familiarity it needs, and a
  magus with a Tidy trait rolls for Spotless; a Hidden Defect can be found
  one at a time, or gained again; a take-over that lowers Refinement says
  when the Virtues no longer fit (DE pp. 287-288; Covenants p. 118).
- A covenant that ends the year broke gets an **Upkeep unpaid** line for
  each of its laboratories, to give each a Flaw that lowers it (DE p. 288).
- An Arcane Connection keeps its **last active season**, and fixing one
  that has lapsed is refused (DE p. 250).
- **Practice** can be split between up to three Abilities at the lowest of
  their qualities, and a language practised among native speakers is worth
  8 only below a score of 5 (DE p. 377).
- Books can be written on a **spell's Mastery** and read into it (DE pp.
  378-379).
- **Blood of the Nephilim** slows every season's learning by age / 10 once
  Decrepitude starts, never below 1 (DE p. 72).
- An aging roll's points **in any Characteristic** are the player's to
  place, one choice a point (Place Aging Points), with the highest offered
  first; the Crisis rolls with the Decrepitude they bring (DE p. 392).
- A Crisis that can't kill doesn't harm the **Unaging**, and a **leper**
  takes a Heavy Wound with each one (DE pp. 114, 135).

### Pagina

- **Constant Effects**, a new section under Aging: the spells and items on
  a character all the time, each giving its Warping every Winter (1 a
  year, and 1 a season for a powerful one not made for them), with **The
  Effect** at the foot of its form (DE pp. 390-391).
- A laboratory's **Personality Traits**, under its Virtues and Flaws, with
  a warning when they don't add up to its Warping (DE p. 289).
- The Aging section warns at **Decrepitude 4 and 5** (DE p. 392).

### Computus

- The lab Virtues and Flaws that lacked them now have their modifiers:
  Cramped's and Empty's choices, the Specialization points of Natural
  Environment, Greater Guardian, Greater Horde and Sacrifices, Faerie
  Ingredients' lower Upkeep, Lightless, Invisible and Shrouded on
  Aesthetics, and an Illusion's balancing Virtue having no effect (DE pp.
  293-296; Covenants pp. 118-119).
- Under a new spell's level, a line says how far its **Target** reaches
  with its extra magnitudes, from the Form's base Individual (DE pp.
  310-311, 546).

### Orbis

- **Cast a Spell** in a fight asks for casting requisites, and the lowest
  Technique and Form among them count (DE p. 312).

## 3.12.0 — 2026-10-25

### Pagina

- **Powers**, a new section under the Virtues and Flaws: the powers
  Greater, Lesser, Personal, Ritual and Focus Power grant, each with its
  Initiative, Fatigue and Penetration, and each Virtue's levels used
  against those it gives; **The Power** at the foot of its form works them
  out as you type (DE pp. 81-106).
- A device can say it is **had by a Virtue**: Minor Enchantments (25
  levels a Virtue, no power over 30), a Masterpiece (one lesser
  enchantment) or a Redcap's 50 levels (DE pp. 97-98, 105).
- **Magic Resistance** from a Church office or crown (with a fifth of it
  to Soak), the relic relied on (added to the office's), Strong Angelic
  Heritage's Divine Might and a Guardian Angel (added to True Faith's);
  the sheet says where it comes from (DE pp. 84, 109, 419-420).
- Device uses come back each season as well as each new day.

### Computus

- The casting Virtues and Flaws the Casting Score can't hold get a
  reminder each with its page (DE pp. 70-145); Clumsy and Inconstant Magic
  take 3 off aiming; Incompatible Arts forbids a spell using its pair.
- Susceptibility to Faerie or Infernal Power halves Magic Resistance
  against that realm; a creature's Magic Resistance and Penetration take
  the aura's modifier for its realm (DE pp. 146, 412).
- Weak Magic buys an item's Penetration a level a point (DE p. 152).
- Susceptibility to Warping gives a point for each realm that gave
  Warping that year: a Virtue counts as its own realm, an event as the
  realm recorded with it (Gain Warping Points asks it) (DE pp. 64, 146).

### Orbis

- In a fight, Cast a Spell applies Incompatible Arts, Painful Magic's
  pain and Life-Linked Spontaneous Magic's Fatigue; a spontaneous spell
  short of its level fails.

### Gauntlet

- Creation follows more Virtues and Flaws: Feral, Sheltered and Foreign
  Upbringing, Savantism's halved xp and caps, Student of (Realm)'s one
  Lore, a Redcap's 300 xp, Warped by Magic's Magic Lore, a Devil Child's
  three free points; the review advises Warped by Magic's Warping, a
  written language for Academic Abilities, Mastered Spells' 50 xp, the
  Nephilim's Great Characteristics, and the Gifted non-magus's Hermetic
  Virtues of intrinsic ability only (DE pp. 56-158).

### Book of Hours

- Fluctuating Fortune alternates Wealthy and Poor years, the troupe
  choosing which years are the Wealthy ones (DE p. 130).

## 3.11.0 — 2026-10-24

### Orbis

- **Fights in full** (Definitive Edition pp. 394-398). A fighter can be
  **mounted** (Ride, at most +3, on Attack and Defence) or **defend**
  another, as shield grogs defend a magus: nobody may strike the one
  defended while a defender stands, and only a defender's botch lets a
  blow through. Edit Fight sets the **range** between the sides (only
  missiles strike at range, -3 an increment past the first) and the
  **Magic aura** where they fight.
- New actions on Next Blow: **Grapple** (the Advantage becomes the Grapple
  Strength), **Break free**, **Split the group** (in half, or thirds),
  **Cast a spell** (a known spell or spontaneous magic: Casting Total,
  Penetration against Magic Resistance, and damage) and **Use a device**.
  Only the actions a fighter can take are offered.
- A magus's **Form Bonus** adds to Soak against harm of its Form: teeth
  and claws, bare hands, wooden or metal weapons, and spells.

### Illuminatio

- **The Blow to Come**: Next Blow, Add and Edit Combatant show an
  inspector at their foot, boxed like a gloss, saying what the choice will
  do and the totals it rolls, or why it can't be done. The terminal shows
  it in a bordered box.
- The fight page reads as a book: the order of blows is a row of
  medallions in the saga's set, each carrying its Initiative, and the
  fighters are entries ruled off on the page. Titles gild only their
  capitalised words.

### Book of Hours

- **The Gift** costs a season of teaching or training 3 (6 for the
  Blatant Gift) when the other side isn't protected by a Parma Magica and
  isn't one of the magus's own covenfolk (DE pp. 169, 186, 204); two
  unprotected Gifted characters both pay.
- Vis for instilling an effect, binding or empowering a familiar can be
  paid in either the Technique or the Form (DE pp. 258, 266-268).
- Bond powers can work out their modified level from uses a day,
  Penetration and the other modifications (DE pp. 267-268).

### Pagina

- **Use an Effect** uses a device's finished effect: its Initiative,
  Penetration and how many of its uses a day are spent (DE pp. 257, 259).
- Attuning a talisman is refused when another magus made the item or
  instilled one of its effects (DE pp. 259-260).
- **Take Harm** asks what the harm comes from (fire, claws, a weapon of
  wood or metal, a poison's kind, drowning) and adds the highest Form
  Bonus that resists it (DE pp. 206-209).

## 3.10.1 — 2026-10-24

### Computus

The closing audit's small fixes, each checked against the Definitive
Edition:

- **Casting.** Fast Caster adds +3 to fast-casting speed; Wound and
  Fatigue penalties apply to fast casting, Concentration (three times the
  Wound Penalty) and aiming; Afflicted Tongue takes 2 off a spell cast
  with words; Susceptibility to Divine Power doubles a Divine aura's
  penalty and botch dice; Twilight Prone risks Twilight on a single botch.
  The sheet reminds you of Heartbeast's -15 and Verditius casting tools,
  and its Casting Score names the Fatigue it costs.
- **Character creation.** Weak Characteristics takes 3 points off the
  budget; eight Virtues and Flaws open the Lore they name; a Supernatural
  Ability from a Virtue lets the character take Penetration; Magic Theory
  3 is advised at Gauntlet; Church Upbringing's 25 xp is checked; missing
  Loyal and Brave are advice, not warnings.
- **Covenants.** Winter Ruins takes the right monster Hook, and a
  covenant has at most seven Aura Boons and an aura of at most 10.
- **The laboratory.** Penetration levels in a device round up; vis
  extraction gives no free pawn and needs a Magic aura; a device's
  capacity counts only effects begun; a companion whose Arts are opened
  gets a full Longevity Ritual; a Momentary Creo spell that isn't a
  Ritual gets a note; a Bjornaer can't bind a familiar, and strengthening
  a bond uses the Arts it was made with.
- **Seasons.** Months lost cut a summa's writing, copying or translating;
  magi can plan Worship; Good Teacher's +5 applies to training; copying a
  Parma Magica or Supernatural Ability book needs the matching score; a
  botched apprentice search leaves the magus duped; the Crisis text says
  what a physician adds.
- **Fights and sieges.** A botched roll keeps its negative total.
- Two spells carry their printed names.

### Concilium

- **The Redcap vote.** An unGifted Redcap has no vote at any Tribunal,
  while a Gifted one votes (DE p. 15); a Redcap carrying a magus's sigil
  casts that magus's vote. Tribunals whose customs give Redcaps no vote
  keep them silent.

## 3.10.0 — 2026-10-24

### Orbis

- **Conflicts**, a new place in the saga beside Seasons and the Bestiary:
  its battles, fights and sieges.
- **Battles between two armies.** A battle is kept once, between two
  armies: each a lord, town or other power of the Region, a covenant, or
  just a name. It shows on the Fief tab of each lord it names, so lords
  can fight one another. A lord's combat groups fill in from his title's
  army, Battle Event asks which army its character fights for, and each
  event is written in both armies' Diaries. Older saves' battles move
  into Conflicts by themselves.
- **Fights, blow by blow** (Definitive Edition pp. 394-398): two sides
  of characters (with their weapons, their wounds going onto their
  sheets), Bestiary creatures (as many as you like) or typed fighters, in
  combat groups with a vanguard and a leader. Initiative is rolled once;
  Next Blow plays each turn (attack, Exertion, a scuffle, disarm or trip,
  disengage), Next Round the rest of the round. A fight's end is written
  in its fighters' Diaries.
- **Sieges, event by event** (Lords of Men pp. 111-116): a castle's
  Garrison, Defenses, Supplies and four walls against the besiegers'
  miners, engines and soldiers. Next Siege Event undermines, bombards,
  scales a wall or sends the garrison sallying out, at the castle's own
  pace, and the stockade's supplies rolls come due by themselves. A
  siege can link the lords on each side, whose armies fill in its
  numbers, and it shows on both their Fief tabs.
- **A lord's Diary**, as places and factions have, after his Standing.

### Illuminatio

- The fight and siege pages drawn as manuscript leaves: the order of
  blows on a red ribbon, each side under its arms, the blow worked out;
  the castle's plan, cord-bound gauges and the seasons the siege has run
  as medallions.
- **Season medallions**, six sets to choose from on Edit Saga: stained
  glass, an illuminated letter's adornment, a wax seal, Limoges enamel, a
  Book of Hours roundel, and pen and wash.

### Glossa

- Help for Conflicts, a fight and a siege, and how-tos for running each.

## 3.9.0 — 2026-10-24

### Computus

- **The rules checked against the books.** Every system was read again
  in the Definitive Edition and its supplements, with the printed pages
  cited in the code; where they disagree, the Definitive Edition wins.
- **Laboratory.** Verditius Runes add Philosophiae to a Shape and
  Material bonus; learning a spell from a teacher has the book's caps;
  Opening the Arts loses, keeps or converts a student's Abilities by the
  book; Mystery Cults' Alexandrite, Hickory Wood and Platinum join the
  Shape and Material tables.
- **Casting.** The Casting Scores now show fast casting, ceremonial
  casting, Concentration, aiming and a talisman's attunements. Mastery
  abilities count by name; the Golden Cord lowers spellcasting botch
  dice. A Spontaneous grid appears beside the Formulaic one whenever its
  levels differ: for Method Caster, Poor Formulaic Magic, a Deficiency,
  Diedne Magic, Weak, Difficult or Ceremonial Spontaneous Magic, or
  Unstructured Caster. A Ritual's Fatigue past unconsciousness becomes
  wounds, and a casting botch can bring Warping and Twilight.
- **Warping, Twilight and aging.** A botched comprehension can reach
  Final Twilight; Age Quickly takes the year it began; Demonic Blood ages
  twice as fast without losing Characteristics; time spent in the aura
  where a character lives sets their Warping from it; the Blood Virtues
  that give Might, and Faerie Virtues in a Faerie aura, protect from
  Warping.
- **Combat and equipment.** Any one-handed weapon is fought with the best
  shield carried; only a shield's Defence counts against missiles; the
  mounted Attack bonus is for melee; weapons' damage levels and types
  come from Lords of Men; Grogs' equipment bonuses and four-footed beasts'
  burdens follow that book.
- **Reputations.** A Reputation is good or bad by its score's sign;
  covenant Loyalty, university exams and disputatio read them as the
  books say. **End of Session**, on More on Reputations, gives the
  session's Confidence Points and counts noteworthy deeds toward a
  Reputation.
- **Medicine**, Art & Academe's, as a saga option: diseases as records
  of their own, with stages, Crises, prognoses and the covenant's
  physician. A Crisis survived asks where its Aging Point goes before
  the next season is played (Place Aging Points, on More on Aging).
- **Creatures.** A creature's build is checked against the rules the
  Definitive Edition states, with its Quality points counted; a power can
  take its cost and Initiative from the Quality that gives it.

### Book of Hours

- **Teaching and books.** Reading and writing need their language and
  Artes Liberales; a teacher can take several students; copies don't use
  up the tractatus allowance; wounds slow or stop study; a Supernatural
  Ability's first season follows the book.
- **Mysteries.** Ordeals lower later Initiations by the Definitive
  Edition's table; varying a Script is rolled, and a failure fails the
  Initiation; distractions cost the Initiation Total; a Gift a hedge
  tradition opened needs 30 more to open the Arts.
- **The covenant's year.** A deficit comes out of Wealth; inflation,
  Familiarity, pensions and soldiers' pay follow the books; excellent and
  wondrous items, moving up a social class and pushed travel are worked
  out; a vis source's yield is hinted from the saga's vis level.

### Concilium

- **Thebes.** Redcaps don't vote, the archon does, and a defamation
  decree names only a magus who is present. The Rhine skips its Grand
  Tribunal year. Each is a Tribunal custom, so other Tribunals keep the
  core rules.

### Peregrinatio

- **The Sundered Eagle, Against the Dark and Guardians of the Forests**
  read page by page against their packs, and the mistakes found fixed.

### Glossa

- Help and the how-to guides follow every change above.

## 3.8.0 — 2026-10-24

### Computus

- **Wounds that heal.** Each wound now remembers where it came from (an
  injury, which heals with Chirurgy, or a disease, poison or deprivation,
  which heal with Medicine) and the +3 its stable Recovery rolls have
  built up. The Recovery Total (Definitive Edition p. 405) is Stamina +
  the best Chirurgy or Medicine among the character's covenant-mates,
  named, + those +3s + magical aid (a Zenodochium's +9) + the
  laboratory's Health + a familiar's Bronze Cord + Rapid Convalescence or
  Fragile Constitution, less an Infernal aura where they live, in which a
  disease can't improve. Health shows it under the wounds.
- **Take Harm**, in More on Health: an injury from heat and corrosion (by
  how much of the body it covers), a fall or an impact, read on the Damage
  Table against Soak; a poison or a disease from the books' tables, a
  Stamina check against its Ease Factor; deprivation of air, water or food,
  costing Fatigue (long-term for food and water) and then wounds. **Recovery
  Roll** rolls the wounds now, during a story. Both are kept only when you
  choose Keep.
- **Long-term Fatigue.** The Fatigue Level shows how many of its levels
  are long-term.
- **Bruises**, a Lords of Men rule option: a non-lethal blow gives a
  bruise, whose penalty counts as a wound's; it heals within hours and a
  Heavy or worse one leaves a residual wound.
- **Penalties everywhere.** Wound and Fatigue penalties now come off the
  Casting Score and certamen totals too.
- **Animal grogs' natural Protection** (at least 1, Grogs p. 137) is
  added to their Soak and can be set on their animal form.

### Book of Hours

- **A season of healing.** When a season is advanced, every wounded
  character makes its Recovery rolls: a Light wound weekly, a Medium one
  monthly, a Heavy one once, an Incapacitating one twice a day until it
  becomes Heavy or kills; bruises leave their residual wounds; everyone's
  Fatigue is rested away. The rolls go into the Diary.

## 3.7.0 — 2026-10-24

### Computus

- **Faerie Magic.** House Merinita's magi, and anyone else with Faerie
  Magic, are attuned to Faerie auras as to Magic ones (Definitive Edition
  p. 236): a Faerie aura adds its full score to their casting, Lab Totals
  and Magic Resistance, neither aura adds botch dice to their magic, and
  neither gives them Warping. Finishing Touches checks that a Merinita
  with no faerie Virtue or Flaw starts with the Warping Point his parens
  gave him.
- **At home in an aura.** Nobody gains Warping from living in an aura of
  the realm their supernatural powers come from (p. 390): a hedge wizard
  in his tradition's realm, anyone with a supernatural Ability in a Magic
  aura (a Divine one for Sense Holiness and Unholiness), as well as magi.
- **Regiones and botch dice.** A foreign aura's extra botch dice double
  when the covenant stands on a regio level, in casting and in vis study.
  Vis study now takes the aura of the student's laboratory, and the
  Twilight from a laboratory mishap or research is rolled against the
  laboratory's aura.
- **The senses.** Magic Sensitivity, Second Sight and Sense Holiness and
  Unholiness list the Ease Factors of what each senses (pp. 168-170), and
  Magic Sensitivity's score comes off Magic Resistance.
- **Dominion Magic Resistance** now takes effect: with the option on, a
  Christian, Jew or Muslim (or anyone whose religion is blank) living in a
  Dominion aura shows Magic Resistance of 5 x that aura on their sheet.

### Orbis

- **Seeing into a regio.** Regio Levels has a See column: the Ease Factor
  to see into each level from the one below, the level's own roll when it
  has one, else the Definitive Edition's (p. 421).
- **Auras that change, by the books.** With the Auras change option, a
  Magic aura follows Realms of Power: Magic: its tethers (scored in the
  place's Tethers) give a base aura, and each winter its yearly modifier
  (the base, auras impinging on it, the covenant's magic, vis study and
  extraction there, this year's botches) may roll it on the Strengthening
  or Weakening table, with botch dice that build up. An Infernal aura
  inside a stronger one erodes as Realms of Power: The Infernal says,
  unless a demon or an enchantment keeps it, and shows its corruption
  roll's Ease Factors. Any Infernal place may now be tarnished with a sin
  and corrupted.

## 3.6.0 — 2026-10-24

### Book of Hours

- **A laboratory's Safety and Warping matter.** Safety now takes dice off
  the botch roll of all lab work, experiments included, and Cautious
  Sorcerer's reduction comes first. A lab with negative Safety risks an
  accident each season: a simple die at or under its Safety means a botch
  roll on the Disaster table. A lab with positive Warping may warp what is
  made in it: a simple die at or under its Warping gives the season's
  product a side effect on an odd die or a modified effect on an even one,
  which you describe in Experiment Results. A season that was not an
  experiment shows these rolls there too, and writes a Laboratory Mishap
  entry in the lab's Diary. These are core rules (Definitive Edition pp.
  288-289), so they apply whether or not Covenants is in play.
- **Experiments follow the book more closely.** Botch dice count the
  laboratory's own aura, as its Lab Total does, and the research odds use
  the same count. A wasted experiment spends its vis. No Benefit drops only
  the experiment's die and risk, so Inventive Genius and an
  Experimentation Specialization still count; and if what is left is too
  low, the project is abandoned with its progress. Stabilizing a discovery
  can botch on a 12+'s extra rolls, two-dice Virtues get their second die
  there, and a run of 12+ is no longer cut off at three. An item being
  investigated resists harmful side effects when its protection holds, and
  a Disaster's Twilight comes to anyone opened to the Hermetic Arts, not
  only magi.

## 3.5.0 — 2026-10-23

### Glossa

- **Go there.** Help can now take you to what it describes. On a topic
  about a tab or section of a sheet, press `g` in the terminal's Help, or
  click **Go there** under the desktop's topic list: Help closes and that
  tab (on the desktop, that chapter) opens on the record you were looking
  at, with the section focused. Steps in the guides for familiars,
  creatures, a covenant's library, a Mystery's Lore and lab planning end
  with a **Go there** link that does the same. When the record you were
  looking at has no such tab, Help stays open and says which sheet it is
  on.

## 3.4.1 — 2026-10-23

### Fundamenta

- **A faster, leaner test suite.** Behind the scenes: the app's checks
  run about a tenth faster, and there are about 570 fewer of them, with
  nothing left unchecked. The check that each sheet shows what it should
  and the check that the key bar stays quick now share one pass through
  the sheets. The check of every key on every section no longer waits a
  second after each key that does nothing. A few form tests that the
  per-form checks already covered are gone, and what only they checked
  has moved into those per-form checks.

## 3.4.0 — 2026-10-23

### Pagina

- **Magic items in a laboratory.** A laboratory's Attributes (on the
  desktop, its Specializations chapter) gain a **Magic Items** list: an
  enchanted device kept in the lab is installed as a Free Magic Item
  Virtue (Minor when very large) or an Enchantment of the lab, and each
  of its effects either grants the lab Virtue or Flaw it duplicates, with
  no space or Build Point cost, or buys points by its level (a
  Specialization point for every 10 levels, a Characteristic point for
  every 20). The form refuses more points than the level buys. An item
  gives nothing while it is kept elsewhere, and its row says so. Deleting
  the device or its effect takes away what it gave.

### Gauntlet

- **Install a magic item while setting up a laboratory.** The Setting Up
  step makes a new device kept in the lab, then its effect, then asks
  what the effect gives; or it installs a device already there. A
  starting laboratory's devices are paid for from the covenant's Build
  Points and listed on its Resources step.

### Glossa

- **How to install a magic item in a laboratory**, a new guide, and help
  for the Magic Items list.

## 3.3.1 — 2026-10-23

### Orbis

- **Undoing a world turn.** Deleting a world turn's entry puts back what
  that year changed more reliably.

### Fundamenta

- **A code-health pass.** Behind the scenes: each shared helper is
  written once (the season order, an Ability's level, the Tribunal
  packs' helpers), the rules no longer reach up into the parts of the
  app built on them (a test now keeps it so), the lists a neighbour
  keeps (castles, guilds, fairs, a threat's stages, a place's levels and
  the rest) and other saved records are type-checked, data read from a
  file is checked with a message rather than a crash, the Tribunal packs
  are read once per form, and code nothing used is gone. The app works
  as before.

## 3.3.0 — 2026-10-23

### Computus

- **Virtues and Flaws in study.** Linguist, Savantism, Flawless Magic
  and Loose Magic change what a season's study gives; Study Bonus and
  Study Requirement ask whether the Art is present; Ability Block and
  Restricted Learning refuse what they forbid; Secondary Insight
  (with a grid to tick the Arts that gain), Elemental Magic, Hermetic
  Sorcery and Magian Lineage share the experience; Master of None
  loses a second raise in a year; Waster of Vis wastes vis studied.
- **Virtues and Flaws in the laboratory.** The lab plan offers only the
  magus's own options (Potent Magic, Cyclic Magic, Environmental Magic
  Condition, a Laboratory Horoscope, extracting Form vis), and counts
  Short-Ranged and Disjointed Magic, Hubris, Waster of Vis, Magical
  Memory and Hermetic Alchemy by themselves.
- **Casting.** The Casting Scores list the Virtues that count only
  sometimes, with a Spontaneous line for Diedne Magic; a Ritual's vis
  counts Mercurian Magic and Waster of Vis.
- **Working seasons and the year.** Wealthy, Poor and License of Absence
  change the working seasons; Perfect Eye for Commodity and Bigamist
  change the business year; Necessary Realm Aura and Independent
  Craftsman change workshop seasons; Academic Concentration and
  Aristotelian Training adjust Artes Liberales by subject; Raised from
  the Dead, Immortality of the Forest and Susceptibility to Warping add
  the year's Warping.
- **Combat.** A specialty naming the weapon adds 1 to Attack and
  Defence, and the combat Flaws (Lame, Missing Eye, Hobbled, Poor
  Eyesight, Slow Reflexes, Primitive Equipment) and natural weapons'
  Qualities and Inferiorities count, each named on a Counted line. A
  character with Ride gets a Mounted line: Ride (at most +3) to Attack
  and Defence, and a charge.
- **Battles (Lords of Men).** A lord's Fief tab lists his battles, and
  More > Battle Event plays each one's next event: the Event Total
  against the stage's Ease Factor, and the losing side's losses.
- **Disputatio (Art & Academe).** More > Disputatio stages a schoolmen's
  debate between two characters, with the Virtues and Flaws that change
  it, and keeps it in both Diaries.
- **A physician's regimen (Art & Academe).** The Aging form takes a
  physician's regimen, which raises Living Conditions for aging once
  lived under for a year.

### Glossa

- Help for each of these, and a guide, How to fight a battle.

## 3.2.1 — 2026-10-23

### Peregrinatio

- **King Fir's Might.** The Rhine pack gives the King of the Black
  Mountain Faerie Might 60, as the book's errata corrects (it prints 90),
  on his Bestiary entry and in the Black Forest and Feldberg places. His
  notes say why it differs from the printed page.

## 3.2.0 — 2026-10-22

### Pagina

- **Connections.** A character's, covenant's and laboratory's sheet has
  a Connections section listing every record tied to it, each name a
  link: its covenant, where it is (and each place around it), the Rhine
  gilds a covenant belongs to, the factions whose links include it
  (**Member of**, with the note on the link), the neighbours it rules,
  and anything else that links to it. On the desktop click a name to
  open it (Back returns); in the terminal click it, or press `m` for Go
  To. Nothing new is stored: each connection is worked out from the
  record that makes it, so changing that record changes both sides.

### Orbis

- **Linked from, clickable.** A place's and a creature's page lists what
  links to it among its facts, on the desktop too, each name opening its
  record; the unclickable rows under Links are gone.
- **A faction's Diary.** A faction has a Diary tab, as a place has, for
  what it does season by season.

### Glossa

- Help on Connections and a faction's Diary, and the faction how-to now
  follows a member back to the faction and keeps its history.

## 3.1.0 — 2026-10-22

### Orbis

- **Names that open their records.** A neighbour's page draws the
  records it names as links: its ruler or leader, the neighbour it
  answers to, the place it is in, and a place's claimant and what is
  found there. On the desktop click one to open its page, and Back
  returns; in the terminal (and a player's browser) click it, or use
  **Go To** in More to choose from them all by keyboard. A Links row
  has an **Open** button on the desktop.
- **Ruler or leader is a record.** Choose a character, another
  neighbour or a creature from the Bestiary (a faerie queen can lead her
  court), or type a name for one the saga has no record of. A typed name
  opens the one record that has it, so packs' rulers link as soon as
  their records are there; deleting the ruler keeps their name, and
  importing keeps the link.
- **Who answers to it, and what it rules.** A neighbour's page lists
  under **Answer to it** every neighbour whose Answers to names it (a
  lord's vassals, a faction's members), and a creature's page lists the
  neighbours it rules.

### Glossa

- **How to set up a faction's leader and members**, a new how-to, and
  help on following a record's links, Go To and the Ruler or Leader
  chooser.

## 3.0.0 — 2026-10-22

### Peregrinatio

- **The Cradle and the Crescent region pack.** Arabia, Mesopotamia,
  Persia and the Silk Road ship as a content pack that sits outside any
  Tribunal: thirteen houses of wisdom kept as covenants, each with an
  aura; the sahirs as companions, 'Arkhaman with the stats the book
  prints and the jinni Kharrat bound to him; the region's cities, holy
  and magical places, peoples and powers; the jinn and other creatures in
  the Bestiary; the Zoroastrians; and the book's history and stories. Its
  assumptions page in Help lists the judgement calls, and the guide to
  starting a saga from a sourcebook names the traditions to turn on.
- **Shared with the Levant pack.** The Order of Suleiman, the jinn, the
  caliph and the other records both books describe are built the same
  way, so a saga can import both packs; the first pack imported keeps its
  version of a record they share.
- **New catalog entries.** The Jinni Virtue and Theology: Zoroastrian,
  which has its own mark on the desktop: a sacred fire on its altar.
- **Leaving out a pack's history** now also leaves out its covenants'
  diary entries.

## 2.127.2 — 2026-10-22

### Illuminatio

- **A long form in Saga Management scrolls.** Export Pack's list of
  Tribunals, covenants and neighbours to tick ran off the bottom of the
  window on the desktop, with no way to reach the last ticks or the
  Export button. A form opened from a chapter with no sections, such as
  Saga Management, now opens in the chapter in place of its buttons and
  scrolls with it, as forms in a section always have.

## 2.127.1 — 2026-10-22

### Illuminatio

- **The desktop remembers its theme.** Whether you last chose Scriptorum
  or Scriptorum Dark, the desktop now opens in it next time, instead of
  always opening in Scriptorum. The choice is kept in this computer's
  settings, beside your bookmarks and the sounds setting.

## 2.127.0 — 2026-10-22

### Peregrinatio

- **The Levant Tribunal pack.** Blood and Sand, with its web companion
  Secrets in Sand, ships as a content pack: the Levant Tribunal of 1220
  with its Code and the Treaty of Baghdad up for renewal in 1221; its
  twelve covenants, four of them rebuilt in full; 49 magi, the eight the
  books print converted from Fourth Edition and Wardat a Hermetic Sahir;
  the crusader states, the Muslim powers, the military orders and the
  region's churches and faiths; its holy and magical places, Bestiary,
  history and stories. Its assumptions page in Help says the stats follow
  the Definitive Edition's conversion guide where it applies, and lists
  every judgement call made for the rest.
- **Shared records for the Middle East.** The Order of Suleiman, the jinn,
  the Nizaris, the Ayyubid sultans and the other powers the Levant shares
  with its neighbours are built the same way in every pack that has them,
  so importing two such packs updates them rather than making copies.

### Concilium

- **The Levant's customs.** A Tribunal can keep the Levant's customs: the
  Treaty of Baghdad, renewed every ten years, shown on its Peripheral
  Code tab.

### Florilegium

- **Secrets in Sand in the catalog.** Its four Virtues and Flaws for magi
  of the Islamic Tradition, and the book itself among the saga's sources.

## 2.126.0 — 2026-10-22

### Sodales

- **Host for Players from inside the app.** The saga page's Saga
  Management on the desktop, and More on the saga in the terminal, now
  have **Host for Players**: choose your address on the private network
  (a Tailscale one is marked), the browser port and, if you like, SSH,
  and the players can open the saga in their browsers. Saga Management
  then says where they reach it, and **Stop Hosting** ends it and closes
  every player's copy; closing the app stops it too. The form remembers
  what you chose, and refuses an address the computer doesn't have or a
  port another program is using. `tools/serve.py` still hosts from a
  terminal as before.
- The hosting guide now walks through starting and stopping from either
  version.

## 2.125.3 — 2026-10-22

### Illuminatio

- **One New Character at a time.** On the desktop, New Magus, New
  Companion and New Grog in a covenant's People chapter could each open
  another New Character form while one was already open, so several
  could pile up. Now, while any form is open on a page, clicking a New
  card takes you back to the open form (scrolled to, with the cursor in
  its first field) instead of opening another.

## 2.125.2 — 2026-10-22

### Book of Hours

- **Taking over a laboratory with no owner.** A laboratory left with no
  owner couldn't be taken over: the season was only offered on the
  laboratory's own Planning tab, which plans for its owner. A magus now
  plans Take over the laboratory on their own Planning tab (under
  Order & covenant), choosing the laboratory; when the season is
  played the laboratory becomes theirs, its Refinement drops to at
  most their Magic Theory - 3, and the Predecessor may linger. Any
  laboratory they had is left with no owner.

## 2.125.1 — 2026-10-22

### Illuminatio

- **A neighbour's lists fill the Inspector.** Clicking a row in a
  neighbour's lists on the desktop now shows it in full in the
  Inspector, as other pages' tables do. A threat's stage shows when it
  comes, what became of it, its clues, and what happens if it is
  ignored, stopped or turned; a lord's castles, a town's guilds and the
  rest show each of their columns.

## 2.125.0 — 2026-10-22

### Book of Hours

- **Experiment Results in Advance Season.** Each experiment whose
  Extraordinary Results need the storyguide's word gets one form: which
  of two rolls stands (Exciting Experimentation, Creative Block), what
  each side or modified effect is, where a Discovery's experience goes,
  what a special result becomes, a Disaster of 5 or more, and whether to
  take a Discovery the risk can reach.
- **Experimental effects stay with the creation,** warts and all: on
  spells (and the copies learned from them), instilled effects and their
  Lab Texts, bond powers, the familiar's bond and Longevity Rituals, each
  with the season it came from and a fatal flaw marked. They can be
  described or changed later from a known spell's Mastery, an item's
  effect or a bond power; a new Range, Duration or Target changes the
  creation, never its level.
- **Potency is worked out.** One step is 5 points of the Lab Total, or 1
  point of a Longevity Ritual's modifier, so a weakened ritual protects
  less on every aging roll. Help names this as the app's assumption.
- **Special results are carried out:** a story event goes into the
  laboratory's and covenant's Diaries as an open Story Event, a spell
  created as well is learned with its Lab Text, and extra vis is paid
  (or the season is a Complete Failure).
- **Experimenting follows the Definitive Edition more closely:** a 12+'s
  further rolls are stress dice that can botch; a Disaster of 5 or more
  is a story for the covenant or the laboratory destroyed; work whose Lab
  Total is too low still rolls the chart and loses its vis; and
  investigating an item by experiment can destroy it unless one of its
  own effects protects it.
- **Original research is now Arcane Discovery,** the Definitive Edition's
  name, and its Research log keeps what each season left on the work.

### Illuminatio

- **The Troupe.** The saga page opens on a new first chapter gathering
  the player characters (by covenant), the covenants the troupe plays
  and any page you bookmark, each a click from its sheet.
- **Bookmarks.** A ribbon at the right of a record's header bookmarks it
  onto The Troupe; bookmarks are kept on this computer, saga by saga.
- **A page reopens on the chapter you left it at,** until the app is
  closed.

## 2.124.0 — 2026-10-21

### Book of Hours

- **Breakthroughs unlock spell parameters.** Inventing a spell offers
  the standard Ranges, Durations and Targets, and beyond them only those
  open to the magus: from a Virtue (Canaanite Magic's Veil of Death,
  Fertility Ritual Magic's Unborn Child, Hermetic Rune Magic's Rune and
  Inscription, and the rest), from a breakthrough they reached, or from a
  spell they know that uses a breakthrough's parameter. The line under
  each list says what opened it.
- **Ancient Magic's new parameters.** Event (a Ritual held until its
  trigger), Unlimited Range and the 19 Years Duration, each costed as the
  book gives it.
- **A goal can grant a Range, Duration or Target of the troupe's own,**
  written as "Range: Horizon (as Sight)"; reaching it puts it on the
  magus's lists.
- **True Lineages' discoveries** join the ready-made research goals: the
  six Parma Magica folds, Parmulae, Figurine Magic, and Realm-aligned
  spells and mastery.

### Computus

- **Other... is now an optional rule.** Any spell parameter (Edit Saga,
  off by default) lets a spell have any Range, Duration or Target with
  its magnitudes typed in.

## 2.123.0 — 2026-10-21

### Pagina

- **A Research tab for every magus.** Their research goals and a Research
  Log of every season spent on them: the die, the risk, any move and what
  came of it. A goal's details show where it stands, step by step (Goal
  agreed, Seek, Discovery, Stabilize, Breakthrough, Spread), and the odds
  of its next season; a season's show its roll on the Extraordinary
  Results chart. Research Goals moved here from Hermetic Magic.
- **Secret targets.** A goal can keep its target secret: the sheet shows
  only the points gained until it is reached.
- **A laboratory shows its owner's research** on a Research tab of its
  own while any is under way.

### Book of Hours

- **Research is chosen, not typed.** Planning lab work or an insight
  season picks the goal from the magus's own; Risk + names the chance of
  a Discovery at each risk, and the line above Schedule gives the
  season's odds as you change it (for stabilizing, the chance it holds).
- **A roll card when a Discovery is in reach.** Advance Season shows the
  roll, the chart with its band marked, and the chance a stabilization
  would then succeed, before asking whether to take the move.

### Illuminatio

- **A Research chapter, set like a book.** Each goal is a card with the
  road of its research drawn in gilt roundels; the log is a ruled ledger,
  and the chosen season's roll is drawn on a ribbon of the chart.

### Scriptorum

- **A tenth tab opens with 0**, as the number keys run along the keyboard.

## 2.122.1 — 2026-10-21

### Book of Hours

- **Original research follows the Definitive Edition.** Taking the move
  onto 10 now gives a Discovery as well as the roll's own result (a side
  effect or modified effect still stands), and a season the roll wastes
  gives none. A Discovery toward a research goal no longer gives the
  Discovery table's experience, nor does one rolled while stabilizing.
- **Stabilizing repeats the Discovery exactly.** It uses the Discovery's
  own risk and moves the roll as before; a failed attempt must be tried
  again the very next season, and a goal's details say when.
- **One Discovery per spell.** A spell or enchantment that has given a
  Discovery toward a goal can't be used to seek another, and the goal's
  details list them.
- **Smaller fixes.** Inventive Genius adds 3 to Seek an insight; a
  Discovery's experience roll of 9 brings the Art to its next score, and
  10 or more rolls twice more; Stabilize a Discovery and Seek an insight
  no longer need Houses of Hermes: True Lineages in play.

## 2.122.0 — 2026-10-21

### Book of Hours

- **The covenant's Seasons board.** A covenant's Seasons tab is now a
  board for the year: each person down the side, this season and the
  three after it across, with what each has planned or "nothing", and
  each companion's working seasons this year ("1 of 2"). The details
  panel lists the chosen person's seasons ahead.

## 2.121.0 — 2026-10-21

### Book of Hours

- **Seasons ahead count the seasons before them.** A season ahead is
  now worked out from the character as the seasons planned before it
  will leave them: a summa read in Spring counts in Summer's Lab Total,
  and a second season on the same book starts where the first leaves
  off. A season whose die isn't rolled yet counts as nothing gained, and
  the seasons after it say so.
- **A calendar of each character's seasons.** Each character has a
  calendar of their seasons, a year a line: in the terminal a new
  Calendar section on the Planning tab, on the desktop the Diary's
  Seasons calendar. Each planned season shows what it's expected to
  give, such as "Ignem 7 (+15 xp)".

## 2.120.0 — 2026-10-21

### Gauntlet

- **Animal grogs.** A grog can be a horse, a hound, a hawk or any other
  beast that serves the covenant (Grogs, Horses & Hounds). The Animal
  Form on the worksheet sets its kind (Clawed Beast, Hoofed Beast, Bird,
  or Fish or Serpent), species, animal Language, lifespan and Size, and
  the worksheet follows the book: Restricted Learning, No Hands and Mute
  at no cost, an animal's Social Status, a Pre-adult Life step of 120 xp
  in place of Early Childhood, its Language fixed at 2, no training
  packages, Strength and Quickness moved by Size, and its kind's
  penalties with humans on the sheet, where Intelligence reads Cunning.
- **Animal templates.** New Character offers the book's sample Dog (1
  or 4 years old), Horse (3 or 10) and Hawk (8), marked "(Grogs, an
  animal)", through the same choices as the human grog templates.
- **The Grogs Aging Chart.** An older grog's worksheet can take its
  pre-play aging from the chart of expected Aging Points a decade, mild,
  average or harsh, instead of rolling every year; harsh aging may raise
  the Ability cap by 1 and mild lower it by 1, and the chart's crises
  are optional.

### Book of Hours

- **Animals age by their kind.** An animal grog ages from its kind's
  age, with its own roll bonus and number of rolls a year (five for a
  clawed beast, spread over the seasons, two for a hoofed beast), when
  the seasons are advanced.

### Pagina

- **Hounds.** The covenant's Covenfolk tab has a Hounds list beside
  Horses, with a quantity for each. An animal grog can be put on either
  list; hounds count no inhabitant points.

## 2.119.0 — 2026-10-21

### Gauntlet

- **Quick and Easy Virtues and Flaws.** New Character offers the
  Definitive Edition's quick recipes, marked "(DE quick)": one for a
  grog, four for a companion (martial, learned, social and magical) and
  one for a magus. Each asks only for its few choices (the Ability its
  Puissant and Affinity name, the Flaw, the Social Status) and makes the
  character In Creation with just those Virtues and Flaws, to finish on
  the worksheet.
- **Mythic Companion templates.** A Mythic Companion's Template list
  has one for each kind the books describe: the Definitive Edition's
  Devil Child, Faerie Doctor, Nephilim and Spirit Votary, and the Zahid,
  Perfectus, Kabbalist, Diabolist, Summoner, Blood of Heroes and Maestro
  of the supplements. Each gives the Virtues and Flaws that kind must
  take, lets you swap a Flaw where the book allows a substitute, offers
  more Virtues and Flaws of your own, and can put the book's minimum
  Abilities on the worksheet. Realms of Power: The Divine's Mythic
  Companion Perfectus is now a Virtue of its own, beside the Definitive
  Edition's Perfectus Social Status.
- **The supplements' companions.** A companion's list has 24 ready-made
  companions from Realms of Power: The Divine, The Church, Art &
  Academe, City & Guild, Covenants, Apprentices, Magi of Hermes, Hedge
  Magic and Mythic Africa, such as the Byzantine Priest and the Mystic
  Nun. Each brings the book's age, Characteristics, Virtues and Flaws
  (untick any to leave it out), Abilities and specialties, and starts
  In Creation so the worksheet checks it.
- **A Grogs template as a companion.** With Grogs in play, each of its
  grog templates can be played as a companion, held to a companion's
  limits once a Story Flaw is added, as Grogs says.
- **A Gifted companion.** The worksheet now gives the Definitive
  Edition's advice when a companion takes The Gift: allowed, but it
  should be extremely unusual.

## 2.118.0 — 2026-10-21

### Gauntlet

- **The Grogs templates.** With the Grogs book in play, New Character
  offers the 19 grog templates of Grogs' Chapter 7, from the Advisor to
  the Time-Lost Witness. Choosing one first asks its choices: the
  version (Christian, Islamic or Jewish Confessor, say), the age, the
  Social Status, the book's Virtues and Flaws (untick any to leave it
  out), its suggestions, any other Minor Virtue or Flaw, its
  Characteristics and its Personality Traits. A grog's limits hold: no
  Major or Hermetic Virtues or Flaws, at most three Minor Flaws, and no
  more Virtue points than Flaw points. The grog then starts In Creation
  with the book's Abilities for that age, its traits (with Loyal, and
  Brave for a warrior), and a biography noting where the app differs
  from the book.
- The Creation Worksheet no longer warns a grog off Inoffensive or
  Offensive to (Being) as if they were Hermetic.

## 2.117.0 — 2026-10-21

### Gauntlet

- **Training packages show their years.** A grog's Later Life line now
  names the years a training package takes, so a grog of 31 with a
  5-year package reads "26 years: 5 in training packages, 21 years at
  15 xp = 315 xp" instead of seeming to have lost five years.
- **The Grogs childhoods.** With the Grogs book in play, Covenant
  Upbringing offers the Covenant-bred childhood (which may also buy
  Latin and Order of Hermes Lore), and Feral Upbringing the Feral one:
  a feral child has no Language and 120 childhood xp instead of 75 + 45.
- **More training packages.** Failed Apprentice (which needs that
  Virtue), Student (monastic school) and Student (private tutor or
  university), and Natural Philosopher's formulae in its name.

### Florilegium

- **Three Grogs Virtues and Flaws.** Mythic Farrier, Pack Mentality and
  Worthless Abilities join the catalog; the rest of Grogs' Chapter 6 was
  already there under its Definitive Edition names.

## 2.116.0 — 2026-10-21

### Book of Hours

- **Paired plans.** Planning Be taught or Be trained now plans the
  teacher's or master's season too; planning Teach with a student plans
  the student's Be taught; and lab work can name an assistant, whose
  Assist is planned for them. If the other person already has a
  different plan, Save says so. Clearing either side clears both, after
  one question.
- **A default for unplanned seasons.** When you advance the season,
  anyone with nothing planned gets the saga's default, set in Edit Saga
  for Magi, Companions and Grogs: Work / Exposure in their Profession,
  else Magic Theory for a magus, else their highest Ability that isn't a
  language; for Grogs, 2 xp a season in their best Ability. Their Diary
  marks it "(default)". Each can be set to Nothing instead.
- **Who has nothing planned.** Advance Season names the player
  characters with nothing planned (and, with a new saga setting, the
  non-player characters too). For each you can choose the default,
  nothing, or planning their season there and then. A plan that can't
  be carried out can be planned again from the same step.

## 2.115.0 — 2026-10-21

### Pagina

- **Formatting in what you write.** The longer text you write yourself,
  such as a Biography, a covenant's Description, a record's Secrets, a
  book's Description or a diary entry's Details, shows `**bold**`,
  `*italic*` and `~~struck through~~` text, lines starting `- ` as
  bullets and lines starting `1. ` as numbered items (two spaces in
  front nests an item). The hint under each such box lists the marks.
- The same text is formatted wherever it's shown, in the terminal and
  the desktop version alike: a Biography, Physical Description and
  Effects of Aging, summaries and a Tribunal's History, a creature's
  Appearance and Notes, spell descriptions and a season plan's Notes
  now take it too.

### Illuminatio

- The desktop sheets show that formatting in the text itself, not only
  in the details pane: the hint promised bold and italic where the
  sheets showed the asterisks. A bulleted or numbered item that wraps
  lines up under its words, not under its bullet.

### Glossa

- A guide, How to format your notes, with every mark and an example.

## 2.114.0 — 2026-10-21

### Book of Hours

- **Plan long work in one go.** The Plan Season form's new For field
  plans a season for this season only, for 2 to 4 seasons, or until the
  work is done: reading a summa up to its Level, or writing, copying or
  translating a book, for as many seasons as it needs. A number of
  seasons repeats any plan.
- **Plans that keep up.** After each season of work planned until it's
  done, the seasons it still needs are worked out again: an interrupted
  or weak season adds one at the end, and finishing early clears the
  seasons no longer needed.
- **Interruptions.** When work runs until it's done, Advance Season
  first asks whether anything interrupted it: days away from the
  laboratory, months lost to distractions, or the whole season lost.
- **Clearing a longer plan.** Clearing the first season of a plan that
  runs for several seasons asks whether to clear the later seasons too.

## 2.113.0 — 2026-10-21

### Pagina

- **Every record keeps its secrets apart.** Covenants, characters,
  Tribunals, neighbours and creatures have a Secrets tab of their own,
  the last on the sheet: what only the storyguide should know, written
  and edited there instead of under a heading at the end of the notes.
- Older saves move what they kept under a "Secrets" heading in a
  record's notes or summary into its Secrets when they load.

### Sodales

- A player signed in to a hosted copy doesn't see a record's Secrets,
  and a web export a player makes leaves them out.

### Peregrinatio

- The Tribunal packs put their secrets on covenants, characters,
  Tribunals, neighbours and creatures in the new Secrets tab. Places,
  cases, diary events and book descriptions keep theirs under a Secrets
  heading as before.
- Aedes Mercurii's founding is no longer hidden among its secrets.

### Illuminatio

- The desktop sheets have a Secrets chapter, marked with a keyhole.

### Glossa

- A help page for the Secrets tab, and a guide to keeping secrets from
  the players.

## 2.112.0 — 2026-10-21

### Book of Hours

- **Plan a full year ahead.** A character's Planning tab now lists the
  Seasons Ahead under This Season: the next three seasons, a full year
  with this one. Each can be planned, changed or cleared there.
- **Move a plan within the year.** The Plan Season form has a Season
  field, so a plan can be moved to another season of the year. A season
  that already has a plan can't be chosen for another one.

## 2.111.0 — 2026-10-20

### Book of Hours

- **Find an activity fast.** Choosing a season's activity, or a lab's
  work, opens a list grouped by Type (Study, Writing & books, Order &
  covenant and so on) that you can narrow by Type, by Book or by typing
  part of a name, with the character's recent activities at the top.
  The list shows just each activity's name; its sourcebook, Type and rule
  are shown beside it.
- **Set up a new laboratory from the character sheet.** "Set up a new
  laboratory", under Order & covenant, needs no lab yet: applying it
  makes the lab in the magus's covenant with the Basic Flaw, and Advance
  Season then offers to have the magus finish it next season, which you
  can decline.
- **Invent from any spell.** A new spell can start from any spell as a
  template, the magus's own known spells listed first, from New Spell
  or the form's Start from. A spell the magus already knows has to be
  changed before it can be invented.

## 2.110.0 — 2026-10-20

### Concilium

- **Hold Tribunal is clearer.** Each step's form says which step it is
  (Step 3 of 9), which step comes next, what the app works out for you
  and what your entries change. Saving a step opens the next one
  straight away, and Cancel stops with the meeting waiting where you
  left it. The Meeting tab shows the step in hand, the step after it and
  the same guidance.
- **The roll call comes first.** Tick who is present, covenant by
  covenant (or the whole covenant at once), count a sketch covenant's
  unnamed magi, and record the proxies. The meeting shows whether it is
  quorate: twelve magi in person from four covenants, and a Quaesitor.
  The Praeco and the Presiding Quaesitor no longer vote, as the rules
  say, though the Praeco breaks a tie.
- **Speakers come from drop-downs.** The prosecution and defence (or a
  motion's speakers) are chosen from the magi present, a Guernicus
  advocate for an accused who stayed away, the Presiding Quaesitor for a
  high crime, or the Tribunal itself against a motion. A speaker with no
  scores debates as Middling, Able or Formidable.
- **A case can be settled in private** at the private hearing, with no
  debate and no vote.
- **The vote says why** each covenant leans as it does, and a tie asks
  how the Praeco casts the deciding vote.
- **Rulings from templates.** A ruling can be written from a template
  with blanks to fill ("Keep holds the ford for 7 years, until it is
  debated again"). Edit Saga keeps the saga's own templates.
- **Terms come due.** A ruling made for a term warns you the season
  before it ends and again when it ends, puts the matter back on the
  Tribunal's docket, and shows in Ahead.
- A new guide, How to hold a Tribunal, walks through a whole meeting.

### Scriptorum

- Notes at the top of a form now wrap instead of being cut off.

### Illuminatio

- Notes at the top of a form now wrap instead of being cut off.

## 2.109.1 — 2026-10-20

### Peregrinatio

- **Slips in the Rhine pack fixed.** Tabanus and Felicia, the two
  wandering magi of the Tribunal chapter, now have the book's own stat
  blocks (Tabanus is 38, not an assumed 50, and Felicia has a record of
  her own). Stentorius no longer leads the Oak Gild: Murion does, and
  only her raven thinks otherwise. Roznov has seven magi, so five are
  unnamed. The Diary gives the book's other date for Rethra, Oakdell
  and Grand Silesia.
- **Slips in the Normandy pack fixed.** Barnabé the cursor has the
  book's stat block, as a grog you can place at your covenant, and
  Skuld's record notes that the book has her at Atramentum before it
  was founded.
- **Slips in the Theban pack fixed.** Monorchis keeps Latin as his
  Hermetic language, like the rest of Gigas, and Alexandria has
  thirteen unnamed Redcaps, which matches the book's fifteen.
- **Slips in the Provence pack fixed.** The Diary no longer dates the
  Coenobium's founding to 975, which matches its 970 founding year.
  Aedes Mercurii has seven unnamed magi. The eight magi whose age is
  only the default of 50 now say so on their sheets.
- Each pack's Assumptions page in Help says what changed.

## 2.109.0 — 2026-10-20

### Insignia

- **A symbol for every tradition.** The other 75 traditions in the
  catalogue (faerie, holy, infernal, Ex Miscellanea and the regional
  traditions) each have their own symbol, so every hedge wizard shows
  their tradition's symbol in place of the figure of a person.
- **A mark for every Ability.** The 114 Abilities from the other hedge
  books that borrowed a related Ability's mark now have their own: the
  faerie rites and Ars Fabulosa, the Holy Methods and Powers, the
  maleficia and Goetic Arts, the settut powers, the Solomonic arts, the
  Amazons' Vowels and Consonants, the Augustan Schools, the Muspelli
  powers, the Soqotran tribes, the Hyperborean hymns and the Hunters'
  Arts.

## 2.108.0 — 2026-10-20

### Insignia

- **Tradition symbols.** The six Hedge Magic traditions (Elementalists,
  Folk Witches, Gruagachan, Learned Magicians, Nightwalkers and Vitkir)
  each have a symbol cut like the House symbols. A hedge wizard shows
  their tradition's symbol wherever a magus shows their House: on their
  person card, beside their portrait and over their laboratory.
- **Clearer leaves.** The leaves on the Folk Witch Magic Theory and
  Salutem marks are drawn at their proper size.

## 2.107.0 — 2026-10-20

### Extra Ordinem

- **Creating a tradition member.** A hedge wizard is created by the
  book: the tradition's free Virtues, its apprenticeship (the vitkir's
  290 xp, the gruagach's years of training) and its Gift and score
  rules are checked on the worksheet's Training step.
- **Casting and Magical Defenses.** Each tradition's chapter shows its
  Casting Scores in the covenant's aura, with Penetration, and its
  Magical Defenses, as the book works them out.
- **A tradition's seasons.** A master can Open a student's Gift to his
  tradition, each tradition's own work is on the Activity list for its
  members, and initiation into a tradition's Mysteries uses its Scripts.
  Each chapter gains a Seasons section saying what its seasons give.
- **Effects and items.** Each chapter has an Effects and Items list:
  spells, charms, rune scripts, rites and powers, and the amulets,
  chartae, fetishes, potions, tattoos and wondrous items made with them,
  each with its Casting Score or Lab Total.
- **Bound beings, Warping and pools.** Familiars, fetches and other bound
  beings, with what they add; each tradition's Warping response in place
  of Twilight (the elementalists' worked out Trait by Trait); and the
  pools some traditions keep.
- **Every tradition in the books.** 81 traditions in all, from the
  Realms of Power books, the Houses of Hermes, the regional books, Rival
  Magic, Ancient Magic and Against the Dark, each switched on under
  Traditions Offered while its book is in play.
- **Hybrid magic.** A magus with Holy Magic uses it for Magic Theory in
  the lab and draws on Divine auras; Chthonic Magic draws on Infernal
  auras; neither gives Warping from its realm's auras. A Ritual adds
  Method + Power when that is better than Artes Liberales +
  Philosophiae, and a magus holding a Goetic Art may use Rego and Vim
  for it.
- **Magi in traditions.** A magus of House Ex Miscellanea can join his
  House's traditions, whose Virtues become his free House Virtues, and
  any magus can join the holy societies; a magus keeps Twilight.
- **Integration breakthroughs.** Add Research Goal offers the books'
  integrations (Ancient Magic's nineteen, Subtle Opening and Quick
  Charged Items) ready-made, with their points and what they grant.

### Florilegium

- **The traditions' Arts, Virtues and Flaws.** 118 more Abilities
  (Sihr, the Goetic Arts, the Holy, Unholy and Faerie Methods and
  Powers, Fertility Lore...) and 121 more Virtues and Flaws, among them
  the six Hermetic Virtues the integrations grant.

### Peregrinatio

- **The packs' hedge wizards.** A faction can name the tradition its
  members are played from. The six packs' hedge factions are linked, and
  Thietmar and Tibor of Transylvania are tradition members with real
  Art scores.

### Insignia

- **Marks for the new Abilities.** Each new Ability shows the mark of a
  kindred one on the desktop sheet until it has its own.

## 2.106.0 — 2026-10-20

### Extra Ordinem

- **Hedge traditions.** The six traditions of Hedge Magic, Revised
  Edition (elementalists, folk witches, gruagachan, learned magicians,
  nightwalkers and vitkir) are in the app. Each has its own switch under
  Traditions Offered on the Books tab, off until you turn it on, and is
  offered only while its book is in play.
- **A chapter per tradition.** A character joins a tradition from More,
  Traditions (on the desktop, the Traditions button in the Abilities
  chapter). It then gets a tab or chapter named after the tradition's
  magic, such as Rune Magic, listing its Arts and Abilities grouped as
  Techniques, Forms, Runes and so on. Those leave the Abilities chapter.
- **Hedge Arts score as the book says.** Most hedge Arts and the vitkir's
  runes advance on the Art table, as Hermetic Arts do; Difficult Arts
  (the elementalist Forms, the gruagach's Give and Take, the learned
  magicians' Techniques) advance as Abilities. Study, teaching and the
  seasons use the same table.
- **A guide.** Help has a new how-to, How to play a hedge wizard.

### Florilegium

- **Hedge Magic's Arts, Virtues and Flaws.** 54 hedge Arts and Abilities
  and 110 Virtues and Flaws, checked against the printed book and Atlas
  Games' errata. Short-Lived Runes is a Major Flaw, as its own entry
  says; the book's sidebar lists it as Minor.
- **One Divining Art for the elementalists.** The book gives each
  elementalist Technique one score shared by its medicinal,
  philosophical and theurgical kinds, so Medicinal Divining is now
  Elementalist Divining. A saved Medicinal Divining loads as Elementalist
  Divining, at the same score.

### Insignia

- **Marks for the hedge Arts.** Every new hedge Art and Ability has its
  own mark on the desktop sheet, drawn in code like the rest.

## 2.105.0 — 2026-10-20

### Peregrinatio

- **The Hibernian Tribunal pack.** The Contested Isle ships as a content
  pack: the Tribunal of 1220 with its Code, docket, ambassadors,
  treaties and the Coill Trí's túatha; its eleven covenants with their
  cathaigh, magi and Redcaps; the five provinces' lords, churches, towns
  and faerie places; the High Roads; its stories, history and Bestiary.
  Its assumptions page in Help lists what the pack inferred and the
  judgement calls it made where the book is silent.

### Florilegium

- **A spell's name corrected.** "It Will Be Health To Your Flesh, And
  Strength To Your Bones" now has its full name in the spell catalog.

## 2.104.0 — 2026-10-19

### Glossa

- **What's New by feature and edition.** What's New now shows what changed
  feature by feature: Latest at the top, then each feature with its
  numbered editions (the newest in full, earlier ones a line per change),
  then the Chronicle, every version newest first under its major version
  and its day. The page is about half as long as before, so the desktop
  lays it out fully at any window size.
- **Names for the major versions.** The title page shows the major
  version's name rather than a feature's: Incipit for 0.x, Folio for 1.x
  and Codex for 2.x. The sheets feature is now called Pagina.

## 2.103.0 — 2026-10-19

### Concilium

- **Hibernia's cathaigh.** A covenant of a Tribunal that keeps Hibernia's
  customs has a cathach, the treasure it shows to be heard at the
  meeting. The covenant's form records which it is and who holds it if
  it was taken; a covenant that can't show its cathach is marked so at
  Attendance, and its votes don't count.
- **No vassals in Hibernia.** A covenant there can't swear itself to
  another covenant of the same Tribunal: the form says why.
- **Ambassadors and treaties.** The Tribunal's new Ambassadors tab lists
  the ambassadors who speak for the túatha and other peoples, and the
  treaties they have sworn. A confirmed ambassador takes a seat in the
  hall and casts a vote of their own.
- **The Sacred Council and the tithe.** Holding a Hibernian meeting opens
  with the Sacred Council, which confirms the ambassadors and notes any
  disputes, and closes with the tithe of Gifted children. The children
  are generated, each with a name, an age, the kind of Gift and signs of
  what they may become; the storyguide gives them out by hand or lets the
  covenants bid for them, and each winner pays in vis and gains an
  apprentice.

## 2.102.1 — 2026-10-19

### Illuminatio

- **The Armarius icon on the Windows taskbar.** The desktop version now
  tells Windows it is its own app, so the taskbar shows the Armarius
  sigil rather than Python's icon on every computer, whatever its
  taskbar settings.

## 2.102.0 — 2026-10-19

### Peregrinatio

- **The Transylvania pack.** Against the Dark: the Transylvanian Tribunal
  ships as a content pack. It holds the ten oppida the book writes up,
  with the zenodochia and Leviathan as sketches, and the forty-two named
  magi, each with their privilege in the five legal covenants and each
  oppidum's aediles. Monica Ierne comes as the book prints her and the
  rest have generated stats. Albertus is the Praeco and Benilda the
  Presiding Quaesitor. It also brings Hungary, Bulgaria, the Slav lands
  and Transylvania's border peoples with their places, regiones, auras
  and vis, Tablinum's ten regio levels, the Teutonic Knights and the
  kings and churches around them, and the hedge traditions as factions.
  The Peripheral Code, the docket for the Tribunal of 1221 at the Shipka
  Pass and the Tribunal's history are there too, with the book's
  creatures in the Bestiary and the Dragon War as the main story.

### Florilegium

- **Storm wizards, black hawthorn and the Zenodochium.** The storm
  wizards' Storm Calling, Storm Fighting and Storm Riding join the
  Abilities, each with its own mark. Black hawthorn joins the shapes and
  materials, and the Zenodochium joins the covenant Hooks.

### Glossa

- **What each pack assumed.** Help has a page for each Tribunal pack,
  "Assumptions made for" its book. Each page lists the values the pack
  inferred from the book's words, the ones it chose where the book is
  silent (an aura it never numbers, a season, a placement), and where it
  corrects the book. Importing a pack now says so and names the page.

## 2.101.0 — 2026-10-19

### Peregrinatio

- **Transylvania's oppida and five covenants.** In a Tribunal following
  Transylvania's customs, the places where magi live are oppida: the
  roster is headed Oppida, and an oppidum's sheet and its magi's sheets
  say so. Each magus belongs to one of the five legal covenants
  (Coeris, Domostron, Asclepius, Diodorus, Pannonia), whose privilege
  says what they may do. A new Five Covenants tab lists every magus with
  their oppidum, privilege and offices, grouped by legal covenant, and a
  magus's sheet shows their privilege. Each oppidum's aediles are chosen
  from its own magi on its Edit form, and the roster's Aediles column
  shows them. The old per-covenant Class column is gone: a saga that
  gave an oppidum a class gives it to each of that oppidum's magi.

## 2.100.0 — 2026-10-19

### Florilegium

- **Change what a Virtue or Flaw names.** Edit on a Virtue or Flaw now
  changes what it names, such as Puissant Magic Theory to Puissant
  Finesse, Affinity with Creo to Affinity with Rego, or a laboratory
  Virtue's Specialization, without deleting it and taking it again. It
  keeps its place in the list. The choices and refusals are the same as
  when it was taken, and changing a Great or Poor Characteristic moves
  both scores, which the form shows before you save. This works for
  characters, familiars, creatures and laboratories, on the terminal
  and the desktop.
- **Boons and Hooks can name choices too.** A Boon or Hook may now ask
  for something when it is taken, such as a Form picked from a list, and
  Edit changes it later. The House Rules form has a new *Asks for* field,
  so your saga's own Virtues, Flaws, Boons and Hooks can ask for their
  own choices ("Vis Source ({form})" shows as "Vis Source (Aquam)").

## 2.99.1 — 2026-10-19

### Fundamenta

- **Tidier code, nothing new to see.** A code health pass: the longest
  functions and forms are broken into smaller parts, the questions each
  kind of season work answers are looked up in tables instead of long
  chains of checks, the workspace screen's actions are grouped by what
  they act on, the forms and sheets each live in their own folder, and
  three functions nothing used are gone. The app works exactly as it
  did.

## 2.99.0 — 2026-10-18

### Peregrinatio

- **The Theban pack.** New Saga and Import offer *The Sundered Eagle*:
  the Theban Tribunal of 1220 in the book's own words, with its thirteen
  covenants, each in its phyle and with its patron, and about sixty
  magi, polites and metoikos, with their tokens and shards. Its Council
  of Magistrates sits as the book has it (the archon Aiakia is Praeco).
  The Greek mainland, the islands and Delos, Constantinople and Anatolia
  come with their auras, vis, towns, lords and churches. There are the
  ruined covenants (Wilusa a regio of Ilion), the leagues, cults and
  hedge traditions, the Bestiary's creatures, the Peripheral Code and
  the cases for the Tribunal of 1221 on Delos, its history, and An Enemy
  Within with the other stories. Magi trained in the Tribunal learn
  their Art in Classical Greek; incomers keep Latin. The text is a
  paraphrase of the book, credited to it. Elysian Ecstasy and Olympian
  Pact join the Virtues.
- **Pack magi know their own Tribunal.** Generated magi in the Normandy
  and Provence packs had Rhine lore; their lore now names their own
  Tribunal.

## 2.98.1 — 2026-10-18

### Illuminatio

- **A saga opens quickly again on the desktop.** Opening a saga drew a
  card for every neighbour in The Region, and a Tribunal pack brings
  hundreds, so a saga started from a pack took many seconds to open, and
  as long again to come back to from a covenant. The Region and The
  Bestiary are now drawn the first time you open them, and each group of
  neighbours shows its first twelve cards with a **Show more** card that
  draws the rest. A saga started from the Normandy pack opens about ten
  times faster.

## 2.98.0 — 2026-10-18

### Peregrinatio

- **The Theban Tribunal in its own words.** The Theban customs now use
  The Sundered Eagle's terms. Each magus is a polites (citizen) or a
  metoikos (resident foreigner), and every magus present votes once, by
  voting sigil, so Your votes counts as for any other Tribunal; tokens
  are civic merit, not votes. A metoikos holds no tokens or shards.
  Liturgies are now Services (older saves are read the same way). Each
  covenant belongs to a phyle, Ionian, Aegean, Kretan or Propontian, set
  on the covenant's form or the roster, and shown in the roster's Phyle
  column. The tab is The Polity and its office list The Council of
  Magistrates.

### Concilium

- **The Theban meeting.** Holding a Theban Tribunal follows the book's
  phases. On the first day the Hermetic Assembly sets the principal
  phyle in turn and hears decrees of citizenship, contrition and
  defamation, then holds the ostrakismos: the shard-holders are read and
  the one chosen is ostracised for seven years. The Law Council and the
  People's Court are the meeting's motions and cases. On the last day
  the Council of Archai pays the outgoing magistrates their tokens (2
  for an arche, 3 for the archon, 5 for the polemarch), draws four new
  archai by lot from each phyle (one may be set aside for the next
  drawn), and elects the archon, who becomes Praeco, and the polemarch.
  Each step writes its minutes, and the new offices go into the Acta.

## 2.97.1 — 2026-10-18

### Concilium

- **A shorter Tribunal page.** A long In the Saga, such as the Normandy
  and Provence packs write, no longer pushes the covenants off the
  Roster: only its first paragraph shows under the Tribunal's name, and
  the rest opens the History tab, above the history.

## 2.97.0 — 2026-10-18

### Orbis

- **The Bestiary.** The saga now keeps its creatures: beasts, spirits,
  faeries, demons and angels, each with its stat block as the books
  print one. The Bestiary has its own place in the navigation, after The
  Region (on the desktop, a chapter of creature cards on the saga's
  page), and each creature has its own sheet: its Might and Realm,
  Characteristics (Cunning in place of Intelligence for an animal mind),
  Size, Age and Confidence, Virtues, Flaws and Qualities, Personality
  Traits, Reputations and Abilities; its natural weapons, Soak, Fatigue
  levels and Encumbrance, with its Wound Penalties worked out from its
  Size; its powers, each with its Might cost and its Penetration worked
  out as the Definitive Edition gives it (Might, less five per Might
  Point, plus its Penetration Ability); the vis in its body; and its
  appearance and notes. A demon also has its Order, Hierarchy and
  Weakness. A creature can be found at a place in the Region, and any
  neighbour can link to it. New Creature is in the New menu.

### Peregrinatio

- **Creatures in the packs.** The Rhine, Normandy and Provence packs
  bring every creature their books give a stat block, each at the place
  it haunts and linked to the threat or court it belongs to.

### Glossa

- **Help** has pages for the Bestiary and a creature's sheet, and a new
  how-to: How to add a creature from a book.

## 2.96.0 — 2026-10-17

### Illuminatio

- **Keys on the desktop.** The desktop version now answers the same
  page-wide keys as the terminal: `?` (or F1) opens Help on the page
  you're on, `Esc` cancels a form or question that's open (or, with none
  open, goes back a page, and from Help back to the page you came from),
  and `q` quits. While you're typing in a box, `?` and `q` just type, and
  they do nothing while a form is open, so they never act by accident.
  Help's Keys page lists them.

## 2.95.0 — 2026-10-16

### Peregrinatio

- **The Provence pack.** New Saga and Import offer *Faith & Flame*: the
  Provençal Tribunal of 1220, with its eleven covenants and their votes,
  about sixty magi (the Praeco Dama and Rebecca as the book prints
  them), Toulouse, Gascony, the Pyrenees, the Narbonnais and the Arelat
  with their auras, vis, towns, lords and churches, thirty ruined
  covenants and Val-Negra's regio, the Albigensian Crusade, its
  Peripheral Code and the cases for the Tribunal of 1221 at Glanum, its
  history, and the Praeco's secret as a story. The text is a paraphrase
  of the book, credited to it. The Virtues, Flaws and spells it names
  that the catalogs lacked are added.

### Insignia

- **Clean artwork.** Two of the app's drawings carried a hidden
  content-credential tag that a file sync had added; it is removed, and
  a check keeps any shipped file from carrying one.

## 2.94.1 — 2026-10-16

### Computus

- **A lab Servant adds its Safety.** The Servant Virtue now gives the
  laboratory Safety equal to half the servant's Intelligence, rounded up,
  as the book says. Adding it asks for the servant: one of the saga's
  grogs, whose Intelligence is then read from their sheet and follows any
  change to it, or, with no grog chosen, the servant's Intelligence typed
  in. Greater Guardian and Greater Horde likewise ask for the creature's
  Intelligence and add it to Safety. The Virtue's card and details say
  whose Intelligence it is, the desktop's Characteristic cards list what
  each Virtue and Flaw adds, and a warning appears when nothing has been
  entered or the servant has left the saga. The desktop's Virtues & Flaws
  chapter now shows the laboratory's warnings too.

## 2.94.0 — 2026-10-16

### Peregrinatio

- **The Normandy pack.** New Saga and Import offer *The Lion and the
  Lily*: the Normandy Tribunal of 1220, with its fifteen covenants and
  their magi, the places, towns, lords and churches of each region, the
  ruins of its fallen covenants, its Peripheral Code and open cases, its
  history, the vis held under the Perthean Compact, and the lines of
  fealty between covenants. The text is a paraphrase of the book,
  credited to it. The Rhine pack now also brings its wandering magi.

### Orbis

- **Vassals and oaths.** A covenant can be sworn as the vassal of
  another in its Tribunal, with the oath's duties written down and, if
  you like, the Boons and Hooks the oath brings to each side. The
  covenant's page shows "Vassal of" or its vassals.
- **Dormant stories.** A pack's threats can be brought in asleep: a tick
  per story on import or New Saga says which begin at once. A dormant
  story stays out of What's Ahead and the season's turn until you choose
  Begin This Story on its page, which sets its stages from next season.

### Concilium

- **Normandy's meetings.** A Normandy Tribunal meeting now settles the
  Praeco's succession (the eldest magus, unless set aside) and draws
  the next host by lot. Founding a covenant there reminds you of the
  vis its Code asks for.

### Insignia

- **New heraldry.** The eagle, fleur-de-lis, tower, cross, crescent,
  star and tree are now proper heraldic drawings from Wikimedia Commons,
  in any tincture, and there is a new charge: a lion with its tail
  knotted (queue-nowed).

## 2.93.0 — 2026-10-16

### Orbis

- **Ruined covenants.** A place can be marked a ruined covenant: it
  shows a broken tower instead of its usual picture, and "Ruin" in the
  lists. The Rhine's Rethra, Treverorum and Rudiaria's old site are
  marked.
- **Found a covenant on a ruin.** Found a Covenant Here (More in the
  terminal, Manage on the desktop) raises a new covenant on a ruin, as
  the Winter Ruins situation does: named for the ruin, sited there and
  taking its aura, with Winter Ruins's Boons and Hooks if you like. On a
  ruin with a regio you choose its site, the surface or a regio level,
  and the Regio Boon or Hook that goes with it.

## 2.92.0 — 2026-10-16

### Illuminatio

- **Spin boxes to match the drop-downs.** On the desktop the level
  filters are the same inked blank: their number in italic on a dotted
  line, solid purple while in use, with two small purple steps for the
  arrows, faint at the end of the range.

## 2.91.0 — 2026-10-16

### Insignia

- **New arms: ermine, a bend, bendy and checky.** Ermine joins the
  tinctures as a fur (argent with black tails), free of the rule of
  tincture. A shield can bear a bend across it, or be divided bendy or
  checky. They are available in every saga.
- **A proper lion.** The lion rampant is now drawn from a public-domain
  heraldic lion from Wikimedia Commons, in place of the old one that
  looked like a bear. It takes any tincture with black line work (silver
  on a black lion), and its claws and tongue are red (blue on a red lion
  or a red field).

## 2.90.0 — 2026-10-16

### Illuminatio

- **A gilt title page.** The name Armarius on the title page is drawn
  letter by letter with a gilt edge, as a record's initial is, and the
  page's frame is burnished gold; its buttons take the gold wash under
  the pointer.
- **Drop-downs as a blank in a manuscript.** On the desktop each
  drop-down shows its choice in italic on a dotted line, with a purple
  silk bookmark at its right; the line turns solid purple while it has
  focus. Its open list is a slip ruled in ink, a purple margin rule down
  its side, the chosen line washed in purple.

## 2.89.0 — 2026-10-16

### Illuminatio

- **Tables as a ruled ledger.** On the desktop, tables lose their boxes,
  fills and stripes: a small-caps serif heading over a gilt double rule,
  a hairline under each row, and the chosen row a gold wash that fades to
  the right, with a leaf in the margin. XP is an ink line ending in a
  lozenge. No selection anywhere turns the system's blue.
- **A gilt leaf and gilt rods.** The inspector is a leaf of paper in a
  burnished frame with flourishes in its corners, its text in the serif;
  every scroll bar is a gilt rod with a bead at each end.
- **Gilt initials.** A character's, covenant's or place's name opens with
  its first letter in rubric red, a gold edge catching the light along its
  left side.
- **Sounds.** A page turns for a chapter, a longer one for another record;
  a quill marks a saved form, coins a save in the Treasury, a chest the
  Inventory, a wax seal Advance Season, and a dull knock a refused entry.
  The speaker button in the top bar turns them off. Windows only; the
  sounds are CC0, credited in NOTICE.md.

## 2.88.1 — 2026-10-16

### Peregrinatio

- **Create a New Saga fits its window.** Start from a pack now names the
  Tribunal and what it brings ("Rhine Tribunal: 10 covenants, 74
  characters, 319 places and neighbours") instead of the pack's long
  title. On the desktop a long choice no longer stretches a form past its
  window, so forms never scroll sideways, and forms open a little wider.

### Insignia

- **The motto leads a coat of arms.** On the desktop the motto is set
  large above the blazon, which sits smaller beneath it, on a covenant's
  and a neighbour's Arms. The terminal's covenant and neighbour sheets and
  the Region's details now show the motto too, above the arms, and the
  arms form's preview puts it first.

## 2.88.0 — 2026-10-16

### Peregrinatio

- **Every Rhine magus statted.** The 61 magi Guardians of the Forests
  describes but prints no stat block for now have full sheets:
  Characteristics, Virtues and Flaws, Arts, Abilities, spells, aging and
  Warping, inferred from what the book says of each by the creation
  rules. They are not an official write-up, and each one's Biography
  says so; where the book gives no age, the one assumed is noted too.
- **Full stats or the book's sketches.** Importing a content pack asks
  "Generated stats for magi": untick it to bring those magi in as the
  book's sketches. The magi the book does print stat blocks for come in
  full either way.

### Orbis

- **The Region's filter on its heading's line.** On the desktop, the
  Show drop-downs sit at the right of the first list's heading instead of
  on a line of their own.
- **Open the threat that is due.** On the desktop, a small leaf beside
  the Region's Threat due opens that threat's page.

## 2.87.0 — 2026-10-15

### Concilium

- **A covenant's gilds on its own form.** In a Tribunal that follows the
  Rhine's customs, Edit Covenant, New Covenant and a sketch covenant's
  form each have a tick for every gild; ticking one makes the covenant a
  member, just as the Gilds tab does.
- **A Tribunal's history.** A Tribunal has a History of its own, written
  on its form and shown in a History chapter (a tab in the terminal), so
  In the Saga stays a short summary. The Rhine pack's eras of history
  have moved there.

### Orbis

- **The troupe's covenants stand out.** Every list of covenants puts the
  ones the troupe plays first, marked with ✦. The Tribunal's roster and
  the desktop's World page set the rest under an "Other covenants"
  divider, and the troupe's cards there have gold corners.
- **Filter the Region's neighbours.** The Region's lists can be narrowed
  to one region (everything inside it, however deep) and one kind, and
  each list's title says how many it shows of how many. On the desktop
  it is two quiet drop-downs under the facts; in the terminal, press `/`
  on any of the lists.

### Insignia

- **The Rhine's gild symbols.** Each of the six gilds bears its tree (an
  oak leaf, a thorn, an ash spearhead, an elder sprig, a linden leaf, an
  apple), cut like the Arts' woodblocks: small beside its name on the
  Gilds tab, large in the inspector.

## 2.86.3 — 2026-10-15

### Concilium

- **The Rhine's notice of cases.** Notice of a case is now due a season
  before a Rhine meeting, as under the core rules: Guardians of the
  Forests sets no other period, and the pack no longer lists a ruling
  saying otherwise.
- **The Rhine's gild dues.** The book sets no dues, so each gild in the
  Rhine pack now says: "None: a member owes the gild their vote and
  reasonable aid."

### Glossa

- **The docket explained.** The Cases help now says what each field of a
  case records, among them Sought: what the case asks the Tribunal to do
  if it succeeds. The case form gives Sought a hint too. The help also
  says where the Peripheral Code's Case column comes from, and which
  treasury entries a meeting adds by itself.

## 2.86.2 — 2026-10-15

### Fundamenta

Steadier tests. Screen tests that sometimes failed when the computer was busy now wait for a section to keep its focus, and for a form or confirmation to actually open, before they go on.

## 2.86.1 — 2026-10-15

### Fundamenta

Faster tests. The desktop tests now close the windows they open, so later
tests no longer slow down, and the full suite takes about half as long
(about 10 minutes instead of 21 on a 4-core machine). Work in progress now
runs a quick tier of tests after each step, and the full suite runs once
per story.

## 2.86.0 — 2026-10-15

### Peregrinatio

The first book pack: the Rhine Tribunal.

- **The Rhine pack.** Start from a pack (and Import, A Content Pack) now
  lists the packs that ship with the app first, and the first is
  Guardians of the Forests: the Rhine Tribunal as of spring 1220. It
  brings the Tribunal with its six gilds, Peripheral Code and open cases;
  ten covenants with 74 magi and others and their libraries; the forests,
  regions and regiones; the lords, towns, churches and factions of the
  mundane world with their arms; the Curse of the Rhine Gorge as a threat
  with its stages; and the Tribunal's history in its Diary. Secrets sit
  under a Secrets heading. Importing a pack puts its book in play.
  Help: a new guide, How to start a saga from a Tribunal book.
- **Full characters from the book.** Philippus Niger, Imanitos Mendax,
  Falke and Ioannes Acer, and six people of the Rhine Gorge story, come
  with their full stats.

### Insignia

- **Proxy sigils.** The pack's covenants carry the Rhine's proxies to
  the meeting of 1221: one for each master, two for each archmage, and
  the Tremere sigils their exarchs hold.

### Florilegium

- **Forest Lore.** A new Arcane Ability from Guardians of the Forests.

### Concilium

- **Fixed: the Tribunal's inspector.** On the desktop, choosing a ruling
  of the Peripheral Code, a Diary entry or a gild now shows it in the
  inspector, instead of leaving the last thing chosen there.

## 2.85.0 — 2026-10-15

### Peregrinatio

Groundwork for the book packs, one content pack per Tribunal book.

- **Choose what a pack imports.** Import, A Content Pack now asks what to
  bring in before the preview. The pack's Tribunals and covenants always
  come; five ticks, all on to begin with, cover their people, places and
  regiones, the mundane world, the Peripheral Code with its cases and
  fines, and the history. A part the pack holds nothing of isn't asked
  about, and a line under the ticks says what the pack brings as you
  change them. What a left-out part held is matched by name to the
  saga's own or its links are dropped, and the preview lists which.
  Starting a new saga from a pack still brings everything. Help: a new
  Import a Content Pack page.

### Insignia

- **More arms.** Four new charges: an eagle, a lion, a wheel and a
  fleur-de-lis. The Arms form asks How many of the charge (one, two side
  by side, or three as two and one, as heralds place them) and the
  blazon says so ("Gules, three crowns or"). Churches bear arms too, so a
  bishop's see can carry its own. A wheel keeps its spokes: a hole in a
  charge now cuts only the shapes drawn before it.

## 2.84.0 — 2026-10-15

### Peregrinatio

- Content packs: **Export Pack** in Saga Management writes chosen
  Tribunals, covenants, places and neighbours to one file, with their
  characters and calendar if you like. A Tribunal takes everything in it:
  its covenants, the places they sit in and whoever is there, and the
  neighbours that deal with them.
- Import, **A Content Pack**, previews what a pack adds, what the saga
  already has of the same name (kept, with the pack's links pointing to
  it) and what is skipped; importing the same pack twice adds nothing
  the second time.
- Create a New Saga can start from a pack in the exports folder.
- Importing a whole saga now brings its places, neighbours, calendar and
  Tribunals' records too, and an imported covenant keeps its place and
  links where the saga has them.

## 2.83.0 — 2026-10-15

### Concilium

- The desktop's Meeting tab opens on the Grand Hall: the Tribunal drawn
  as a hemicycle with a seat for every vote, each covenant's seats
  together under its pennant, every seat marked with its magus's House
  and coloured by the side its vote went. The debate's speakers stand at
  the centre and a pair of scales weighs the tally.
- **Call the Vote** calls the covenants one at a time, their seats filling
  as the Praeco calls each one.
- Opening a meeting on the desktop shows an opening card first: the year
  in Roman numerals, the Tribunal and where it meets, the arms of its
  covenants hung one by one, and the meeting's numbers.

## 2.82.0 — 2026-10-15

### Insignia

- **Arms.** A covenant, and a lord, town or faction, can bear arms: choose
  the field's tincture, how it is divided (plain, per pale, per fess, per
  bend, quarterly or per chevron) and its second tincture, a charge (a
  tower, a book, a key, a star, a sword, a crown, a cross, a crescent, a
  tree or a chalice) and its tincture, and a motto. The blazon is written
  for you as you choose ("Per bend azure and argent, a tower or"), and a
  charge that breaks the rule of tincture (a colour on a colour, a metal
  on a metal) is warned of but allowed.
- On the desktop the shield is painted in the Arms section of a
  covenant's Charter or Sketch and of a neighbour's Standing, and in the
  form as you choose; a covenant's Charter also shows the arms of the
  other covenants of its Tribunal. In the terminal, More's Arms draws the
  shield in half-blocks beside the blazon, and the blazon shows in the
  record's panel and in the Region.

## 2.81.0 — 2026-10-15

### Concilium

- **The minutes.** Each step of a meeting, once held, writes its
  minutes into the Tribunal's Diary: an entry headed with its day, what
  was done in plain words, its numbers in the margin (the votes in the
  hall, a debate's levels lost, a vote's tally, a fine) and its Note.
  Holding a step again rewrites its entry. The Diary has a new Numbers
  column, and any entry's numbers can be edited.
- **Rulings that take effect.** The Rulings step now takes, for each
  case, any fine (pawns of an Art, or pounds of silver) and who pays it,
  whether the ruling goes into the Peripheral Code, and how the other
  party's attitude toward a troupe covenant moves. When the meeting
  closes, the fines are owed to the Tribunal's treasury, the rulings go
  into the Code and the attitudes move, each with its reason.
- **The Acta.** Closing a meeting writes its Acta into the Diary: the
  meeting's acts set out as a charter (who attended, each ruling and
  its fine, the offices filled, the witnesses), which you can reword
  like any entry. On the desktop, Print prints the chosen Acta to a PDF.
- A debater now loses no more than five levels, however hard the last
  blow.

## 2.80.0 — 2026-10-15

### Concilium

- **The debate.** Each case and motion at a meeting is now debated by
  the rules of Houses of Hermes: Societates (The Fine Arts of Debate).
  Enter each side's debate Fatigue levels lost, or leave them blank and
  the debate is rolled round by round from the debaters' own scores
  (Communication with Folk Ken, Intrigue or Artes Liberales against
  Intelligence with Charm, Guile or Leadership), with the case's
  evidence as the prosecution's testimony and any you add for the
  defence. Each round is written down, with who won and the Argument
  Strength; a motion that adds to or alters the Code is harder to carry.
- **Calling the vote.** After each debate comes its vote. Each covenant
  starts from its leaning (a party votes its own side; any other leans
  by its attitude to a troupe covenant in the case), which you can
  change; the debate's winner then sways a share of the undecided votes
  (and, from a Triumphant Victory, of the other side's). The Meeting tab
  shows the vote covenant by covenant as the Praeco calls it, with the
  tally and a bar for the hall, and the rulings start from how each vote
  went.

## 2.79.0 — 2026-10-15

### Concilium

- **Hold Tribunal.** Each Tribunal has a new Meeting tab (a chapter on
  the desktop): the order of business day by day, who is in the hall,
  and the step in hand. Hold any step to open the meeting: the Opening
  (where, how many days, and the day each case and motion is heard),
  Attendance and proxies (who is absent, the proxies each covenant
  carries and whether the Presiding Quaesitor allows them), each case
  and motion with its prosecutor and defender, the Theban elections,
  the rulings, the treasury, and the Closing, which decides the cases
  with a ruling, writes the meeting into the Diary and sets the next
  one.
- **Leave and come back.** The meeting is saved after every step, so
  you can leave it at any point; holding it again resumes at the step
  in hand. Any step can be held again to change it, or the meeting
  abandoned.

## 2.78.0 — 2026-10-15

### Orbis

- **The world turns.** When Winter is played, Advance Season now asks
  one more question before the season is played out: what the year
  brought beyond the covenants. A place's triggers that came this year
  (written into its Diary) and, with Auras change on, the roll to raise
  a Magic aura; a threat's dated stages that have come; each fair's
  income roll; a loan due to a Tribunal; and the year's events with
  each neighbour. Each line has a tick box, and only the ticked lines
  are applied.
- **Attitudes are never guessed.** A neighbour's attitude moves only by
  the change you choose, and a change needs its reason.
- **Undo by deleting.** Everything applied goes into one entry, "The
  world turns, Winter 1220", under The World Turned on Seasons. Delete
  it to undo the lot; anything changed by hand since is left alone, and
  you are told.

## 2.77.0 — 2026-10-15

### Orbis

- **Ahead: what's coming.** Seasons (the tree's Seasons in the terminal,
  the Seasons page on the desktop) now opens on Looking Ahead:
  everything coming in the seasons ahead, a season at a time, worked out
  from the saga itself. Each Tribunal's next meeting and when notice of
  its cases is due; the towns' fairs (a covenant's income roll among
  them); the places' triggers; the threats' dated stages; the year a
  character's aging rolls begin and the season one comes back from
  Twilight; and the world turning each Winter.
- **How far it looks** is kept with the saga: 2 years to start with, or
  1, 3 or 5, or to the next Tribunal. Show narrows the list to one kind
  of entry (chips on the desktop).
- **Your own calendar.** Add your own entries to Ahead: once, each year
  or every so many years, for the whole saga or one covenant. A row
  worked out from another record is changed on that record.
- **Ahead for a covenant.** A covenant's Seasons tab starts with what
  concerns it.

## 2.76.0 — 2026-10-15

### Orbis

- **Triggers.** A place's Regio tab lists its triggers: what comes once,
  each year, every few years, or whenever something happens. The dated
  ones show their next date, and the soonest is shown as the place's
  Next.
- **Roll tables.** A place has a Roll Tables tab: name the die and write
  the rows ("1-3: Nothing stirs", "9+: The Hall opens"), then More >
  Roll (or the Roll button on the desktop) rolls it and writes the
  result to the place's new Diary tab.
- **Auras change**, a new Rule Option with Realms of Power: Magic in
  play: a Magic aura can rise by 1 on a yearly stress die plus the magic
  worked there against 15, and an Infernal aura whose focus is gone
  fades by 1 after as many years as its strength.
- Who can see each regio level now shows among the place's facts, which
  leaves room for the level list at narrower windows.

## 2.75.0 — 2026-10-15

### Orbis

- **Places and regiones.** The Region has a list of Places: forests,
  ruins, crags and regiones. A place has an aura, its tethers, how far
  the troupe has got with it and how widely it is known, and the
  covenant that claims it, and can sit inside another place (a regio
  inside a forest inside a county).
- A covenant, a laboratory or a neighbour can name the place it is in,
  or one of its regio levels. A covenant placed somewhere takes its aura
  from there, and gets back the aura typed on it if it is moved out; a
  laboratory built in a regio takes that level's aura.
- A place's Regio tab lists its regio levels, deepest first, each with
  its realm and aura and how to see and enter it. Write a roll as "Per +
  Awareness against 9" and it shows which of the troupe's characters
  reach it with their scores alone.
- A place's effects work for real: a lab bonus reaches the Lab Totals of
  the laboratories there, an aging or Living Conditions change reaches
  the aging rolls of those who live there, Warping a season is added to
  their yearly Warping, and an aura effect replaces a level's aura.

## 2.74.0 — 2026-10-15

### Orbis

- Threats and their stages. A threat has an antagonist, a way of moving
  (by fixed dates, along a track, or by an omen count) and an ordered
  list of stages, each with when it comes, its clues, and what happens
  if it is ignored, stopped or turned. Its Stages tab shows the stage it
  has reached and the next to come, worked out from the saga's date (or
  its position on the track); a stage can be marked as happened, stopped
  or turned. The Region's top panel names the threat due soonest.

## 2.73.0 — 2026-10-15

### Orbis

- Churches in detail (The Church). A church has a kind (a chapel up to
  an archbishop's cathedral) and an order, and a Church tab showing its
  Dominion aura and its relics, each with its saint, Faith Points,
  Might and the Magic Resistance it gives its bearer. With Realms of
  Power: The Divine in play, touching a relic adds +1 to invoking its
  saint, and a new Rule Option, Dominion growth, grows a church's aura
  with the years of worship, fades it once worship stops, and raises it
  for a relic of more than 5 Faith Points.
- Universities in detail (Art & Academe). A university or school has a
  kind and fees, and a Studium tab showing the highest it can teach,
  the degrees its faculties grant, its faculties with their rectors and
  chairs, and its masters with the Academic Reputation their licences
  start.
- Factions in detail. A faction records what kind it is, how it
  decides, its members, its rules, what it wants and what it offers, on
  a Faction tab.

## 2.72.0 — 2026-10-15

### Orbis

- Lords in detail (Lords of Men). A lord has a title, a wealth, his
  manors and his seat, and a Fief tab that works out his income, what he
  has to spend, the knights, serjeants, infantry and levies his title
  raises, and what he owes the neighbour he answers to (knight service
  or scutage, aids and relief). Where the book gives two figures, the
  lower is used. The tab lists his castles and the Gratitude he owes
  each character, with what its points are enough for.
- Towns in detail (City & Guild). A town has a charter, a council and a
  population, and a Town tab showing its size and how many guilds a
  town its size has in the saga's year, then its guilds and its fairs
  and markets. A fair a covenant trades at is a source of income to it;
  Roll Income rolls its year's Income Modification on a stress die and
  keeps the new income.
- Changing a neighbour's kind shows its new kind's tab at once.

## 2.71.0 — 2026-10-15

### Orbis

- The Region and its neighbours. A saga keeps the lords, towns, churches,
  universities, factions and threats of its region, each with its
  summary, its detail, its ruler, who it answers to and its realm, and
  its attitude toward each player covenant, the favours owed and its
  links, as a sketch covenant has. New Neighbour asks for the kind first,
  offering those whose book is in play.
- The terminal's Region sheet shows the other covenants and a list per
  group of neighbours, with each one's attitude toward the troupe and the
  chosen one's details below; each neighbour has its own sheet, under its
  group in the tree. On the desktop, the saga's page gains a Region
  chapter of neighbour cards, each opening the neighbour's own page.

## 2.70.0 — 2026-10-15

### Concilium

- Four more Tribunals' customs. Normandy (The Lion and the Lily): a
  Tenure tab recording who holds each vis source under the Perthean
  Compact (seisin, legacy, tropaeum, luctatio or interim lease) and until
  when, and a Tourney tab where each team's points give its rank, prize
  pawns and any named Siege. Transylvania (Against the Dark): each
  covenant's privilege class, entered with the roster's Edit and shown in
  a Class column. Provence (Faith & Flame) and Hibernia (The Contested
  Isle) add no lists: their customs are a note on the Peripheral Code
  tab, as they now are for every region.

## 2.69.0 — 2026-10-15

### Concilium

- The Theban Tribunal's customs (The Sundered Eagle): a Tokens and Archai
  tab with each magus's tokens, shards and liturgies served and their
  standing (an office, or ostracised and until when), and the archai who
  hold its offices, with their terms and duties. Its Your votes counts the
  troupe's tokens. Holding a Theban meeting will add its elections.

## 2.68.0 — 2026-10-15

### Concilium

- A Tribunal follows the core rules or one region's customs, chosen as
  Customs in Edit Tribunal; a region's customs are offered while its
  sourcebook is in play, and are never mixed. The top panel names them.
- The Rhine's customs: its covenants' gilds, each with its members and
  dues, on a Gilds tab, and a Gild column on the roster. Notice of a case
  is due a year before a Rhine meeting, a season under the core rules.
- Switching a Tribunal's customs keeps what the old ones recorded,
  hidden; switching back shows it again.

## 2.67.0 — 2026-10-15

### Concilium

- A Tribunal's sheet has its lists. The Roster shows each covenant's
  detail, magi, votes, the proxies it holds for the next meeting and its
  attitude toward the troupe's covenant, then the covenants not written
  down, counted; under it, the Magi of Note: the Praeco, the Presiding
  Quaesitor, the magi of its other covenants and anyone pleading a case.
- The Docket lists the cases for the next meeting (charges, motions and
  appeals), with when notice is due and whether it has been given, and
  flags the ones against the troupe. Withdraw takes a case off the
  docket; decided and withdrawn cases are kept as the Rulings of Past
  Tribunals.
- The Peripheral Code holds the Tribunal's own rulings, the Treasury its
  vis, silver, loans and fines with the balance worked out, and the
  Diary its minutes. The top panel counts the cases pending and the
  troupe's votes, proxies included.

## 2.66.0 — 2026-10-15

### Concilium

- Tribunals are records of their own. A covenant chooses its Tribunal
  from the saga's in Edit Covenant, and New Tribunal adds one: its name,
  how often and where it next meets, its Praeco and Presiding Quaesitor,
  and how many covenants and magi it really has.
- A Tribunal's sheet shows those facts, the troupe's votes and its roster
  of covenants with their votes. Deleting a Tribunal says which
  covenants it leaves without one.
- In the terminal, The Region sits below the troupe's covenants in the
  tree, with each Tribunal and, under it, the covenants the troupe
  doesn't play. On the desktop, the saga's World chapter lists the
  Tribunals.
- Older sagas typed a covenant's Tribunal as a name: each name becomes a
  Tribunal the first time the saga is opened, shared by the covenants
  that typed it. An exported covenant brings its Tribunal's name, and
  joins the Tribunal of that name where it is imported.

## 2.65.0 — 2026-10-15

### Orbis

- Covenants can be kept as a line or a sketch too, for the other
  covenants of the Tribunal. A sketch opens on its Overview: its magi
  (named ones, at any detail, plus how many more go unnamed) and the
  votes they give it, What Matters to it, its Attitude toward each
  player covenant, the favours owed either way and its links. A line
  is only who they are and their relations.
- An Attitude starts somewhere between -3 and +3 and moves only with a
  reason: what happened, by how much and when.
- Favours (who owes whom, for what, and whether it has been repaid) and
  links to other characters and covenants, which show on both records.
- Promote and Demote work on covenants. A covenant not played by the
  troupe ("Played by the troupe" in Edit Covenant) is left out of the
  seasons, and a full covenant that isn't played shows its Attitude,
  Favours and Links too.
- Bind Familiar offers only magi kept in full.

## 2.64.0 — 2026-10-15

### Orbis

- Characters can be kept as a line or a sketch instead of in full, the
  way the books print their NPCs. A sketch opens on its Statblock: who
  they are in the saga, then their Characteristics, Arts, the Abilities
  they have (any not listed count as 0), Virtues and Flaws, signature
  spells, Personality and Reputations. A line is only who they are.
  Sketches leave out Inventory and Planning; a line leaves out
  Abilities, Virtues & Flaws and Hermetic Magic too.
- Promote and Demote (under More in the terminal, under Manage on the
  desktop) move a character one level up or down without losing
  anything written. Promoting a sketch to full starts its creation, so
  the Creation Worksheet can check it.

## 2.63.0 — 2026-10-15

### Orbis

- The groundwork for the Saga World. Characters and covenants can now be
  written down at three levels of detail: a line, a sketch or in full.
  Only full records are played: sketches are left out of season plans,
  ageing, the year's accounts and creation budgets. Your existing
  characters and covenants are all full, so nothing changes for them.
- A covenant can hold an attitude toward each player covenant, from
  Hostile to Allied, worked out from where it started and every reason
  since, along with the favours owed and links to other records. The
  forms for these arrive with the sketch covenants and neighbours that
  use them.

### Pagina

- A Reputation can now say its type (Hermetic, Local, Noble, Academic,
  Ecclesiastical or Infernal) and how far it reaches. Both show in
  brackets on its row.

## 2.62.1 — 2026-10-14

### Fundamenta

- Opening a saga that a newer version of Armarius saved no longer loses
  what this version doesn't know about. Whatever the newer version added
  is kept through every save and backup, even though you can't see or
  change it here, and the saga stays marked as the newer version's.
- Opening such a saga now says which version saved it and which one you
  are using, so you know to update the app.

## 2.62.0 — 2026-10-14

### Glossa

- Help now fits the version you are using. The desktop version's Help
  describes the desktop: its window, trail, chapters, Inspector and
  buttons, with a Keys page of its own. The terminal's Help keeps its
  tree, footer and keys. Pages, sheet sections and how-to guides that
  differ between the two say what to click on the desktop and what to
  press in the terminal, and neither shows the other's.
- Where something can't be done on the desktop yet, such as Unassigned
  Books or hosting a saga for players, the desktop's Help says so and
  points to the terminal version.
- Help opened from a desktop chapter named differently from the
  terminal's tab (Charter, People, Covenfolk, Treasury, Specializations,
  Stores, Seasons) opens on that chapter's help.

## 2.61.0 — 2026-10-14

### Illuminatio

- Print to PDF lays a character out as a sheet made for paper, not a
  picture of the screen. The name is set in the title lettering, with a
  gilt edge and a bound strip down each page, and the text is real text
  you can search and copy. Nothing is cut by a page edge: a table that
  fits on a page is never split, a heading stays with what it heads, and
  empty sections are left off.
- A magus's Hermetic Arts, Grimoire and Biography each start a page. The
  Grimoire lists the spells by Form, under each Form's symbol, and every
  Art and Ability has its symbol beside it.
- Combat & Condition follows the published character sheet: boxes for
  each Fatigue level and for five Light, Medium and Heavy Wounds, the
  current ones ticked, and blank lines to pencil in weapons, armor and
  equipment.
- A Virtue or Flaw taken more than once prints once with its count, as
  Great Intelligence × 2. The screens still show each one.
- Print to PDF first asks the paper size (US Letter or A4), and for a
  character short or full spells and a parchment or plain white page. It
  remembers your choices. Covenants, laboratories and familiars still
  print their page as it looks on screen, now on Letter or A4.

## 2.60.0 — 2026-10-14

### Book of Hours

- Give: vis, books and lab texts, enchanted devices (with their
  epitome), personal gear and silver can be handed from one character,
  covenant or laboratory to another, and both sides' Diaries record it.
  Gear can be split by how many, and gear and silver never go to a
  laboratory. Characters now carry pounds of silver, and Give Silver
  gives from a character's purse or a covenant's Wealth.
- Set Up Research Library walks the covenant's research subjects one at
  a time, showing which books back each bonus and the bonuses so far.

### Illuminatio

- On the desktop, a magus's Sanctum button opens their laboratory (or
  makes one), and the laboratory's owner is a button back to them.
- Print to PDF, in every record's Manage chapter on the desktop, lays
  the sheet out on parchment-coloured A4.
- Every ability on the desktop has a drawn woodcut-style mark in its
  row, larger in the details panel. An ability with no mark of its own
  shows its category's.
- The desktop has no New or More buttons. Every action they held now
  sits on the section or page it acts on.
- Section buttons are quieter, sitting on the section title's line at
  the far right, flat with a soft shadow line. Every button in the app
  takes the same look, and a button with nothing to act on is hidden.
- The message after a step is drawn on the app's paper, with no system
  title bar.
- Windows Snap, Win+arrow keys and maximising work again with the
  desktop's own title bar.

### Pagina

- A character can have a portrait in a gilt frame beside their name.
  The picture you choose is copied into the saves folder, and the House
  symbol shows while there is none.
- The Treasury reads Annual Income and Annual Expense, and every Raw Vis
  and vis store shows its Art's symbol.

### Gauntlet

- The creation worksheet shows each stage's budgets as bars (gold, red
  when over), every stage's experience in each Ability and Art with its
  total and score, and a red line naming any broken creation rule.

### Fundamenta

- Export Saga writes the whole saga in one file, and Import reads it
  back as A Whole Saga.

## 2.59.0 — 2026-10-14

### Illuminatio

- On the desktop, the saga's page is in chapters. The World shows its
  covenants, unassigned characters and unassigned laboratories, each list
  ending in a blank card that makes a new one. Seasons sets the date, Rules
  and Content opens Saga Content, and Saga Management holds Edit Saga and
  Import. The row of buttons under the saga's name is gone.
- A covenant's People chapter shows every group, each ending in a blank
  New Magus, New Companion or New Grog card, and its Laboratories end in a
  New Laboratory card shaped like the labs beside it.
- A magus with no familiar has a blank Bind Familiar card where the
  familiar would be; in the laboratory it is a button beside Planning.

## 2.58.0 — 2026-10-14

### Illuminatio

- On the desktop, the actions that were in More now sit on what they act
  on: Improve beside a covenant's Sources of Income, Texts Read beside a
  magus's Hermetic Background and their laboratory's Lab Texts, and
  Perform Ritual in the laboratory's Seasons chapter.
- A spell a magus invented has a Shared tick in its Edit form, and Known
  Spells marks it once it is shared. A shared spell stays shared.
- Bind Familiar is a button on a magus who has none, and in their
  laboratory's Seasons chapter.
- Add on a covenant's Magi and Companions offers every magus or companion
  in the saga who isn't on the list: someone taken off comes back, and
  someone from another covenant moves here after asking. This replaces
  Restore on the desktop; the terminal keeps Restore too.

## 2.57.0 — 2026-10-14

### Illuminatio

- The desktop's saga page sets out what it does as a row of buttons under
  its name: Edit Saga, Import, Set Date, New Covenant, New Character and
  New Laboratory. Each button is gilt-edged, and its first letter is an
  illuminated initial.
- A covenant's People chapter opens with New Character and its
  Laboratories chapter with New Laboratory. What they make belongs to
  that covenant.
- New and More keep only what has no place on the page: Bind Familiar is
  on a covenant or a magus, not the saga, and companions and grogs no
  longer offer New.

## 2.56.0 — 2026-10-14

### Illuminatio

- Every character, covenant, laboratory and familiar on the desktop ends
  with a Manage chapter: Export, Update from a File and Delete, each with
  a line on what it does. Delete is set apart in the warning colour.
- Update from a File (also in the terminal's More, for the storyguide)
  reads an export of a record back over it, for example after working on
  it on another computer. It shows what would change first and keeps the
  record's place in the saga: its covenant, laboratory or owner.
- The record's header shows its mode, a seal for In Play or a quill for
  In Creation; click it to switch. While a record is In Creation, its
  page fades to ruled drafting vellum and the Creation Worksheet is a
  click away beside the mode.
- The desktop's More menu no longer lists what the page now offers
  itself: Export, Delete, the mode and the worksheet.

## 2.55.0 — 2026-10-13

### Illuminatio

- The desktop window draws its own title bar on the paper, in place of
  the system's: minimise, maximise and close as small glyphs at the right
  of the top bar, and the app's name in the middle. Drag the bar to move
  the window and double-click it to maximise; drag an edge or corner to
  resize it. The title page has the same buttons.

## 2.54.0 — 2026-10-13

### Illuminatio

- On the desktop, the lists that were lines of fixed-width text are now
  real tables in the app's own fonts: Enchanted Devices, Research Goals,
  Personal Gear (a table for each kind), Books, Raw Vis, the Diary, the
  covenant's season lists, Lab Texts, a laboratory's Planning, the
  Creation Worksheet's lists and the Seasons records. Long names show in
  full, headings run across the table, and problems keep their colours.
- The Creation Worksheet's budget lines up its figures in a grid.

## 2.53.0 — 2026-10-13

### Illuminatio

- The app now opens on a title page: an illuminated initial A in gold
  and knotwork, the name Armarius and its tagline, and the version.
  From it you can open the saga you had open last, choose or begin
  another saga, or read Help. Enter takes the first of these.
- The terminal version opens on a matching title card in front of the
  saga picker. Players joining a hosted saga skip it.
- The app remembers the saga you opened last.

## 2.52.0 — 2026-10-13

### Fundamenta

- The app is now called **Armarius**, a saga manager for Ars Magica.
  The title bar, the saga picker, Help's About page, the desktop
  window and the hosted browser tab say so.
- Your save folder's default is now `Armarius` at the top of your
  OneDrive. The first time the app starts, it renames the old `Ars
  Magica Manager` folder and says so. A folder you chose yourself stays
  where it is; if both folders exist, nothing is merged and `Armarius`
  is used.
- Everything set up under the old name still works: a save folder you
  chose, the `ARS_MAGICA_MANAGER_DATA` and
  `ARS_MAGICA_MANAGER_TRANSPORT` environment variables (now also
  `ARMARIUS_DATA` and `ARMARIUS_TRANSPORT`), and exports made before
  the rename, which still import.

## 2.51.0 — 2026-10-13

### Illuminatio

- Advance Season is on the desktop, as a button in the top bar. After a
  season with plans, a Seasons page shows what it did; the saga page
  opens the seasons kept.
- Advancing asks the same questions in both: at the year's end with a
  covenant in deficit, whether to advance anyway; each contested
  resource secured, and each Discovery taken, is a tick on one form.
- Help on the desktop: F1 (or Help in the top bar) opens the help pages
  on the page you're looking at, with the guides and a filter.
- The desktop's Sagas page has New Saga, Change Save Folder and a Delete
  on each saga.
- A laboratory's Lab Texts on the desktop can be filtered by kind, Arts,
  level and whether the owner can read them.
- Import chooses its file in the desktop's Open window. In the terminal,
  Books comes first in the Import list, a duplicate's question offers
  Skip first, cancelling it imports nothing, and the spell CSV help is a
  form with a tick to save an example.
- Invent a Spell refuses a number box that isn't a number, rather than
  reading it as 0.

## 2.50.0 — 2026-10-13

### Illuminatio

- The Creation Worksheet is on the desktop: a new character, covenant or
  laboratory opens on it, each step listed down the side with its
  budget, what's been spent, its checks and its buttons, ending with
  Move to In Play. The terminal and the desktop now share one worksheet,
  so both offer the same steps.
- Lists to choose from are searchable on the desktop, and a Show
  everything switch lists what isn't offered too, each marked with why
  (the terminal's F3). In the terminal, the sample childhoods, training
  packages, Covenant Situations and the saga's books a new covenant may
  buy are searchable lists too.
- Enchanted devices on the desktop: characters, laboratories and
  covenants show the devices they hold, with Instill an Effect and Use a
  Charge.
- A laboratory's Specializations can be turned off and on from the
  desktop, and several books can be given one new owner at once.
- On the worksheet's Virtues step, Add a Virtue and Add a Flaw are
  separate buttons.

## 2.49.0 — 2026-10-13

### Illuminatio

- The desktop version can now edit everything it shows. Every section of
  a character, familiar, laboratory, covenant and the Saga Content page
  has Add, Edit and Delete buttons, using the same forms and rules as
  the terminal, and a deletion always asks first.
- Forms, lists to choose from and delete questions open in place, inside
  the section they belong to, rather than in a separate window; the
  rest of the page waits until the step is saved or cancelled.
- Seasons can be planned on the desktop: a character's, a laboratory's
  and a covenant's season plans are added, changed and cleared there.
- Each desktop page has New and More menus with the terminal's rarer
  actions, including creating characters and deleting records.
- The books on the library shelves have larger spine titles that can
  run to two lines, so a long title makes a thicker book.
- Every desktop page fits a 1280-pixel-wide window without scrolling
  sideways.
- The message for a reputation score out of range now reads "between -3
  and +3".

## 2.48.0 — 2026-10-13

### Illuminatio

- The desktop version has a Saga Content page, opened from the saga's
  page under "The Saga's Books and Rules". It shows which books are in
  play, the saga's own sources, the catalogs and what is hidden from
  them, the House Rules as cards with their points, and every spell the
  saga can use, which can be searched, filtered and sorted as on the
  terminal, plus the players and who they play.
- Every desktop page is set with printer's ornaments: a headpiece band
  across the top, a hedera leaf opening each heading's rule, a tailpiece
  closing each chapter, and gilt flourishes in the corners of every card
  and the inspector.

## 2.47.0 — 2026-10-13

### Illuminatio

- The desktop version has a page for each covenant, with every chapter of
  the terminal's covenant sheet. The header shows the Tribunal, season and
  founding, the Aegis of the Hearth and living conditions, and the aura
  and Loyalty as seals. Its chapters: the charter (the description, Boons
  and Hooks as cards, Reputations), its people, covenfolk with Loyalty,
  laboratories, possessions, the treasury as a year's account, the
  library, its seasons, the Diary and the Build Points.
- The library stands its books on wooden shelves, bound in muted leather
  with gilt lettering: each spine carries its Art's symbol, its whole
  title and its level and quality. The shelves fill to the page's width.
- Every desktop page now lies on paper (vellum by candlelight in the dark
  theme), darker toward its edges; cards, seals and the inspector sit on
  it with soft shadows, and the bookcase has depth.
- A familiar has its own page, opened from its covenant's people or its
  magus's sheet: its Magic Might as a seal, its Characteristics, the
  binding, the three Cords as twisted cords of gold, silver and bronze
  with a knot for each point, its Virtues and Flaws, health and natural
  weapons, Abilities, and Bond Powers as cards.

## 2.46.0 — 2026-10-13

### Illuminatio

- The desktop version has a page for each laboratory, opened from its
  card on the covenant's page. The header shows whose sanctum it is, the
  Size its Virtues and Flaws take up, the free Virtues left, the Base
  Safety, and the aura as a seal in its realm's colour. The eight
  Characteristics are drawn as a compass rose, each point as long as its
  score (gilt when it adds, red when it takes away), beside a card each
  that shows what you typed and what the Virtues and Flaws add.
- Its chapters: the owner's Lab Total for every Technique and Form as a
  coloured grid (click one to see its terms), with the Base Lab Total and
  what each activity adds; the Virtues and Flaws as cards; Specializations
  as bars, with the Features and rooms; the stores (raw vis, equipment,
  Arcane Connections, books); and the lab's seasons as a calendar beside
  its diary.

## 2.45.0 — 2026-10-13

### Illuminatio

- The desktop Character sheet is laid out as a codex: a chapter list on the
  left, the chapter in the middle, and a panel on the right that shows
  whatever you click (an Art, a Virtue, a spell, a casting score). The
  header shows the House symbol, the name with a red initial,
  Confidence, and Warping and Decrepitude as dials: the arc and its notches
  fill with the points toward the next score, and wind up as the sheet
  opens. Characteristics are cards; the Arts are two tables, Techniques
  beside Forms, each with its score and a bar of experience toward the next,
  like the Abilities; every casting score is a coloured grid; the known
  spells sort and filter; Virtues and Flaws are cards.
- The Description chapter sets its facts in the book's type with unset
  fields dimmed, the Biography opens with a red initial, Personality Traits
  and Reputations are bars, wounds are a row of boxes and Fatigue a ladder.
- No more tree or saga drop-down: a trail across the top (Sagas, the saga,
  the covenant, the character) leads back up. A saga shows its covenants
  as cards; a covenant shows its people (Magi, Companions, Grogs) and
  laboratories as cards, and a timeline of everyone's seasons, coloured by
  kind of activity, with planned seasons dashed. A character's Diary opens
  with the same seasons as a calendar, a row per year.

## 2.44.0 — 2026-10-12

### Illuminatio

- A first look at the desktop version: `run-gui.bat` (or `uv run --group gui
  python gui.py`) opens a window with your saga's covenants and characters
  and a read-only Character sheet, with the same tabs and text as the
  terminal's, the Arts' symbols, the House symbol beside a magus's name and
  the Scriptorum light and dark themes. It never saves, so it is safe to
  open beside the terminal app. The terminal's Character sheet now reads
  its text from the same shared place, and shows exactly what it did.
- The desktop version's libraries now come with the developer install
  (`uv sync`), so the automatic checks cover it too.

## 2.43.5 — 2026-10-12

### Illuminatio

- Behind the scenes, preparing for the desktop version: the fifteen Arts
  and the Houses now have their symbols, traced from the artwork Atlas
  Games has released under its open licence (Guernicus shows the
  Quaesitor's), along with a set of everyday icons, the Order of Hermes
  sigil as the app icon, and the EB Garamond and Uncial Antiqua fonts.
  Help's About page credits them all. The terminal version doesn't show
  them, so nothing in the app itself changed.

## 2.43.4 — 2026-10-12

### Illuminatio

- Behind the scenes, preparing for the desktop version: the terminal
  screens now sit in a package of their own beside an empty one for the
  desktop window, and the desktop's libraries are an optional install
  (`uv sync --group gui`) so the terminal install stays as it is. The app
  starts and works exactly as before.

## 2.43.3 — 2026-10-12

### Illuminatio

- Behind the scenes, preparing for the desktop version: an automatic check
  now makes sure the shared rules, saga and form code never depends on the
  terminal screens, so a second front-end can use it unchanged. Nothing in
  the app itself changed.

## 2.43.2 — 2026-10-12

### Fundamenta

- The automatic checks run about a quarter faster (from about 32 to about
  24 minutes when run one at a time), with the same coverage: screen tests
  open only the sheet and tab they look at, the key-routing check notes
  which form a key opens without drawing it, and the list and sheet-text
  checks share one app session where they repeated it. Nothing in the app
  itself changed.

## 2.43.1 — 2026-10-12

### Illuminatio

- Behind the scenes, first step toward a desktop version: what each form
  asks for and how its entries are checked, and what can be done in each
  part of a sheet (add, edit, delete, and the More and New menus), now
  live outside the terminal screens, so a second front-end can share
  them. Nothing in the app looks or behaves differently.

## 2.43.0 — 2026-10-12

### Fundamenta

- You can choose where your sagas, backups, exports and settings are
  kept: More (`m`) on the saga picker has Change save folder. It checks
  the folder can be written to (some system settings, or a synced or
  read-only folder, may not allow it), offers to move your files there
  without overwriting anything, and remembers the choice. The saga
  picker always shows which folder it is reading and why.

### Computus

- Many more Virtues and Flaws now change the numbers they should:
  Student of (Realm) and the Faerie Blood heritages' Ability bonuses,
  Characteristic bonuses taken at creation, Soak and Protection, Wound
  and Fatigue penalties, aging rolls, Magic Resistance and Penetration,
  casting totals, and creation experience. The blood kinds from Realms
  of Power: Faerie are in the catalog, and spontaneous casting text names
  its Fatigue cost.

### Gauntlet

- On the covenant creation worksheet, each Lab Text and Casting Tablet
  has its own row under the Lab Texts pool, so you can edit (`e`) or
  delete (`d`) one there; the pool's levels and Build Points update.

## 2.42.0 — 2026-10-09

### Book of Hours

- Planning an Initiation now says what its Ordeal costs: the Initiate
  gains a Flaw, loses one of their Minor or Major Virtues, or has one of
  their Minor Flaws raised to a related Major Flaw. The Ordeal's size
  follows from that (a raised Flaw is a Medium Ordeal), so the separate
  Ordeal size choice is gone. A successful Initiation takes the lost
  Virtue away (with its point, for a Great Characteristic) or replaces
  the raised Flaw; a failed one changes nothing. Plans made before keep
  their Ordeal Flaw.

## 2.41.0 — 2026-10-09

### Florilegium

- The Spells tab lists only the spells whose book is in play, plus the
  saga's own. The Source filter's new "Not in play" choice shows the
  rest, and choosing a book shows its spells whether it is in play or
  not. A spell out of play, or hidden in this saga, is marked "(not in
  play)" there and in a character's Known Spells, and its details say
  why; a magus who knows it keeps it.

### Book of Hours

- Planning an Initiation: Virtue initiated and Ordeal Flaw open the
  Virtues & Flaws picker, which asks for anything the entry names (an
  Affinity's Art), and the Virtue is added with it. Picking the Flaw sets
  the Ordeal size, and a size that doesn't fit the Flaw is refused.
  Leaving the Mystagogue blank plans a self-initiation, which the form
  couldn't before. The Mystagogue must know the Lore, and the Initiate
  needs it at 1 unless it is their own House's.
- Undergo an Initiation is offered without The Mysteries in play: its
  rules are in the Definitive Edition.
- Fixed: only the latest Ordeal was remembered, so a smaller Ordeal after
  a bigger one lost the bigger one's help. Every Ordeal now counts down
  on its own, and an Initiation's Target takes the largest reduction.

### Scriptorum

- In any form, Delete clears a chosen value that may be left empty.

### Glossa

- A new how-to guide, How to initiate a character into a Mystery.

## 2.40.0 — 2026-10-09

### Florilegium

- A new Saga Content node in the tree gathers what the saga's pickers
  offer, in tabs: Books, Catalogs, House Rules, Spells and (for the
  storyguide) Players. It replaces the separate Spells, House Rules and
  Players nodes, and the books in play move there from Edit Saga.
- Saga sources: the saga can have sources of its own (a house-rules
  list, a fan supplement) that House Rules entries cite. A source is put
  in or out of play like a book; renaming one carries over to the entries
  citing it, and one still cited can't be deleted.
- Catalogs: a saga can stop offering a whole catalog (Virtues & Flaws,
  Lab Virtues & Flaws, Boons & Hooks, Abilities, Spells, Shapes &
  Materials) or single entries in it. Pickers leave them out as if their
  book were out of play (F3 shows them); the saga's own entries are always
  offered, and the shared catalog files are never changed.
- Everything a supplement adds now switches off with its book: the
  season activities it brings, its optional rules (Harsher Infernal vis,
  Extended book Quality: hidden and off, the choice kept), the library's
  book kinds and fields (commentaries, florilegia, epitomes, palimpsests,
  encyclopedias and more), Gloss it while reading, and Research Bonuses.
  Anything already using one keeps it.

## 2.39.0 — 2026-10-09

### Book of Hours

- Correspondence: a tractatus can be a bound correspondence, read at the
  two writers' Communication added, or an expert correspondence (120 or
  more letters each), which also raises its library's research on the
  subject. Plan Season's Correspondence on adds 1 xp in a subject for a
  season of useful letters.
- A summa or tractatus can be glossed (+1 Quality, once) -- in the book
  form, or while reading it with Gloss it, which checks the reader. Edit a
  florilegium binds the tractatus on one subject into a florilegium (+1
  Quality each, +2 for an authority's).
- A congregational book can be read by several magi in one season.
  Pictorial works on a subject raise the library's research one level (10
  Build Points, a new Build tab row). Recorded lectures become lecture
  commentaries, which don't count against a teacher's tractatus and are
  limited by the teacher's score.
- A book can be an epitome: enchanted as an item (material level 2, size
  x4), held where the book is kept. The shape list has the Book shape's
  bonuses.

## 2.38.0 — 2026-10-09

### Book of Hours

- A Casting Tablet's details show each magus of its covenant casting
  from it: Stamina + Technique + Form + Aura before the stress die, and
  what each die gives by the Definitive Edition's table, from one Fatigue
  level down to not casting it, with Warping Points and a Twilight check.
  Reading a tablet needs Artes Liberales 1 and Latin 4.
- Write Casting Tablets, a magus's season: tablets of a spell they have
  mastered, as many as Latin x 20 levels holds. Copy Lab Texts copies
  Casting Tablets too.

## 2.37.0 — 2026-10-09

### Book of Hours

- Library research shows its roll: Intelligence + the Ability + the
  better of the covenant library's research bonus for it and its best
  encyclopedia's, against the storyguide's Ease Factor.
- "Read a commentary, florilegium or glossed book" is no longer offered:
  Read a book adds those bonuses itself. An older plan using it says to
  plan Read a book instead.

## 2.36.0 — 2026-10-08

### Book of Hours

- A new optional rule, Extended book Quality (Edit Saga), uses Covenants'
  extended rules: a book's Quality is built from parts. An author gives
  Communication + 3 instead of + 6, and the book form records a skilled
  scribe, binder and illuminator (+1 each), resonant materials (+1 bought,
  +2 from a story), clarification (+1) and a gloss (+1), all counted in
  its Build Point cost. A book's details warn of what can't go together
  and of an Art book over what it effectively reaches.
- The guides cover reading codices, commentaries, florilegia, folios and
  books still to be set, the library's research bonuses, and the bundled
  ArM5 book package.

## 2.35.0 — 2026-10-08

### Book of Hours

- A tractatus can be a commentary on a summa (the book form's Opus and
  Commentary on): read at +1 Quality, which its Build Point cost leaves
  out, and only after a season studying its summa -- the season plan notes
  it when no such season is on record. Summae studied are now recorded.
- A codex can be a florilegium (tractatus on one topic, each at +1
  Quality, or +2 when edited by an authority) or a folio (reading one of
  its books also gives 1 xp in Order of Hermes Lore).
- A book's physical form: an exemplar (-3 Quality), a flap-bound book
  (-1), juvenilia (-3), or one that changes nothing by a set amount, such
  as an edition de luxe or a damaged book.
- A book's details show what its Quality is read at and why, and a Kind
  line names its opus and form. A book import reads opus and
  physical_form columns.

## 2.34.3 — 2026-10-08

### Book of Hours

- Fixed: on a shorter screen (120x45) a covenant's Library tab had room
  for one book row, or none once a book was chosen. Book rows no longer
  wrap onto a second line (a long one is cut short), the Library Summary
  takes four rows instead of seven, and the details panel gives up rows,
  its text scrolling, so the book list always keeps five.

## 2.34.2 — 2026-10-08

### Fundamenta

- Behind the scenes: the data model is split into one module per kind of
  record (characters, covenants, laboratories, books and so on) instead of
  one very long file. Nothing about saving or loading a saga changes.
- Behind the scenes: importing a covenant, laboratory or character, and
  the book form, are each built from smaller pieces. Both work exactly as
  before.

## 2.34.1 — 2026-10-08

### Fundamenta

- Behind the scenes: three hand-built dialogs (a Familiar's Binding &
  Cords, Improve Income and Spell Mastery) are now ordinary forms like the
  rest. Each Cord's choices show their point cost, Improve Income still
  asks before changing the income, and a spell's Mastery Abilities are
  added, edited and deleted in a small list, like a device's components.
- Behind the scenes: choosing a tree node, working out a supplement
  season (Labor Points, workshops, initiation and the rest), and the
  enchanting and spell-lab seasons are split into small pieces, and the
  sheets' code is split into one file per sheet. Nothing else changes.

## 2.34.0 — 2026-10-08

### Gauntlet

- On a new covenant's Resources step, a can buy one of the saga's own
  books (Unassigned Books, such as an imported book list): the picker
  lists only those a new covenant may buy, with their Build Points, and
  F3 shows the rest marked with why. The covenant gets its own copy; the
  saga's book stays where it is.

## 2.33.0 — 2026-10-08

### Gauntlet

- An Illusory Resources Hook's 250 Build Points can be tracked in play,
  the same way as Hidden Resources: a Diary Story Event linked to one has
  a Build Points found illusory field, counted once the event is
  Resolved and never past the Hook's 250. The Hook's row shows how much
  has been found out ("60/250 BP"), its details list the Story Events
  that revealed it, and the Build tab shows the pool, what's found
  illusory and what's still believed real, apart from its totals.

## 2.32.0 — 2026-10-08

### Gauntlet

- A Hidden Resources Boon's 250 Build Points can be tracked in play. A
  Diary Story Event linked to one has a Build Points unlocked field; once
  the event is Resolved its points count against that Boon, and the form
  refuses more than the Boon has left. A Boon can be unlocked over
  several stories.
- The Boon's row shows how much is unlocked ("120/250 BP"), and its
  details list the Story Events that unlocked it. The Build tab shows the
  covenant's Hidden Resources pool, what's unlocked and what's still
  hidden, apart from its totals. Only the points are recorded: what was
  found (vis, books, items) is added on its own tab as usual.

## 2.31.0 — 2026-10-08

### Book of Hours

- A summa's or tractatus's details show its value -- Excellent, Sound,
  Vain or Discarded, from its Quality against its Level -- with a guide to
  its price: in vis for a book on an Art, an Arcane Ability or a
  supernatural power, about a pound for a mundane book.
- Research Bonuses (More, on a covenant's Library tab) sets how well the
  library serves research on each subject it has a book on, from None to
  +5 (a few books, a respectable collection, a broad and deep one,
  specialized, peerless), with what the library holds on each as a guide.
- A codex can be marked as an encyclopedia (or by a book import's new
  encyclopedia column): it aids research on its own, +1 for each of its
  tractatus on the subject. A book's details give its subject's research
  bonuses, and the Library Summary counts the subjects aided.

## 2.30.1 — 2026-10-08

### Book of Hours

- Fixed: the delete confirmation and the duplicate-book question during an
  import are drawn in a framed box again, like every other dialog, instead
  of as bare text over the dimmed screen.

## 2.30.0 — 2026-10-07

### Florilegium

- The ability catalog gains the supplement abilities the ArM5 books index
  uses: the Divine's Adjuration, Blessing, Holy Music, Kabbalah and
  Merkavah, Mechanica of Heron, Mythic Herbalism and Theology: Pagan. Each
  is offered only while its book is in play.
- A new Hedge Art category holds a hedge tradition's Arts: Elementalist
  Air, Earth, Fire and Water, and Medicinal Divining. Like a Supernatural
  Ability, one is bought at creation through the Virtue that grants it.

## 2.29.0 — 2026-10-07

### Book of Hours

- A book can come in with its Level or Quality still to be set: "var"
  (or "variable") in a book import's level or quality column. The book is
  highlighted until you edit it to give its numbers, can't be studied
  until then, and its cost reads "to be set". A blank cell is still
  refused.
- A summa or tractatus missing its Level or Quality is highlighted the
  same way.
- Fixed: a highlighted book's warning mark no longer wraps onto the next
  line of the book list.

## 2.28.0 — 2026-10-07

### Book of Hours

- Books can be bound together in a codex: one tome holding several
  books, such as a tractatus and two summae on related subjects. Choose
  it in a book's new Codex field (or start a new one). A codex's books
  are listed together in the Library, and the details panel names the
  codex. Each book is still studied on its own, but only one reader can
  use the codex in a season, and moving one of its books moves them all.
- A palimpsest is a codex written over a scraped text: each text in it is
  read, and priced, at -3 Quality.
- Two characters can no longer both read the same book in one season.
- A book import's new codex column binds the rows that share a codex
  name; exporting a covenant or character takes its codices along.

## 2.27.0 — 2026-10-07

### Gauntlet

- The covenant worksheet's Review step says how many grogs and other
  covenfolk the creation baseline gives for free (about one grog and two
  others per magus), to add on the Inhabitants tab once the covenant is
  In Play.

## 2.26.0 — 2026-10-07

### Gauntlet

- Use a base covenant, on the covenant worksheet's Baseline step, starts
  from one of the book's Weak (200 Build Points), Medium (800) or Powerful
  (2000) covenants: it sets the Power Level and Build Points and adds the
  books and vis as placeholders whose subject or Art you choose. Its Lab
  Text and enchanted item levels are an allowance Resources counts
  against what you add. Choosing another replaces the placeholders the
  first one left unfilled.
- Moving a covenant to In Play with Build Points left says so, and turns
  them into Mythic Pounds in its Wealth (10 for each Build Point). They
  are only ever converted once.
- Review advises when a covenant has fewer servants or teamsters than its
  inhabitants need.
- Starting income counts each Secondary Income Boon as another Typical
  source.

## 2.25.0 — 2026-10-07

### Gauntlet

- New Covenant also asks for the covenant's Season and Aura realm (Magic
  unless you say otherwise), and a new covenant starts at the creation
  baseline's aura of 3.
- The covenant's Creation Worksheet has new steps: Baseline, Resources,
  Boons & Hooks and Review.
- Baseline: Power Level and Build Points, the season and aura, a Covenant
  Situation, and the starting income. Set starting income makes one
  Typical source (100 pounds a year) or two Lesser (40 each), or what a
  Poverty Hook or Wealth Boon allows. A new optional rule, Starting income
  by number of magi, adds or takes 15 pounds (6 for a Lesser source) for
  each magus over or under six.
- Choosing a second Covenant Situation warns first, then replaces the
  Boons and Hooks the first one brought; ones you added yourself stay.
- Resources: a tally of Build Points by category, then everything they
  bought, with a to buy a book, vis source, vis stock, enchanted item or
  specialist, and e and d on any row.
- Buy a Specialist picks the Ability from the Ability picker, and the
  Ability decides where they belong: a Craft makes a craftsperson, a
  Martial Ability a member of the turb, anyone else a specialist.
- A Contested, Indiscreet or Dwindling Resource Hook names the vis or
  income source it is about, which marks that source; until then it says
  it needs its source.
- New creation checks: a Faerie aura needs the Faerie Aura Hook, other
  realms are outside the creation rules, and the starting income should
  be one of the book's choices.

## 2.24.0 — 2026-10-07

### Gauntlet

- The covenant's Creation Worksheet shows what was added. Build Points
  lists every book in the Library with its points (one with no level or
  Quality yet shows 0, marked not priced), then vis, enchanted items,
  laboratories and specialists, with what is spent and left; a adds a
  book, e and d edit or delete one.
- Boons and Hooks lists each one with its points and rules: a adds a
  Boon, e edits the chosen one and d removes it.
- A laboratory's Setting Up step lists its Virtues and Flaws with their
  rules: a adds one, d removes one.

## 2.23.0 — 2026-10-07

### Gauntlet

- The Creation Worksheet opens by itself when you make a new covenant,
  laboratory or character, and fills the screen.
- Each step lists what was spent or taken there, with the chosen row's
  details below: a adds, e changes the chosen row and d takes it back,
  like every list on the sheets. The Change one, Take back one, Remove
  one, Drop a package, Spell details and Forget a spell buttons are gone.
- xp rows show the pool xp spent and the xp it gained (half again with an
  Affinity), the score and the Specialty. Taking xp back gives back the
  pool xp and takes off exactly what it gained.
- Spending xp shows, as you type, what it gains, the score that buys and
  the pool xp the next score needs, with what the Ability or Art covers;
  it warns past the creation cap, and an Ability's Specialty can be set
  there too.
- The Virtues and Flaws step shows the full rules of the chosen one, and
  the Virtue picker shows each entry's book text, not just a summary.
- An Affinity with an Ability raises its creation cap by 2, and Mentored
  by Demons lifts the cap.
- While a character is In Creation, Edit Ability and Edit Arts say how
  much xp came from the worksheet, to be taken back there.

## 2.22.1 — 2026-10-07

### Pagina

- The live score while editing XP now shows the total the next score
  needs, like the XP field beside it, rather than the xp still to gain:
  "Latin: Score 2 · Score 3 at 30 xp", with the Ability's name first.
  Edit Arts shows it in Score and Next at columns. The Affinity note
  is gone from these forms, which hold totals.

## 2.22.0 — 2026-10-07

### Pagina

- Editing an Ability's or Art's XP shows, as you type, the score it buys
  and the xp still needed for the next, e.g. "Score 3 (5) · 13 xp to
  next". This replaces the table of scores under the Ability's XP, and
  works when adding an Ability, for a familiar's Abilities and beside
  every Art in Edit Arts. A fixed bonus such as Puissant shows the score
  used in brackets; with an Affinity it also says how much xp gained
  before the Affinity's half again reaches the next score ("9 with
  Affinity").

## 2.21.0 — 2026-10-07

### Pagina

- A familiar can be removed on its own: press `d` on it in the tree or
  on its Familiar Info panel. The confirmation says what goes with it:
  the bond is broken, the magus loses the True Friend Virtue and Loyal
  (Partner) Trait the bond gave them, and any planned seasons of binding
  or empowering it are deleted. The magus's sheet is shown afterwards.

## 2.20.0 — 2026-10-07

### Florilegium

- The Boons and Hooks, Laboratory Virtues and Flaws, and Abilities
  pickers now show the highlighted entry's details under the list, as
  the spell picker does: its rules text, tier and points, what it
  requires or rules out, its effects and the book it comes from.
- Pickers name an entry's books in full ("Ars Magica Definitive
  Edition; Covenants"), core book first.

## 2.19.3 — 2026-10-07

### Fundamenta

- Behind the scenes: the Plan Season form and the Invent Spell screen are
  now built from short named parts instead of two very long functions,
  and a code check now stops new over-long functions from creeping in.
  Nothing you see changes.

## 2.19.2 — 2026-10-07

### Fundamenta

- Behind the scenes: the app's screen tests, which were all in one very
  long file, are now in one file per area, with the helpers they share
  in a file of their own. Nothing you see changes.

## 2.19.1 — 2026-10-07

### Fundamenta

- Behind the scenes: the code that plans and advances the seasons, which
  was all in one very long file, is now organised into one file per part
  (plans, what a season does to a character, the covenant, lab work and
  advancing). Nothing you see changes.

## 2.19.0 — 2026-10-07

### Florilegium

- The spell catalog is rebuilt from the Definitive Edition's spell chapter
  and the Grand Grimoire of Hermetic Spells: 1,313 spells from the
  Definitive Edition and every supplement the Grimoire covers, each with
  its full description, book and page. Where the two disagree, the
  Definitive Edition's version is kept. Spells from a book not in play
  stay hidden in the pickers until F3 shows them. Known spells whose old
  catalog entry is gone show as "Unknown spell".
- The catalog pickers (spells, Virtues and Flaws, Abilities, Boons and
  Hooks, laboratory Virtues and Flaws, Shape and Material bonuses) open
  and search far faster: with every book in play the spell picker opens
  in about a quarter of a second instead of four and a half.
- Every spell picker now shows the highlighted spell's details under the
  list, description included, so you can compare spells before choosing.

## 2.18.3 — 2026-10-07

### Fundamenta

- Behind the scenes: the app's forms, which were all in one very long
  file, are now organised into one file per area (characters, covenants,
  laboratories, books, spells, seasons, enchanted devices and so on).
  Nothing you see changes.

## 2.18.2 — 2026-10-06

### Computus

- Great (Characteristic) now raises the Characteristic it names by 1, and
  can only be taken when that Characteristic is at +3 (or +4, for the
  second copy, which takes it to +5). The Virtue picker offers only the
  Characteristics that qualify. Removing it takes the point off again.
  Poor (Characteristic) works the same way from -3.

## 2.18.1 — 2026-10-06

### Fundamenta

- Tidier code notes: the program's comments now state each rule plainly,
  without internal ticket numbers, and the rules note on covenant
  finances no longer shows one either. The README now describes what
  the app does today: the rules, seasons, creation and hosting a saga.

## 2.18.0 — 2026-10-06

### Sodales

- Players can also reach a hosted saga over SSH: start hosting with
  `--ssh-port 2222` and they connect with `ssh -p 2222 player@ADDRESS`
  from Windows Terminal, macOS or Linux, to the same saga list and
  sign-in as in a browser. No accounts on your computer are involved.
  Export isn't offered over SSH, since the file could only land on the
  host. Help's hosting guide says how.
- Sodales (2.12.0 to 2.18.0) is the troupe release: the storyguide hosts
  the saga and players sign in from their own computers.

### Scriptorum

- Every form now opens with its first field ready to type into. Before,
  the first letters typed went nowhere until you pressed Tab or clicked
  a field.

## 2.17.1 — 2026-10-06

### Glossa

- Help gains "How to host a saga for your troupe": what to set up, how
  to start and stop hosting, Tailscale and ZeroTier recipes, and what
  players see. A character's Biographical Detail now shows who it is
  Played by when the saga has players.

## 2.17.0 — 2026-10-06

### Sodales

- When several people have a hosted saga open, each one sees the others'
  changes within a couple of seconds: the sheet on show updates where it
  is, with a note such as "Ana changed Corvinus; reloaded". If two people
  open the same character, both are told. A saga with no players works
  exactly as before.

## 2.16.0 — 2026-10-06

### Sodales

- Players signed in to a hosted saga now change only what is theirs: the
  characters they play, with those characters' familiars, laboratories
  and books. Choose who plays a character with **Played by** in its
  Biographical Detail, and tick **May change covenants** on a player to
  let them change the covenants too. Making new records, the season and
  date, importing, moving vis and sharing spells stay with the storyguide.
  Elsewhere a player can look and Export, and in a browser an export
  downloads to their own computer.

## 2.15.0 — 2026-10-06

### Sodales

- When the saga is hosted and several people have it open, saving no
  longer wipes out what the others saved meanwhile: each save keeps
  everyone else's changes and writes only its own, down to the single
  field. If two people change the same thing, the later save wins.

## 2.14.0 — 2026-10-06

### Sodales

- Players who open a hosted saga in a browser now sign in first, with
  their name and a passcode. You add them on the saga's new **Players**
  node (only the storyguide sees it), each as a Player or a Storyguide.
  Passcodes are kept only scrambled. In a browser the saga list no longer
  offers New or Delete Saga, and the header shows who is signed in.
  For now everyone signed in can still change everything.

## 2.13.0 — 2026-10-06

### Glossa

- Help has a What's New page, under REFERENCE after About this App: every
  version's changes, newest first. It shows its start at once and fills
  in the rest as you read.
- The big releases now have names, after the books and crafts of a
  medieval scriptorium and a Hermetic covenant (Incipit, Florilegium,
  Codex, Computus, Book of Hours, Gauntlet and more): each named
  version's heading carries its name, and a Release names table near the
  top of What's New says what each one brought.

## 2.12.1 — 2026-10-06

### Computus

- Fixes an experiment's Extraordinary Result of 11 (a modified effect):
  one die is now rolled for the whole Modified Effect table, as the book
  says, instead of a new die for each row checked, which skewed the odds
  of each kind of change.

## 2.12.0 — 2026-10-06

### Sodales

- First step towards players and the storyguide sharing a saga: the app
  can now be opened in a web browser from another computer, with
  `uv run python tools/serve.py --host <address>`. Each browser tab gets
  its own copy of the app. This is an early test: there is no sign-in
  yet, so only use it on a private network (your home network,
  Tailscale or ZeroTier), and two people editing at once can still
  overwrite each other's changes.

## 2.11.3 — 2026-10-05

### Gauntlet

- Fixes a covenant's starting laboratories taking 50 Build Points off for
  every magus whose laboratory wasn't entered (Dammerstein's Build tab
  showed -200 for Laboratories). Every magus has a free standard
  laboratory whether or not it is entered; only the magi you say go
  without one refund 50, set on the Power Level step as **Magi without a
  laboratory**. To recount a covenant already in play, move it back to
  In Creation and then to In Play again.

## 2.11.2 — 2026-10-05

### Fundamenta

Behind the scenes: the rules for each kind of seasonal activity are now
grouped into one place per family, the order in which a season's end is
played out is tested on its own, and more of the season rules are covered
by tests. Nothing changes in what the app shows or does.

## 2.11.1 — 2026-10-05

### Fundamenta

- Fixes 2.11.0 failing to start when Windows' Controlled folder access
  (ransomware protection) blocks writing to Documents. Your data now lives
  in **Ars Magica Manager** at the top of your OneDrive folder (or the app
  data folder without OneDrive). If the app can't write there, it keeps
  using wherever your saves already are and says why, instead of stopping.
- Behind the scenes: the covenant sheet now updates its tabs the same way
  the other sheets do, and the automatic GitHub checks run only on request.

## 2.11.0 — 2026-10-05

### Fundamenta

Your data now has a home of its own: sagas, their backups, exports and the
app's settings are kept in **Ars Magica Manager** in your Documents folder
(found wherever Windows keeps it, OneDrive included), where they are easy to
find and back up. The first time this version starts it moves your existing
saves there from the app's own folder, never overwriting anything, and says
what it moved. Another folder can be chosen (see the README). The project
also gained its package details and automatic checks on GitHub for every
change pushed.

## 2.10.2 — 2026-10-05

### Computus

Rules corrections.

- Lab Texts and Casting Tablets are bought as a pool, as the book says:
  the levels of all a covenant's Lab Texts are added up and cost 1 Build
  Point per 5 levels (Casting Tablets 2), and the Build tab and a text's
  details show the levels bought but not yet used.
- The season plan offers a supplement's activities only while that book is
  in play (a plan already made keeps its activity).
- The minimum number of servants follows the book: 2 for every 10 points
  of inhabitants or part of 10.
- A Dwindling Resource loses a tenth of its original value each year and is
  gone after ten years.
- Where a rule doesn't say how to round, the app rounds down (recorded
  lectures now do).

## 2.10.1 — 2026-10-05

### Fundamenta

Safer saving. A saga, the settings and an export are now written in full
before they replace the old file, so a crash or a full disk mid-save can no
longer leave a half-written saga. The app now keeps the last five backups
of a saga (taken before each season with plans is applied) instead of only
one. A damaged settings file no longer stops the app starting, and a saga
saved by an older version with a since-removed field in any record now
opens instead of failing.

## 2.10.0 — 2026-10-05

### Glossa

How-to guides in Help: eight step-by-step walk-throughs, listed under
HOW-TO GUIDES when you press ?: planning and running a season, managing
the covenant, how advancement works, lab planning, getting started,
creating characters, covenants and laboratories, familiars, and
importing and exporting. The help pages they cover link to them.

Two out-of-date hints are fixed: the Advance Time dialog now says Set
Date is in More on the saga, and the Export dialog says to import with
More's Import.

## 2.9.0 — 2026-10-05

### Scriptorum

Easier to read, with a clearer order of importance on every screen.

- Text fields have a background of their own, a shade deeper than the
  page, so it's clear where to type; the field you're typing in lights
  up. Number fields are short, so long forms no longer read as one block.
- Names and dialog titles are headings, every section title is bold, and
  the tab you're on stands out. Labels are quieter than their values,
  values that come from the saga are in italics, and each details panel
  has an accent edge.
- Warnings have their own colour instead of the accent's gold, placeholder
  text in fields is readable, and every text colour now meets the
  standard readability contrast in both Scriptorum themes. A focused
  character name no longer disappears into its highlight.
- Abilities line up in Score and XP columns.
- Problems start with ✘ and things still to do with ☞ (the pointing hand
  scribes drew in margins), so they stand out by shape as well as colour.

## 2.8.0 — 2026-10-04

### Glossa

Help: press ? anywhere (F1 while typing in a dialog) for help on the part of
the screen you're in: the section, its tab and the sheet, with the keys that
work there. Every sheet, tab and section has a page saying what it's for and
what you type versus what the app works out, and the processes (planning and
advancing a season, inventing a spell, the Creation Worksheet, importing) have
their own. Topics can be filtered with /. About this App now lives in Help.

## 2.7.1 — 2026-10-04

### Pagina

A magus's free House Virtue no longer counts toward Virtue points.

- On the character sheet, the Virtue the House gives free (Hermetic
  Houses Summary, Definitive Edition Chapter Three) is left out of the
  Virtues points and marked Free in its row, so a balanced magus no
  longer shows one point too many in the error colour. For Ex
  Miscellanea, its two free Virtues and its compulsory Hermetic Flaw are
  left out of the points.
- The sheet and the Creation Worksheet now agree on which Virtue is the
  free one.
- The Virtues & Flaws lists update straight away after the House or the
  character type is changed.

## 2.7.0 — 2026-10-03

### Scriptorum

The details panel at the bottom of a sheet's tab fits what it shows.

- It is as tall as its text, from 3 rows up to 12; longer text still
  scrolls inside it. With nothing chosen it shrinks to 3 rows, and the
  list above it gets the rows it gives back.
- Three laboratory hints are shorter so they fit on one line: Attributes,
  Inventory and Planning.

## 2.6.0 — 2026-10-03

### Gauntlet

Character templates: start a new character from one of the book's
ready-to-play characters.

- New Character has a Template choice under Type. It starts at None and
  offers only that type's templates from the Definitive Edition: six grogs,
  five companions and a magus for each of the twelve Houses (the book has
  none for Mythic Companions). The form describes the chosen template as
  you pick it.
- A template fills in the whole sheet: Characteristics, age, Virtues and
  Flaws, Abilities with their specialties, Arts, spells, weapons, armor and
  gear, Personality Traits, Reputations and the House. The character
  starts In Play, and its Biography notes the template and the book's
  advice on customizing it.
- It asks for the area and native language the template leaves to you;
  cancelling there creates no character.
- Two spells the templates know but the spell list lacks (Piercing the
  Magical Veil, Unravelling the Fabric of Imaginem) are added to the
  saga's own spells the first time they are needed.

## 2.5.0 — 2026-10-01

### Scriptorum

The keyboard rework: one key per verb, everywhere.

- `a` adds, `e` edits and `d` deletes whatever has focus: the highlighted
  row, the section, or the record itself (on its tree node or top panel).
  Delete always asks first; the `Delete` key works too. Nothing asks
  "which one?" any more: a focused list always has a row chosen.
- `m` (More) holds the rare actions for where you are: Move Vis, Share
  Spell, Perform Ritual, Improve Income, Instill an Effect, Use a Charge,
  Restore, Export, Import, Set Date, In Creation / In Play and the Creation
  Worksheet. With one action it runs at once and the footer names it; with
  several it opens a menu, a letter each.
- `n` (New) makes a Covenant, Character, Laboratory or Familiar. `/`
  filters: the Lab Texts filter, or the search box on Spells.
- `Tab` and `Shift+Tab` stop once per section instead of on every button
  and title. `1` to `9` open the numbered tabs. `Esc` steps out: sheet,
  then tree, then the saga picker. `c` collapses or expands the focused
  section; Enter on a title no longer does.
- Mouse: a click on a section that isn't focused only focuses it. A click
  on the focused section's title collapses or expands it. A click on a
  sheet button leaves focus on its section.
- The footer shows the focused section's keys on the left and the fixed
  ones on the right, and the row above it says where you are.
- After a delete the next row is chosen (a second `d` still asks).
- Gone: `A`, `v`, `V`, `Ctrl+D`, `r`, `i`, `u`, `s`, `I`, `x`, `T`, `F`,
  and `c` / `l` / `f` as create keys.
- Fixed: editing an existing Vis Source crashed.

## 2.4.0 — 2026-10-01

### Gauntlet

Lab Texts, House Rules, and moving records between sagas.

- A laboratory's Inventory tab has a Lab Texts list of its own, apart from
  its other Books: each text's kind (Spell, Enchantment, Longevity Ritual
  or Other), Arts, level, author and Sigil, whether the laboratory's owner
  can read it, and what a copy costs a scribe. `F` filters it by kind,
  Art, level and readable only.

### Book of Hours

- Instilling an effect in a device and performing a Longevity Ritual each
  leave a raw Lab Text in the laboratory. Taming and Discovery texts
  record their Arts, so another magus can decode them.
- Enchanting can be planned "From Lab Text": one season if the Lab Total is
  at least the level (a lesser enchantment no longer needs twice it, and a
  charged item gets a charge per 5 of the whole Lab Total). `u` on the Lab
  Texts list performs a Longevity Ritual again from its text: no season,
  only the vis, including any extra vis it was first made with.
- A magus's Hermetic Background lists whose Lab Texts they can read, with
  a "Lab Texts Read" button to set it. Renaming an author no longer loses
  what was decoded. The Invent and Copy pickers show texts that still need
  decoding instead of hiding them.

### Florilegium

- House Rules: a new node under the saga keeps the saga's own Virtues,
  Flaws, Boons and Hooks (name, type, tier, category, description). Every
  picker offers them alongside the catalog's. They are text only: no
  effects are applied.

### Fundamenta

- `x` on a covenant, laboratory or character exports it to a file with
  what travels with it (a character's familiar, devices, books and Diary;
  a laboratory's books; optionally a covenant's laboratories and
  characters). `I` on a saga imports one: Characters, Covenants and
  Laboratories now work in the Import list. A preview shows what is added
  and which links are kept or dropped before anything changes.

## 2.3.0 — 2026-10-01

### Book of Hours

Moving raw vis, paying from the covenant's vis, and live Characteristic
points.

- Raw vis can be moved: `m` (Move Vis) on a magus's Raw Vis, a laboratory's
  Raw Vis or a covenant's Raw Vis Stores asks how many pawns and who gets
  them: any other covenant, laboratory or magus in the saga. A covenant
  takes it into its store of that Art (a new one if it has none), and both
  sides' Diaries record the move.
- Season work can pay from the covenant's vis: "Vis from" on vis study and
  on every lab activity has a third choice, the covenant's vis stores.
  Spending takes from the stores of that Art in list order, vis extracted
  that way goes into the covenant's store, and the covenant's Diary
  records each change.

### Pagina

- A covenant's Raw Vis Store says where it is kept: the covenant, one of
  its laboratories or one of its characters. Location text in older saves
  that names a laboratory or character becomes that link; anything else is
  kept at the covenant, with the text left in Location as a note on where
  exactly.

### Gauntlet

- While a character is In Creation, the Edit Characteristics form shows the
  points spent and left, and each score's cost, as each number is typed:
  red when over the budget, green when it is spent exactly.

## 2.2.0 — 2026-10-01

### Gauntlet

Covenant Situations, Poverty warnings, and sharing an invented spell.

- A covenant's Creation Worksheet can add a Covenant Situation: one of the
  books' ready-made sets of Boons and Hooks (the core book's six, and
  Covenants' eighteen when that book is in play), on top of what the
  covenant already has. Where Covenants' own lists disagree with its
  catalog, the preset says so before it is added.
- Boons and Hooks that don't go together are warned about above the Boons
  and Hooks lists and on the worksheet: the Minor Poverty Hook with Wealth
  or Secondary Income, and income that Poverty doesn't allow (one Lesser
  source for Minor Poverty, none for Major). Nothing is blocked.
- On the worksheet, Boons may cost less than the Hooks give (advice); only
  costing more breaks the rule.

### Pagina

- A magus can make an invented spell available to the whole saga: `s`
  (Share Spell) on Known Spells moves it to the saga's Spells, after
  asking. The magus still knows it and its Lab Texts still link to it.

## 2.1.0 — 2026-10-01

### Gauntlet

Build Points have one home: a Build tab on the covenant sheet.

- The covenant sheet has a Build tab: a row for each kind of resource
  (summae, tractatus, Lab Texts, Casting Tablets, vis sources and stocks,
  enchanted items, laboratories, specialists, money) with what was spent
  when the covenant started (Initial) and what it is worth now (Current),
  a total, and a list of everything counted. Initial is recorded when the
  covenant moves to In Play; a covenant already in play shows "-" there.
- Books no longer show their Build Point cost once the covenant is in
  play: the cost and the covenant-creation limit warnings appear only
  while the covenant is In Creation, and the Library summary has no Total
  Cost.
- A laboratory's Build Points are worked out (Size x 20, plus 10 for each
  Minor Virtue and 20 for each Major one) instead of typed.
- While a covenant is In Creation its top panel shows the Build Points
  spent against the storyguide's figure.

## 2.0.0 — 2026-10-01

### Gauntlet

Phase 4: creating covenants, laboratories and characters by the book.

- Every covenant, laboratory and character is now either In Creation or In
  Play. New ones start In Creation; everything you already had is In Play.
  A button beside Edit on each sheet shows the mode and switches it (it
  asks first), and records still being created are marked in the tree.
- While a record is In Creation its sheet offers a Creation Worksheet: the
  book's steps down the left, each marked as passing, breaking a rule, or
  carrying advice, with the chosen step's budget, checks and buttons on
  the right. The worksheet edits the real record, and "Move to In Play" on
  the last step reviews what is still open.
- Characters: concept (type, House, age), Virtue and Flaw limits by
  character type, the 7 Characteristic points, Early Childhood (with the
  sample childhoods), Later Life xp (only Abilities the character may
  learn, Virtue xp, the Ability cap by age), Grogs training packages, a
  magus's apprenticeship (240 xp, 120 spell levels, each spell capped by
  the magus's Lab Total) and years past Gauntlet, pre-play aging rolls,
  and Personality Traits, Reputations and Confidence.
- Each House gives its free Virtue: a magus's Virtues balance exactly, with
  the House's Virtue free, and the worksheet offers to add it.
- Covenants: pick a Power Level and the Build Points the storyguide gives;
  the library, vis, enchanted items, starting laboratories and bought
  specialists are totalled against them, and Boons must balance Hooks.
- Laboratories: a starting lab's Build Points go to its covenant, its
  builder needs Magic Theory 3, and its Virtues must fit.
- Rules the book says a record must follow are warnings; its "should"s are
  advice. A new saga option, "Enforce creation rules strictly", stops a
  record with a broken rule moving to In Play.

### Florilegium

- The Grogs book is now in the list of sourcebooks.

## 1.9.2 — 2026-09-30

### Pagina

A fix to the covenant's Economics tab.

- Deleting the chosen source of income no longer leaves the next source
  chosen in its place, so pressing Delete again can't remove a second
  source by mistake. Like every other list, nothing is chosen after a
  delete; editing something elsewhere on the tab still keeps your choice.

## 1.9.1 — 2026-09-30

### Fundamenta

The performance plan is saved with the project. Nothing in the app changes.

- The plan records where the app spends its time (the screen, not the
  save file), why a database isn't needed at this size, and the fixes
  planned from it.

## 1.9.0 — 2026-09-30

### Pagina

Polish across the sheets.

- Magical Arts on the Hermetic Magic tab collapses like the other sections.
- A score raised or lowered by a Virtue or Flaw shows both numbers in the
  Abilities and Arts lists: "Magic Theory 5 (7)".
- A Virtue or Flaw that names a Characteristic, Ability, Art, Technique or
  Form is chosen from a list instead of typed, leaving out the ones already
  taken as often as the book allows.
- The laboratory's Lab Totals tab is easier to read: the grid, the Base Lab
  Total and what each activity adds are now separate sections, one term per
  line, with bonuses in green and penalties in red.

### Computus

- Botch dice count the Virtues and Flaws that change them for spellcasting
  and experimenting: Cautious Sorcerer, Careless Sorcerer, Weird Magic,
  Afflicted Tongue, Deaf and Palsied Hands.

### Fundamenta

- A test that failed now and then under load is steady.

## 1.8.0 — 2026-09-30

### Book of Hours

The rest of the seasonal activities: almost everything a character can do
with a season now plays out when you advance it.

- **Laboratory work:** opening items, instilling effects, lesser and
  charged enchantments, attuning talismans, investigating items, binding
  and empowering familiars, decoding Lab Texts, taming magical beasts,
  assisting in a lab, and setting up, refining, taking over and moving a
  laboratory.
- **Books:** writing summae and tractatus, copying and translating books,
  and rewriting, copying and teaching the abbreviations of Lab Texts.
- **Aging and Warping:** yearly aging rolls with Longevity Rituals,
  Decrepitude and crises; Warping from magic and experiments, with
  Twilight when a score rises.
- **Experimentation and original research:** experimenting on any lab work
  that allows it, with the Extraordinary Results chart played for you
  (including Cautious Sorcerer and the two-dice Flaws). A Research Goals
  list on the Hermetic Magic tab tracks Breakthroughs; the season advance
  asks before moving a roll onto a Discovery, stabilizing repeats the
  experiment, and a reached goal grants its Ability or Virtue. Side effects
  stay with what was made, and an invented spell passes them on to anyone
  who learns it.
- **Apprentices:** searching for one, opening their Arts, teaching a
  Hermetic Virtue.
- **Covenant and grogs:** covenant seasons, contested resources (lost for
  the year if not settled, noted in the covenant Diary), and each grog's
  yearly update.
- **Other activities:** crafts and livelihoods, scholars, physicians and
  artists, religious seasons, Mysteries and House activities, animals,
  travel and more study sources.

## 1.7.2 — 2026-09-30

### Fundamenta

A leaner test suite, finished. Nothing in the app changes.

- Every form's checks (it fits the screen, starts with the current values,
  Cancel saves nothing, bad entries are refused, Save stores the change and
  the sheet shows it) now run in one go per form, and 36 more forms are
  covered this way.
- More of the sheet lists are checked the same way, including deleting the
  chosen entry; the older one-off tests they replace are gone.
- The data catalogs, and saving and loading a saga, are each checked by a
  few broad tests instead of many narrow ones.
- The full test run is about 3 minutes shorter (19 to 16 minutes).

## 1.7.1 — 2026-09-30

### Fundamenta

A leaner test suite, first part. Nothing in the app changes.

- Removed UI tests that only repeated what the shared form, list, sheet and
  key checks already cover, and ran the shared trait-list checks on fewer
  of the lists that share one handler.
- A few rules that were only checked through the screens (the Boons & Hooks
  titles and details panel, which Abilities the picker offers, the Known
  Spells rows) are now plain functions with fast tests of their own.

## 1.7.0 — 2026-09-30

### Book of Hours

Lab work, planned from the laboratory.

- The laboratory's Planning tab lists the owner's scheduled activities and
  the seasons each spans, with the chosen one's Lab Total line by line.
  e plans or changes lab work, a starts a new spell, A clears a plan (and
  every season it spans).
- Inventing a spell has its own screen: start from any spell or a blank
  one and change anything -- name, effect, Arts, requisites, base level,
  Range, Duration, Target, Ritual. The level is worked out as you edit;
  Virtues and Mysteries that grant extra Ranges, Durations or Targets add
  them to the lists, and "Other..." takes any with its magnitudes. Lab
  options: a similar spell, Magical Focus, Magic Theory Specialty, days
  away and any other modifier. It shows when the spell will be invented,
  and scheduling fills every season needed. Reset clears the form.
- Inventing from a Lab Text, too. A finished spell is known, a Lab Text is
  written for the lab, and the lab's Diary records it; every lab season
  gives 2 xp Exposure in Magic Theory.
- More lab work: extract Vim vis (Magic aura only), fix an Arcane
  Connection (1 pawn of Vim) and Longevity Rituals, your own or someone
  else's. The ritual's aging modifier is kept on its subject, whose season
  is planned with the magus's.
- Arcane Connections are kept on the laboratory's Inventory tab: what each
  connects to, and whether it is fixed or how long it lasts.
- The lab work screen opens with no activity chosen until you pick one.

## 1.6.0 — 2026-09-29

### Book of Hours

Study seasons.

- New activities to plan: Read a book, Be taught, Teach, Be trained and
  (magi) Study from vis. A summa gives its Quality up to its Level; a
  tractatus gives its Quality once to each reader; a teacher needs to plan
  Teach for the same season; vis study rolls its die when the season is
  played out (or use the roll you made at the table) and spends the vis.
- Who can read a book: everyone in the covenant can read its library's
  books; a book a character keeps (or keeps in their laboratory) is theirs
  alone. A book's details list only those who may read it.

## 1.5.1 — 2026-09-29

### Fundamenta

- Behind the scenes: the code now passes its type check with no errors,
  and that is the standard from here on. Nothing changes in the app.

## 1.5.0 — 2026-09-29

### Book of Hours

- After a season with plans is played out (t), a summary shows what each
  person did and what it gave, by covenant, and who had nothing planned.
- A new Seasons entry in the tree lists past seasons, newest first; choose
  one to read its record again.
- Edit Saga has "Keep season records" (on by default). Off, the summary
  still shows after each season, but it isn't saved; the characters'
  Diaries keep their entries either way.

## 1.4.0 — 2026-09-29

### Book of Hours

- Each covenant has a new Seasons tab, after Inhabitants: its magi,
  companions and grogs, each with what they have planned for the season
  (or "nothing planned"), and a count of who has planned in each list.
  Choose someone to see their plan and what it will give; e plans their
  season and A clears it.

## 1.3.0 — 2026-09-29

### Book of Hours

Seasons can be planned and played out (the start of Phase 3).

- Each character sheet has a new Planning tab, just before the Diary. Plan
  the season there: Work / Exposure, Practice (including a spell's
  Mastery), Adventure, or Other for anything else. While you fill it in,
  the plan shows what the season will give and the rule behind it.
- Advancing the season (t) warns about magi and companions with nothing
  planned, works out every plan from where things stood before the season
  (one character's results can't change another's that season), backs the
  saga up to data/sagas/backups, then adds the experience and writes each
  character's Diary.
- Characters have a Diary, like laboratories: an entry for every season
  played out, and entries you add yourself.
- A magus's Lab Totals moved from the character sheet to a new Lab Totals
  tab on their laboratory's sheet. The laboratory's Planning tab shows
  what its owner has planned for the season.

## 1.2.2 — 2026-09-29

### Fundamenta

The app is quicker to use.

- Switching tabs, moving between sections and arrowing through lists take
  about half the time or less: the key hints at the bottom used to be
  rebuilt several times for every keypress, and now only change when the
  keys do.
- Sheets open two to three times faster (a covenant in about a third of
  the time): a sheet now builds only the tab you see, and builds each other
  tab the first time you open it.
- The rulebook catalogs (Virtues and Flaws, Abilities, Houses and so on)
  are read once when the app starts instead of being checked on disk every
  time a total is worked out; Lab Totals come out over ten times faster. A
  rebuilt catalog is picked up the next time the app starts.

## 1.2.1 — 2026-09-29

### Fundamenta

Behind the scenes: a way to measure how fast the app is.

- A timing script (`tools/perf_probe.py`) that works on a copy of a saga
  and times loading, saving, the reference catalogs, and opening every
  sheet, switching every tab and redrawing after an edit. It can also try
  a saga made several times bigger, and profile where the time goes.
- What it found: saving and loading take under a millisecond (under 40 ms
  even for a saga 100 times bigger), so the saga file isn't what makes the
  app feel slow. The time goes on the screen: the key hints at the bottom
  are rebuilt several times for every keypress, and a sheet builds all of
  its tabs when it opens. Fixing those is planned next.

## 1.2.0 — 2026-09-29

### Computus

The Rules Engine (Phase 2) works out the book's totals from what's on the
sheets. Every figure shows where it comes from.

- Laboratories: the Planning tab (and the magus's Laboratory tab) shows the
  owner's Lab Total for every Technique and Form, with what each activity
  adds: inventing, enchanting, working from a Lab Text, binding a familiar,
  a Longevity Ritual's aging modifier and the vis a season's extraction
  gives. Laboratory Virtues and Flaws now grant their Specializations
  themselves; when the book lets you choose which, you're asked as the
  Virtue is added.
- Casting: the Hermetic Magic tab shows Casting Scores for every Technique
  and Form in your covenant's aura, Magic Resistance per Form, the
  Penetration bonus and certamen figures. A known spell's details give its
  Casting Score and the die it needs, with Fatigue and botch dice.
- Covenants have an Aura Realm; a Divine, Faerie or Infernal aura changes
  Hermetic casting and lab work as the book says.
- Characters: Soak (the old typed Soak becomes an adjustment on top),
  Encumbrance, the Wound and Fatigue penalties, the Damage Table for the
  character's Size, and a weapon's Initiative, Attack, Defence and Damage.
  Puissant shows as a bonus on the score (5+2). True Faith shows its Magic
  Resistance.
- Spells show their design ("Base 5, +2 Voice, +2 Sun, +2 Group = 35"), and
  the spell form fills in Level from its base and Range, Duration and
  Target.
- Books show what a season's reading gives each magus and companion of the
  covenant.
- Optional rules on Edit Saga, all off until you turn them on: simple dice
  only, Dominion Magic Resistance, harsher Infernal vis.
- Many Virtues and Flaws now change the totals they affect (Affinity,
  Puissant, Book Learner, Inventive Genius, Tough, Large, Deficient Arts and
  more).

## 1.1.0 — 2026-09-29

### Computus

The first piece of Phase 2, the Rules Engine.

- Art and Ability scores now come from experience: you enter each one's
  total XP and the score follows, from the Definitive Edition's
  Advancement Table (an Ability's score 5 costs 75 xp, an Art's 15). The
  XP is always the running total and never resets when a score is reached.
- An Ability reads like "Magic Theory 5 75/105" (score 5, 75 xp, score 6
  at 105), and its details show the score and XP. The Arts grid has a
  Score column; Edit Arts takes each Art's XP and shows its score beside
  it as you type.
- Older saves, which kept a typed score beside the XP, are converted when
  loaded: XP that already buys the score is kept; a smaller figure is read
  as XP toward the next score and added on; a pair that fits neither keeps
  the typed score.

## 1.0.0 — 2026-09-29

### Pagina

Phase 1, the core tracker, is complete.

- Enchanted devices and talismans: a record for each enchanted item in the
  saga -- Invested Devices (a magus's Talisman is one), Lesser
  Enchantments and Charged Items -- shown in a new Enchanted Devices
  section on its holder's sheet: the laboratory's and character's
  Inventory tab, or the covenant's Possessions tab. Each device lists its
  effects under it; a magus's talisman is listed first and named on the
  Hermetic Magic tab.
- The app works out the item side of the Definitive Edition's enchantment
  rules: capacity from Material and Size (or a talisman's from its magus's
  Arts), each effect's modified level with its breakdown, its vis, pawns
  used, Effect Expiry, and a Charged Item's charges from its Lab Total.
  Any figure can be typed over. Warnings flag what doesn't add up (effects
  using more pawns than were opened, a second talisman, two attunements in
  one season, too many charges...) without stopping you.
- Shape & Material bonuses and talisman attunements can be picked from the
  Definitive Edition's table (all 241 shapes and materials) or typed in.
- Keys in an Enchanted Devices section: a adds a device, i instils an
  effect in the chosen device, e edits, A removes, u uses a charge of the
  chosen Charged Item. i and u only show in the footer where they can act.
- Deleting a character or laboratory passes the devices it holds to its
  covenant (or deletes them, with no covenant); deleting a covenant
  deletes the devices it holds. The confirmation says which.
- T (Set Date) still works everywhere but is no longer listed in the
  footer, to keep it on one line.

## 0.12.0 — 2026-09-28

### Pagina

- Covenants, characters and laboratories can be deleted: select one in the
  tree and press Ctrl+D. The confirmation says what else happens. Books,
  and a covenant's characters and laboratories, become unassigned rather
  than deleted; a laboratory loses its owner; a magus's Familiar goes with
  them; a magus's invented spells that anyone else still uses move to the
  saga's own spells.
- The covenant Diary tab is built: a dated record of what happens to the
  covenant, in 15 categories (Improvements, Purchases & Sales, Vis,
  Library, Story Events and more), with optional pounds, vis and Loyalty
  points. Its Loyalty points add into the Loyalty block's Actions and
  Events. A Story Event can be Open or Resolved and linked to one of the
  covenant's Boons or Hooks, counting the stories played against a Hook.
- True Faith: the character sheet shows a True Faith Score and Faith
  Points for a character with the True Faith Virtue (or any points), and
  the Edit form warns if a Score doesn't fit the rules.
- New Covenant, New Character, New Laboratory and Bind Familiar are offered
  only on the saga and next to their own kind of record, so a sheet's key
  bar shows what belongs there.

### Florilegium

- Choose which sourcebooks are in play for each saga, from Edit Saga. The
  core book is always in play and every book is by default. Catalog pickers
  hide entries from books not in play; F3 shows them anyway.
- The laboratory Virtue/Flaw catalog now has all 128 entries from
  Covenants (it had 53).
- Corrected two House descriptions (Bonisagus, Tytalus) and the chapter
  the laboratory Virtues and Flaws are cited from.

## 0.11.1 — 2026-09-28

### Scriptorum

- Add and edit dialogs are now checked to fit a 120x45 terminal (the
  smallest size the app is checked at) rather than 80x24, which is no
  longer a target. Nothing you see in the app changes.

## 0.11.0 — 2026-09-28

### Florilegium

- Adding a Virtue or Flaw now opens on the side you added it from: the
  Virtues section lists Virtues, the Flaws section lists Flaws. F2 switches
  to the other side or to both.
- The picker has Type and Tier filters beside the search box, and the
  search also matches each entry's one-line summary (names that match come
  first). The chosen entry's summary and source book show under the list.
- The picker hides what the character can't take: Hermetic Virtues and
  Flaws without The Gift (a magus counts as having it); for grogs, Major
  entries, Hermetic ones and The Gift; and entries meant for faeries,
  magic beings, corrupted beasts or animals. F3 (or "Show ineligible")
  lists them anyway, each marked with the reason, and they can still be
  taken if the troupe allows it.
- New character type: Mythic Companion. Only Mythic Companions are offered
  the Mythic Companion Virtues (Blood of Heroes, Nephilim, Spirit Votary,
  Zahid...); otherwise they count as companions, including on the
  covenant's Inhabitants tab. A companion's Edit form can switch it between
  Companion and Mythic Companion.
- A familiar's picker offers the animal and magic-being Qualities and
  Inferiorities as well as the ordinary Virtues and Flaws.

## 0.10.0 — 2026-09-28

### Florilegium

- The character Virtues & Flaws catalog has been checked entry by entry
  against the Definitive Edition and the open supplements: missing entries
  added, wrong ones fixed, bogus ones removed (1,100 entries, up from 625).
  Each entry names its source book. Where the book offers a Virtue or Flaw
  as "Major or Minor", both versions are in the list; the non-human
  Qualities and Inferiorities are there too, marked with who they're for.
- Virtues and Flaws the book lets a character take more than once (Affinity
  with Art, Puissant Ability, Great Characteristic...) are offered again
  after the first, up to the book's limit, and refused past it, or when the
  same choice (the same Art, the same Ability) is taken too often. The
  details panel says "May be taken more than once" or "up to N times".
  Familiars follow the same rule.
- A Virtue or Flaw whose choice isn't part of its name shows it in brackets:
  "Deficient Technique (Creo)".
- Weapons and armor can be chosen from the book's tables (melee weapons and
  shields, missile weapons, armor, and a familiar's natural weapons).
  Choosing one fills in its Init, Attack, Defense and Damage (or armor's
  Protection), its Load, its Quality from the book's cost, and its name if
  you haven't typed one. Everything stays editable, and the form shows the
  book's description as you choose.
- Weapons now record Load, and armor records Protection and Load, shown as
  list columns. Combat figures show signed as the book prints them (+2,
  +0), and a figure the book gives as n/a (a Dodge's Attack) can be left
  blank. A full suit of a material that only comes as partial armor is
  refused.
- A weapon's or armor's details name the book entry it came from, with its
  Ability, minimum Strength and range.
- A character's Personal Gear shows column titles on its Weapons, Armor and
  Other Items rows, and a familiar's Natural Weapons list has them too.

## 0.9.0 — 2026-09-28

### Scriptorum

- Every details panel now works the same way on every sheet and list: one
  per tab, at the bottom of the tab below the part that scrolls, always 12
  rows tall. Longer text scrolls inside the panel, and it starts at the top
  whenever you choose another row. The character's Inventory tab shares one
  panel between Personal Gear and Books, like the laboratory's.
- Section titles show the list's figure: "(1 of 2)" where there's a limit
  (Features against the lab's Feature Virtues, as Specializations already
  did), the points on each side of a balance, and a plain count elsewhere
  ("Rooms (2)"). A character's Virtues and Flaws show their points in green
  when they balance and red when they don't; a laboratory's and a
  familiar's show their points uncoloured. Book lists no longer show Build
  Points in their titles.
- Side-by-side lists are the same distance apart on every sheet, and so are
  side-by-side blocks of text.
- Every details panel's prompt now reads "Select a ... to see its details."

## 0.8.0 — 2026-09-27

### Florilegium

- Unknown Hooks: a Minor Hook the book says "may be Unknown" (35 of them)
  can be marked Unknown in its add or Edit form. It then counts 3 points in
  the Hooks total, as a Major Hook, and says so in its row ("Favors
  (Unknown, 3 pts)") and details panel. The picker notes which Hooks may be
  Unknown.

### Fundamenta

- Ars Magica Manager is now licensed under the GNU GPL v3 (LICENSE). The
  Ars Magica rules text in its catalogs is credited to Atlas Games under
  CC BY-SA 4.0: every catalog carries the attribution line, and NOTICE.md
  lists the sources, changes made and trademark notices.

### Glossa

- The saga picker has an About dialog (`?`) showing the version and the
  licences and credits.

## 0.7.0 — 2026-09-27

### Florilegium

- The covenant Boons & Hooks catalog has been checked against Covenants
  and ArM5 and now has 216 entries: Writ of Crenellation, Haunted,
  Non-magical Regio, the Monster in the Surroundings and the Free Choice
  keeps and moat (Hall Keep, Courtyard Castle, Gatehouse Keep, Chemise,
  Barbican and Moat) were added, and a bogus "Historical" Boon removed.
- Corrected requirements and exclusions (e.g. the castle Boons and Hooks
  now need a Castle; Vis Grant and Vis Salary exclude each other), which
  Boons and Hooks can be taken more than once, and the Buildings cost of
  Bedrock, Vast and Labyrinthine, Natural Fortress, Magical Fortress and
  Superior Engineering.
- The details panel and picker show when a Boon or Hook needs one of
  several others, how many times it can be taken, and which book it comes
  from.

## 0.6.0 — 2026-09-27

### Florilegium

- Laboratory Features: each Feature (Altar, Cauldron, Window... all 36, or a
  custom one) is built on one of the lab's Lesser or Greater Feature
  Virtues and puts its 1 or 3 points into the Specializations it offers.
  Adding a Feature can add the Feature Virtue it needs (after asking), and
  deleting a Feature Virtue takes its Feature with it.
- A Feature can be the lab's Focus when the lab has the matching Focus
  Flaw, for 2 or 4 more points; deleting the Focus Flaw clears it.
- Feature and Focus points count in the Specializations list, labelled with
  the Feature's name. Old free-text Features are converted (e.g. "Large
  Brass Cauldron" becomes a Cauldron on the lab's first Lesser Feature).
- The Specializations list shows how many count against each limit in its
  headings ("Activity (2 of 2)", "Art (3 of 4)"); the other sources are
  nested inside it as "Specializations: Other". Specializations and Features
  no longer collapse.
- Whether the sanctum is marked now shows in the laboratory's Identity
  ("Sanctum?: Yes") and is set in its Edit form.
- The laboratory's Attributes and Inventory tabs each have one details panel
  at the bottom of the tab, as on the covenant's tabs, showing whichever row
  was last chosen.

## 0.5.0 — 2026-09-27

### Pagina

- The laboratory's Virtues and Flaws are two lists side by side, with a
  panel showing the chosen one's category, tier, points, effect on the
  Characteristics and rules. A warning appears above them when the lab is
  over capacity or has more than one Focus.
- Rooms, Raw Vis, Equipment & Stores (formerly Items) and the Diary are
  selectable lists: edit and delete act on the chosen row, every delete asks
  first, and Rooms, Equipment & Stores and Diary entries show their text in
  a details panel. Descriptions and Diary details can run to several lines.
- Diary entries have an Activity Type (Invent Spell, Extract Vis, Study...).
- Changing the lab's Virtues and Flaws now updates the Characteristics
  straight away.
- A new Specializations list on the Attributes tab adds up each Activity and
  Art Specialization from every source and shows where the points come
  from. At most 2 Activity and 4 Art Specializations (no more than 2
  Techniques) count: Space turns one off or back on, one that would go over
  a limit arrives turned off, and turned-off ones are dimmed and struck
  through.
- Specialization points from other sources (a Virtue such as Subterranean,
  a Flaw such as Undecorated) are entered by hand under Other Specialization
  Sources. Old free-text Specialties are converted, e.g. "Terram +1".
- The Attributes tab records whether the sanctum is marked.

## 0.4.0 — 2026-09-27

### Scriptorum

- Every highlight in the app now uses the current theme's own colours
  instead of fixed red, green and cyan, so it stays legible whichever theme
  you pick: problems, deficits and unmet minimums in the theme's error
  colour; balanced Boons/Hooks and met minimums in its success colour. A
  covenant surplus or break-even, and Boons that cost less than the Hooks
  provide, are now shown plain.
- Book problems, CSV rows that will be skipped, "can't be read" sagas and
  unknown spells are highlighted in the theme's error colour; the check mark
  on multi-selected books uses its success colour.

## 0.3.0 — 2026-09-27

### Scriptorum

- The laboratory sheet's top panel is more compact: Identity is titled with
  the lab's name, with Covenant/Owner and Location/Points side by side and
  the Aura below; the Characteristics sit in three columns (the derived
  figures, then the eight Characteristics four and four) instead of one long
  table. On a narrow terminal the columns stack one above the other.
- Characteristic numbers are coloured with the current theme's own colours
  (bonuses in its success colour, penalties in its error colour, zeros
  plain), so they stay legible whichever theme you pick.
- The wizard's sigil is entered in a multi-line box.

## 0.2.1 — 2026-09-27

### Scriptorum

- A saved choice that a list no longer offers is kept when you save a form
  without touching it, instead of being cleared: a House missing from the
  House list shows as "… (not in the list)", and a laboratory owner who is no
  longer a magus shows by name.
- Multi-line fields (Biography, descriptions) keep an indented first line,
  such as a Markdown list; only trailing spaces and blank lines are dropped.

### Fundamenta

- Behind the scenes: the standard form's code is simpler and better checked,
  and the tests are sturdier.

## 0.2.0 — 2026-09-27

### Fundamenta

The first tracked version. Includes everything since 0.1.0:

- **Versions.** The app now has a version number, shown in the title bar and
  on the saga picker and saved into each saga file, and this changelog.
- **Code health.** The screen code, one file of about 14,000 lines, is now
  organised into smaller pieces. Most add/edit dialogs are one standard
  form: they look and behave alike and fit an 80×24 terminal. Many more
  tests, and the full test run is much faster in parallel.
- **Bug fixes.**
  - A damaged saga file no longer stops the app from starting: it's listed
    as unreadable and can be deleted.
  - Names containing square brackets show correctly everywhere.
  - Every delete now asks first (familiar traits, reputations and Virtues &
    Flaws, laboratory Virtues & Flaws, Mastery Abilities).
  - Bind Familiar suggests a magus only when a magus is on show.
  - Clicking an Art row no longer stops the arrow keys working.
  - An old save with a field the app no longer uses still loads.
  - Changing the theme no longer wipes other settings.
  - Renaming a character or laboratory updates its book list straight away.
  - Importing spells asks about duplicate names whatever their case.
  - Reputation scores all show as "+2".
  - Smaller fixes: the familiar sheet's details panels are shaded like
    every other sheet's, the Hermetic Magic details panel keeps its hint,
    placeholder tabs read properly, and a few rare display races are gone.

## 0.1.0 — 2026-09-17

### Pagina

Everything before versioning began, from the first sheets on 17 September 2026.
