"""What a front-end asks of a Creation Worksheet's tables as they are typed in:
the desktop of the saga it has open, a Remote seat of its host.

Pattern: Command, one step before the writer's own. Each is what was typed, and
only a save becomes something the writer is sent.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from ..catalog import Catalog
from ..seats import Viewer
from ..store import SagaReads
from .forms import FormRequest
from .stage_years import LabSeasonsSave, lab_seasons_command
from .xp_table import (
    Edit,
    Picked,
    Typed,
    XpRows,
    XpTableSave,
    xp_row_command,
    xp_table_add,
    xp_table_rows,
)


@dataclass(frozen=True, slots=True, kw_only=True)
class _TableAsk:
    character_id: str
    stage_id: str
    age: int | None = None


@dataclass(frozen=True, slots=True, kw_only=True)
class ReadRows(_TableAsk):
    """A table's rows with what is typed in them."""

    typed: Typed = field(default_factory=Typed)

    def read(self, saga: SagaReads, viewer: Viewer, catalog: Catalog) -> XpRows | None:
        ids = self.character_id, self.stage_id
        return xp_table_rows(saga, viewer, *ids, catalog, self.typed, age=self.age)


@dataclass(frozen=True, slots=True, kw_only=True)
class AddRow(_TableAsk):
    """Open the form that adds an Ability to a table."""

    typed: Typed = field(default_factory=Typed)

    def read(
        self, saga: SagaReads, viewer: Viewer, catalog: Catalog
    ) -> FormRequest[Picked] | None:
        ids = self.character_id, self.stage_id
        return xp_table_add(saga, viewer, *ids, catalog, self.typed, age=self.age)


@dataclass(frozen=True, slots=True, kw_only=True)
class SaveRow(_TableAsk):
    key: str
    xp: Edit[int] | None = None
    specialty: Edit[str] | None = None
    added: tuple[Picked, ...] = ()

    def read(self, saga: SagaReads, viewer: Viewer, catalog: Catalog) -> XpTableSave:
        return xp_row_command(
            saga,
            viewer,
            self.character_id,
            self.stage_id,
            catalog,
            key=self.key,
            xp=self.xp,
            specialty=self.specialty,
            added=self.added,
            age=self.age,
        )


@dataclass(frozen=True, slots=True, kw_only=True)
class SaveLabSeasons:
    character_id: str
    stage_id: str
    age: int
    seasons: Edit[int]

    def read(self, saga: SagaReads, viewer: Viewer, catalog: Catalog) -> LabSeasonsSave:
        ids = self.character_id, self.stage_id
        return lab_seasons_command(
            saga, viewer, *ids, catalog, age=self.age, seasons=self.seasons
        )
