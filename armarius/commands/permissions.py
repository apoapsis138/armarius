"""Who may ask for each Command (ADR 0015, ADR 0048).

Pattern: a declarative permission table, a plain dict. The writer asks it
inside the Command's transaction, so a rule judges the saga the change would
land on. It fails closed: a Command with no row is refused to everyone, the
host's desktop included.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping
from typing import Never, cast

from ..records import (
    Book,
    CalendarEntry,
    Character,
    Covenant,
    Place,
    Record,
    TeachingRequest,
)
from ..seats import DESKTOP, FIELDS, Viewer, may_take, seen, typed_acts
from ..store import SagaReads
from .abilities import RollAbility
from .books import AddBook, DeleteBook, EditBook, GiveBook
from .bound import BoundRoll
from .calendar_entries import (
    AddCalendarEntry,
    DeleteCalendarEntry,
    EditCalendarEntry,
    HideCalendarEntry,
    RevealCalendarEntry,
)
from .casting import CastSpell
from .command import SagaCommand
from .conditions import AddCondition, DeleteCondition, EditCondition, SetConditions
from .confidence import AwardConfidence, RaiseConfidenceScore, SpendConfidence
from .creation import (
    BuyCharacteristics,
    ChooseHouse,
    ChooseMythicKind,
    ChooseTradition,
    CreationCommand,
    FinishCreation,
)
from .creation_seasons import (
    LowerTeacherScores,
    PlanSeasonBefore,
    SetSeasonsStartAge,
)
from .dates import Advance, AdvanceSeason, RunDowntime, SetDate, UndoAdvance
from .decided_rolls import ConfirmDecidedRoll
from .deeds import NoteDeed
from .deleting import Delete
from .diary_entries import (
    AddDiaryEntry,
    EditDiaryEntry,
    PutBackDiaryEntry,
    RemoveDiaryEntry,
)
from .disclosing import ForgetName
from .edits import Create, Put, SetPortrait
from .experience import (
    DeclareLabSeasons,
    RefundCreationXp,
    RenameAbility,
    SetCreationXp,
    SpendCreationXp,
    TakeStartingSpell,
    TakeStartingSpells,
)
from .fatigue import (
    DrawOnReserves,
    FatigueRoll,
    Rest,
    RestEveryone,
    SetFatigueMarks,
)
from .gear import GiveGear
from .goals import AddGoal, EditGoal, RemoveGoal
from .hermetic_background import EditHermeticBackground
from .house_rules import (
    DeleteHouseRule,
    MoveHouseRules,
    SaveHouseRule,
    SaveTraditionAndJoin,
)
from .personality import RollPersonality, RollReputation
from .places import AddPlace, DeletePlace, EditPlace, HidePlace, RevealPlace
from .raw_vis import (
    AddRawVis,
    DeleteRawVis,
    EditRawVis,
    GiveRawVis,
    SetTaintedVisUsed,
)
from .recovery import OverdidIt, RecoveryRoll, SetMagicalAid, SetMedics
from .reserves import StopDrawingOnReserves
from .rolling import LatestRoll, RollCommand
from .season_plans import DaysAway, PlanSeason, SetDefaultPlan
from .sleep import RollTonightsSleep
from .sources import (
    AddEmptySource,
    AddEventsSource,
    AddSource,
    EditSource,
    RemoveSource,
    ReplaceSource,
    SwitchSource,
    SwitchTradition,
)
from .study_path import PlanPath
from .switches import (
    ApplySagaSettings,
    EditSaga,
    SetAuraChanges,
    SetMedallionStyle,
    SetSagaDefault,
    SetWhoRolls,
    SwitchRule,
)
from .taking import ChangeVirtuesAndFlaws, DropVirtueOrFlaw
from .teaching_requests import (
    AcceptRequest,
    AskForLesson,
    DeclineRequest,
    WithdrawRequest,
)
from .templates import CreateAndTake, CreateFromTemplate
from .vis_hunger import ConsumeVisPawn
from .wounds import (
    AggravateLingeringInjury,
    RecordWound,
    RemoveWound,
    SetDeathProphecyMet,
    SetEpitaph,
    TakeBackDeath,
)

#: Whether the viewer may ask for the Command, on the saga as it stands.
#: Each takes its own kind of Command, so it is only called as the table pairs them.
Rule = Callable[[Viewer, Never, SagaReads], bool]


def _a_storyguide(viewer: Viewer, _: SagaCommand, __: SagaReads) -> bool:
    return viewer.role == "storyguide"


def _host_only(viewer: Viewer, _: SagaCommand, __: SagaReads) -> bool:
    return viewer == DESKTOP


def _edits_change(kind: type[Record]) -> bool:
    """Whether a plain edit changes anything of that kind. One it changes
    nothing of is made and changed by Commands of its own."""
    shape = FIELDS.get(kind)
    return shape is not None and any(
        each.change is not None for each in shape.fields.values()
    )


def _may_create(viewer: Viewer, asked: Create, _: SagaReads) -> bool:
    """A storyguide creates a record they will run (unassigned or theirs);
    a player creates a character they or the whole troupe will play."""
    new = asked.record
    if not _edits_change(type(new)):
        return False
    return viewer.runs(new) or viewer.plays(new)


def _may_make_their_own(
    viewer: Viewer, _: CreateFromTemplate | CreateAndTake, __: SagaReads
) -> bool:
    """Whoever may make a character of their own, since neither has a say in
    who plays the one it makes."""
    return viewer.role == "storyguide" or viewer.is_named_player


def _may_put(viewer: Viewer, asked: Put, saga: SagaReads) -> bool:
    """A storyguide puts what they run, and only a record's own storyguide
    hands it on: one nobody runs can be taken, not given. A player puts
    a character they play, and who plays it stays the same. An id the saga hasn't got
    or that they can't read is refused alike."""
    new, stored = asked.record, seen(viewer, saga, asked.record.id)
    if (
        stored is None
        or not _edits_change(type(new))
        or type(stored.record) is not type(new)
    ):
        return False
    held = stored.record
    if viewer.runs(held):
        return held.storyguide_id == viewer.id or viewer.runs(new)
    if not isinstance(held, Character) or not isinstance(new, Character):
        return False
    return viewer.plays(held) and new.owner == held.owner


