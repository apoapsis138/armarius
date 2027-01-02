"""Strict pydantic wire message schemas and Command builder (ADR 0028, ADR 0048).

Every incoming wire frame is checked against `max_bytes` before UTF-8 or JSON
decoding. Every non-catalog id field is checked as a plain id and every catalog
entry id field as a catalog id (ADR 0049) at the pydantic boundary before any
Command is constructed, and the Command's `actor` is always set by the host
from the authenticated connection, never from the message.

An app opens with the protocol version it was built for, and another version
is refused before anything else the message holds is judged.
"""

from __future__ import annotations

import base64
import json
from collections.abc import Mapping
from dataclasses import replace
from typing import Annotated, Any, Final, Literal, Self, TypedDict, cast

from pydantic import (
    AfterValidator,
    BaseModel,
    BeforeValidator,
    ConfigDict,
    Field,
    PlainValidator,
    SkipValidation,
    TypeAdapter,
    ValidationError,
    model_validator,
)

from ..calendarium import SeasonYear
from ..catalog import BeingKind, BookCodes, EntryRef
from ..commands import (
    MOST_COVENANTS_TOLD,
    MOST_WORDS,
    AcceptRequest,
    AddBook,
    AddCalendarEntry,
    AddCondition,
    AddDiaryEntry,
    AddGoal,
    AddPlace,
    AddRawVis,
    Advance,
    AdvanceSeason,
    AggravateLingeringInjury,
    AskForLesson,
    AtPlace,
    AwardConfidence,
    BoundRoll,
    BuyCharacteristics,
    CastSpell,
    ChangeVirtuesAndFlaws,
    ChooseHouse,
    ChooseMythicKind,
    ChooseTradition,
    ConsumeVisPawn,
    Create,
    CreateAndTake,
    CreateFromTemplate,
    DaysAway,
    DeclareLabSeasons,
    DeclineRequest,
    Delete,
    DeleteBook,
    DeleteCalendarEntry,
    DeleteCondition,
    DeletePlace,
    DeleteRawVis,
    DrawOnReserves,
    DropVirtueOrFlaw,
    EditBook,
    EditCalendarEntry,
    EditCondition,
    EditDiaryEntry,
    EditGoal,
    EditHermeticBackground,
    EditPlace,
    EditRawVis,
    EveryCondition,
    FatigueLost,
    FatigueMarks,
    FatigueRoll,
    FinishCreation,
    ForgetName,
    GiveBook,
    GiveGear,
    GiveRawVis,
    HideCalendarEntry,
    HidePlace,
    LatestRoll,
    LowerTeacherScores,
    Move,
    NoteDeed,
    OverdidIt,
    OwnCondition,
    Parens,
    PlanSeason,
    PlanSeasonBefore,
    Put,
    PutBackDiaryEntry,
    RaiseConfidenceScore,
    RecordsRead,
    RecordWound,
    RecoveryRoll,
    RefundCreationXp,
    RefusedFor,
    RemoveDiaryEntry,
    RemoveGoal,
    RemoveWound,
    RenameAbility,
    Rest,
    RestEveryone,
    RevealCalendarEntry,
    RevealPlace,
    RollAbility,
    RollPersonality,
    RollReputation,
    RollTonightsSleep,
    RunDowntime,
    SeasonRuling,
    Seat,
    SetAuraChanges,
    SetConditions,
    SetCreationXp,
    SetDate,
    SetDeathProphecyMet,
    SetDefaultPlan,
    SetEpitaph,
    SetFatigueMarks,
    SetMagicalAid,
    SetMedics,
    SetPortrait,
    SetSagaDefault,
    SetSeasonsStartAge,
    SetTaintedVisUsed,
    SpendConfidence,
    SpendCreationXp,
    StopDrawingOnReserves,
    Stopped,
    SwitchRule,
    TaintMark,
    Take,
    TakeBackDeath,
    TakeStartingSpell,
    UndoAdvance,
    Went,
    WholeSaga,
    WithdrawRequest,
    XpSpend,
)
from ..commands.character_command import MOST_NOTE
from ..commands.rolling import RollCommand, With, WithCharacter
from ..commands.taking import MOST_CHANGES
from ..commands.writer import Request
from ..diary_lines import MOST_LONGER_TEXT, MOST_TYPED_WORDS, tidied_longer_text
from ..diary_lines import Activity as DiaryActivity
from ..records import (
    ARTS,
    DAY_KINDS,
    FIRST_YEAR,
    LAST_YEAR,
    MAX_CHOICE_LENGTH,
    MOST_BOOK_FIGURE,
    MOST_BOOK_WORDS,
    MOST_CONDITION_NAME,
    MOST_CONDITION_NOTE,
    MOST_CONDITIONS,
    MOST_COPIES,
    MOST_DAMAGE,
    MOST_DAY_NAME,
    MOST_DAYS_IN_SEASON,
    MOST_EPITAPH,
    MOST_FATIGUE,
    MOST_GEAR_QUANTITY,
    MOST_GOAL,
    MOST_GOAL_SCORE,
    MOST_GOAL_WORDS,
    MOST_PAWNS,
    MOST_PLACE_NAME,
    MOST_SEASONS_IN_RUN,
    MOST_STRESS_DIE,
    MOST_TENDED,
    MOST_VIS_USED,
    MOST_VIS_WORDS,
    SUPERNATURAL_REALMS,
    Activity,
    Art,
    Aura,
    AuraChange,
    BookKind,
    BookWork,
    Characteristic,
    CharacterType,
    Chosen,
    DayMark,
    MagicalAid,
    Medic,
    NonBlankText,
    PlaceRelation,
    PlanSubject,
    Realm,
    Record,
    Recurrence,
    SagaDate,
    ScoreThen,
    Season,
    SupernaturalRealm,
    TypedBook,
    TypedTeacher,
    WoundCause,
    WoundLevel,
    check_catalog_id,
    check_plain_id,
)
from ..rules import (
    MOST_BOTCH_ADJUSTMENT,
    MOST_DEED_XP,
    MOST_EASE_FACTOR,
    MOST_TERRIFIED,
    ActingAura,
    Breakdown,
    Cause,
    Check,
    DeedFor,
    DieMode,
    Line,
    Mark,
    Pick,
    Roll,
    StartsReputation,
    base_botch_dice,
    check_claimed,
)
from ..rules.options import RuleKey
from ..rules.seasons import DefaultGroup
from ..seats import Role, SeatView
from ..store.boundary import problem, validate_edit
from ..store.kinds import BY_NAME
from .limits import Limits
from .page_asks import Asking, read_asking
from .registry import Challenge, JoinState, JoinStatus


def _no_id(fields: dict[str, Any]) -> dict[str, Any]:
    if "id" in fields:
        raise ValueError("A record's fields must not carry its id.")
    return fields


def _check_cited(value: str) -> str:
    return NonBlankText(value).text


PlainId = Annotated[str, AfterValidator(check_plain_id)]
CatalogIdStr = Annotated[str, AfterValidator(check_catalog_id)]
CitedText = Annotated[str, AfterValidator(_check_cited)]
#: Counted once tidied, as a Command counts it.
LongerText = Annotated[
    str, AfterValidator(tidied_longer_text), Field(max_length=MOST_LONGER_TEXT)
]
PageNumber = Annotated[int, Field(ge=1)]
Claimed = Annotated[list[str], AfterValidator(check_claimed)]
RecordFields = Annotated[dict[str, Any], AfterValidator(_no_id)]
RecordKindName = Literal["covenant", "character"]
ErrorCode = Literal[
    "unauthenticated",
    "malformed",
    "revoked",
    "rate_limited",
    "oversized",
    "invalid_invite",
    "locked",
    "other_saga",
    "other_version",
    "signed_out",
    "unavailable",
]

#: The host and an app have to be built for the same one: raised by any change
#: that would leave either misunderstanding the other.
PROTOCOL_VERSION = 19

#: The bytes of a picture one message carries, in base64, all but the last.
PIECE: Final = 11 * 1024
#: The pieces of a picture sent before the first of them is answered.
PIECES_AT_ONCE = 8

#: The two apps of a connection.
Side = Literal["host", "seat"]


def _this_version(protocol: int) -> int:
    if protocol != PROTOCOL_VERSION:
        raise ValueError("Another protocol version.")
    return protocol


def _computer_name(name: str) -> str:
    """One line of plain text, since the storyguide reads it in a list."""
    if not name.isprintable() or name != name.strip():
        raise ValueError("A computer's name is one line of plain text.")
    return name


ThisVersion = Annotated[int, AfterValidator(_this_version)]
ComputerName = Annotated[
    str, Field(min_length=1, max_length=60), AfterValidator(_computer_name)
]
#: A SHA-256 hash, HMAC or scrypt digest, written in one way only.
Hex32 = Annotated[str, Field(pattern=r"^[0-9a-f]{64}$")]
#: A passcode's salt, likewise.
Hex16 = Annotated[str, Field(pattern=r"^[0-9a-f]{32}$")]
Credential = Annotated[str, Field(min_length=1, max_length=256)]


def _from_base64(said: object) -> bytes:
    if not isinstance(said, str):
        raise ValueError("A piece of a picture is base64.")
    return base64.b64decode(said, validate=True)


PictureBytes = Annotated[bytes, BeforeValidator(_from_base64), Field(max_length=PIECE)]

_STRICT = ConfigDict(extra="forbid", strict=True)


class WireProtocolError(ValueError):
    """A wire message failed size, shape, or state checks."""

    def __init__(
        self,
        code: ErrorCode,
        message: str,
        *,
        wait_seconds: int | None = None,
        older: Side | None = None,
    ) -> None:
        super().__init__(message)
        self.code: ErrorCode = code
        self.message = message
        self.wait_seconds = wait_seconds
        self.older: Side | None = older


class _WireModel(BaseModel):
    model_config = _STRICT


class _Opening(BaseModel):
    """What any version's first message says of itself, whatever else is in
    it. One without `protocol` counts as older than any version."""

    model_config = ConfigDict(extra="ignore", strict=True)

    type: Literal["redeem_invite", "get_join_status", "hello", "request_reset"]
    protocol: int = 0


class RedeemInviteMsg(_WireModel):
    type: Literal["redeem_invite"]
    protocol: ThisVersion
    invite: str = Field(min_length=1, max_length=2048)
    #: Of the Device credential the player's app made for itself.
    credential_hash: Hex32
    #: What its player calls the computer, for the storyguide.
    computer: ComputerName


class _CredentialMsg(_WireModel):
    """Any message that shows the Device credential."""

    protocol: ThisVersion
    #: The saga the Invite was for.
    saga_id: PlainId
    credential: Credential


class GetJoinStatusMsg(_CredentialMsg):
    """Asks how a redeemed Invite stands. A computer asks until it is told,
    on any connection."""

    type: Literal["get_join_status"]


class HelloMsg(_CredentialMsg):
    type: Literal["hello"]
    seat_id: PlainId


class ProveMsg(_WireModel):
    type: Literal["prove"]
    proof: Hex32


class RequestResetMsg(_CredentialMsg):
    """Says a passcode is forgotten, from a computer that was let in."""

    type: Literal["request_reset"]
    seat_id: PlainId


class StartPasscodeChangeMsg(_WireModel):
    """Asks a signed-in seat's host for a nonce to prove the old passcode
    against, as signing in does."""

    type: Literal["start_passcode_change"]
    request_id: PlainId


class ChangePasscodeMsg(_WireModel):
    """The new passcode in its scrambled form alone (ADR 0013), so whether it
    is long enough is for the player's own app to say."""

    type: Literal["change_passcode"]
    request_id: PlainId
    proof: Hex32
    salt: Hex16
    digest: Hex32


class CreateRecordMsg(_WireModel):
    """Wire message for creating a new record: carries no id field at all."""

    type: Literal["create"]
    request_id: PlainId
    kind: RecordKindName
    fields: RecordFields
    read: dict[PlainId, int] = Field(default_factory=dict)
    words: str = Field(min_length=1, max_length=MOST_WORDS)
    as_role: Role


class CreateFromTemplateMsg(_WireModel):
    """Which template, and what it leaves open. What the character has is the
    host's to copy."""

    type: Literal["create_from_template"]
    request_id: PlainId
    template_id: CatalogIdStr
    name: str = Field(min_length=1, max_length=200)
    covenant_id: PlainId | None = None
    answers: dict[PlainId, Annotated[str, Field(min_length=1, max_length=200)]] = Field(
        default_factory=dict, max_length=10
    )
    start_in_play: bool
    read: dict[PlainId, int] = Field(default_factory=dict)
    as_role: Role


class PutRecordMsg(_WireModel):
    type: Literal["put"]
    request_id: PlainId
    kind: RecordKindName
    id: PlainId
    fields: RecordFields
    read: dict[PlainId, int]
    words: str = Field(min_length=1, max_length=MOST_WORDS)
    as_role: Role


class DeleteRecordMsg(_WireModel):
    """It carries no words: the Diary's are the host's own."""

    type: Literal["delete"]
    request_id: PlainId
    kind: Literal["character"]
    id: PlainId
    read: dict[PlainId, int]
    as_role: Role


class BaseDateMsg(_WireModel):
    """A move of the date to or towards `target`, a day the calendar has."""

    request_id: PlainId
    change_counter: int = Field(ge=0)
    target: SagaDate
    as_role: Role


class AdvanceMsg(BaseDateMsg):
    type: Literal["advance"]
    #: Only the host's own desktop throws its own dice as the date moves.
    own_dice: bool = False


class SetDateMsg(BaseDateMsg):
    type: Literal["set_date"]


