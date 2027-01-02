"""Wire-purity and JSON round-trip tests for port page views and form questions."""

from __future__ import annotations

import importlib
import inspect
import itertools
import json
import pkgutil
from collections.abc import Callable, Iterator, Mapping
from dataclasses import MISSING, fields, is_dataclass, replace
from pathlib import Path
from typing import Any

import pytest
from conftest import INFO, MAY_CAST, new_saga, writer_on
from rules_kit import wound
from season_kit import STUDY
from sources_kit import (
    FEN_LORE,
    MARSH_BORN,
    NIGHT_LORE,
    PACK_TRADITION,
    pack,
    played,
    with_sources,
)
from test_vis_hunger import hunger_for

import armarius.port
from armarius.calendarium import SeasonYear, days_later, last_night, season_of
from armarius.catalog import Catalog, ReadEvent, load_definitive_edition
from armarius.commands import (
    AddDiaryEntry,
    Advance,
    Applied,
    Desk,
    FatigueLost,
    RecordsRead,
    RollPersonality,
    SaveHouseRule,
    SetPortrait,
    SetWhoRolls,
    WholeSaga,
)
from armarius.port import (
    Answer,
    Asked,
    Entry,
    FormRequest,
    Question,
    RollOutcome,
    SectionView,
    SeenContext,
    character_sheet,
    character_worksheet,
    saga_content_view,
    saga_view,
)
from armarius.port.pages import Page
from armarius.port.recovered_roll import RecoveredRoll
from armarius.port.seasons_page import seasons_view
from armarius.port.sheet import PageView
from armarius.port.taking import AddVirtuesForm, EditVirtueForm
from armarius.records import (
    TROUPE,
    AbilityXp,
    Activity,
    ArtXp,
    Aura,
    Book,
    CalendarEntry,
    Character,
    Chosen,
    Covenant,
    CreationSpend,
    DayRating,
    Disclosure,
    GearItem,
    Goal,
    LabSeasons,
    PersonalityTrait,
    Place,
    PlanSubject,
    Recurrence,
    Reputation,
    SagaDate,
    SeasonPlan,
    Secret,
    SourceEntry,
    TaintedVisUsed,
    TakenEntry,
    TeachingRequest,
    VisLot,
)
from armarius.remote.view_codec import HeldForm, decode, encode
from armarius.rules import Breakdown, Die, Roll
from armarius.seats import DESKTOP
from armarius.settings import SavedSagaSettings
from armarius.store import SagaReader, SagaReads, SagaStore

CATALOG = load_definitive_edition()
KNOWN = Covenant(id="cov-1", name="Durenmar", known=True)
FLAMMA = Character(
    id="ch-flamma",
    name="Flamma",
    type="magus",
    player_name="Ana",
    known=True,
    play_state="In Play",
    year_of_birth=1195,
    intelligence=2,
    stamina=1,
    arts=(ArtXp(art="creo", xp=15), ArtXp(art="ignem", xp=55)),
    abilities=(AbilityXp(id="ab_awareness", xp=30, specialty="searching"),),
    spells=(TakenEntry(id="spell_pilum_of_fire"),),
    virtues_and_flaws=(TakenEntry(id="vf_tough"),),
    gear=(GearItem(id="g-axe", entry="weapon_axe"),),
)


