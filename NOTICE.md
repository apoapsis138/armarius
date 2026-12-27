# Licences, credits and trademarks

Armarius, a saga manager for Ars Magica, is an unofficial, fan-made tool. It is not published,
approved or endorsed by Trident, Inc. d/b/a Atlas Games or by Paradox
Interactive AB.

## Licences

**The program** is © 2026 apoapsis and is free software: you can
redistribute it and/or modify it under the terms of the GNU General Public
License, version 3, as published by the Free Software Foundation. It is
distributed in the hope that it will be useful, but WITHOUT ANY WARRANTY;
without even the implied warranty of MERCHANTABILITY or FITNESS FOR A
PARTICULAR PURPOSE. See [LICENSE](LICENSE) for the full text.

**The Ars Magica rules text** the program contains is adapted from
material licensed under the [Creative Commons Attribution-ShareAlike 4.0
International licence (CC BY-SA 4.0)](https://creativecommons.org/licenses/by-sa/4.0/),
which permits adaptations to be shared under the GNU GPL v3. Those
adaptations are also available on their own under CC BY-SA 4.0. They are:

- the catalogs in `data/de/`: the Definitive Edition's rules, tables and
  entries as structured data. Each Ability's description in
  `abilities.json` is the book's full text, with a summary in the program's
  own words beside each long one;
- rules descriptions written into the code, such as the descriptions of
  the fifteen Arts in `armarius/arts.py`;
- the content packs in `data/packs/` and the modules that build them in
  `armarius/book_packs/`: summaries, in the program's own words,
  of the Tribunal and region sourcebooks' open content (*Guardians of the Forests:
  The Rhine Tribunal*, from its [open content on Project: Redcap](https://redcap.org/page/Guardians_of_the_Forest:_The_Rhine_Tribunal_Open_Content);
  *The Lion and the Lily: The Normandy Tribunal*; *Faith & Flame: The
  Provençal Tribunal*; *The Sundered Eagle: The Theban Tribunal*,
  from its [open content on Project: Redcap](https://redcap.org/page/The_Sundered_Eagle:_the_Theban_Tribunal);
  *Through the Aegis: Developed Covenants*; *Magi of Hermes*; *Legends of Hermes*; *Lands of the Nile*;
  *Between Sand and Sea*; *Land of Fire & Ice*;
  *The Icelandic Wars*; *Antagonists*;
  *Against the Dark: The Transylvanian Tribunal*, from its [open
  content on Project: Redcap](https://redcap.org/page/Against_the_Dark_Open_Content);
  *The Contested Isle: The Hibernian Tribunal*, from its [open
  content on Project: Redcap](https://redcap.org/page/The_Contested_Isle:_the_Hibernian_Tribunal);
  *Blood and Sand: The Levant Tribunal* with its web supplement
  *Secrets in Sand*, from Atlas Games' open content release on
  Project: Redcap; *The Cradle and the Crescent*, the region book
  of Arabia, Mesopotamia, Persia and the Silk Road, from the same
  release; and three Fourth Edition Tribunal books from Atlas Games'
  open content, listed on Project: Redcap's [Open Content Conversion
  Tracker](https://redcap.org/page/Ars_Magica_Open_Content_Conversion_Tracker):
  *Sanctuary of Ice: The Greater Alps Tribunal*, *Heirs to Merlin: The
  Stonehenge Tribunal* and *The Dragon and the Bear: The Novgorod
  Tribunal*).

### Attribution

Based on the material for Ars Magica, ©1993–2024, licensed by Trident, Inc.
d/b/a Atlas Games®, under Creative Commons Attribution-ShareAlike 4.0
International license 4.0 ("CC-BY-SA 4.0").

Sources: the *Ars Magica Fifth Edition* and *Ars Magica Definitive Edition*
core rules, and the sourcebooks *Covenants*, *Art & Academe*, *Houses of
Hermes: True Lineages*, *Houses of Hermes: Mystery Cults*, *Houses of
Hermes: Societates*, *The Mysteries: Revised Edition*, *Grogs* and, for the
content packs, *Guardians of the Forests: The Rhine Tribunal*, *The Lion and
the Lily: The Normandy Tribunal*, *Faith & Flame: The Provençal
Tribunal*, *The Sundered Eagle: The Theban Tribunal*, *Against the
Dark: The Transylvanian Tribunal*, *The Contested Isle: The Hibernian
Tribunal*, *Blood and Sand: The Levant Tribunal* with *Secrets in
Sand*, *The Cradle and the Crescent*, *Lands of the Nile*, *Between Sand
and Sea*, *Land of Fire & Ice* with *The Icelandic Wars*, *Through the
Aegis: Developed Covenants*, *Magi of Hermes*, *Legends of Hermes*,
*Antagonists*, *Sanctuary of Ice: The Greater Alps Tribunal*, *Heirs to
Merlin: The Stonehenge Tribunal* and *The Dragon and the Bear: The
Novgorod Tribunal*. Where it is
recorded, each catalog entry's `source` field names its book. The spell
catalog was built from [The Grand
Grimoire](https://www.redcap.org/page/The_Grand_Grimoire) on Project:
Redcap, which collects the Hermetic spells of those books under the same
licence.

**Changes made:** the text has been condensed, reformatted and split into
structured data (names, costs, prerequisites, game effects) for use in the
program; some entries are summarised rather than quoted, and examples and
sidebars are left out. The Ability descriptions in `data/de/abilities.json`
are neither condensed nor summarised: only their links, page breaks and the
type printed after each were taken out, and the Art of Memory's table of
Ease Factors follows its description. The descriptions of the kinds of Mythic
Companion in `data/de/mythic_companion_kinds.json` are the book's in full,
without its page breaks and the sidebar on Sin-Eating, each with a summary in
the program's own words. The Charter of Arae Flaviae (*Covenants*, Appendix
pp. 125-128) is given in full as a charter template, split into clauses under
the charter's sections, its blanks made fill-ins, and a doubled "may be" in
its Protected Guest clause dropped.

### Artwork, icons and fonts

**The Technique, Form and House symbols** in
`armarius/assets/symbols/` are adapted from the released images
on Atlas Games's [Open Ars Magica](https://atlas-games.com/arsmagica/openars)
page, and **the sigil** in `armarius/assets/app/` from its
Order of Hermes sigil. Based on the material for Ars Magica, ©1993–2024,
licensed by Trident, Inc. d/b/a Atlas Games®, under Creative Commons
Attribution-ShareAlike 4.0 International license 4.0 ("CC-BY-SA 4.0").
These adaptations are available under CC BY-SA 4.0 too.

**Changes made:** the symbols were trimmed, centred on a square and traced
from the original black-and-white bitmaps to vector outlines (SVG), drawn
in a single colour that the app tints to its theme. House Guernicus has no
released symbol and shows the Quaesitor symbol. The sigil was scaled down,
and its light parts are cut out of a block as
the Code of Hermes Ability's mark.

**The Ability marks** are drawn by the app's own code
(`armarius/gui/mark_charges.py`, `armarius/gui/charges/`) in the style of the Art
symbols; they are part of the app and under its licence. So are **the
hedge traditions' symbols** in `armarius/assets/symbols/traditions/`,
drawn by `tools/draw_traditions.py` in the manner of the House symbols.

**The lion** in `armarius/assets/charges/` is adapted from
[Lion rampant element](https://commons.wikimedia.org/wiki/File:Lion_rampant_element.svg)
on Wikimedia Commons, by Inductiveload after Jiří Louda, in the public
domain. Its shapes were merged into a silhouette, line work and claws so
the app can paint it in any tincture (`assets/charges/LICENSE.txt`).

**The other drawn charges** in the same folder are adapted the same way
from Wikimedia Commons files, each in the public domain or under CC0:
the lion with its tail knotted (*Lion rampant (tail nowed)*, by
Inductiveload), the eagle (*Meuble héraldique Aigle éployée*), the
fleur-de-lis (*Meuble héraldique Fleur de lis*), the tower (*Meuble
Héraldique Tour ajourée*), the cross (*Pièce héraldique croix dentelée*,
CC0), the crescent (*Coa Illustration Elements Planet Crescent*, after
Fox-Davies and Graham Johnston), the star (*Coa Illustration Elements
Planet Star*) and the tree (*Coa Illustration Elements Plant Pear Tree*,
after Jérôme de Bara). `assets/charges/LICENSE.txt` links each file.

**The icons** in `armarius/assets/icons/` are
[Phosphor Icons](https://phosphoricons.com) (Light weight), © 2023
Phosphor Icons, under the MIT licence (`assets/icons/LICENSE.txt`). **The
ruin** in `armarius/assets/drawn/` is drawn by the app's own
code (`tools/draw_ruin.py`) after Phosphor's castle turret, its top
broken off and fallen stones at its foot; as a modified Phosphor icon it
is under the same MIT licence. **The key and the sealed charter** beside
it, the icons of a covenant's Attributes and Charter chapters, are drawn
by the app's own code (`tools/draw_charter_icons.py`) in the manner of
the Phosphor icons, and are the app's own work under its licence. **The
faiths' icons** of a character's Religion chapter (a Star of David, a
crescent and star, a fire altar and a sacred tree) are drawn the same way
by `tools/draw_faith_icons.py`, and are the app's own work under its
licence. **The ten-sided die** of a Session's Chronicle,
`assets/drawn/d10.svg`, is drawn the same way by `tools/draw_d10.py`
(Phosphor has only six-sided dice), and is the app's own work under its
licence. **House Diedne's sign**, `assets/drawn/diedne.svg`, is invented,
not adapted: the books give the Renounced House no symbol, so the app's
own code (`tools/draw_diedne_mark.py`) draws a triskelion scraped away,
and it is the app's own work under its licence.

**The sounds** in `armarius/assets/sounds/` are recordings from
[Freesound](https://freesound.org), each dedicated to the public domain
under [CC0 1.0](https://creativecommons.org/publicdomain/zero/1.0/)
(`assets/sounds/LICENSE.txt`). No credit is required; with thanks to
their recordists:

- `page.wav`: [book_page.wav](https://freesound.org/people/fellur/sounds/429724/) by fellur;
- `page-long.wav`: [Page Turn](https://freesound.org/people/davidbain/sounds/136778/) by davidbain;
- `quill.wav`: [Scribble](https://freesound.org/people/Tomoyo%20Ichijouji/sounds/211247/) by Tomoyo Ichijouji;
- `coins.wav`: [Money Bag](https://freesound.org/people/PhilSavlem/sounds/338260/) by PhilSavlem;
- `chest.wav`: [Wooden Chest Open.wav](https://freesound.org/people/The_Frisbee_of_Peace/sounds/573654/) by The_Frisbee_of_Peace;
- `seal.wav`: [Wax seal](https://freesound.org/people/Cerise_Virtuelle/sounds/759526/) by Cerise_Virtuelle;
- `tock.wav`: [wood_knock.wav](https://freesound.org/people/110110010/sounds/66397/) by 110110010.

Changes made: each was converted from Freesound's preview to mono 44.1 kHz
WAV, its silence trimmed, and its level evened with the others.

The four season sounds, also each dedicated to the public domain under
CC0 1.0, are from Freesound and [BigSoundBank](https://bigsoundbank.com):

- `spring.wav`: [ambient sound](https://freesound.org/people/cballew3251/sounds/426237/) by cballew3251;
- `summer.wav`: [Chimes "Dream" #1](https://bigsoundbank.com/sound-2079-chimes-dream-1.html) by Joseph Sardin;
- `autumn.wav`: [Carrion Crow #4](https://bigsoundbank.com/sound-3464-carrion-crow-4.html) by Le tiroir du fond, over [26.07.17- Wind in Tree Leaves](https://freesound.org/people/Valerie-Vivegnis/sounds/865353/) by Valerie-Vivegnis;
- `winter.wav`: [Wind howling 1/1](https://freesound.org/people/Jeffreys2/sounds/721216/) by Jeffreys2.

Changes made: each was trimmed to 4.75 seconds (spring's and summer's
looped once with a crossfade, autumn's crows mixed over the breeze at a
little over a quarter of their level, winter's cut before an end click),
faded in and out, its level evened with the others, and saved as mono
44.1 kHz WAV.

**The fonts** in `armarius/style/assets/fonts/` are under the SIL Open
Font License, version 1.1, with each font's licence beside it: EB Garamond,
© 2017 The EB Garamond Project Authors; Uncial Antiqua, © 2011 Brian J.
Bonislawsky DBA Astigmatic (AOETI), Reserved Font Name "Uncial Antiqua";
Manufacturing Consent, © 2019 The Manufacturing Consent Project Authors;
Cinzel, © 2020 The Cinzel Project Authors
(https://github.com/NDISCOVER/Cinzel), from the Google Fonts repository;
Noto Sans Runic, © 2022 The Noto Project Authors
(https://github.com/notofonts/runic). The fonts as published are
unchanged. Changes made: three files were added, made from those fonts
with fontTools: EB Garamond Bold, EB Garamond Bold Italic and Cinzel Bold,
each a static copy of its variable font at weight 700, renamed to match.
They are under the same licence.

**The user-docs website** (built from `site/` by `tools/build_site.py`)
serves EB Garamond, Cinzel and Uncial Antiqua unchanged, each with its
licence beside it. It is built with MkDocs (BSD-2-Clause) and the theme
Material for MkDocs (MIT), whose icons are Material Design Icons (Apache
2.0); neither ships with the app.

**The word list** in `armarius/assets/words/english.txt` is the
English list of [BIP-39](https://github.com/bitcoin/bips/blob/master/bip-0039/english.txt)
(2,048 common words), under the MIT licence
(`assets/words/LICENSE.txt`). The app uses it to show a host's key
fingerprint as words that can be read aloud.

## Trademarks

Ars Magica Open License Logo ©2024 Trident, Inc. The Ars Magica Open
License Logo, Ars Magica, and Mythic Europe are trademarks of Trident,
Inc., and are used with permission.

Order of Hermes, Tremere, Doissetep, and Grimgroth are trademarks of
Paradox Interactive AB and are used with permission.