class AdvanceSeasonMsg(_WireModel):
    type: Literal["advance_season"]
    request_id: PlainId
    change_counter: int = Field(ge=0)
    own_dice: bool = False
    as_role: Role


class RunDowntimeMsg(_WireModel):
    """How long a run may be is the Command's to say, by the saga's own date."""

    type: Literal["run_downtime"]
    request_id: PlainId
    change_counter: int = Field(ge=0)
    season: Season
    year: int = Field(ge=FIRST_YEAR, le=LAST_YEAR)
    own_dice: bool = False
    as_role: Role


class UndoAdvanceMsg(_WireModel):
    type: Literal["undo_advance"]
    request_id: PlainId
    confirm_at: int | None = Field(default=None, ge=0)
    as_role: Role


class SwitchRuleMsg(_WireModel):
    type: Literal["switch_rule"]
    request_id: PlainId
    key: PlainId
    on: bool
    as_role: Role


#: No more than there are realms and kinds of day to pair. That no pair comes
#: twice is the command's to check.
_SaidAuraChanges = Annotated[
    list[AuraChange], Field(max_length=len(SUPERNATURAL_REALMS) * len(DAY_KINDS))
]


class SetAuraChangesMsg(_WireModel):
    type: Literal["set_aura_changes"]
    request_id: PlainId
    instead_of: _SaidAuraChanges
    changes: _SaidAuraChanges
    as_role: Role


class SetSagaDefaultMsg(_WireModel):
    type: Literal["set_saga_default"]
    request_id: PlainId
    group: DefaultGroup
    instead_of: Activity | None
    activity: Activity | None
    as_role: Role


class _WithCharacter(_WireModel):
    character_id: PlainId


class _RollChoices(_WireModel):
    """What someone rolling chooses, whatever they roll."""

    character_id: PlainId
    read: dict[PlainId, int]
    botch_adjustment: int = Field(
        default=0, ge=-MOST_BOTCH_ADJUSTMENT, le=MOST_BOTCH_ADJUSTMENT
    )
    cant_botch: bool = False
    #: The circumstances the roller says the roll is made in.
    claimed_circumstances: Claimed = Field(default_factory=list[str])
    #: Whom a roll based on social interaction is with: a kind of being, or a
    #: character. None for any other roll, and in a message that doesn't say.
    with_whom: BeingKind | _WithCharacter | None = None


class _PlacedChoices(_RollChoices):
    """A roll an aura may change. It names a Place of the saga, whose aura is
    the host's to say, or says what aura there is somewhere else."""

    place_id: PlainId | None = None
    realm: Realm | None = None
    aura: int | None = None
    in_regio: bool | None = None
    mode: DieMode

    @property
    def place(self) -> ActingAura | AtPlace:
        """ValueError for a message that says both, or neither whole."""
        said = (self.realm, self.aura, self.in_regio)
        if self.place_id is not None:
            if said != (None, None, None):
                raise ValueError("A roll at a Place says nothing of its aura.")
            return AtPlace(self.place_id)
        if self.realm is None or self.aura is None:
            raise ValueError("A roll names a Place, or a realm and its aura.")
        return ActingAura(
            realm=self.realm, rating=self.aura, in_regio=bool(self.in_regio)
        )

    @model_validator(mode="after")
    def _one_place(self) -> Self:
        _ = self.place
        return self


class CastChoices(_PlacedChoices):
    type: Literal["cast_spell"]
    spell_id: CatalogIdStr
    #: None leaves it to what is kept with the spell.
    within_focus: bool | None = None


class AbilityChoices(_PlacedChoices):
    type: Literal["roll_ability"]
    ability_id: CatalogIdStr | None = None
    detail: str = ""
    characteristic: Characteristic
    specialty: bool | None = None
    ease_factor: int | None = Field(
        default=None, ge=-MOST_EASE_FACTOR, le=MOST_EASE_FACTOR
    )

    @model_validator(mode="after")
    def _specialty_required_for_ability(self) -> AbilityChoices:
        if self.ability_id is not None and self.specialty is None:
            raise ValueError("specialty is required when ability_id is set.")
        return self


class PersonalityChoices(_RollChoices):
    type: Literal["roll_personality"]
    trait: str = Field(min_length=1)
    ease_factor: int = Field(ge=-MOST_EASE_FACTOR, le=MOST_EASE_FACTOR)


#: What fills the blanks of a Virtue or Flaw, one of which may take many
#: Abilities. The entry says which it has, and the Command refuses any other;
#: this only keeps a message small.
Choices = Annotated[list[Chosen], Field(max_length=50)]


class _GivenBy(_WireModel):
    id: CatalogIdStr
    choices: Choices = Field(default_factory=list[Chosen])


class ReputationChoices(_RollChoices):
    type: Literal["roll_reputation"]
    content: str = Field(min_length=1)
    reputation_type: CatalogIdStr
    given_by: _GivenBy | None = None
    step: int = Field(ge=-MOST_EASE_FACTOR, le=MOST_EASE_FACTOR)


class FatigueChoices(_RollChoices):
    type: Literal["fatigue_roll"]


class RecoveryChoices(_RollChoices):
    type: Literal["recovery_roll"]
    wound_id: PlainId


class BoundChoices(_RollChoices):
    type: Literal["bound_roll"]


class OverdidItChoices(_RollChoices):
    type: Literal["overdid_it"]


class StopDrawingOnReservesChoices(_RollChoices):
    type: Literal["stop_drawing_on_reserves"]


class TonightsSleepChoices(_RollChoices):
    type: Literal["roll_tonights_sleep"]
    #: Taken from the roll by the character's own storyguide alone.
    events: int = Field(default=0, ge=-MOST_TERRIFIED, le=0)


AnyRollChoices = (
    CastChoices
    | AbilityChoices
    | PersonalityChoices
    | ReputationChoices
    | FatigueChoices
    | RecoveryChoices
    | BoundChoices
    | OverdidItChoices
    | StopDrawingOnReservesChoices
    | TonightsSleepChoices
)


class CastSpellMsg(CastChoices):
    request_id: PlainId
    as_role: Role


class RollAbilityMsg(AbilityChoices):
    request_id: PlainId
    as_role: Role


class RollPersonalityMsg(PersonalityChoices):
    request_id: PlainId
    as_role: Role


class RollReputationMsg(ReputationChoices):
    request_id: PlainId
    as_role: Role


class FatigueRollMsg(FatigueChoices):
    request_id: PlainId
    as_role: Role


class RecoveryRollMsg(RecoveryChoices):
    request_id: PlainId
    as_role: Role


class BoundRollMsg(BoundChoices):
    request_id: PlainId
    as_role: Role


class OverdidItMsg(OverdidItChoices):
    request_id: PlainId
    as_role: Role


class StopDrawingOnReservesMsg(StopDrawingOnReservesChoices):
    request_id: PlainId
    as_role: Role


class RollTonightsSleepMsg(TonightsSleepChoices):
    request_id: PlainId
    as_role: Role


#: The book has no limit on points; this keeps a mistyped number out.
_MOST_POINTS = 1000
_MOST_XP = 10_000
_MOST_AGE = 1000


class _CharacterMsg(_WireModel):
    request_id: PlainId
    character_id: PlainId
    read: dict[PlainId, int]
    as_role: Role


class SpendConfidenceMsg(_CharacterMsg):
    type: Literal["spend_confidence"]
    #: The `id` of the roll's summary.
    roll_id: PlainId
    points: int = Field(ge=1, le=_MOST_POINTS)


class GetLatestRollMsg(_WireModel):
    """Asks again for a roll whose answer was lost, once reconnected."""

    type: Literal["get_latest_roll"]
    request_id: PlainId
    character_id: PlainId
    #: The `request_id` of the message that made the roll. Apps draw theirs at
    #: random, so that no two of a Player's computers use the same one.
    roll_request_id: PlainId
    as_role: Role


class AwardConfidenceMsg(_CharacterMsg):
    type: Literal["award_confidence"]
    points: int = Field(ge=1, le=_MOST_POINTS)
    difficult_task: int = Field(default=0, ge=0, le=1)
    bonus: int = Field(default=0, ge=0, le=1)


class RaiseConfidenceScoreMsg(_CharacterMsg):
    type: Literal["raise_confidence_score"]
    note: str = Field(min_length=1, max_length=MOST_NOTE)


class _DeedForMsg(_WireModel):
    type: Literal["deed_for"]
    content: str = Field(min_length=1)
    reputation_type: CatalogIdStr
    bad: bool
    general: bool = False
    xp: int = Field(default=1, ge=1, le=MOST_DEED_XP)
    lowers_old: bool = False


class _StartsReputationMsg(_WireModel):
    type: Literal["starts_reputation"]
    content: str = Field(min_length=1, max_length=MOST_NOTE)
    reputation_type: CatalogIdStr
    bad: bool
    beyond_most: bool = False


class NoteDeedMsg(_CharacterMsg):
    type: Literal["note_deed"]
    deed: str = Field(min_length=1, max_length=MOST_NOTE)
    to: Annotated[_DeedForMsg | _StartsReputationMsg, Field(discriminator="type")]


class _SaidConditionMsg(_CharacterMsg):
    name: str = Field(min_length=1, max_length=MOST_CONDITION_NAME)
    note: str = Field(default="", max_length=MOST_CONDITION_NOTE)
    last_day: SagaDate | None = None


class AddConditionMsg(_SaidConditionMsg):
    type: Literal["add_condition"]


class EditConditionMsg(_SaidConditionMsg):
    """Carries the whole Condition, so what it leaves out is emptied."""

    type: Literal["edit_condition"]
    condition_id: PlainId


class DeleteConditionMsg(_CharacterMsg):
    type: Literal["delete_condition"]
    condition_id: PlainId


class _FatigueMarksMsg(_WireModel):
    not_resting: bool
    travelling_hard: bool
    travelling_on_foot: bool
    baneful_circumstances: bool


class _OwnConditionMsg(_WireModel):
    id: PlainId | None = None
    name: str = Field(min_length=1, max_length=MOST_CONDITION_NAME)
    note: str = Field(default="", max_length=MOST_CONDITION_NOTE)
    last_day: SagaDate | None = None


class SetConditionsMsg(_CharacterMsg):
    """Carries every one, so what it leaves out is switched off or removed."""

    type: Literal["set_conditions"]
    marks: _FatigueMarksMsg
    states: list[CatalogIdStr] = Field(max_length=MOST_CONDITIONS)
    reserves_on: bool
    own: list[_OwnConditionMsg] = Field(max_length=MOST_CONDITIONS)


class _PlanSeasonMsg(_CharacterMsg):
    year: int = Field(ge=FIRST_YEAR - 1, le=LAST_YEAR)
    season: Season
    place_id: PlainId | None = None
    times: int = Field(default=1, ge=1, le=MOST_SEASONS_IN_RUN)
    until: int | None = Field(default=None, ge=1, le=MOST_GOAL)
    later: bool = False
    teacher_id: PlainId | None = None
    parma_covers_students: bool | None = None
    #: What their teacher is to give in the same seasons, from one who plans for
    #: both. The permission rule refuses it to anyone else.
    teaches: Activity | None = None
    #: What their teacher's storyguide rules of those seasons, as it is said of a
    #: season in a ruled message, and refused to the same people.
    teacher_ruling: _TeacherRulingMsg | None = None
    book_id: PlainId | None = None
    work: BookWork | None = None
    making_id: PlainId | None = None
    source_ids: tuple[PlainId, ...] | None = Field(default=None, max_length=MOST_COPIES)


class PlanSeasonMsg(_PlanSeasonMsg):
    """No activity drops what is planned. What a storyguide ruled stays as it is."""

    type: Literal["plan_season"]
    activity: Activity | None


class _TeacherRulingMsg(_WireModel):
    days_away: int = Field(ge=0, le=MOST_DAYS_IN_SEASON)
    work_excused: bool
    #: None leaves what was ruled of sharing as it was.
    shares_book: bool | None = None
    #: None leaves what was ruled of a score they stop at as it was.
    lifts_limit: bool | None = None

    @property
    def said(self) -> SeasonRuling:
        return SeasonRuling(
            days_away=self.days_away,
            work_excused=self.work_excused,
            shares_book=self.shares_book,
            lifts_limit=self.lifts_limit,
        )


class _RulingMsg(_TeacherRulingMsg):
    #: The Source Quality of an Adventure or of Practice. None leaves it as it was.
    source_quality: int | None = Field(default=None, ge=4, le=10)

    @property
    def said(self) -> SeasonRuling:
        return replace(super().said, source_quality=self.source_quality)


class PlanSeasonRuledMsg(_PlanSeasonMsg, _RulingMsg):
    """What a storyguide rules of the season too. The permission rule refuses it
    to anyone else."""

    type: Literal["plan_season_ruled"]
    activity: Activity


AnyPlanSeasonMsg = PlanSeasonMsg | PlanSeasonRuledMsg


class SetSeasonsStartAgeMsg(_CharacterMsg):
    type: Literal["set_seasons_start_age"]
    start_age: int | None = Field(ge=0, le=_MOST_AGE)
    replaces: bool


class LowerTeacherScoresMsg(_CharacterMsg):
    type: Literal["lower_teacher_scores"]
    year: int = Field(ge=FIRST_YEAR, le=LAST_YEAR)
    #: A season of spells may turn on all fifteen Arts, and on Magic Theory.
    scores: tuple[ScoreThen, ...] = Field(min_length=1, max_length=len(ARTS) + 1)