def _to_wire(value: Any, path: str = "root") -> Any:
    """Encode a pure frozen view/form graph to JSON-safe wire primitives,
    failing on callables, live handles, bytes, mutable sets, or non-string dict keys."""
    if value is None or isinstance(value, (bool, int, float, str)):
        return value
    if callable(value):
        raise AssertionError(f"{path}: callable {value!r}")
    if isinstance(value, (Catalog, SagaReads, SeenContext)):
        raise AssertionError(f"{path}: live {type(value).__name__}")
    if is_dataclass(value) and not isinstance(value, type):
        return {
            "__type__": type(value).__qualname__,
            **{
                f.name: _to_wire(getattr(value, f.name), f"{path}.{f.name}")
                for f in fields(value)
            },
        }
    if isinstance(value, tuple):
        return {"__tuple__": [_to_wire(v, f"{path}[{i}]") for i, v in enumerate(value)]}
    if isinstance(value, frozenset):
        items = [_to_wire(v, f"{path}<{i}>") for i, v in enumerate(value)]
        return {
            "__frozenset__": sorted(items, key=lambda x: json.dumps(x, sort_keys=True))
        }
    if isinstance(value, dict):
        out: dict[str, Any] = {}
        for k, v in value.items():
            if not isinstance(k, str):
                raise AssertionError(f"{path}: non-string key {k!r}")
            out[k] = _to_wire(v, f"{path}[{k!r}]")
        return out
    raise AssertionError(f"{path}: non-JSON-serializable {type(value).__name__}")


def _assert_json_roundtrip(value: object, name: str) -> None:
    encoded = _to_wire(value, name)
    raw = json.dumps(encoded, sort_keys=True, allow_nan=False)
    assert json.loads(raw) == encoded, name
    _assert_codec_roundtrip(value, name)


def _assert_codec_roundtrip(value: object, name: str) -> None:
    """What a seat reads is what the host wrote, with each form a page's acts
    ask kept by the host and only its handle sent."""
    kept: list[object] = []

    def keep(form: object) -> str:
        kept.append(form)
        return f"f-{len(kept)}"

    def handle(form: object) -> str:
        assert isinstance(form, HeldForm)
        return form.handle

    shown, kind = value, Asked
    if isinstance(value, PageView):
        shown, kind = Page(view=value), Page
    said = json.loads(json.dumps(encode(shown, kind, keep), allow_nan=False))
    read = decode(said, kind)
    assert encode(read, kind, handle) == said, name
    assert not [form for form in kept if type(form).__name__ in json.dumps(said)]


def test_page_views_hold_only_pure_serializable_data(tmp_path: Path) -> None:
    """Every page view (`WorksheetView`, `SheetView`, `SagaView`,
    `SagaContentView`, `SeasonsView`) round-trips cleanly through JSON/wire encoding with zero
    callables, `Catalog`, or `SagaReads` references."""
    creating = replace(
        FLAMMA,
        id="ch-creating",
        name="Creating",
        play_state="In Creation",
        creation_ledger=(
            CreationSpend(budget="stage_later_life", target="ab_awareness", amount=5),
        ),
    )
    played = SeasonPlan(
        id="plan-played",
        character_id=FLAMMA.id,
        year=1219,
        season="Winter",
        activity=STUDY,
        applied=True,
    )
    path = new_saga(tmp_path, KNOWN, DELL, FLAMMA, creating, played)
    # Give `creating` a kept portrait so `PortraitEdits.another` is populated too.
    png = (
        b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x00\x01\x00\x00\x00\x01"
        b"\x08\x02\x00\x00\x00\x90wS\xde\x00\x00\x00\x0cIDATx\x9cc\xf8\xcf\xc0"
        b"\x00\x00\x03\x01\x01\x00\x18\xdd\x8d\xb0\x00\x00\x00\x00IEND\xaeB`\x82"
    )
    with writer_on(path) as writer:
        result = writer.submit(
            SetPortrait(
                actor=Desk(),
                read=RecordsRead({creating.id: 1}),
                character_id=creating.id,
                picture=png,
            )
        ).result(timeout=10)
        assert isinstance(result, Applied)
    with SagaReader.open(path) as reader:
        views = {
            "SagaView": saga_view(reader, DESKTOP, CATALOG),
            "SagaContentView": saga_content_view(reader, DESKTOP, CATALOG),
            "SeasonsView": seasons_view(reader, DESKTOP, CATALOG),
            "SheetView(In Play)": character_sheet(reader, DESKTOP, FLAMMA.id, CATALOG),
            "SheetView(In Creation)": character_sheet(
                reader, DESKTOP, creating.id, CATALOG
            ),
            "WorksheetView": character_worksheet(reader, DESKTOP, creating.id, CATALOG),
        }
    for name, view in views.items():
        assert view is not None, name
        _assert_json_roundtrip(view, name)