def _may_act_for(
    viewer: Viewer,
    asked: AddCondition
    | AddDiaryEntry
    | AddGoal
    | AddRawVis
    | AggravateLingeringInjury
    | AskForLesson
    | ConsumeVisPawn
    | CreationCommand
    | DeleteCondition
    | DeleteRawVis
    | DrawOnReserves
    | EditCondition
    | EditDiaryEntry
    | EditGoal
    | EditHermeticBackground
    | EditRawVis
    | FinishCreation
    | GiveGear
    | GiveRawVis
    | LatestRoll
    | PlanPath
    | PlanSeason
    | PlanSeasonBefore
    | PutBackDiaryEntry
    | RecordWound
    | RemoveDiaryEntry
    | RemoveGoal
    | Rest
    | RollCommand
    | SetSeasonsStartAge
    | SetConditions
    | SetFatigueMarks
    | SetMagicalAid
    | SetMedics
    | SetPortrait
    | SetEpitaph
    | SpendConfidence,
    saga: SagaReads,
) -> bool:
    """Whoever runs or plays the character, reading them not being enough."""
    stored = seen(viewer, saga, asked.character_id)
    if stored is None or not isinstance(stored.record, Character):
        return False
    return viewer.standing(stored.record) != "anyone"


def _may_advance_season(viewer: Viewer, asked: AdvanceSeason, _: SagaReads) -> bool:
    """A storyguide, and the host desktop alone with the faces of its dice."""
    return viewer.role == "storyguide" and (not asked.entered or viewer == DESKTOP)