class _RulingBeforeMsg(_WireModel):
    """What a storyguide rules of a season before play, where None leaves each part
    as it was."""

    work_excused: bool | None = None
    shares_book: bool | None = None
    lifts_limit: bool | None = None
    source_quality: int | None = Field(default=None, ge=4, le=10)

    @property
    def said(self) -> SeasonRuling:
        return SeasonRuling(
            work_excused=self.work_excused,
            shares_book=self.shares_book,
            lifts_limit=self.lifts_limit,
            source_quality=self.source_quality,
        )


class PlanSeasonBeforeMsg(_CharacterMsg):
    """No activity drops what is planned."""

    type: Literal["plan_season_before"]
    year: int = Field(ge=FIRST_YEAR, le=LAST_YEAR)
    season: Season
    activity: Activity | None
    times: int = Field(default=1, ge=1, le=MOST_SEASONS_IN_RUN)
    place_id: PlainId | None = None
    teacher_id: PlainId | None = None
    book_id: PlainId | None = None
    typed_teacher: TypedTeacher | None = None
    typed_book: TypedBook | None = None
    stress_die: int | None = Field(default=None, ge=0, le=MOST_STRESS_DIE)
    botched: bool = False
    #: The permission rule refuses it to anyone but a storyguide.
    ruling: _RulingBeforeMsg | None = None


class SetDefaultPlanMsg(_CharacterMsg):
    type: Literal["set_default_plan"]
    activity: Activity | None


class AskForLessonMsg(_WireModel):
    """Only a seat's own may ask, by the permission rule, and the host alone says
    who asked."""

    type: Literal["ask_for_lesson"]
    request_id: PlainId
    character_id: PlainId
    teacher_id: PlainId
    year: int = Field(ge=FIRST_YEAR - 1, le=LAST_YEAR)
    season: Season
    activity: Activity
    as_role: Role


class _LessonRequestMsg(_WireModel):
    """Names the request by its id alone: the host reads off it who asked whom, and
    for what."""

    request_id: PlainId
    lesson_request_id: PlainId
    read: dict[PlainId, int]
    as_role: Role


class WithdrawRequestMsg(_LessonRequestMsg):
    type: Literal["withdraw_request"]


class DeclineRequestMsg(_LessonRequestMsg):
    type: Literal["decline_request"]


class AcceptRequestMsg(_LessonRequestMsg):
    type: Literal["accept_request"]


AnyLessonRequestMsg = (
    AskForLessonMsg | WithdrawRequestMsg | DeclineRequestMsg | AcceptRequestMsg
)


#: The most who can be said to be away at once: as many as one message has room
#: for.
MOST_AWAY: Final = 200


class _WentMsg(_WireModel):
    character_id: PlainId
    instead_of: int = Field(ge=0, le=MOST_DAYS_IN_SEASON)


class DaysAwayMsg(_WireModel):
    """Who a storyguide says is away in the season it is now, and for how long."""

    type: Literal["days_away"]
    request_id: PlainId
    as_role: Role
    year: int = Field(ge=FIRST_YEAR - 1, le=LAST_YEAR)
    season: Season
    days: int = Field(ge=0, le=MOST_DAYS_IN_SEASON)
    who: list[_WentMsg] = Field(min_length=1, max_length=MOST_AWAY)


class _SaidEntryMsg(_WireModel):
    """The whole of what a storyguide says of a Calendar entry. A recurrence
    with no day, or that contradicts itself, is refused as malformed."""

    request_id: PlainId
    as_role: Role
    name: Annotated[str, Field(max_length=MOST_DAY_NAME), AfterValidator(_check_cited)]
    recurrence: Recurrence
    day_kind: DayMark


class _EntryMsg(_WireModel):
    request_id: PlainId
    as_role: Role
    entry_id: PlainId
    read: dict[PlainId, int]


class AddCalendarEntryMsg(_SaidEntryMsg):
    type: Literal["add_calendar_entry"]
    #: The asker's own id, to keep the entry from the other storyguides.
    storyguide_id: Literal[""] | PlainId = ""


class EditCalendarEntryMsg(_SaidEntryMsg, _EntryMsg):
    type: Literal["edit_calendar_entry"]


class DeleteCalendarEntryMsg(_EntryMsg):
    type: Literal["delete_calendar_entry"]


class RevealCalendarEntryMsg(_EntryMsg):
    type: Literal["reveal_calendar_entry"]
    covenant_ids: list[PlainId] = Field(
        default_factory=list[PlainId], max_length=MOST_COVENANTS_TOLD
    )


class HideCalendarEntryMsg(_EntryMsg):
    type: Literal["hide_calendar_entry"]


class _SaidPlaceMsg(_WireModel):
    """The whole of what a storyguide says of a Place. An aura that no aura may
    be is refused as malformed. What the auras are together, and with the rest,
    is for `Place` to refuse."""

    request_id: PlainId
    as_role: Role
    name: Annotated[
        str, Field(max_length=MOST_PLACE_NAME), AfterValidator(_check_cited)
    ]
    parent_id: PlainId | None = None
    relation: PlaceRelation = "inside"
    #: At most one of each realm, the first of two as strong holding sway.
    auras: list[Aura] = Field(
        default_factory=list[Aura], max_length=len(SUPERNATURAL_REALMS)
    )
    mundane: bool = False


class _PlaceMsg(_WireModel):
    request_id: PlainId
    as_role: Role
    place_id: PlainId
    read: dict[PlainId, int]


class AddPlaceMsg(_SaidPlaceMsg):
    type: Literal["add_place"]
    known: bool = False
    #: The asker's own id, to keep the Place from the other storyguides.
    storyguide_id: Literal[""] | PlainId = ""


class EditPlaceMsg(_SaidPlaceMsg, _PlaceMsg):
    type: Literal["edit_place"]
    #: The Place it is inside, as the asker read it.
    leaves: PlainId | None = None
    #: None leaves whether the players know of it as it is.
    known: bool | None = None


class DeletePlaceMsg(_PlaceMsg):
    type: Literal["delete_place"]


class RevealPlaceMsg(_PlaceMsg):
    type: Literal["reveal_place"]


class HidePlaceMsg(_PlaceMsg):
    type: Literal["hide_place"]


_BookText = Annotated[str, Field(max_length=MOST_BOOK_WORDS)]


class _SaidBookMsg(_WireModel):
    """The whole of what is said of a book. What a summa or a tractatus may be is
    for `Book` to refuse."""

    request_id: PlainId
    as_role: Role
    holder_id: PlainId
    title: Annotated[_BookText, AfterValidator(_check_cited)]
    kind: BookKind
    subject: PlanSubject
    quality: int = Field(ge=0, le=MOST_BOOK_FIGURE)
    level: int | None = Field(default=None, ge=1, le=MOST_BOOK_FIGURE)
    language: Annotated[_BookText, AfterValidator(_check_cited)]
    author: _BookText = ""
    corrupted: bool = False


class _BookMsg(_WireModel):
    request_id: PlainId
    as_role: Role
    book_id: PlainId
    read: dict[PlainId, int]


class AddBookMsg(_SaidBookMsg):
    type: Literal["add_book"]


class EditBookMsg(_SaidBookMsg, _BookMsg):
    type: Literal["edit_book"]


class DeleteBookMsg(_BookMsg):
    type: Literal["delete_book"]


class GiveBookMsg(_BookMsg):
    type: Literal["give_book"]
    receiver_id: PlainId


class _FatigueLostMsg(_WireModel):
    short_term: int = Field(ge=0, le=MOST_FATIGUE)
    long_term: int = Field(ge=0, le=MOST_FATIGUE)


class RestMsg(_WireModel):
    type: Literal["rest"]
    request_id: PlainId
    character_id: PlainId
    read: dict[PlainId, int]
    #: How much Short-Term Fatigue to give back, or how much of each kind they
    #: are to have lost.
    to: Literal["one", "all"] | _FatigueLostMsg
    as_role: Role


class RestEveryoneMsg(_WireModel):
    type: Literal["rest_everyone"]
    request_id: PlainId
    as_role: Role


class SetFatigueMarksMsg(_WireModel):
    type: Literal["set_fatigue_marks"]
    request_id: PlainId
    character_id: PlainId
    read: dict[PlainId, int]
    not_resting: bool
    travelling_hard: bool
    travelling_on_foot: bool
    baneful_circumstances: bool
    as_role: Role


class DrawOnReservesMsg(_CharacterMsg):
    type: Literal["draw_on_reserves"]


class AggravateLingeringInjuryMsg(_CharacterMsg):
    type: Literal["aggravate_lingering_injury"]


class RecordWoundMsg(_CharacterMsg):
    type: Literal["record_wound"]
    cause: WoundCause
    #: Its level, or the Damage Total the host takes their Soak off.
    harm: WoundLevel | Annotated[int, Field(ge=0, le=MOST_DAMAGE)]


class RemoveWoundMsg(_CharacterMsg):
    type: Literal["remove_wound"]
    wound_id: PlainId


class SetPortraitMsg(_CharacterMsg):
    """A portrait of `size` bytes and the first piece of it, or their portrait
    taken away with a `size` of 0. The rest follows once the host wants it."""

    type: Literal["set_portrait"]
    size: int = Field(ge=0)
    piece: PictureBytes

    @model_validator(mode="after")
    def _begins(self) -> Self:
        if len(self.piece) != min(self.size, PIECE):
            raise ValueError("A picture begins with a whole piece.")
        if self.read.keys() != {self.character_id}:
            raise ValueError("A portrait reads its own character and nobody else.")
        return self


class PortraitPartMsg(_WireModel):
    """The piece at byte `at` of the picture whose `SetPortraitMsg` had the
    request id `upload`."""

    type: Literal["portrait_part"]
    request_id: PlainId
    upload: PlainId
    at: int = Field(ge=0)
    piece: PictureBytes
    as_role: Role


class SetMedicsMsg(_CharacterMsg):
    """A medic it leaves out stays, and one the seat can't read was shown to it as
    nobody. `specialization_fits` names every wound the ones it can read, or
    names here, have a specialization for. Without it a medic who stays keeps
    theirs, and a new one has none."""

    type: Literal["set_medics"]
    chirurgeon: Medic | Literal["keep"] | None = "keep"
    physician: Medic | Literal["keep"] | None = "keep"
    specialization_fits: list[PlainId] | None = Field(
        default=None, max_length=MOST_TENDED
    )
    aid: MagicalAid | Literal["keep"] | None = "keep"
    restart_interval: bool = False


class SetMagicalAidMsg(_CharacterMsg):
    type: Literal["set_magical_aid"]
    aid: MagicalAid | None
    restart_interval: bool = False


class ForgetNameMsg(_CharacterMsg):
    type: Literal["forget_name"]
    player_id: PlainId


class TakeBackDeathMsg(_CharacterMsg):
    type: Literal["take_back_death"]


class SetDeathProphecyMetMsg(_CharacterMsg):
    type: Literal["set_death_prophecy_met"]
    met: bool


class SetEpitaphMsg(_CharacterMsg):
    type: Literal["set_epitaph"]
    text: str = Field(max_length=MOST_EPITAPH)


class ParensIn(_WireModel):
    """Who trained a magus: one in the saga, a name and House, or nobody."""

    character_id: PlainId | None = None
    name: str = Field(default="", max_length=MAX_CHOICE_LENGTH)
    house: CatalogIdStr | None = None


class EditHermeticBackgroundMsg(_CharacterMsg):
    """What to change under Hermetic Background; None leaves a part as it is."""

    type: Literal["edit_hermetic_background"]
    parens: ParensIn | None = None
    wizard_sigil: str | None = None
    #: Empty for the member themselves.
    sigil_holder_id: Literal[""] | PlainId | None = None


class GiveGearMsg(_WireModel):
    type: Literal["give_gear"]
    request_id: PlainId
    #: Who gives it.
    character_id: PlainId
    item_id: PlainId
    quantity: int = Field(ge=1, le=MOST_GEAR_QUANTITY)
    receiver_id: PlainId
    read: dict[PlainId, int]
    as_role: Role


class _SaidGoalMsg(_CharacterMsg):
    """All that is said of a Goal, each time in full, so that leaving a part out
    can't share or change one. That a score goes with what it is in is for `Goal`
    to refuse."""

    words: str = Field(min_length=1, max_length=MOST_GOAL_WORDS)
    shared: bool
    subject: PlanSubject | None
    target_score: int | None = Field(ge=1, le=MOST_GOAL_SCORE)
    target_year: int | None = Field(ge=FIRST_YEAR, le=LAST_YEAR)


class AddGoalMsg(_SaidGoalMsg):
    type: Literal["add_goal"]


class EditGoalMsg(_SaidGoalMsg):
    type: Literal["edit_goal"]
    goal_id: PlainId


class RemoveGoalMsg(_CharacterMsg):
    type: Literal["remove_goal"]
    goal_id: PlainId


AnyGoalMsg = AddGoalMsg | EditGoalMsg | RemoveGoalMsg


class _DiaryEntryMsg(_WireModel):
    """Nothing in one says who typed or Removed an entry: that is whose connection
    it came by."""

    request_id: PlainId
    character_id: PlainId
    as_role: Role


class _SaidDiaryEntryMsg(_DiaryEntryMsg):
    """The whole of what somebody types of an entry, so that leaving a part out
    can't clear it."""

    date: SagaDate
    words: str = Field(min_length=1, max_length=MOST_TYPED_WORDS)
    activity: DiaryActivity | None
    longer_text: LongerText


class _HeldDiaryEntryMsg(_DiaryEntryMsg):
    """A change to an entry as the seat read it."""

    entry_id: PlainId
    version: int = Field(ge=1)


class AddDiaryEntryMsg(_SaidDiaryEntryMsg):
    type: Literal["add_diary_entry"]


