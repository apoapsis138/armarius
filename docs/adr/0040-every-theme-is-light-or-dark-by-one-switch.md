# Every theme is light or dark by one switch

ADR 0016 gave each House theme one mood, light or dark, and kept
Scriptorum and Scriptorum Dark as two themes. Someone who reads better on
a dark page had to give up most Houses, and someone who prints had no
light page for a dark House. We reverse the one mood: every theme has a
light and a dark palette, and one app-wide Light | Dark switch, saved
beside the theme, chooses between them. Scriptorum Dark becomes
Scriptorum's dark half, so the Settings window lists each theme once.

The pairing is shared data in the core (`style/palettes.py`,
`LIGHT_AND_DARK`, theme name to its light and dark palette), beside the In
Creation twins, so the desktop and printing read one table. A theme in
the desktop's registry asks it for a palette by brightness and mode; it
paints the same in either.

## Considered Options

- A dark variant as a separate theme per House (Tremere Dark): doubles the
  list and the choices, and a switch of mood means finding the other row.
- The switch per theme: each theme remembers its own brightness, so moving
  between themes flips the page from light to dark unasked.

## Consequences

- A saved "Scriptorum Dark" opens as Scriptorum, dark; a settings file
  from before the switch opens in the saved palette's own brightness, so
  nothing looks different after an update.
- Until a House's other half is drawn, its own palette stands for both;
  a guard test lists such Houses and the list only shrinks. (Every House
  now has both halves, so that list, and the fallback, are gone.)
- A sheet on the theme's paper prints in the app's brightness, passed in
  by the desktop; on plain white it prints in the theme's light palette.
- A House's heading and accent stay at least 30 apart in CIE L* in a new
  half, so they don't read as one colour; the palettes already shipped
  keep theirs.
- "Mode" stays a record's In Creation or In Play: the code and the
  settings say dark (`desktop_dark`).