def _may_change_typed(
    viewer: Viewer,
    asked: EditDiaryEntry | PutBackDiaryEntry | RemoveDiaryEntry,
    saga: SagaReads,
) -> bool:
    """Whoever runs or plays the character, as `typed_acts` has it of this entry.
    One of Armarius's own, one in another Diary and one that isn't there are refused
    as somebody else's is."""
    if not _may_act_for(viewer, asked, saga):
        return False
    entry = saga.typed_entry(asked.character_id, asked.entry_id)
    if entry is None or entry.typed is None:
        return False
    may = typed_acts(
        viewer, entry.actor, entry.typed.removed, by_player=entry.as_player
    )
    match asked:
        case EditDiaryEntry():
            return may.edit
        case RemoveDiaryEntry():
            return may.remove
        case PutBackDiaryEntry():
            return may.put_back


def _may_roll(viewer: Viewer, asked: RollCommand, saga: SagaReads) -> bool:
    """Whoever runs or plays the character, and only their storyguide where the
    amount is the storyguide's to pick (DE p. 92, Luck). Entered dice faces are
    accepted from the host desktop alone."""
    if asked.entered is not None and viewer != DESKTOP:
        return False
    if asked.picked_amounts:
        return _runs_the_character(viewer, asked, saga)
    return _may_act_for(viewer, asked, saga)


def _may_roll_sleep(viewer: Viewer, asked: RollTonightsSleep, saga: SagaReads) -> bool:
    """As any roll, but the storyguide alone says what recent events take from
    it (DE p. 138)."""
    if asked.events and not _runs_the_character(viewer, asked, saga):
        return False
    return _may_roll(viewer, asked, saga)


def _may_change_vis(
    viewer: Viewer, asked: AddRawVis | EditRawVis, saga: SagaReads
) -> bool:
    """Whoever runs or plays the character, but their storyguide alone says
    anything of a Taint, that there is none included."""
    if asked.mark is not None and not _runs_the_character(viewer, asked, saga):
        return False
    return _may_act_for(viewer, asked, saga)


def _may_edit_background(
    viewer: Viewer, asked: EditHermeticBackground, saga: SagaReads
) -> bool:
    """Whoever runs or plays the magus, but their storyguide alone says which
    magus in the saga trained them, or who holds their voting sigil."""
    links = asked.parens is not None and asked.parens.character_id is not None
    if links or asked.sigil_holder_id is not None:
        return _runs_the_character(viewer, asked, saga)
    return _may_act_for(viewer, asked, saga)


def _may_plan_season(viewer: Viewer, asked: PlanSeason, saga: SagaReads) -> bool:
    """Whoever runs or plays the character, but their storyguide alone says that
    they are away or need not work. A teacher planned along with them is asked
    about as anyone is, in the same way."""
    if asked.ruling is not None and not _runs_the_character(viewer, asked, saga):
        return False
    plans_both = asked.teaches is not None and asked.teacher_id is not None
    if asked.teacher_ruling is not None and not plans_both:
        return False
    if plans_both and not _may_plan_season(viewer, asked.teachers_half(), saga):
        return False
    return _may_act_for(viewer, asked, saga)


def _may_plan_before(viewer: Viewer, asked: PlanSeasonBefore, saga: SagaReads) -> bool:
    """Whoever runs or plays the character, but what is their storyguide's to rule
    of a season is theirs alone."""
    if asked.ruling is not None:
        return _runs_the_character(viewer, asked, saga)
    return _may_act_for(viewer, asked, saga)


def _may_plan_path(viewer: Viewer, asked: PlanPath, saga: SagaReads) -> bool:
    """Whoever may plan each season of it, or ask for its lesson, alone."""
    return _may_act_for(viewer, asked, saga) and all(
        _may_plan_season(viewer, each, saga)
        if isinstance(each, PlanSeason)
        else _may_act_for(viewer, each, saga)
        for each in asked.parts
    )