class EditDiaryEntryMsg(_SaidDiaryEntryMsg, _HeldDiaryEntryMsg):
    type: Literal["edit_diary_entry"]


class RemoveDiaryEntryMsg(_HeldDiaryEntryMsg):
    type: Literal["remove_diary_entry"]


class PutBackDiaryEntryMsg(_HeldDiaryEntryMsg):
    type: Literal["put_back_diary_entry"]


AnyDiaryEntryMsg = (
    AddDiaryEntryMsg | EditDiaryEntryMsg | RemoveDiaryEntryMsg | PutBackDiaryEntryMsg
)


class _SaidRawVisMsg(_CharacterMsg):
    """What anyone may say of a lot of vis. None of it says anything of a Taint,
    so that a player's message can't."""

    art: Art
    pawns: int = Field(ge=1, le=MOST_PAWNS)
    words: str = Field(default="", max_length=MOST_VIS_WORDS)


class _TaintedRawVisMsg(_SaidRawVisMsg):
    """What a storyguide says of one, its Taint too, each time in full. The
    permission rule refuses it to anyone else."""

    taint: CatalogIdStr | None
    taint_known: bool


class AddRawVisMsg(_SaidRawVisMsg):
    type: Literal["add_raw_vis"]


class EditRawVisMsg(_SaidRawVisMsg):
    """Carries all but the Taint, which stays as it is."""

    type: Literal["edit_raw_vis"]
    lot_id: PlainId


class AddTaintedRawVisMsg(_TaintedRawVisMsg):
    type: Literal["add_tainted_raw_vis"]


class EditTaintedRawVisMsg(_TaintedRawVisMsg):
    type: Literal["edit_tainted_raw_vis"]
    lot_id: PlainId


class DeleteRawVisMsg(_CharacterMsg):
    type: Literal["delete_raw_vis"]
    lot_id: PlainId


class GiveRawVisMsg(_CharacterMsg):
    """From `character_id`, whose lot it is."""

    type: Literal["give_raw_vis"]
    lot_id: PlainId
    pawns: int = Field(ge=1, le=MOST_PAWNS)
    receiver_id: PlainId


class SetTaintedVisUsedMsg(_CharacterMsg):
    """The permission rule refuses it to anyone but the character's own
    storyguide."""

    type: Literal["set_tainted_vis_used"]
    taint: CatalogIdStr
    pawns: int = Field(ge=0, le=MOST_VIS_USED)


class ConsumeVisPawnMsg(_CharacterMsg):
    """A pawn for Hunger for (Form) Magic."""

    type: Literal["consume_vis_pawn"]
    lot_id: PlainId


AnyRawVisMsg = (
    AddRawVisMsg
    | EditRawVisMsg
    | AddTaintedRawVisMsg
    | EditTaintedRawVisMsg
    | DeleteRawVisMsg
    | GiveRawVisMsg
    | SetTaintedVisUsedMsg
    | ConsumeVisPawnMsg
)


class BaseBotchDiceMsg(_WireModel):
    """Asks for the botch dice a roll would have before its adjustment."""

    type: Literal["base_botch_dice"]
    request_id: PlainId
    roll: Annotated[AnyRollChoices, Field(discriminator="type")]
    as_role: Role


class BuyCharacteristicsMsg(_WireModel):
    type: Literal["buy_characteristics"]
    request_id: PlainId
    character_id: PlainId
    read: dict[PlainId, int]
    #: The score wanted for each, not a change to it. The Command refuses one
    #: a Characteristic can't have, in words.
    scores: dict[Characteristic, int] = Field(min_length=1)
    as_role: Role


class GivenMsg(_WireModel):
    """Which realm something given outright is of."""

    id: CatalogIdStr
    #: Only needed to tell two of the same entry apart.
    choices: Choices = Field(default_factory=list[Chosen])
    realm: SupernaturalRealm


class PickMsg(_WireModel):
    #: Empty to say only which realm something given outright is of.
    choice: PlainId | Literal[""]
    id: CatalogIdStr
    choices: Choices = Field(default_factory=list[Chosen])
    #: As for a Virtue or Flaw taken directly, but one they hold from the same
    #: choice already keeps its realm if this isn't said.
    realm: SupernaturalRealm | None = None
    #: What it gives outright in turn.
    gives: list[GivenMsg] = Field(default_factory=list[GivenMsg], max_length=20)

    @model_validator(mode="after")
    def _realm_said_of_what_is_given(self) -> PickMsg:
        if not (self.choice or self.realm or self.gives):
            raise ValueError("realm is required when choice is empty.")
        return self


class SuggestedPickMsg(_WireModel):
    """An optional paid Virtue or Flaw taken when joining a magical tradition."""

    id: CatalogIdStr
    choices: Choices = Field(default_factory=list[Chosen])
    realm: SupernaturalRealm | None = None
    picks: list[PickMsg] = Field(default_factory=list[PickMsg], max_length=20)


class ChooseHouseMsg(_WireModel):
    type: Literal["choose_house"]
    request_id: PlainId
    character_id: PlainId
    read: dict[PlainId, int]
    #: The House's catalog id, or None to be in no House.
    house: CatalogIdStr | None
    picks: list[PickMsg] = Field(default_factory=list[PickMsg], max_length=20)
    #: The catalog id of the House they were created in, if that is another.
    origin: CatalogIdStr | None = None
    #: Optional listed magical tradition catalog id, or quick tradition name.
    tradition_id: CatalogIdStr | None = None
    tradition_name: str = Field(default="", max_length=200)
    clear_tradition: bool = False
    tradition_picks: list[PickMsg] = Field(default_factory=list[PickMsg], max_length=20)
    suggested: list[SuggestedPickMsg] = Field(
        default_factory=list[SuggestedPickMsg], max_length=20
    )
    as_role: Role

    @model_validator(mode="after")
    def _not_both_traditions(self) -> ChooseHouseMsg:
        if self.tradition_id is not None and self.tradition_name:
            raise ValueError("Choose a listed tradition or type a name, not both.")
        if self.clear_tradition and (
            self.tradition_id is not None
            or self.tradition_name
            or self.tradition_picks
            or self.suggested
        ):
            raise ValueError("Cannot clear and choose a tradition at the same time.")
        return self


class ChooseTraditionMsg(_WireModel):
    type: Literal["choose_tradition"]
    request_id: PlainId
    character_id: PlainId
    read: dict[PlainId, int]
    tradition_id: CatalogIdStr | None = None
    tradition_name: str = Field(default="", max_length=200)
    picks: list[PickMsg] = Field(default_factory=list[PickMsg], max_length=20)
    house_picks: list[PickMsg] = Field(default_factory=list[PickMsg], max_length=20)
    suggested: list[SuggestedPickMsg] = Field(
        default_factory=list[SuggestedPickMsg], max_length=20
    )
    as_role: Role

    @model_validator(mode="after")
    def _not_both_traditions(self) -> ChooseTraditionMsg:
        if self.tradition_id is not None and self.tradition_name:
            raise ValueError("Choose a listed tradition or type a name, not both.")
        return self


class ChooseMythicKindMsg(_WireModel):
    type: Literal["choose_mythic_kind"]
    request_id: PlainId
    character_id: PlainId
    read: dict[PlainId, int]
    #: The kind of Mythic Companion's catalog id, or None to be of none.
    kind: CatalogIdStr | None
    picks: list[PickMsg] = Field(default_factory=list[PickMsg], max_length=20)
    as_role: Role


class SpendCreationXpMsg(_WireModel):
    type: Literal["spend_creation_xp"]
    request_id: PlainId
    character_id: PlainId
    read: dict[PlainId, int]
    #: The creation budget's catalog id, and the Ability's.
    budget: CatalogIdStr
    target: CatalogIdStr
    detail: str = Field(default="", max_length=200)
    amount: int = Field(ge=1, le=_MOST_XP)
    age: int | None = Field(default=None, ge=0, le=_MOST_AGE)
    note: str = Field(default="", max_length=200)
    specialty: str = Field(default="", max_length=200)
    as_role: Role


class XpSpendMsg(_WireModel):
    target: CatalogIdStr
    detail: str = Field(default="", max_length=200)
    amount: int = Field(ge=0, le=_MOST_XP)
    specialty: str = Field(default="", max_length=200)


class SetCreationXpMsg(_WireModel):
    type: Literal["set_creation_xp"]
    request_id: PlainId
    character_id: PlainId
    read: dict[PlainId, int]
    #: The creation budget's catalog id.
    budget: CatalogIdStr
    spends: list[XpSpendMsg] = Field(min_length=1, max_length=200)
    age: int | None = Field(default=None, ge=0, le=_MOST_AGE)
    as_role: Role


class TakeStartingSpellMsg(_WireModel):
    type: Literal["take_starting_spell"]
    request_id: PlainId
    character_id: PlainId
    read: dict[PlainId, int]
    #: The creation budget's catalog id, and the spell's.
    budget: CatalogIdStr
    spell: CatalogIdStr
    age: int | None = Field(default=None, ge=0, le=_MOST_AGE)
    within_focus: bool = False
    as_role: Role


class DeclareLabSeasonsMsg(_WireModel):
    type: Literal["declare_lab_seasons"]
    request_id: PlainId
    character_id: PlainId
    read: dict[PlainId, int]
    #: The creation budget's catalog id, and the age reached in the year.
    budget: CatalogIdStr
    age: int = Field(ge=0, le=_MOST_AGE)
    seasons: int = Field(ge=0, le=4)
    as_role: Role


class RefundCreationXpMsg(_WireModel):
    type: Literal["refund_creation_xp"]
    request_id: PlainId
    character_id: PlainId
    read: dict[PlainId, int]
    #: The line's place in the creation ledger, counted from 0.
    line: int = Field(ge=0)
    as_role: Role


class RenameAbilityMsg(_WireModel):
    type: Literal["rename_ability"]
    request_id: PlainId
    character_id: PlainId
    read: dict[PlainId, int]
    #: The Ability's catalog id, and what fills its blank before and after. What
    #: is saved may be longer than a new name may be, and is only looked for.
    target: CatalogIdStr
    detail: str
    to: str = Field(min_length=1, max_length=200)
    as_role: Role


class TakeMsg(_WireModel):
    """One Virtue or Flaw to be taken, or chosen in place of a copy they hold."""

    #: The Virtue or Flaw's catalog id, and what fills each of its blanks.
    id: CatalogIdStr
    choices: Choices = Field(default_factory=list[Chosen])
    #: The realm a Supernatural one is to be of. If not said, it is the entry's
    #: own or the Magic one.
    realm: SupernaturalRealm | None = None
    #: What answers the choices the entry offers, as for a House.
    picks: list[PickMsg] = Field(default_factory=list[PickMsg], max_length=20)
    #: The copy it is chosen in place of, by its own id. Empty for one more.
    instead_of: PlainId | Literal[""] = ""
    #: Whether that copy is of another entry, which this is exchanged for.
    exchange: bool = False

    @model_validator(mode="after")
    def _exchanged_for_a_copy(self) -> TakeMsg:
        if self.exchange and not self.instead_of:
            raise ValueError("instead_of is required for an exchange.")
        return self


class CreateAndTakeMsg(_WireModel):
    """Who a new character is, and what they are to have chosen first. The
    Command refuses a take in place of a copy, as they hold none."""

    type: Literal["create_and_take"]
    request_id: PlainId
    character_type: CharacterType
    name: str = Field(min_length=1, max_length=200)
    covenant_id: PlainId | None = None
    #: The kind of Mythic Companion's catalog id, or None to be of none.
    kind: CatalogIdStr | None = None
    picks: list[PickMsg] = Field(default_factory=list[PickMsg], max_length=20)
    takes: list[TakeMsg] = Field(default_factory=list[TakeMsg], max_length=MOST_CHANGES)
    #: Which one each Ability is that the kind's least scores leave open, by its
    #: catalog id, or None to have none of those scores.
    least: (
        Annotated[
            dict[CatalogIdStr, Annotated[str, Field(min_length=1, max_length=200)]],
            Field(max_length=10),
        ]
        | None
    ) = None
    read: dict[PlainId, int] = Field(default_factory=dict)
    as_role: Role


class ChangeVirtuesAndFlawsMsg(_WireModel):
    """Drops, then takes. The Command limits how many there are together."""

    type: Literal["change_virtues_and_flaws"]
    request_id: PlainId
    character_id: PlainId
    read: dict[PlainId, int]
    #: The copies to drop, each by its own id.
    drops: list[PlainId] = Field(default_factory=list[str], max_length=MOST_CHANGES)
    takes: list[TakeMsg] = Field(default_factory=list[TakeMsg], max_length=MOST_CHANGES)
    cause: Cause | None = None
    story: LongerText = ""
    as_role: Role


class DropVirtueOrFlawMsg(_WireModel):
    type: Literal["drop_virtue_or_flaw"]
    request_id: PlainId
    character_id: PlainId
    read: dict[PlainId, int]
    #: Which of the copies that character holds, by its own id.
    copy_id: PlainId
    as_role: Role


class FinishCreationMsg(_WireModel):
    type: Literal["finish_creation"]
    request_id: PlainId
    character_id: PlainId
    read: dict[PlainId, int]
    as_role: Role


class CreationChecklistMsg(_WireModel):
    """Asks how each step stands that finishing would check."""

    type: Literal["creation_checklist"]
    request_id: PlainId
    character_id: PlainId
    read: dict[PlainId, int]
    as_role: Role


class GetViewMsg(_WireModel):
    type: Literal["get_view"]
    request_id: PlainId


