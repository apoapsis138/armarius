---
status: accepted
---

# The core defines the port the desktop draws

ADR 0036 kept the seam between the core and the desktop, and in 5.x the core's side of it was a set of description types (sheets as rows, forms as fields, where each action is placed, the steps a change walks) that had grown around the desktop's pages. A form there applied its answers by changing a saga in memory, which a frozen Command applied by one writer (ADR 0048) can't be.

So in Armarius 6 the core defines a small port of its own, `armarius/port/`, and the desktop is ported onto it a page at a time:

- **A sheet is sections of entries.** `SheetView`, `SectionView` and `Entry` say what one viewer may read of a record: a section names its columns, and each entry gives a cell under each, the book and page it is printed on, and the rules' own `Breakdown` of `Line`s where a total is worked out for it (ADR 0003). The port has no `Line` of its own.
- **It is worked out for a `Viewer`.** A record they may not know of gives nothing, as a missing one does. A section says which fields it shows and is left out when they may not read one of them, and every section is handed the record holding only what they may read, as the seat view has it (ADR 0015).
- **A change is asked, then made.** A `FormRequest` names its questions; the front-end gathers every answer and the request turns them into one frozen Command. The questions can be stale by the time they are answered: a Command that names what it read is refused by the single writer then, and one that reads nothing is applied as asked.
- **Sections are a dict.** `SECTIONS` holds one `Section` per section of a character's sheet, by key: its title, the fields it shows and the function that lists its entries. A feature such as the Chronicle adds its own entry there, and the core never imports it.
- **The port says nothing of drawing.** No Qt, no markup, no size or position, and none of the layout hints ADR 0036's amendment allowed (`cards`, `inspector`, `anchor`): that amendment no longer applies. A front-end may still draw two sections with different widgets; it decides that by itself, from the section's key.

5.x's `sheets/`, `form_spec`, `actions` and `commands.drive` are not brought across.

## Slots for whole pages

A feature as large as the Chronicle or a virtual tabletop brings pages of its own, not only sections of a sheet. No such slot is built yet, since there is nothing to shape it against, but the seams it needs are kept open:

- **The shell holds it, not the port.** A page is widgets, so the slot is a dict in `gui/` of functions that each take the open saga and give a page, as `SECTIONS` is a dict in the core. The port stays free of drawing.
- **It reads what every page reads.** A feature's page gets records through `seats` for its `Viewer`, and changes them by Command through the single writer.
- **It hears what every page hears.** A change reaches the shell as `OpenSaga.changed`. Events the core has no name for yet, such as a roll, are added in the core when a feature first needs one, and the core never imports the feature.
- **What the first one changes.** The window chooses its page and trail in its own code (`gui/window.py`); that choice becomes the dict.

## Considered options

- **Port and pin the 5.x description types:** the pages would come across unchanged, but a form's stateful `apply` conflicts with a frozen Command, and the types carry a decade of one desktop's layout.
- **Let each page read records and call the rules itself:** nothing to define, but every page would then decide what a viewer may read, and each kind of entry would need screen code of its own.
- **One widget for every section:** the least screen code, and the loss of what makes a spell list read differently from a list of Virtues.

## Consequences

- The port is a one-way door: every ported page and every 6.x feature that draws on a sheet is written against it.
- Adding a catalog entry of a kind the port already lists takes no screen code.
- A page is ported when it reads only the port and `seats`, and imports nothing of the 5.x core.
- `tests/test_desktop_port.py` holds the port's behaviour and that it names nothing of drawing.