def _runs_the_character(
    viewer: Viewer,
    asked: AddRawVis
    | AwardConfidence
    | ConfirmDecidedRoll
    | Delete
    | EditHermeticBackground
    | EditRawVis
    | ForgetName
    | LowerTeacherScores
    | NoteDeed
    | PlanSeason
    | PlanSeasonBefore
    | RaiseConfidenceScore
    | RemoveWound
    | RollCommand
    | SaveTraditionAndJoin
    | SetDeathProphecyMet
    | SetTaintedVisUsed
    | SetDefaultPlan
    | TakeBackDeath,
    saga: SagaReads,
) -> bool:
    """The character's own storyguide alone, whoever plays them."""
    stored = seen(viewer, saga, asked.character_id)
    if stored is None or not isinstance(stored.record, Character):
        return False
    return viewer.runs(stored.record)


def _runs_everyone_away(viewer: Viewer, asked: DaysAway, saga: SagaReads) -> bool:
    """Only who runs every one of them, and in the same words when one isn't
    there as when another storyguide runs them."""
    found = [seen(viewer, saga, each.character_id) for each in asked.who]
    return viewer.role == "storyguide" and all(
        each is not None
        and isinstance(each.record, Character)
        and viewer.runs(each.record)
        for each in found
    )


def _may_add_for_storyguides(
    viewer: Viewer, asked: AddCalendarEntry | AddPlace, _: SagaReads
) -> bool:
    """A storyguide, for themselves or for every storyguide."""
    return viewer.role == "storyguide" and asked.storyguide_id in ("", viewer.id)


def _runs_the_entry(
    viewer: Viewer,
    asked: DeleteCalendarEntry
    | EditCalendarEntry
    | HideCalendarEntry
    | RevealCalendarEntry,
    saga: SagaReads,
) -> bool:
    """A storyguide who runs the Calendar entry. One they can't read is
    refused as one that isn't there."""
    stored = seen(viewer, saga, asked.entry_id)
    if stored is None or not isinstance(stored.record, CalendarEntry):
        return False
    return viewer.runs(stored.record)


def _runs_the_place(
    viewer: Viewer,
    asked: DeletePlace | EditPlace | HidePlace | RevealPlace,
    saga: SagaReads,
) -> bool:
    """A storyguide who runs the Place. One they can't read is refused as one
    that isn't there."""
    stored = seen(viewer, saga, asked.place_id)
    if stored is None or not isinstance(stored.record, Place):
        return False
    return viewer.runs(stored.record)


def _has_say_over(viewer: Viewer, saga: SagaReads, holder_id: str) -> bool:
    """Whoever runs or plays a character, or runs a covenant, has a say over its
    books and its requests. One they can't read is refused as one that isn't there."""
    stored = seen(viewer, saga, holder_id)
    if stored is None or not isinstance(stored.record, Character | Covenant):
        return False
    return viewer.standing(stored.record) != "anyone"


def _may_add_book(viewer: Viewer, asked: AddBook, saga: SagaReads) -> bool:
    return _has_say_over(viewer, saga, asked.holder_id)


def _may_change_book(
    viewer: Viewer, asked: DeleteBook | EditBook | GiveBook, saga: SagaReads
) -> bool:
    """Whoever has a say over its holder's books, and over those of whoever an
    edit hands it on to. A gift's receiver is for `GiveBook` to refuse. A book they
    can't read is refused as one that isn't there."""
    stored = seen(viewer, saga, asked.book_id)
    if stored is None or not isinstance(stored.record, Book):
        return False
    return _has_say_over(viewer, saga, stored.record.holder_id) and (
        not isinstance(asked, EditBook) or _has_say_over(viewer, saga, asked.holder_id)
    )


def _request(viewer: Viewer, saga: SagaReads, asked_id: str) -> TeachingRequest | None:
    """None alike for one they can't read and one that isn't there."""
    stored = seen(viewer, saga, asked_id)
    if stored is None or not isinstance(stored.record, TeachingRequest):
        return None
    return stored.record


def _may_withdraw(viewer: Viewer, asked: WithdrawRequest, saga: SagaReads) -> bool:
    """Whoever runs or plays the student who asked."""
    request = _request(viewer, saga, asked.lesson_request_id)
    return request is not None and _has_say_over(viewer, saga, request.student_id)