class GetPictureMsg(_WireModel):
    type: Literal["get_picture"]
    request_id: PlainId
    name: str = Field(min_length=1, max_length=128)


class PageMsg(_WireModel):
    """Asks for a page, or about a form one of its acts opened."""

    type: Literal["page"]
    request_id: PlainId
    as_role: Role
    #: An `Asking`: read by the port's own dataclasses, not by pydantic.
    ask: Annotated[object, PlainValidator(read_asking)]

    @property
    def asking(self) -> Asking:
        return cast("Asking", self.ask)


PreAuthMessage = (
    RedeemInviteMsg | GetJoinStatusMsg | HelloMsg | ProveMsg | RequestResetMsg
)
PasscodeMessage = StartPasscodeChangeMsg | ChangePasscodeMsg
CommandMessage = (
    CreateRecordMsg
    | CreateFromTemplateMsg
    | CreateAndTakeMsg
    | PutRecordMsg
    | DeleteRecordMsg
    | AdvanceMsg
    | SetDateMsg
    | AdvanceSeasonMsg
    | RunDowntimeMsg
    | UndoAdvanceMsg
    | SwitchRuleMsg
    | SetAuraChangesMsg
    | SetSagaDefaultMsg
    | CastSpellMsg
    | RollAbilityMsg
    | RollPersonalityMsg
    | RollReputationMsg
    | FatigueRollMsg
    | RecoveryRollMsg
    | BoundRollMsg
    | OverdidItMsg
    | StopDrawingOnReservesMsg
    | RollTonightsSleepMsg
    | DrawOnReservesMsg
    | AggravateLingeringInjuryMsg
    | RestMsg
    | RestEveryoneMsg
    | SetFatigueMarksMsg
    | BuyCharacteristicsMsg
    | ChooseHouseMsg
    | ChooseMythicKindMsg
    | ChooseTraditionMsg
    | SpendCreationXpMsg
    | SetCreationXpMsg
    | TakeStartingSpellMsg
    | DeclareLabSeasonsMsg
    | RefundCreationXpMsg
    | RenameAbilityMsg
    | ChangeVirtuesAndFlawsMsg
    | DropVirtueOrFlawMsg
    | FinishCreationMsg
    | GetLatestRollMsg
    | SpendConfidenceMsg
    | AwardConfidenceMsg
    | NoteDeedMsg
    | RaiseConfidenceScoreMsg
    | AddConditionMsg
    | EditConditionMsg
    | DeleteConditionMsg
    | SetConditionsMsg
    | EditHermeticBackgroundMsg
    | GiveGearMsg
    | AnyGoalMsg
    | AnyDiaryEntryMsg
    | AnyRawVisMsg
    | RecordWoundMsg
    | RemoveWoundMsg
    | TakeBackDeathMsg
    | SetDeathProphecyMetMsg
    | SetEpitaphMsg
    | SetPortraitMsg
    | SetMedicsMsg
    | SetMagicalAidMsg
    | ForgetNameMsg
    | AddCalendarEntryMsg
    | EditCalendarEntryMsg
    | DeleteCalendarEntryMsg
    | RevealCalendarEntryMsg
    | HideCalendarEntryMsg
    | AddPlaceMsg
    | EditPlaceMsg
    | DeletePlaceMsg
    | RevealPlaceMsg
    | HidePlaceMsg
    | AddBookMsg
    | EditBookMsg
    | DeleteBookMsg
    | GiveBookMsg
    | AnyPlanSeasonMsg
    | SetSeasonsStartAgeMsg
    | LowerTeacherScoresMsg
    | PlanSeasonBeforeMsg
    | SetDefaultPlanMsg
    | DaysAwayMsg
    | AnyLessonRequestMsg
)
#: Asks about a Command, and sends none.
QuestionMessage = BaseBotchDiceMsg | CreationChecklistMsg
ClientMessage = Annotated[
    PreAuthMessage
    | PasscodeMessage
    | CommandMessage
    | QuestionMessage
    | GetViewMsg
    | GetPictureMsg
    | PortraitPartMsg
    | PageMsg,
    Field(discriminator="type"),
]

_CLIENT_ADAPTER: TypeAdapter[ClientMessage] = TypeAdapter(ClientMessage)


def _check_version(raw: bytes) -> None:
    """Raise if `raw` opens as an app of another version does, whose messages
    needn't have the shape this one's have."""
    try:
        opening = _Opening.model_validate_json(raw)
    except ValueError:
        return
    if opening.protocol == PROTOCOL_VERSION:
        return
    if opening.protocol < PROTOCOL_VERSION:
        older, words = "seat", "This Armarius is older than the host's; update it."
    else:
        older, words = (
            "host",
            "The host's Armarius is older than this one; the storyguide has to "
            "update it.",
        )
    raise WireProtocolError("other_version", words, older=older)


def decode_client_message(
    raw: bytes, *, max_bytes: int = Limits.max_message
) -> ClientMessage:
    """Check `raw` length before parsing, then decode and validate via pydantic.
    Always raises `WireProtocolError` on bad input, never another exception."""
    if len(raw) > max_bytes:
        raise WireProtocolError("oversized", "Message exceeds the size limit.")
    try:
        return _CLIENT_ADAPTER.validate_json(raw)
    except ValidationError as exc:
        _check_version(raw)
        raise WireProtocolError("malformed", problem(exc, whole="message")) from exc
    except ValueError as exc:
        raise WireProtocolError("malformed", "Message was not understood.") from exc


def _record(message: CreateRecordMsg | PutRecordMsg, record_id: str) -> Record:
    try:
        return validate_edit(
            BY_NAME[message.kind],
            {**message.fields, "id": record_id},
            found_in="message",
        )
    except ValueError as exc:
        raise WireProtocolError("malformed", str(exc)) from exc


def build_roll(choices: AnyRollChoices, seat_id: str) -> RollCommand:
    """The Command that would make the roll `seat_id` chose, with what every
    kind of roll claims alike."""
    other = choices.with_whom
    with_whom: With = (
        WithCharacter(other.character_id)
        if isinstance(other, _WithCharacter)
        else other
    )
    return replace(
        _build_kind(choices, seat_id),
        claimed_circumstances=tuple(choices.claimed_circumstances),
        with_whom=with_whom,
    )


def _build_kind(choices: AnyRollChoices, seat_id: str) -> RollCommand:
    actor, read = Seat(seat_id), RecordsRead(choices.read)
    if isinstance(choices, PersonalityChoices):
        return RollPersonality(
            actor=actor,
            read=read,
            character_id=choices.character_id,
            botch_adjustment=choices.botch_adjustment,
            cant_botch=choices.cant_botch,
            trait=choices.trait,
            ease_factor=choices.ease_factor,
        )
    if isinstance(choices, ReputationChoices):
        given_by = choices.given_by and _entry(choices.given_by)
        return RollReputation(
            actor=actor,
            read=read,
            character_id=choices.character_id,
            botch_adjustment=choices.botch_adjustment,
            cant_botch=choices.cant_botch,
            content=choices.content,
            reputation_type=choices.reputation_type,
            given_by=given_by,
            step=choices.step,
        )
    if isinstance(choices, RecoveryChoices):
        return RecoveryRoll(
            actor=actor,
            read=read,
            character_id=choices.character_id,
            botch_adjustment=choices.botch_adjustment,
            cant_botch=choices.cant_botch,
            wound_id=choices.wound_id,
        )
    if isinstance(choices, BoundChoices):
        return BoundRoll(
            actor=actor,
            read=read,
            character_id=choices.character_id,
            botch_adjustment=choices.botch_adjustment,
            cant_botch=choices.cant_botch,
        )
    if isinstance(choices, TonightsSleepChoices):
        return RollTonightsSleep(
            actor=actor,
            read=read,
            character_id=choices.character_id,
            botch_adjustment=choices.botch_adjustment,
            cant_botch=choices.cant_botch,
            events=choices.events,
        )
    if isinstance(choices, StopDrawingOnReservesChoices):
        return StopDrawingOnReserves(
            actor=actor,
            read=read,
            character_id=choices.character_id,
            botch_adjustment=choices.botch_adjustment,
            cant_botch=choices.cant_botch,
        )
    if isinstance(choices, OverdidItChoices):
        return OverdidIt(
            actor=actor,
            read=read,
            character_id=choices.character_id,
            botch_adjustment=choices.botch_adjustment,
            cant_botch=choices.cant_botch,
        )
    if isinstance(choices, FatigueChoices):
        return FatigueRoll(
            actor=actor,
            read=read,
            character_id=choices.character_id,
            botch_adjustment=choices.botch_adjustment,
            cant_botch=choices.cant_botch,
        )
    if isinstance(choices, CastChoices):
        return CastSpell(
            actor=actor,
            read=read,
            character_id=choices.character_id,
            place=choices.place,
            mode=choices.mode,
            botch_adjustment=choices.botch_adjustment,
            cant_botch=choices.cant_botch,
            spell_id=choices.spell_id,
            within_focus=choices.within_focus,
        )
    return RollAbility(
        actor=actor,
        read=read,
        character_id=choices.character_id,
        place=choices.place,
        mode=choices.mode,
        botch_adjustment=choices.botch_adjustment,
        cant_botch=choices.cant_botch,
        ability_id=choices.ability_id,
        detail=choices.detail,
        characteristic=choices.characteristic,
        specialty=bool(choices.specialty),
        ease_factor=choices.ease_factor,
    )


def build_finish(
    message: FinishCreationMsg | CreationChecklistMsg, seat_id: str
) -> FinishCreation:
    """The Command that would finish the creation `message` names, asked for
    by `seat_id`."""
    return FinishCreation(
        actor=Seat(seat_id),
        read=RecordsRead(message.read),
        character_id=message.character_id,
    )


def _entry(
    message: PickMsg | GivenMsg | SuggestedPickMsg | TakeMsg | _GivenBy,
) -> EntryRef:
    return EntryRef(id=message.id, choices=tuple(message.choices))


def _pick_list(picks: list[PickMsg]) -> tuple[Pick, ...]:
    return tuple(
        Pick(
            choice=pick.choice,
            entry=_entry(pick),
            realm=pick.realm,
            gives=tuple(
                Pick(choice="", entry=_entry(each), realm=each.realm)
                for each in pick.gives
            ),
        )
        for pick in picks
    )


def _picks(
    message: ChooseHouseMsg | ChooseMythicKindMsg | ChooseTraditionMsg | TakeMsg,
) -> tuple[Pick, ...]:
    return _pick_list(message.picks)


def _takes(items: list[TakeMsg]) -> tuple[Take, ...]:
    return tuple(
        Take(
            entry=_entry(each),
            picks=_picks(each),
            realm=each.realm,
            instead_of=each.instead_of,
            exchange=each.exchange,
        )
        for each in items
    )


def _suggested(items: list[SuggestedPickMsg]) -> tuple[Pick, ...]:
    return tuple(
        Pick(
            choice="",
            entry=_entry(item),
            realm=item.realm,
            gives=_pick_list(item.picks),
        )
        for item in items
    )


def _ledger_command(
    message: SpendCreationXpMsg
    | SetCreationXpMsg
    | TakeStartingSpellMsg
    | DeclareLabSeasonsMsg
    | RefundCreationXpMsg
    | RenameAbilityMsg,
    actor: Seat,
) -> Request:
    """`build_command` for the messages that change the lines of a character's
    creation ledger."""
    match message:
        case SpendCreationXpMsg():
            return SpendCreationXp(
                actor=actor,
                read=RecordsRead(message.read),
                character_id=message.character_id,
                budget=message.budget,
                target=message.target,
                detail=message.detail,
                amount=message.amount,
                age=message.age,
                note=message.note,
                specialty=message.specialty,
            )
        case SetCreationXpMsg():
            return SetCreationXp(
                actor=actor,
                read=RecordsRead(message.read),
                character_id=message.character_id,
                budget=message.budget,
                spends=tuple(
                    XpSpend(
                        target=each.target,
                        detail=each.detail,
                        amount=each.amount,
                        specialty=each.specialty,
                    )
                    for each in message.spends
                ),
                age=message.age,
            )
        case TakeStartingSpellMsg():
            return TakeStartingSpell(
                actor=actor,
                read=RecordsRead(message.read),
                character_id=message.character_id,
                budget=message.budget,
                spell=message.spell,
                age=message.age,
                within_focus=message.within_focus,
            )
        case DeclareLabSeasonsMsg():
            return DeclareLabSeasons(
                actor=actor,
                read=RecordsRead(message.read),
                character_id=message.character_id,
                budget=message.budget,
                age=message.age,
                seasons=message.seasons,
            )
        case RefundCreationXpMsg():
            return RefundCreationXp(
                actor=actor,
                read=RecordsRead(message.read),
                character_id=message.character_id,
                line=message.line,
            )
        case RenameAbilityMsg():
            return RenameAbility(
                actor=actor,
                read=RecordsRead(message.read),
                character_id=message.character_id,
                target=message.target,
                detail=message.detail,
                to=message.to,
            )


