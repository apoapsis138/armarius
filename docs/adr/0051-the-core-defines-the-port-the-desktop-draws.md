---
status: accepted
---

# The core defines the port the desktop draws

Supersedes ADR 0006, ADR 0030 and ADR 0035.

ADR 0036 kept the seam between the core and the desktop, and in 5.x the core's side of it was a set of description types (sheets as rows, forms as fields, where each action is placed, the steps a change walks) that had grown around the desktop's pages. A form there applied its answers by changing a saga in memory, which a frozen Command applied by one writer (ADR 0048) can't be.

So in Armarius 6 the core defines a small port of its own, `armarius/port/`, and the desktop is ported onto it a page at a time:

- **A sheet is sections of entries.** `SheetView`, `SectionView` and `Entry` say what one viewer may read of a record: a section names its columns, and each entry gives a cell under each, the book and page it is printed on, and the rules' own `Breakdown` of `Line`s where a total is worked out for it (ADR 0003). The port has no `Line` of its own.
- **It is worked out for a `Viewer`.** A record they may not know of gives nothing, as a missing one does. A section says which fields it shows and is left out when they may not read one of them, and every section is handed the record holding only what they may read, by the same code as the seat view (`seats.as_seen`, ADR 0015).
- **A page is read once.** Every page's view is a `PageView`: it carries the saga's name, season and year beside what it lists, all from one snapshot of the saga, so the window heads itself from the view and asks the saga nothing more.
- **A change is asked, then made.** A `FormRequest` names its questions; the front-end gathers every answer and the request turns them into one frozen Command. The questions can be stale by the time they are answered: a Command that names what it read is refused by the single writer then, and one that reads nothing is applied as asked.
- **A form's questions follow its answers.** A question takes text, a number, a yes or no, or a pick from a list it carries, and `asks` is a function of the answers so far, so which questions there are and what each list holds can hang on an earlier one. It also says what the answers would do, or why they can't be sent yet; a pick still unmade is one of those reasons, whether or not the form names it. The desktop draws every `FormRequest` with one window (`gui/form_window.py`), which names no rule; one that asks nothing but says what it would do is a yes or no, where Enter answers no. One with nothing to ask or say is done at once, with no box, and a notice tells why if it is refused; `FormRequest.refused` may word that better than the refusal does. A box whose form can no longer be asked greys out its confirm button. A form may also gather something other than a Command, for a page that keeps it until its own change is sent, as a table keeps the rows added to it. After any refusal it asks for the form again, as a switched rule or a new season changes what is offered without moving a record's version.
- **A page is handed its acts with its view.** An `Act` is a label and which form to ask, as a frozen dataclass of only ids and numbers (`EditCharacteristicsForm`, `MoveToPlayForm`). It sits on the part of the view it is about: a character's sheet, or one step of making them. A view holds only the acts its viewer may use, so the page draws a button for each one it is given, and the window asks the form of whichever is pressed without knowing which it is. Where one act is drawn unlike the rest, as moving to In Play is, the page goes by the act's `intent`, a closed set of plain words, and never by the form's class. The form is made from the saga as it is then, for that viewer, and there is none if they may not be asked it.
- **A table saves each row on leave.** `XpTableView` is the read model drawn on the page: the front-end keeps only live in-step edits and held 0-xp rows (`Typed`), stateless port evaluators (`xp_table_rows`, `xp_table_add`, `xp_row_command`) say what every row and budget would come to, and leaving a box builds one `SetCreationXp` Command for that row against a freshly read character version while checking its baseline value.
- **Making a character has a page of its own.** `character_worksheet` gives a `WorksheetView`, the book's steps in order, each with its budgets, checks, sections and acts. The sheet only leads to it.
- **Sections are a dict.** `SECTIONS` holds one `Section` per section of a character's sheet, by key: its title, the fields it shows and the function that lists its entries. A feature such as the Chronicle adds its own entry there, and the core never imports it.
- **The port says nothing of drawing.** No Qt, no markup, no size or position, and none of the layout hints ADR 0036's amendment allowed (`cards`, `inspector`, `anchor`): that amendment no longer applies. A front-end may still draw two sections with different widgets; it decides that by itself, from the section's key.

5.x's `sheets/`, `form_spec`, `actions` and `commands.drive` are not brought across.

## Slots for whole pages

A feature as large as the Chronicle or a virtual tabletop brings pages of its own, not only sections of a sheet. The shell has a slot for them, `SHELL_PAGES` in `gui/slots.py`, which the core leaves empty:

- **The shell holds it, not the port.** A page is widgets, so the slot is a dict in `gui/` of a title and a function (`PageSlot`) that takes the open saga, the `Viewer` and the theme's palette, and gives the page with the `PageView` it was drawn from. The port stays free of drawing.
- **It reads what every page reads.** A feature's page gets records through `seats` for its `Viewer`, and changes them by Command through the single writer.
- **It hears what every page hears.** The window draws it again on `OpenSaga.changed`. Events the core has no name for yet, such as a roll, are added in the core when a feature first needs one, and the core never imports the feature.
- **The way to it comes with the first feature.** `MainWindow.open_page` shows an entry. Nothing on screen leads there yet; the button or card that does is that feature's to design. A feature that wants a side panel or a window of its own widens the slot then.

## Considered options

- **Port and pin the 5.x description types:** the pages would come across unchanged, but a form's stateful `apply` conflicts with a frozen Command, and the types carry a decade of one desktop's layout.
- **Let each page read records and call the rules itself:** nothing to define, but every page would then decide what a viewer may read, and each kind of entry would need screen code of its own.
- **One widget for every section:** the least screen code, and the loss of what makes a spell list read differently from a list of Virtues.

## Consequences

- The port is a one-way door: every ported page and every 6.x feature that draws on a sheet is written against it.
- Adding a catalog entry of a kind the port already lists takes no screen code.
- A ported page and its windows only draw what the port hands them, working nothing out from the saga, the catalog or the rules, so a seat can draw the same from data the host sends. How a list that hangs on an earlier answer reaches a seat is still open.
- A page is ported when it reads only the port and `seats`, and imports nothing of the 5.x core.
- `tests/test_desktop_port.py` holds the port's behaviour and that it names nothing of drawing.