def _may_answer(
    viewer: Viewer, asked: AcceptRequest | DeclineRequest, saga: SagaReads
) -> bool:
    """Whoever runs or plays the teacher who was asked: not the student's player,
    even one who can read the teacher."""
    request = _request(viewer, saga, asked.lesson_request_id)
    return (
        request is not None
        and request.teacher_id is not None
        and _has_say_over(viewer, saga, request.teacher_id)
    )


def _may_take(
    viewer: Viewer,
    asked: DropVirtueOrFlaw | ChangeVirtuesAndFlaws | ChooseTradition,
    saga: SagaReads,
) -> bool:
    stored = seen(viewer, saga, asked.character_id)
    if stored is None or not isinstance(stored.record, Character):
        return False
    return may_take(viewer.standing(stored.record), stored.record.play_state)


def permits(rule: Rule, viewer: Viewer, command: SagaCommand, saga: SagaReads) -> bool:
    """`rule`'s answer on `command`, the kind it was listed for."""
    made = cast("Callable[[Viewer, SagaCommand, SagaReads], bool]", rule)
    return made(viewer, command, saga)


PERMISSIONS: Mapping[type[SagaCommand], Rule] = {
    Create: _may_create,
    CreateFromTemplate: _may_make_their_own,
    CreateAndTake: _may_make_their_own,
    Put: _may_put,
    Delete: _runs_the_character,
    SetPortrait: _may_act_for,
    Advance: _a_storyguide,
    AdvanceSeason: _may_advance_season,
    RunDowntime: _a_storyguide,
    SetDate: _a_storyguide,
    UndoAdvance: _a_storyguide,
    SwitchRule: _a_storyguide,
    EditSaga: _a_storyguide,
    SetAuraChanges: _a_storyguide,
    SetSagaDefault: _a_storyguide,
    DaysAway: _runs_everyone_away,
    SetMedallionStyle: _a_storyguide,
    SetWhoRolls: _host_only,
    ApplySagaSettings: _host_only,
    AddSource: _a_storyguide,
    AddEmptySource: _a_storyguide,
    AddEventsSource: _a_storyguide,
    EditSource: _a_storyguide,
    SwitchSource: _a_storyguide,
    SwitchTradition: _a_storyguide,
    ReplaceSource: _a_storyguide,
    RemoveSource: _a_storyguide,
    SaveHouseRule: _a_storyguide,
    SaveTraditionAndJoin: _runs_the_character,
    DeleteHouseRule: _a_storyguide,
    MoveHouseRules: _a_storyguide,
    BuyCharacteristics: _may_act_for,
    ChooseHouse: _may_act_for,
    ChooseMythicKind: _may_act_for,
    ChooseTradition: _may_take,
    SpendCreationXp: _may_act_for,
    SetCreationXp: _may_act_for,
    RefundCreationXp: _may_act_for,
    RenameAbility: _may_act_for,
    TakeStartingSpell: _may_act_for,
    TakeStartingSpells: _may_act_for,
    DeclareLabSeasons: _may_act_for,
    FinishCreation: _may_act_for,
    DropVirtueOrFlaw: _may_take,
    ChangeVirtuesAndFlaws: _may_take,
    CastSpell: _may_roll,
    RollAbility: _may_roll,
    RollPersonality: _may_roll,
    RollReputation: _may_roll,
    FatigueRoll: _may_roll,
    DrawOnReserves: _may_act_for,
    StopDrawingOnReserves: _may_roll,
    RollTonightsSleep: _may_roll_sleep,
    AggravateLingeringInjury: _may_act_for,
    RecoveryRoll: _may_roll,
    BoundRoll: _may_roll,
    OverdidIt: _may_roll,
    SetMedics: _may_act_for,
    SetMagicalAid: _may_act_for,
    LatestRoll: _may_act_for,
    Rest: _may_act_for,
    SetFatigueMarks: _may_act_for,
    RestEveryone: _a_storyguide,
    RecordWound: _may_act_for,
    RemoveWound: _runs_the_character,
    TakeBackDeath: _runs_the_character,
    SetDeathProphecyMet: _runs_the_character,
    SetEpitaph: _may_act_for,
    SpendConfidence: _may_act_for,
    GiveGear: _may_act_for,
    AwardConfidence: _runs_the_character,
    ConfirmDecidedRoll: _runs_the_character,
    AddCondition: _may_act_for,
    EditCondition: _may_act_for,
    EditHermeticBackground: _may_edit_background,
    SetConditions: _may_act_for,
    DeleteCondition: _may_act_for,
    AddGoal: _may_act_for,
    EditGoal: _may_act_for,
    RemoveGoal: _may_act_for,
    AddDiaryEntry: _may_act_for,
    EditDiaryEntry: _may_change_typed,
    RemoveDiaryEntry: _may_change_typed,
    PutBackDiaryEntry: _may_change_typed,
    AddRawVis: _may_change_vis,
    EditRawVis: _may_change_vis,
    DeleteRawVis: _may_act_for,
    GiveRawVis: _may_act_for,
    SetTaintedVisUsed: _runs_the_character,
    ConsumeVisPawn: _may_act_for,
    RaiseConfidenceScore: _runs_the_character,
    NoteDeed: _runs_the_character,
    ForgetName: _runs_the_character,
    PlanSeason: _may_plan_season,
    PlanSeasonBefore: _may_plan_before,
    SetSeasonsStartAge: _may_act_for,
    LowerTeacherScores: _runs_the_character,
    PlanPath: _may_plan_path,
    SetDefaultPlan: _runs_the_character,
    AddCalendarEntry: _may_add_for_storyguides,
    EditCalendarEntry: _runs_the_entry,
    DeleteCalendarEntry: _runs_the_entry,
    RevealCalendarEntry: _runs_the_entry,
    HideCalendarEntry: _runs_the_entry,
    AddPlace: _may_add_for_storyguides,
    EditPlace: _runs_the_place,
    DeletePlace: _runs_the_place,
    RevealPlace: _runs_the_place,
    HidePlace: _runs_the_place,
    AskForLesson: _may_act_for,
    WithdrawRequest: _may_withdraw,
    AcceptRequest: _may_answer,
    DeclineRequest: _may_answer,
    AddBook: _may_add_book,
    EditBook: _may_change_book,
    DeleteBook: _may_change_book,
    GiveBook: _may_change_book,
}