def _creation_command(
    message: BuyCharacteristicsMsg
    | ChooseHouseMsg
    | ChooseMythicKindMsg
    | ChooseTraditionMsg
    | ChangeVirtuesAndFlawsMsg
    | DropVirtueOrFlawMsg
    | EditHermeticBackgroundMsg,
    actor: Seat,
) -> Request:
    """`build_command` for what is chosen in creation, or under Hermetic
    Background."""
    match message:
        case EditHermeticBackgroundMsg():
            return _background_command(message, actor)
        case BuyCharacteristicsMsg():
            return BuyCharacteristics(
                actor=actor,
                read=RecordsRead(message.read),
                character_id=message.character_id,
                scores=message.scores,
            )
        case ChooseHouseMsg():
            return ChooseHouse(
                actor=actor,
                read=RecordsRead(message.read),
                character_id=message.character_id,
                house=message.house,
                picks=_picks(message),
                origin=message.origin,
                tradition_id=message.tradition_id,
                tradition_name=message.tradition_name,
                clear_tradition=message.clear_tradition,
                tradition_picks=_pick_list(message.tradition_picks),
                suggested=_suggested(message.suggested),
            )
        case ChooseMythicKindMsg():
            return ChooseMythicKind(
                actor=actor,
                read=RecordsRead(message.read),
                character_id=message.character_id,
                kind=message.kind,
                picks=_picks(message),
            )
        case ChooseTraditionMsg():
            return ChooseTradition(
                actor=actor,
                read=RecordsRead(message.read),
                character_id=message.character_id,
                tradition_id=message.tradition_id,
                tradition_name=message.tradition_name,
                picks=_picks(message),
                house_picks=_pick_list(message.house_picks),
                suggested=_suggested(message.suggested),
            )
        case ChangeVirtuesAndFlawsMsg():
            return ChangeVirtuesAndFlaws(
                actor=actor,
                read=RecordsRead(message.read),
                character_id=message.character_id,
                drops=tuple(message.drops),
                takes=_takes(message.takes),
                cause=message.cause,
                story=message.story,
            )
        case DropVirtueOrFlawMsg():
            return DropVirtueOrFlaw(
                actor=actor,
                read=RecordsRead(message.read),
                character_id=message.character_id,
                copy_id=message.copy_id,
            )


def _background_command(message: EditHermeticBackgroundMsg, actor: Seat) -> Request:
    given = message.parens
    return EditHermeticBackground(
        actor=actor,
        read=RecordsRead(message.read),
        character_id=message.character_id,
        parens=given
        and Parens(character_id=given.character_id, name=given.name, house=given.house),
        wizard_sigil=message.wizard_sigil,
        sigil_holder_id=message.sigil_holder_id,
    )


def _condition_command(
    message: AddConditionMsg | EditConditionMsg | DeleteConditionMsg, actor: Seat
) -> Request:
    read = RecordsRead(message.read)
    if isinstance(message, AddConditionMsg):
        return AddCondition(
            actor=actor,
            read=read,
            character_id=message.character_id,
            name=message.name,
            note=message.note,
            last_day=message.last_day,
        )
    if isinstance(message, EditConditionMsg):
        return EditCondition(
            actor=actor,
            read=read,
            character_id=message.character_id,
            condition_id=message.condition_id,
            name=message.name,
            note=message.note,
            last_day=message.last_day,
        )
    return DeleteCondition(
        actor=actor,
        read=read,
        character_id=message.character_id,
        condition_id=message.condition_id,
    )


def _plan_command(
    message: AnyPlanSeasonMsg | SetDefaultPlanMsg | DaysAwayMsg, actor: Seat
) -> PlanSeason | SetDefaultPlan | DaysAway:
    if isinstance(message, DaysAwayMsg):
        return DaysAway(
            actor=actor,
            season=SeasonYear(message.season, message.year),
            days=message.days,
            who=tuple(Went(each.character_id, each.instead_of) for each in message.who),
        )
    read = RecordsRead(message.read)
    if isinstance(message, SetDefaultPlanMsg):
        return SetDefaultPlan(
            actor=actor,
            read=read,
            character_id=message.character_id,
            activity=message.activity,
        )
    ruling = message.said if isinstance(message, PlanSeasonRuledMsg) else None
    return PlanSeason(
        actor=actor,
        read=read,
        character_id=message.character_id,
        season=SeasonYear(message.season, message.year),
        activity=message.activity,
        place_id=message.place_id,
        times=message.times,
        until=message.until,
        later=message.later,
        teacher_id=message.teacher_id,
        parma_covers_students=message.parma_covers_students,
        teaches=message.teaches,
        book_id=message.book_id,
        work=message.work,
        making_id=message.making_id,
        source_ids=message.source_ids,
        teacher_ruling=message.teacher_ruling.said if message.teacher_ruling else None,
        ruling=ruling,
    )


def _before_play_command(
    message: SetSeasonsStartAgeMsg | LowerTeacherScoresMsg | PlanSeasonBeforeMsg,
    actor: Seat,
) -> Request:
    read = RecordsRead(message.read)
    if isinstance(message, LowerTeacherScoresMsg):
        return LowerTeacherScores(
            actor=actor,
            read=read,
            character_id=message.character_id,
            year=message.year,
            scores=message.scores,
        )
    if isinstance(message, SetSeasonsStartAgeMsg):
        return SetSeasonsStartAge(
            actor=actor,
            read=read,
            character_id=message.character_id,
            start_age=message.start_age,
            replaces=message.replaces,
        )
    return PlanSeasonBefore(
        actor=actor,
        read=read,
        character_id=message.character_id,
        season=SeasonYear(message.season, message.year),
        activity=message.activity,
        times=message.times,
        place_id=message.place_id,
        teacher_id=message.teacher_id,
        book_id=message.book_id,
        typed_teacher=message.typed_teacher,
        typed_book=message.typed_book,
        stress_die=message.stress_die,
        botched=message.botched,
        ruling=message.ruling.said if message.ruling else None,
    )


def _lesson_request_command(message: AnyLessonRequestMsg, actor: Seat) -> Request:
    if isinstance(message, AskForLessonMsg):
        return AskForLesson(
            actor=actor,
            character_id=message.character_id,
            teacher_id=message.teacher_id,
            season=SeasonYear(message.season, message.year),
            activity=message.activity,
        )
    read, which = RecordsRead(message.read), message.lesson_request_id
    match message:
        case WithdrawRequestMsg():
            return WithdrawRequest(actor=actor, read=read, lesson_request_id=which)
        case DeclineRequestMsg():
            return DeclineRequest(actor=actor, read=read, lesson_request_id=which)
        case AcceptRequestMsg():
            return AcceptRequest(actor=actor, read=read, lesson_request_id=which)


def _gear_command(message: GiveGearMsg, actor: Seat) -> Request:
    return GiveGear(
        actor=actor,
        read=RecordsRead(message.read),
        character_id=message.character_id,
        item_id=message.item_id,
        quantity=message.quantity,
        receiver_id=message.receiver_id,
    )


def _goal_command(message: AnyGoalMsg, actor: Seat) -> Request:
    read, who = RecordsRead(message.read), message.character_id
    if isinstance(message, RemoveGoalMsg):
        return RemoveGoal(
            actor=actor, read=read, character_id=who, goal_id=message.goal_id
        )
    if isinstance(message, AddGoalMsg):
        return AddGoal(
            actor=actor,
            read=read,
            character_id=who,
            words=message.words,
            shared=message.shared,
            subject=message.subject,
            target_score=message.target_score,
            target_year=message.target_year,
        )
    return EditGoal(
        actor=actor,
        read=read,
        character_id=who,
        goal_id=message.goal_id,
        words=message.words,
        shared=message.shared,
        subject=message.subject,
        target_score=message.target_score,
        target_year=message.target_year,
    )


def _diary_entry_command(message: AnyDiaryEntryMsg, actor: Seat) -> Request:
    who = message.character_id
    if isinstance(message, AddDiaryEntryMsg):
        return AddDiaryEntry(
            actor=actor,
            character_id=who,
            date=message.date,
            words=message.words,
            activity=message.activity,
            longer_text=message.longer_text,
        )
    entry_id, version = message.entry_id, message.version
    if isinstance(message, EditDiaryEntryMsg):
        return EditDiaryEntry(
            actor=actor,
            character_id=who,
            entry_id=entry_id,
            version=version,
            date=message.date,
            words=message.words,
            activity=message.activity,
            longer_text=message.longer_text,
        )
    if isinstance(message, RemoveDiaryEntryMsg):
        return RemoveDiaryEntry(
            actor=actor, character_id=who, entry_id=entry_id, version=version
        )
    return PutBackDiaryEntry(
        actor=actor, character_id=who, entry_id=entry_id, version=version
    )


def _raw_vis_command(message: AnyRawVisMsg, actor: Seat) -> Request:
    read, who = RecordsRead(message.read), message.character_id
    if isinstance(message, DeleteRawVisMsg):
        return DeleteRawVis(
            actor=actor, read=read, character_id=who, lot_id=message.lot_id
        )
    if isinstance(message, ConsumeVisPawnMsg):
        return ConsumeVisPawn(
            actor=actor, read=read, character_id=who, lot_id=message.lot_id
        )
    if isinstance(message, GiveRawVisMsg):
        return GiveRawVis(
            actor=actor,
            read=read,
            character_id=who,
            lot_id=message.lot_id,
            pawns=message.pawns,
            receiver_id=message.receiver_id,
        )
    if isinstance(message, SetTaintedVisUsedMsg):
        return SetTaintedVisUsed(
            actor=actor,
            read=read,
            character_id=who,
            taint=message.taint,
            pawns=message.pawns,
        )
    mark = None
    if isinstance(message, AddTaintedRawVisMsg | EditTaintedRawVisMsg):
        mark = TaintMark(taint=message.taint, known=message.taint_known)
    if isinstance(message, AddRawVisMsg | AddTaintedRawVisMsg):
        return AddRawVis(
            actor=actor,
            read=read,
            character_id=who,
            art=message.art,
            pawns=message.pawns,
            words=message.words,
            mark=mark,
        )
    return EditRawVis(
        actor=actor,
        read=read,
        character_id=who,
        lot_id=message.lot_id,
        art=message.art,
        pawns=message.pawns,
        words=message.words,
        mark=mark,
    )


def _calendar_command(
    message: AddCalendarEntryMsg
    | EditCalendarEntryMsg
    | DeleteCalendarEntryMsg
    | RevealCalendarEntryMsg
    | HideCalendarEntryMsg,
    actor: Seat,
) -> Request:
    if isinstance(message, AddCalendarEntryMsg):
        return AddCalendarEntry(
            actor=actor,
            name=message.name,
            recurrence=message.recurrence,
            day_kind=message.day_kind,
            storyguide_id=message.storyguide_id,
        )
    read, entry_id = RecordsRead(message.read), message.entry_id
    if isinstance(message, EditCalendarEntryMsg):
        return EditCalendarEntry(
            actor=actor,
            read=read,
            entry_id=entry_id,
            name=message.name,
            recurrence=message.recurrence,
            day_kind=message.day_kind,
        )
    if isinstance(message, DeleteCalendarEntryMsg):
        return DeleteCalendarEntry(actor=actor, read=read, entry_id=entry_id)
    if isinstance(message, RevealCalendarEntryMsg):
        return RevealCalendarEntry(
            actor=actor,
            read=read,
            entry_id=entry_id,
            covenant_ids=tuple(message.covenant_ids),
        )
    return HideCalendarEntry(actor=actor, read=read, entry_id=entry_id)


def _place_command(
    message: AddPlaceMsg
    | EditPlaceMsg
    | DeletePlaceMsg
    | RevealPlaceMsg
    | HidePlaceMsg,
    actor: Seat,
) -> Request:
    if isinstance(message, AddPlaceMsg):
        return AddPlace(
            actor=actor,
            name=message.name,
            parent_id=message.parent_id,
            relation=message.relation,
            auras=tuple(message.auras),
            mundane=message.mundane,
            known=message.known,
            storyguide_id=message.storyguide_id,
        )
    read, place_id = RecordsRead(message.read), message.place_id
    if isinstance(message, EditPlaceMsg):
        return EditPlace(
            actor=actor,
            read=read,
            place_id=place_id,
            name=message.name,
            parent_id=message.parent_id,
            leaves=message.leaves,
            relation=message.relation,
            auras=tuple(message.auras),
            mundane=message.mundane,
            known=message.known,
        )
    if isinstance(message, DeletePlaceMsg):
        return DeletePlace(actor=actor, read=read, place_id=place_id)
    if isinstance(message, RevealPlaceMsg):
        return RevealPlace(actor=actor, read=read, place_id=place_id)
    return HidePlace(actor=actor, read=read, place_id=place_id)


def _book_command(
    message: AddBookMsg | EditBookMsg | DeleteBookMsg | GiveBookMsg, actor: Seat
) -> Request:
    if isinstance(message, AddBookMsg):
        return AddBook(actor=actor, **_said_of_book(message))
    read, book_id = RecordsRead(message.read), message.book_id
    if isinstance(message, EditBookMsg):
        return EditBook(
            actor=actor, read=read, book_id=book_id, **_said_of_book(message)
        )
    if isinstance(message, GiveBookMsg):
        return GiveBook(
            actor=actor, read=read, book_id=book_id, receiver_id=message.receiver_id
        )
    return DeleteBook(actor=actor, read=read, book_id=book_id)


class _SaidOfBook(TypedDict):
    holder_id: str
    title: str
    kind: BookKind
    subject: PlanSubject
    quality: int
    level: int | None
    language: str
    author: str
    corrupted: bool


def _said_of_book(message: _SaidBookMsg) -> _SaidOfBook:
    return {
        "holder_id": message.holder_id,
        "title": message.title,
        "kind": message.kind,
        "subject": message.subject,
        "quality": message.quality,
        "level": message.level,
        "language": message.language,
        "author": message.author,
        "corrupted": message.corrupted,
    }