PILUM = TakenEntry(id="spell_pilum_of_fire")
BRAVE = PersonalityTrait(name="Brave", score=3)
FAMED = Reputation(content="Fiery", type="reputation_local", bad=False, xp=5)
LATER, SPELLS = "stage_later_life", "stage_starting_spells"
RHINE = AbilityXp(id="ab_area_lore", detail="Rhine", xp=5)
BLOCK = TakenEntry(
    id="vf_ability_block",
    copy_id="c-block",
    choices=(
        Chosen(blank="abilities", value="named"),
        Chosen(blank="name of the group", value="Street"),
        Chosen(blank="abilities in it", value="ab_guile"),
    ),
)
PLAYED = replace(
    FLAMMA,
    virtues_and_flaws=(*FLAMMA.virtues_and_flaws, hunger_for("ignem")),
    raw_vis=(VisLot(id="lot-1", art="ignem", pawns=2),),
    tainted_vis_used=(TaintedVisUsed(taint="taint_infernal", pawns=7),),
    secrets=(Secret(id="s-1", title="Diabolist", text="One.\n\nTwo."),),
    personality_traits=(BRAVE,),
    reputations=(FAMED,),
    goals=(
        Goal(
            id="go-1",
            words="Master Creo",
            shared=True,
            subject=PlanSubject(art="creo"),
            target_score=30,
        ),
    ),
)
ON_FIRE = Book(
    id="b-1",
    title="Of Fire",
    kind="summa",
    subject=PlanSubject(art="ignem"),
    quality=9,
    level=12,
    language="Latin",
    character_id=FLAMMA.id,
)
AFTER = "stage_after_apprenticeship"
CREATING = replace(
    FLAMMA,
    id="ch-creating",
    name="Creating",
    play_state="In Creation",
    year_of_birth=1190,
    apprenticed_at=10,
    abilities=(RHINE,),
    spells=(PILUM,),
    virtues_and_flaws=(
        TakenEntry(id="vf_the_gift", copy_id="c-gift"),
        TakenEntry(id="vf_hermetic_magus", copy_id="c-magus"),
        BLOCK,
    ),
    creation_ledger=(
        CreationSpend(budget=LATER, target=RHINE.id, detail=RHINE.detail, amount=5),
        CreationSpend(budget=SPELLS, buys="spells", target=PILUM.id, amount=20),
        LabSeasons(budget=AFTER, age=26, seasons=1),
    ),
)
MYTHIC = Character(
    id="ch-mythic", name="Mythic", type="Mythic Companion", play_state="In Creation"
)
ABANDONED = Character(
    id="ch-abandoned",
    name="Abandoned",
    play_state="In Creation",
    year_of_birth=1198,
    apprenticed_at=10,
    virtues_and_flaws=(
        TakenEntry(id="vf_the_gift", copy_id="c-gift"),
        TakenEntry(id="vf_abandoned_apprentice", copy_id="c-abandoned"),
    ),
)
#: In Play, able to learn more Hermetic magic, and with a Magical Focus.
STUDIES = replace(
    FLAMMA,
    id="ch-studies",
    spells=(PILUM,),
    virtues_and_flaws=(
        *FLAMMA.virtues_and_flaws,
        *MAY_CAST,
        TakenEntry(id="vf_major_magical_focus", copy_id="c-focus"),
    ),
)
LONG_AGO = SagaDate(year=1220, month=2, day=1)
NIGHT = DayRating(rating=5, day_kind="night")
DELL = Place(
    id="dell",
    name="The Dell",
    auras=(
        Aura(realm="faerie", rating=2, day_ratings=(NIGHT,)),
        Aura(realm="divine", rating=3),
    ),
)
MARKET = CalendarEntry(
    id="market",
    name="Market",
    known=True,
    recurrence=Recurrence(recurs="yearly", month=9, day=29),
    day_kind="neither",
)
VIGIL = replace(MARKET, id="vigil", name="Vigil", known=False)
#: Hurt, tired and sure to sleep badly, with a wound to roll for.
HURT = replace(
    FLAMMA,
    id="ch-hurt",
    wounds=(
        replace(wound("Incapacitating"), day_taken=LONG_AGO, interval_from=LONG_AGO),
    ),
    short_term_fatigue=1,
    virtues_and_flaws=(
        TakenEntry(id="vf_night_terrors", copy_id="c-terrors"),
        TakenEntry(id="vf_reserves_of_strength", copy_id="c-reserves"),
    ),
    reserves_on=True,
)
RUN = tuple(
    SeasonPlan(
        id=f"plan-{season}",
        character_id=HURT.id,
        year=1220,
        season=season,
        activity=STUDY,
        run_id="run",
    )
    for season in ("Summer", "Autumn")
)
DEAD = replace(FLAMMA, id="ch-dead", dead_on=LONG_AGO, death_cause="injury")
ASKED = TeachingRequest(
    id="request-1",
    student_id=HURT.id,
    teacher_id=DEAD.id,
    year=1220,
    season="Summer",
    activity=replace(STUDY, name="taught"),
)
AWAY = Covenant(id="cov-away", name="Away", known=True, place_id=DELL.id)
BOUND = replace(
    FLAMMA,
    id="ch-bound",
    covenant_id=AWAY.id,
    virtues_and_flaws=(
        TakenEntry(
            id="vf_bound_to_realm",
            copy_id="c-bound",
            choices=(Chosen(blank="realm", value="faerie"),),
        ),
    ),
)
CAST = (PLAYED, CREATING, MYTHIC, ABANDONED, STUDIES)
#: Known by name alone to every player.
HIDDEN = Character(id="ch-hidden", name="Isolde", play_state="In Play")
#: Whose years before play are planned season by season.
JOCOSA = Character(
    id="ch-jocosa",
    name="Jocosa",
    type="companion",
    play_state="In Creation",
    year_of_birth=1210,
    seasons_start_age=5,
    abilities=(AbilityXp(id="ab_awareness", xp=15),),
)
FIRST = SeasonPlan(
    id="plan-first",
    character_id=JOCOSA.id,
    year=1215,
    season="Spring",
    activity=Activity(
        name="exposure", subjects=(PlanSubject(ability_id="ab_awareness"),)
    ),
)