WHO_ROLLS_HOST_ONLY = "Only the host changes who rolls the dice."

#: The Commands only the host's own app may ever ask for, and why. No seat's
#: message carries one.
HOST_ONLY_COMMANDS: Mapping[type[SagaCommand], str] = {
    SetWhoRolls: WHO_ROLLS_HOST_ONLY,
    ApplySagaSettings: "Saved saga settings live on the host's own computer.",
}

_PACK = "It carries a whole Content pack's entries, which need limits of their own."
_SOURCE = "It waits for Saga Content to be opened from a seat."
_SETTINGS = "It waits for Saga Settings to be opened from a seat."
_HOUSE_RULE = "It carries an entry's own text, which needs limits of its own."

#: The Commands a seat's role permits that no message carries yet, and why each
#: waits. One leaves the list when its message and its limits are written.
PENDING_REMOTE_WIRE: Mapping[type[SagaCommand], str] = {
    EditSaga: _SETTINGS,
    SetMedallionStyle: _SETTINGS,
    AddSource: _PACK,
    AddEventsSource: _PACK,
    ReplaceSource: _PACK,
    AddEmptySource: _SOURCE,
    EditSource: _SOURCE,
    SwitchSource: _SOURCE,
    SwitchTradition: _SOURCE,
    RemoveSource: _SOURCE,
    SaveHouseRule: _HOUSE_RULE,
    SaveTraditionAndJoin: _HOUSE_RULE,
    DeleteHouseRule: _HOUSE_RULE,
    MoveHouseRules: "It moves a list of entries, which needs a limit of its own.",
    ConfirmDecidedRoll: "It waits for an Ability to be rolled from the sheet.",
}