def _fatigue_command(
    message: DrawOnReservesMsg | RestMsg | RestEveryoneMsg | SetFatigueMarksMsg,
    actor: Seat,
) -> DrawOnReserves | Rest | RestEveryone | SetFatigueMarks:
    if isinstance(message, RestEveryoneMsg):
        return RestEveryone(actor=actor)
    read = RecordsRead(message.read)
    if isinstance(message, DrawOnReservesMsg):
        return DrawOnReserves(actor=actor, read=read, character_id=message.character_id)
    if isinstance(message, RestMsg):
        to = message.to
        if isinstance(to, _FatigueLostMsg):
            to = FatigueLost(to.short_term, to.long_term)
        return Rest(actor=actor, read=read, character_id=message.character_id, to=to)
    return SetFatigueMarks(
        actor=actor,
        read=read,
        character_id=message.character_id,
        not_resting=message.not_resting,
        travelling_hard=message.travelling_hard,
        travelling_on_foot=message.travelling_on_foot,
        baneful_circumstances=message.baneful_circumstances,
    )


def _wound_command(
    message: AggravateLingeringInjuryMsg
    | RecordWoundMsg
    | RemoveWoundMsg
    | TakeBackDeathMsg
    | SetDeathProphecyMetMsg
    | SetEpitaphMsg
    | SetMedicsMsg
    | SetMagicalAidMsg,
    actor: Seat,
) -> Request:
    read, who = RecordsRead(message.read), message.character_id
    command: Request
    match message:
        case AggravateLingeringInjuryMsg():
            command = AggravateLingeringInjury(actor=actor, read=read, character_id=who)
        case RecordWoundMsg(cause=cause, harm=harm):
            command = RecordWound(
                actor=actor, read=read, character_id=who, cause=cause, harm=harm
            )
        case RemoveWoundMsg(wound_id=wound_id):
            command = RemoveWound(
                actor=actor, read=read, character_id=who, wound_id=wound_id
            )
        case TakeBackDeathMsg():
            command = TakeBackDeath(actor=actor, read=read, character_id=who)
        case SetDeathProphecyMetMsg(met=met):
            command = SetDeathProphecyMet(
                actor=actor, read=read, character_id=who, met=met
            )
        case SetEpitaphMsg(text=text):
            command = SetEpitaph(actor=actor, read=read, character_id=who, text=text)
        case SetMedicsMsg(specialization_fits=fits):
            command = SetMedics(
                actor=actor,
                read=read,
                character_id=who,
                chirurgeon=message.chirurgeon,
                physician=message.physician,
                specialization_fits=None if fits is None else tuple(fits),
                aid=message.aid,
                restart_interval=message.restart_interval,
            )
        case SetMagicalAidMsg(aid=aid, restart_interval=restart):
            command = SetMagicalAid(
                actor=actor,
                read=read,
                character_id=who,
                aid=aid,
                restart_interval=restart,
            )
    return command


def _forget_command(message: ForgetNameMsg, actor: Seat) -> Request:
    return ForgetName(
        actor=actor,
        read=RecordsRead(message.read),
        character_id=message.character_id,
        player_id=message.player_id,
    )


def _confidence_command(
    message: SpendConfidenceMsg | AwardConfidenceMsg | RaiseConfidenceScoreMsg,
    actor: Seat,
) -> Request:
    command: Request
    match message:
        case SpendConfidenceMsg():
            command = SpendConfidence(
                actor=actor,
                read=RecordsRead(message.read),
                character_id=message.character_id,
                roll_id=message.roll_id,
                points=message.points,
            )
        case AwardConfidenceMsg():
            command = AwardConfidence(
                actor=actor,
                read=RecordsRead(message.read),
                character_id=message.character_id,
                points=message.points,
                difficult_task=message.difficult_task,
                bonus=message.bonus,
            )
        case RaiseConfidenceScoreMsg():
            command = RaiseConfidenceScore(
                actor=actor,
                read=RecordsRead(message.read),
                character_id=message.character_id,
                note=message.note,
            )
    return command


def _deed_command(message: NoteDeedMsg, actor: Seat) -> Request:
    match message.to:
        case _DeedForMsg() as asked:
            to = DeedFor(
                content=asked.content,
                type=asked.reputation_type,
                bad=asked.bad,
                general=asked.general,
                xp=asked.xp,
                lowers_old=asked.lowers_old,
            )
        case _StartsReputationMsg() as asked:
            to = StartsReputation(
                content=asked.content,
                type=asked.reputation_type,
                bad=asked.bad,
                beyond_most=asked.beyond_most,
            )
    return NoteDeed(
        actor=actor,
        read=RecordsRead(message.read),
        character_id=message.character_id,
        deed=message.deed,
        to=to,
    )


type _DateMsg = (
    AdvanceMsg | SetDateMsg | AdvanceSeasonMsg | RunDowntimeMsg | UndoAdvanceMsg
)


def _date_command(
    message: _DateMsg,
    actor: Seat,
) -> Request:
    if isinstance(message, UndoAdvanceMsg):
        return UndoAdvance(actor=actor, confirm_at=message.confirm_at)
    read = WholeSaga(message.change_counter)
    if isinstance(message, AdvanceMsg):
        return Advance(
            actor=actor,
            read=read,
            target=message.target,
            own_dice=message.own_dice,
            request_id=message.request_id,
        )
    if isinstance(message, SetDateMsg):
        return SetDate(actor=actor, read=read, target=message.target)
    if isinstance(message, RunDowntimeMsg):
        return RunDowntime(
            actor=actor,
            read=read,
            until=SeasonYear(message.season, message.year),
            own_dice=message.own_dice,
            request_id=message.request_id,
        )
    return AdvanceSeason(
        actor=actor,
        read=read,
        own_dice=message.own_dice,
        request_id=message.request_id,
    )


def _new_character_command(
    message: CreateFromTemplateMsg | CreateAndTakeMsg, actor: Seat
) -> CreateFromTemplate | CreateAndTake:
    """The Command that makes the character `message` describes."""
    read = RecordsRead(message.read)
    if isinstance(message, CreateFromTemplateMsg):
        return CreateFromTemplate(
            actor=actor,
            read=read,
            template_id=message.template_id,
            name=message.name,
            covenant_id=message.covenant_id,
            answers=message.answers,
            start_in_play=message.start_in_play,
        )
    return CreateAndTake(
        actor=actor,
        read=read,
        type=message.character_type,
        name=message.name,
        covenant_id=message.covenant_id,
        kind=message.kind,
        picks=_pick_list(message.picks),
        takes=_takes(message.takes),
        least=message.least,
    )


def _house_rules_command(
    message: SwitchRuleMsg | SetAuraChangesMsg | SetSagaDefaultMsg, actor: Seat
) -> SwitchRule | SetAuraChanges | SetSagaDefault:
    if isinstance(message, SwitchRuleMsg):
        return SwitchRule(actor=actor, key=cast(RuleKey, message.key), on=message.on)
    if isinstance(message, SetSagaDefaultMsg):
        return SetSagaDefault(
            actor=actor,
            group=message.group,
            instead_of=message.instead_of,
            activity=message.activity,
        )
    return SetAuraChanges(
        actor=actor,
        instead_of=tuple(message.instead_of),
        changes=tuple(message.changes),
    )


def _set_conditions(message: SetConditionsMsg, actor: Seat) -> SetConditions:
    conditions = EveryCondition(
        marks=FatigueMarks(**message.marks.model_dump()),
        states=tuple(message.states),
        reserves_on=message.reserves_on,
        own=tuple(
            OwnCondition(id=x.id, name=x.name, note=x.note, last_day=x.last_day)
            for x in message.own
        ),
    )
    return SetConditions(
        actor=actor,
        read=RecordsRead(message.read),
        character_id=message.character_id,
        conditions=conditions,
    )


def build_portrait(message: SetPortraitMsg, seat_id: str) -> SetPortrait:
    return SetPortrait(
        actor=Seat(seat_id),
        read=RecordsRead(message.read),
        character_id=message.character_id,
        picture=message.piece if message.size else None,
    )


def _record_command(
    message: CreateRecordMsg | PutRecordMsg | DeleteRecordMsg, actor: Seat
) -> Create | Put | Delete:
    read = RecordsRead(message.read)
    if isinstance(message, DeleteRecordMsg):
        return Delete(actor=actor, read=read, character_id=message.id)
    if isinstance(message, PutRecordMsg):
        record = _record(message, message.id)
        return Put(actor=actor, read=read, record=record, words=message.words)
    record = _record(message, "")
    return Create(actor=actor, read=read, record=record, words=message.words)


def build_command(message: CommandMessage, seat_id: str) -> Request:
    """Turn a validated wire message into a frozen Command for `seat_id`."""
    actor = Seat(seat_id)
    match message:
        case CreateRecordMsg() | PutRecordMsg() | DeleteRecordMsg():
            return _record_command(message, actor)
        case CreateFromTemplateMsg() | CreateAndTakeMsg():
            return _new_character_command(message, actor)
        case (
            AdvanceMsg()
            | SetDateMsg()
            | AdvanceSeasonMsg()
            | RunDowntimeMsg()
            | UndoAdvanceMsg()
        ):
            return _date_command(message, actor)
        case SwitchRuleMsg() | SetAuraChangesMsg() | SetSagaDefaultMsg():
            return _house_rules_command(message, actor)
        case (
            CastSpellMsg()
            | RollAbilityMsg()
            | RollPersonalityMsg()
            | RollReputationMsg()
            | FatigueRollMsg()
            | RecoveryRollMsg()
            | BoundRollMsg()
            | OverdidItMsg()
            | StopDrawingOnReservesMsg()
            | RollTonightsSleepMsg()
        ):
            return replace(build_roll(message, seat_id), request_id=message.request_id)
        case DrawOnReservesMsg() | RestMsg() | RestEveryoneMsg() | SetFatigueMarksMsg():
            return _fatigue_command(message, actor)
        case (
            AggravateLingeringInjuryMsg()
            | RecordWoundMsg()
            | RemoveWoundMsg()
            | TakeBackDeathMsg()
            | SetDeathProphecyMetMsg()
            | SetEpitaphMsg()
            | SetMedicsMsg()
            | SetMagicalAidMsg()
        ):
            return _wound_command(message, actor)
        case SetPortraitMsg():
            return build_portrait(message, seat_id)
        case ForgetNameMsg():
            return _forget_command(message, actor)
        case GetLatestRollMsg():
            return LatestRoll(
                actor=actor,
                character_id=message.character_id,
                roll_request_id=message.roll_request_id,
            )
        case (
            BuyCharacteristicsMsg()
            | ChooseHouseMsg()
            | ChooseMythicKindMsg()
            | ChooseTraditionMsg()
            | ChangeVirtuesAndFlawsMsg()
            | DropVirtueOrFlawMsg()
            | EditHermeticBackgroundMsg()
        ):
            return _creation_command(message, actor)
        case (
            SpendCreationXpMsg()
            | SetCreationXpMsg()
            | TakeStartingSpellMsg()
            | DeclareLabSeasonsMsg()
            | RefundCreationXpMsg()
            | RenameAbilityMsg()
        ):
            return _ledger_command(message, actor)
        case FinishCreationMsg():
            return build_finish(message, seat_id)
        case SpendConfidenceMsg() | AwardConfidenceMsg() | RaiseConfidenceScoreMsg():
            return _confidence_command(message, actor)
        case NoteDeedMsg():
            return _deed_command(message, actor)
        case GiveGearMsg():
            return _gear_command(message, actor)
        case AddGoalMsg() | EditGoalMsg() | RemoveGoalMsg():
            return _goal_command(message, actor)
        case _DiaryEntryMsg():
            return _diary_entry_command(message, actor)
        case AddConditionMsg() | EditConditionMsg() | DeleteConditionMsg():
            return _condition_command(message, actor)
        case SetConditionsMsg():
            return _set_conditions(message, actor)
        case (
            AddRawVisMsg()
            | EditRawVisMsg()
            | AddTaintedRawVisMsg()
            | EditTaintedRawVisMsg()
            | DeleteRawVisMsg()
            | GiveRawVisMsg()
            | SetTaintedVisUsedMsg()
            | ConsumeVisPawnMsg()
        ):
            return _raw_vis_command(message, actor)
        case (
            AddCalendarEntryMsg()
            | EditCalendarEntryMsg()
            | DeleteCalendarEntryMsg()
            | RevealCalendarEntryMsg()
            | HideCalendarEntryMsg()
        ):
            return _calendar_command(message, actor)
        case AddPlaceMsg() | _PlaceMsg():
            return _place_command(message, actor)
        case AddBookMsg() | EditBookMsg() | DeleteBookMsg() | GiveBookMsg():
            return _book_command(message, actor)
        case (
            PlanSeasonMsg() | PlanSeasonRuledMsg() | SetDefaultPlanMsg() | DaysAwayMsg()
        ):
            return _plan_command(message, actor)
        case SetSeasonsStartAgeMsg() | LowerTeacherScoresMsg() | PlanSeasonBeforeMsg():
            return _before_play_command(message, actor)
        case AskForLessonMsg() | _LessonRequestMsg():
            return _lesson_request_command(message, actor)


def _json_value(value: object) -> object:
    if isinstance(value, tuple):
        return [_json_value(item) for item in cast(tuple[object, ...], value)]
    if isinstance(value, dict):
        return {
            str(k): _json_value(v) for k, v in cast(dict[object, object], value).items()
        }
    return value


class WireRecord(TypedDict):
    kind: str
    version: int
    fields: dict[str, object]


class WireSeatView(TypedDict):
    """A `SeatView` as a message carries it. The host builds this shape; a
    seat's app takes nothing about it on trust until `parse_remote_view` has
    checked it."""

    change_counter: int
    info: dict[str, object]
    records: list[WireRecord]
    pictures: list[str]