def _form_classes() -> Iterator[type[Any]]:
    """Every form a page may open: each dataclass of `armarius.port` that has a
    `request` of its own."""
    for found in pkgutil.walk_packages(armarius.port.__path__, "armarius.port."):
        module = importlib.import_module(found.name)
        for each in vars(module).values():
            if (
                inspect.isclass(each)
                and each.__module__ == module.__name__
                and is_dataclass(each)
                and inspect.isfunction(getattr(each, "request", None))
            ):
                yield each


def _form_functions() -> list[Callable[..., FormRequest[Any] | None]]:
    """Every form the port gives a page as a plain function."""
    given = (getattr(armarius.port, name) for name in armarius.port.__all__)
    return [
        each
        for each in given
        if inspect.isfunction(each)
        and str(inspect.signature(each).return_annotation).startswith("FormRequest")
    ]


def _made(form: type[Any], values: Mapping[str, tuple[Any, ...]]) -> Iterator[Any]:
    """The form about each thing `values` has for its fields, by the field's
    name, or by its class and name where two forms mean different things."""
    tried: dict[str, tuple[Any, ...]] = {}
    for field in fields(form):
        named = f"{form.__name__}.{field.name}"
        said = values.get(named, values.get(field.name))
        if said is not None:
            tried[field.name] = said
        elif field.default is MISSING:
            raise AssertionError(f"Say in `values` what {named} may be.")
    for picked in itertools.product(*tried.values()):
        yield form(**dict(zip(tried, picked, strict=True)))


