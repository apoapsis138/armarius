"""A record's sheet, drawn from what the core's port says of it (ADR 0051).

`page` puts the parts one under another. Each part drawn its own way has a
module here, as `creation` does, and `sections` draws every section the same
way whatever it lists: so an entry added to the catalog, or a section a
feature adds to the port, needs nothing here. The parts share `table` and
`acts`, and import nothing from one another or from `page`.
"""

from .page import sheet_page

__all__ = ["sheet_page"]