def _json_object(values: Mapping[str, object]) -> dict[str, object]:
    return {key: _json_value(value) for key, value in values.items()}


def serialize_seat_view(view: SeatView) -> WireSeatView:
    """Convert a `SeatView` into a JSON-ready dict for the wire."""
    return {
        "change_counter": view.change_counter,
        "info": _json_object(view.info),
        "records": [
            {
                "kind": rec.kind,
                "version": rec.version,
                "fields": _json_object(rec.fields),
            }
            for rec in view.records
        ],
        "pictures": sorted(view.pictures),
    }


class ErrorServerMsg(_WireModel):
    type: Literal["error"] = "error"
    code: ErrorCode
    message: str
    request_id: str | None = None
    #: With `locked`, how long it lasts.
    wait_seconds: int | None = None
    #: With `other_version`, whose app has to be updated.
    older: Side | None = None

    @classmethod
    def of(
        cls, refused: WireProtocolError, request_id: str | None = None
    ) -> ErrorServerMsg:
        return cls(
            code=refused.code,
            message=refused.message,
            request_id=request_id,
            wait_seconds=refused.wait_seconds,
            older=refused.older,
        )


class JoinStatusMsg(_WireModel):
    type: Literal["join_status"] = "join_status"
    #: `lapsed` also for a computer the host doesn't know, which is then told
    #: no seat and no words.
    status: JoinState
    seat_id: str | None = None
    #: What the player reads out for the storyguide to compare.
    words: list[str] | None = None

    @classmethod
    def of(cls, status: JoinStatus) -> JoinStatusMsg:
        return cls(
            status=status.state,
            seat_id=status.seat_id,
            words=list(status.words) or None,
        )


class ChunkMsg(_WireModel):
    type: Literal["chunk"] = "chunk"
    chunk_id: str
    index: int
    total: int
    data_b64: str


class ChallengeMsg(_WireModel):
    type: Literal["challenge"] = "challenge"
    #: Of the passcode change it was asked for, or None at sign-in.
    request_id: str | None = None
    salt: str
    nonce: str

    @classmethod
    def of(cls, challenge: Challenge, request_id: str | None = None) -> ChallengeMsg:
        return cls(request_id=request_id, salt=challenge.salt, nonce=challenge.nonce)


class PasscodeChangedMsg(_WireModel):
    type: Literal["passcode_changed"] = "passcode_changed"
    request_id: str


class WelcomeMsg(_WireModel):
    type: Literal["welcome"] = "welcome"
    seat_id: str
    role: Role
    view: SkipValidation[WireSeatView]


class ViewMsg(_WireModel):
    type: Literal["view"] = "view"
    request_id: str
    view: SkipValidation[WireSeatView]


class ViewUpdateMsg(_WireModel):
    type: Literal["view_update"] = "view_update"
    view: SkipValidation[WireSeatView]
    role: Role | None = None


class ResetRequestedMsg(_WireModel):
    type: Literal["reset_requested"] = "reset_requested"


class PictureMsg(_WireModel):
    type: Literal["picture"] = "picture"
    request_id: str
    name: str
    data_b64: str


class PictureErrorMsg(_WireModel):
    type: Literal["picture_error"] = "picture_error"
    request_id: str
    message: str


class PortraitWantedMsg(_WireModel):
    """The piece the host was just sent is here, and the next is wanted."""

    type: Literal["portrait_wanted"] = "portrait_wanted"
    request_id: str


class PageAnswerMsg(_WireModel):
    """What a `PageMsg` comes to: an `Answering`, and each long list in it the
    seat didn't say it holds, by the id the answer names it by."""

    type: Literal["page_answer"] = "page_answer"
    request_id: str
    answer: SkipValidation[object]
    listings: SkipValidation[dict[str, object]]


class LineMsg(_WireModel):
    """One term of a roll or a budget, with the book and optional page it comes from."""

    source_id: str
    label: str
    amount: int
    book: str
    page: PageNumber | None = None
    verified: bool
    cited: CitedText

    @classmethod
    def of(cls, line: Line, book_codes: BookCodes) -> LineMsg:
        return cls(
            source_id=line.source_id,
            label=line.label,
            amount=line.amount,
            book=line.citation.book,
            page=line.citation.page,
            verified=line.citation.verified,
            cited=book_codes.cite(line.citation),
        )


class RollSummary(_WireModel):
    #: What `spend_confidence` names the roll by. A summary with the id of an
    #: earlier one is that roll, amended.
    id: str
    total: int
    botches: int
    #: The die thrown: a simple one, if `stress_switched_off`, for the stress
    #: die that was asked for.
    mode: DieMode
    stress_switched_off: bool = False
    #: What was added to the die, Confidence included.
    lines: list[LineMsg] = Field(default_factory=list[LineMsg])
    #: The base botch dice, before `botch_adjustment`.
    botch_dice: list[LineMsg] = Field(default_factory=list[LineMsg])
    botch_adjustment: int = 0
    cant_botch: bool = False
    #: The circumstances the roller claimed. What each changed is in
    #: `lines`, `botch_dice`, `ease_factor` or `passed_over`.
    claimed_circumstances: list[str] = Field(default_factory=list[str])
    #: What was claimed on an Art the spell compared and didn't use, which is
    #: not in the total.
    passed_over: list[LineMsg] = Field(default_factory=list[LineMsg])
    #: The most a held entry lets the roll come to, which `total` already keeps
    #: to, so `total` may be less than the die and its lines add up to.
    most: LineMsg | None = None
    #: What makes any 0 with it a botch, whatever the botch dice show.
    always_botches: LineMsg | None = None
    confidence_points: int = 0
    #: The Ease Factor, whether the total reached it and by how much. A
    #: botched 0 reaches an Ease Factor of 0 and is still a botch.
    ease_factor: LineMsg | None = None
    met: bool | None = None
    margin: int | None = None

    @classmethod
    def of(cls, roll: Roll, roll_id: str, book_codes: BookCodes) -> RollSummary:
        outcome, always = roll.outcome, roll.breakdown.always_botches
        return cls(
            id=roll_id,
            total=roll.total,
            botches=roll.botches,
            mode=roll.die.mode,
            stress_switched_off=roll.stress_switched_off,
            lines=[LineMsg.of(line, book_codes) for line in roll.lines],
            botch_dice=[
                LineMsg.of(line, book_codes)
                for line in base_botch_dice(
                    roll.breakdown, adjustment=roll.botch_adjustment
                )
            ],
            botch_adjustment=roll.botch_adjustment,
            cant_botch=roll.cant_botch,
            claimed_circumstances=sorted(roll.claimed_circumstances),
            passed_over=[
                LineMsg.of(line, book_codes) for line in roll.breakdown.passed_over
            ],
            most=(
                None
                if (most := roll.breakdown.most) is None
                else LineMsg.of(most, book_codes)
            ),
            always_botches=(None if always is None else LineMsg.of(always, book_codes)),
            confidence_points=roll.confidence_points,
            ease_factor=(
                None if roll.target is None else LineMsg.of(roll.target, book_codes)
            ),
            met=None if outcome is None else outcome.met,
            margin=None if outcome is None else outcome.margin,
        )


class BotchDiceMsg(_WireModel):
    type: Literal["botch_dice"] = "botch_dice"
    request_id: str
    lines: list[LineMsg]
    can_botch: bool


class BotchDiceRefusedMsg(_WireModel):
    type: Literal["botch_dice_refused"] = "botch_dice_refused"
    request_id: str
    reason: RefusedFor
    words: str


class BudgetMsg(_WireModel):
    #: What is left, less than 0 if too much is spent, or the limit.
    total: int
    lines: list[LineMsg]

    @classmethod
    def of(cls, budget: Breakdown, book_codes: BookCodes) -> BudgetMsg:
        return cls(
            total=budget.total,
            lines=[LineMsg.of(line, book_codes) for line in budget.lines],
        )


class CheckMsg(_WireModel):
    """How one step of creation stands. An entry the budget couldn't count
    could be anything, so it isn't sent."""

    step: str
    mark: Mark
    words: str
    book: str
    page: PageNumber | None = None
    verified: bool
    cited: CitedText
    budget: BudgetMsg | None
    #: The most the step allows, worked out as a budget is.
    limit: BudgetMsg | None = None
    #: What the step may bring with it, which is neither judged nor applied.
    pending: list[LineMsg] = Field(default_factory=list[LineMsg])

    @classmethod
    def of(cls, check: Check, book_codes: BookCodes) -> CheckMsg:
        return cls(
            step=check.step,
            mark=check.mark,
            words=check.words,
            book=check.citation.book,
            page=check.citation.page,
            verified=check.citation.verified,
            cited=book_codes.cite(check.citation),
            budget=check.budget and BudgetMsg.of(check.budget, book_codes),
            limit=check.limit and BudgetMsg.of(check.limit, book_codes),
            pending=[LineMsg.of(line, book_codes) for line in check.pending],
        )


class ChecklistMsg(_WireModel):
    type: Literal["creation_checks"] = "creation_checks"
    request_id: str
    checks: list[CheckMsg]


class ChecklistRefusedMsg(_WireModel):
    type: Literal["creation_checks_refused"] = "creation_checks_refused"
    request_id: str
    reason: RefusedFor
    words: str


class WorkedOutMsg(_WireModel):
    date: SagaDate
    words: str


class MoveMsg(_WireModel):
    """What a move of the date came to (`Move`)."""

    worked: list[WorkedOutMsg]
    reached: SagaDate
    stopped: Stopped
    why: str
    rolled_for: str | None

    @classmethod
    def of(cls, move: Move) -> MoveMsg:
        return cls(
            worked=[
                WorkedOutMsg(date=each.date, words=each.words) for each in move.worked
            ],
            reached=move.reached,
            stopped=move.stopped,
            why=move.why,
            rolled_for=move.rolled_for,
        )


class CommandAppliedMsg(_WireModel):
    type: Literal["command_result"] = "command_result"
    request_id: str
    status: Literal["applied"] = "applied"
    change_counter: int | None
    created_id: str | None = None
    rolls: list[RollSummary] | None = None
    #: How the creation steps the Command looked at stood, before any effect
    #: of finishing ran.
    checks: list[CheckMsg] | None = None
    move: MoveMsg | None = None


class CommandNeedsConfirmationMsg(_WireModel):
    type: Literal["command_result"] = "command_result"
    request_id: str
    status: Literal["needs_confirmation"] = "needs_confirmation"
    change_counter: int
    changed_records: list[str]
    saga_changed: bool
    words: str


class CommandRefusedMsg(_WireModel):
    type: Literal["command_result"] = "command_result"
    request_id: str
    status: Literal["refused"] = "refused"
    reason: RefusedFor
    words: str
    checks: list[CheckMsg] | None = None


ServerMessage = (
    ErrorServerMsg
    | JoinStatusMsg
    | ChunkMsg
    | ChallengeMsg
    | WelcomeMsg
    | ViewMsg
    | ViewUpdateMsg
    | ResetRequestedMsg
    | PasscodeChangedMsg
    | PictureMsg
    | PictureErrorMsg
    | PortraitWantedMsg
    | PageAnswerMsg
    | BotchDiceMsg
    | BotchDiceRefusedMsg
    | ChecklistMsg
    | ChecklistRefusedMsg
    | CommandAppliedMsg
    | CommandNeedsConfirmationMsg
    | CommandRefusedMsg
)


def _strip_optional_none(model: _WireModel, dumped: dict[str, Any]) -> dict[str, Any]:
    """Omit optional `None` fields at every nested `_WireModel` depth while
    preserving required nullable fields (such as `CheckMsg.budget` and
    `CommandAppliedMsg.change_counter`) as explicit `null`."""
    fields = type(model).model_fields
    payload: dict[str, Any] = {}
    for key, info in fields.items():
        raw = getattr(model, key)
        if raw is None and not info.is_required():
            continue
        value = dumped[key]
        if isinstance(raw, _WireModel):
            value = _strip_optional_none(raw, value)
        elif isinstance(raw, list):
            value = [
                _strip_optional_none(item, item_dumped)
                if isinstance(item, _WireModel)
                else item_dumped
                for item, item_dumped in zip(
                    cast("list[object]", raw), value, strict=True
                )
            ]
        payload[key] = value
    return payload


def encode_server_message(message: ServerMessage) -> bytes:
    """Serialize a typed server response or push event to compact UTF-8 JSON,
    omitting optional `None` fields recursively across nested wire models and
    emitting required nullable fields as `null`."""
    payload = _strip_optional_none(message, message.model_dump(mode="json"))
    return json.dumps(payload, ensure_ascii=False, separators=(",", ":")).encode(
        "utf-8"
    )


#: Raw bytes per outbound chunk so its base64 + JSON envelope stays well under
#: `secure.MAX_MESSAGE` (64 KiB).
OUTBOUND_CHUNK_BYTES = 32 * 1024


def chunk_server_message(
    encoded: bytes, *, chunk_id: str, max_bytes: int
) -> list[bytes]:
    """Return `[encoded]` when it fits in `max_bytes`, or split it into
    ordered `ChunkMsg` frames each within `max_bytes`."""
    if len(encoded) <= max_bytes:
        return [encoded]
    parts = [
        encoded[i : i + OUTBOUND_CHUNK_BYTES]
        for i in range(0, len(encoded), OUTBOUND_CHUNK_BYTES)
    ]
    total = len(parts)
    return [
        encode_server_message(
            ChunkMsg(
                chunk_id=chunk_id,
                index=idx,
                total=total,
                data_b64=base64.b64encode(part).decode("ascii"),
            )
        )
        for idx, part in enumerate(parts)
    ]