def test_every_form_asks_only_what_a_wire_can_carry(tmp_path: Path) -> None:
    """What each form in the port asks round-trips through JSON, whoever it is
    asked of. A form added later is found here, and fails until it is opened."""
    path = new_saga(
        tmp_path, KNOWN, DELL, MARKET, VIGIL, *CAST, HIDDEN, ON_FIRE, JOCOSA, FIRST
    )
    with SagaStore.open(path) as store, store.write() as tx:
        tx.disclose(Disclosure(record_id=HIDDEN.id, player_id=TROUPE))
    marsh = pack(tmp_path, MARSH_BORN, FEN_LORE, PACK_TRADITION)
    with_sources(
        path,
        tmp_path,
        ("PP", "Practice Pack", marsh),
        ("VA", "Vale", pack(tmp_path, {**FEN_LORE, "id": "vale:lore"}, name="vale")),
    )
    (tmp_path / "hurt").mkdir()
    # One whose date hasn't moved, so that a roll still waits in it.
    still = new_saga(tmp_path / "hurt", HURT, DEAD, ASKED, *RUN)
    (tmp_path / "ends").mkdir()
    # One whose season ends tonight, in no aura that keeps them well.
    ends = replace(INFO, date=last_night(season_of(INFO.date)), who_rolls="allowed")
    ends = new_saga(tmp_path / "ends", DELL, AWAY, BOUND, info=ends)
    with (
        writer_on(path) as writer,
        SagaReader.open(path) as saga,
        SagaReader.open(still) as hurt,
        SagaReader.open(ends) as ending,
    ):
        assert isinstance(
            writer.submit(
                SetWhoRolls(actor=Desk(), instead_of="app", who_rolls="allowed")
            ).result(10),
            Applied,
        )
        typed = AddDiaryEntry(
            actor=Desk(), character_id=FLAMMA.id, date=saga.info().date, words="Ill."
        )
        assert isinstance(writer.submit(typed).result(10), Applied)
        (line,) = (each.typed for each in saga.diary() if each.typed)
        tonight, counted = replace(saga.info().date, night=True), saga.change_counter
        fallen = Advance(actor=Desk(), read=WholeSaga(counted), target=tonight)
        assert isinstance(writer.submit(fallen).result(10), Applied)
        catalog = played(writer, path)
        first = saga.saga_sources()[0]
        rule = first.entries[0].id
        fell = Roll(
            breakdown=Breakdown(total_kind="personality", lines=()),
            die=Die(mode="stress", faces=(6,)),
            asked_mode="stress",
        )
        values: dict[str, tuple[Any, ...]] = {
            "target": (days_later(tonight, 1),),
            "asks": (True, False),
            "day": (None, tonight),
            "ends": (season_of(tonight),),
            "began": (tonight,),
            "until": (SeasonYear("Winter", 1221), SeasonYear("Winter", 1239)),
            "own_dice": (False,),
            "season": (SeasonYear("Summer", 1220), season_of(tonight)),
            "later": (True, False),
            "changes": ((), ("plan-Summer",), ("plan-Summer", "plan-Autumn")),
            "repeats": (True, False),
            "moved_at": (saga.undoable_at,),
            "wound_id": ("w-1",),
            "level": (None, "Medium"),
            "to": ("all", FatigueLost(1, 0)),
            "toggle": ("not_resting", "reserves"),
            "on": (True, False),
            "conditions": (None,),
            "met": (True, False),
            "EditEntryForm.entry_id": (MARKET.id,),
            "DeleteEntryForm.entry_id": (MARKET.id,),
            "RevealEntryForm.entry_id": (VIGIL.id,),
            "EditDiaryEntryForm.entry_id": (line.id,),
            "MoveDiaryEntryForm.entry_id": (line.id,),
            "HideEntryForm.entry_id": (MARKET.id,),
            "character_id": tuple(who.id for who in (*CAST, HURT, DEAD, BOUND)),
            "ForgetNameForm.character_id": (HIDDEN.id,),
            "SeasonBySeasonForm.character_id": (JOCOSA.id,),
            "start_age": (None,),
            "PlanBeforeForm.character_id": (JOCOSA.id,),
            "PlanBeforeForm.season": (SeasonYear("Spring", 1215),),
            "DropBeforeForm.character_id": (JOCOSA.id,),
            "DropBeforeForm.season": (SeasonYear("Spring", 1215),),
            "TeacherScoresForm.year": (1200,),
            "uses": ((PlanSubject(ability_id="ab_awareness"), None),),
            "player_id": (TROUPE,),
            "copy_id": (BLOCK.copy_id,),
            "secret_id": ("s-1",),
            "item_id": (FLAMMA.gear[0].id,),
            "GoalForm.goal_id": ("", "go-1"),
            "goal_id": ("go-1",),
            "lot_id": (PLAYED.raw_vis[0].id,),
            "taint": (PLAYED.tainted_vis_used[0].taint,),
            "book_id": (ON_FIRE.id,),
            "lesson_request_id": (ASKED.id,),
            "answer": ("Accept", "Decline", "Withdraw"),
            "AskForLessonForm.character_id": (HURT.id,),
            "teacher_id": (DEAD.id,),
            "activity": (ASKED.activity,),
            "place": ("in_hand",),
            "place_id": (DELL.id,),
            "SecretForm.secret_id": ("", "s-1"),
            "reveal": (True, False),
            "stage": (LATER, SPELLS, "stage_native_language", AFTER),
            "DeleteLabYearForm.age": (26,),
            "ability": (RHINE.id,),
            "ability_id": (RHINE.id, "ab_awareness"),
            "detail": ("", RHINE.detail),
            "new": (True, False),
            "DeleteSpellForm.spell": (PILUM, PILUM.id),
            "EditSpellForm.spell": (PILUM,),
            "version": (1,),
            "SetScoreForm.name": ("stamina",),
            "score": (2,),
            "picture": (None,),
            "folder": (tmp_path,),
            "childhood": ("childhood_exploring",),
            "quick_start_id": ("quick_martial", "quick_spirit_votary"),
            "QuickStartForm.name": ("Morwen",),
            "covenant_id": (None,),
            "kind": ("virtue", "flaw"),
            "AddHouseRuleForm.kind": (None, "spell", "weapon", "armor"),
            "play_state": ("In Creation", "In Play"),
            "trait": (None, BRAVE),
            "TraitRollForm.trait": ("", BRAVE.name),
            "reputation": (None, FAMED),
            "DeleteTraitForm.trait": (BRAVE,),
            "DeleteReputationForm.reputation": (FAMED,),
            "ReputationRollForm.reputation": ("", FAMED.content),
            "source_id": (first.id,),
            "in_play": (True, False),
            "entry_id": (rule,),
            "EditTraditionForm.entry_id": ("practice:pack_wardens",),
            "ConfirmHouseRuleEdit.name": ("Marsh-Born",),
            "ConfirmTraditionEdit.name": ("Pack Wardens",),
            "is_virtue": (True,),
            "names": (("Flamma",),),
            "command": (
                SaveHouseRule(actor=Desk(), source_id=first.id, draft=NIGHT_LORE),
            ),
            "PackForm.name": ("practice", "unseen"),
            "entries": ((SourceEntry(id=rule, entry=json.dumps(MARSH_BORN)),),),
            "tradition_id": ("tradition_beast_masters",),
            "offered": (True, False),
            "ToggleRuleForm.key": ("stress_dice",),
            "ToggleRuleForm.on": (True, False),
            "SagaDefaultForm.group": ("magi", "companions", "grogs"),
            "preset": (SavedSagaSettings(saved_on="2026-12-28"),),
            "EnteredDiceForm.title": ("Brave: Flamma",),
            "EnteredDiceForm.command": (
                RollPersonality(
                    actor=Desk(),
                    read=RecordsRead({FLAMMA.id: 1}),
                    character_id=FLAMMA.id,
                    trait=BRAVE.name,
                    ease_factor=6,
                ),
            ),
            "EnteredDiceForm.outcome": (
                RollOutcome(
                    title="Brave: Flamma",
                    added="Brave +2",
                    held="It holds.",
                    failed="It fails.",
                    botched="A botch.",
                ),
            ),
            "heading": ("Import Events",),
            "source_title": ("our events",),
            "events": (
                (
                    ReadEvent(
                        name="Michaelmas",
                        day_kind="holy_day",
                        recurrence=Recurrence(recurs="yearly", month=9, day=29),
                    ),
                ),
            ),
            "rolls": ((("r-1", fell),),),
            "made": (RecoveredRoll(character_id=FLAMMA.id, rolls=(("r-1", fell),)),),
            "alive": ((DEAD.id,),),
        }
        asked_in = (saga, hurt, ending)
        unopened = set[str]()
        for form in _form_classes():
            name = f"{form.__module__}.{form.__name__}"
            unopened.add(name)
            for made in _made(form, values):
                each = (made.request(at, DESKTOP, catalog) for at in asked_in)
                asks = next(filter(None, each), None)
                if asks is not None:
                    unopened.discard(name)
                    _assert_json_roundtrip(asks.asked(), name)
        asked_for: dict[str, Any] = {
            "info": saga.info(),
            "saga": saga,
            "viewer": DESKTOP,
            "character_id": CREATING.id,
            "stage_id": LATER,
            "source_id": first.id,
            "catalog": catalog,
            "typed": None,
            "age": None,
            "preset": SavedSagaSettings(saved_on="2026-12-28"),
            "name": "Matrix",
        }
        functions = _form_functions()
        for made_by in functions:
            needed = inspect.signature(made_by).parameters
            request = made_by(**{name: asked_for[name] for name in needed})
            assert request is not None, made_by.__name__
            _assert_json_roundtrip(request.asked(), made_by.__name__)
    assert unopened == set()


def test_what_a_tick_asks_holds_no_callables(tmp_path: Path) -> None:
    """What ticking an entry asks round-trips through JSON too, and a
    `several` question without a `tick` builder is rejected."""
    path = new_saga(tmp_path, KNOWN, CREATING)
    with SagaReader.open(path) as reader:
        add_virtues = AddVirtuesForm(
            character_id=CREATING.id, kind="virtue", play_state="In Creation"
        ).request(reader, DESKTOP, CATALOG)
        edit_block = EditVirtueForm(
            character_id=CREATING.id, copy_id=BLOCK.copy_id
        ).request(reader, DESKTOP, CATALOG)

    listing = SectionView(
        key="items",
        title="Items",
        columns=("Item",),
        entries=(Entry(key="a", cells=("A",)),),
    )
    missing_tick = FormRequest[dict[str, Answer]](
        title="Missing Tick",
        asks=lambda _: Asked(
            questions=(
                Question(
                    key="k", label="Items", kind="several", now=(), listing=listing
                ),
            )
        ),
        build=dict,
    )
    with pytest.raises(ValueError, match="nothing to tick"):
        missing_tick.asked()

    assert add_virtues is not None
    sub = add_virtues.tick_request({}, "entries", "vf_puissant_ability", ())
    _assert_json_roundtrip(sub.asked(), "AddVirtuesForm.tick.asked")
    assert edit_block is not None
    craft = edit_block.tick_request(
        {"abilities": "named"}, "abilities in it", "ab_craft", ()
    )
    _assert_json_roundtrip(craft.asked(), "EditVirtueForm.tick.asked")
