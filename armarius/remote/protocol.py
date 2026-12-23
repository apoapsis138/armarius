"""Strict pydantic wire message schemas and Command builder (ADR 0028, ADR 0048).

Every incoming wire frame is checked against `max_bytes` before UTF-8 or JSON
decoding. Every id field is checked as a plain id at the pydantic boundary
before any Command is constructed, and the Command's `actor` is always set by
the host from the authenticated connection, never from the message.
"""

from __future__ import annotations

import base64
import json
from typing import Annotated, Any, Literal, cast

from pydantic import (
    AfterValidator,
    BaseModel,
    ConfigDict,
    Field,
    TypeAdapter,
    ValidationError,
)

from ..commands import (
    AdvanceSeason,
    CastSpell,
    Create,
    Put,
    RecordsRead,
    Seat,
    SwitchRule,
    UndoSeason,
    WholeSaga,
)
from ..commands.writer import Request
from ..records import Record, check_plain_id
from ..rules import MOST_BOTCH_ADJUSTMENT, DieMode, Place, Realm
from ..rules.options import RuleKey
from ..seats import Role, SeatView
from ..store.boundary import problem, validate
from ..store.kinds import BY_NAME
from .limits import Limits


def _no_id(fields: dict[str, Any]) -> dict[str, Any]:
    if "id" in fields:
        raise ValueError("A record's fields must not carry its id.")
    return fields


PlainId = Annotated[str, AfterValidator(check_plain_id)]
RecordFields = Annotated[dict[str, Any], AfterValidator(_no_id)]
BotchAdjustment = Annotated[
    int, Field(ge=-MOST_BOTCH_ADJUSTMENT, le=MOST_BOTCH_ADJUSTMENT)
]
RecordKindName = Literal["covenant", "character"]
ErrorCode = Literal[
    "unauthenticated",
    "malformed",
    "revoked",
    "rate_limited",
    "oversized",
    "invalid_invite",
    "unavailable",
]

_STRICT = ConfigDict(extra="forbid", strict=True)


class WireProtocolError(ValueError):
    """A wire message failed size, shape, or state checks."""

    def __init__(self, code: ErrorCode, message: str) -> None:
        super().__init__(message)
        self.code: ErrorCode = code
        self.message = message


class _WireModel(BaseModel):
    model_config = _STRICT


class RedeemInviteMsg(_WireModel):
    type: Literal["redeem_invite"]
    invite: str = Field(min_length=1, max_length=2048)
    passcode_salt: str = Field(min_length=32, max_length=64)
    passcode_digest: str = Field(min_length=64, max_length=64)


class HelloMsg(_WireModel):
    type: Literal["hello"]
    seat_id: PlainId
    credential: str = Field(min_length=1, max_length=256)


class ProveMsg(_WireModel):
    type: Literal["prove"]
    proof: str = Field(min_length=64, max_length=64)


class RequestResetMsg(_WireModel):
    type: Literal["request_reset"]
    seat_id: PlainId


class CreateRecordMsg(_WireModel):
    """Wire message for creating a new record: carries no id field at all."""

    type: Literal["create"]
    request_id: PlainId
    kind: RecordKindName
    fields: RecordFields
    read: dict[PlainId, int] = Field(default_factory=dict)
    words: str = Field(min_length=1, max_length=500)
    as_role: Role


class PutRecordMsg(_WireModel):
    type: Literal["put"]
    request_id: PlainId
    kind: RecordKindName
    id: PlainId
    fields: RecordFields
    read: dict[PlainId, int]
    words: str = Field(min_length=1, max_length=500)
    as_role: Role


class AdvanceSeasonMsg(_WireModel):
    type: Literal["advance_season"]
    request_id: PlainId
    change_counter: int = Field(ge=0)
    as_role: Role


class UndoSeasonMsg(_WireModel):
    type: Literal["undo_season"]
    request_id: PlainId
    confirm_at: int | None = Field(default=None, ge=0)
    as_role: Role


class SwitchRuleMsg(_WireModel):
    type: Literal["switch_rule"]
    request_id: PlainId
    key: PlainId
    on: bool
    as_role: Role


class CastSpellMsg(_WireModel):
    type: Literal["cast_spell"]
    request_id: PlainId
    character_id: PlainId
    spell_id: PlainId
    read: dict[PlainId, int]
    realm: Realm
    aura: int = Field(ge=0, le=10)
    mode: DieMode
    within_focus: bool
    botch_adjustment: BotchAdjustment = 0
    cant_botch: bool = False
    as_role: Role


class GetViewMsg(_WireModel):
    type: Literal["get_view"]
    request_id: PlainId


class GetPictureMsg(_WireModel):
    type: Literal["get_picture"]
    request_id: PlainId
    name: str = Field(min_length=1, max_length=128)


PreAuthMessage = RedeemInviteMsg | HelloMsg | ProveMsg | RequestResetMsg
CommandMessage = (
    CreateRecordMsg
    | PutRecordMsg
    | AdvanceSeasonMsg
    | UndoSeasonMsg
    | SwitchRuleMsg
    | CastSpellMsg
)
ClientMessage = Annotated[
    PreAuthMessage | CommandMessage | GetViewMsg | GetPictureMsg,
    Field(discriminator="type"),
]

_CLIENT_ADAPTER: TypeAdapter[ClientMessage] = TypeAdapter(ClientMessage)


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
        raise WireProtocolError("malformed", problem(exc, whole="message")) from exc
    except ValueError as exc:
        raise WireProtocolError("malformed", "Message was not understood.") from exc


def _record(message: CreateRecordMsg | PutRecordMsg, record_id: str) -> Record:
    try:
        return validate(
            BY_NAME[message.kind],
            {**message.fields, "id": record_id},
            found_in="message",
        )
    except ValueError as exc:
        raise WireProtocolError("malformed", str(exc)) from exc


def build_command(message: CommandMessage, seat_id: str) -> Request:
    """Turn a validated wire message into a frozen Command for `seat_id`."""
    actor = Seat(seat_id)
    match message:
        case CreateRecordMsg():
            return Create(
                actor=actor,
                read=RecordsRead(message.read),
                record=_record(message, ""),
                words=message.words,
            )
        case PutRecordMsg():
            return Put(
                actor=actor,
                read=RecordsRead(message.read),
                record=_record(message, message.id),
                words=message.words,
            )
        case AdvanceSeasonMsg():
            return AdvanceSeason(actor=actor, read=WholeSaga(message.change_counter))
        case UndoSeasonMsg():
            return UndoSeason(actor=actor, confirm_at=message.confirm_at)
        case SwitchRuleMsg():
            return SwitchRule(
                actor=actor, key=cast(RuleKey, message.key), on=message.on
            )
        case CastSpellMsg():
            try:
                place = Place(realm=message.realm, aura=message.aura)
            except ValueError as exc:
                raise WireProtocolError("malformed", str(exc)) from exc
            return CastSpell(
                actor=actor,
                read=RecordsRead(message.read),
                character_id=message.character_id,
                spell_id=message.spell_id,
                place=place,
                mode=message.mode,
                within_focus=message.within_focus,
                botch_adjustment=message.botch_adjustment,
                cant_botch=message.cant_botch,
            )


def _json_value(value: object) -> object:
    if isinstance(value, tuple):
        return [_json_value(item) for item in cast(tuple[object, ...], value)]
    if isinstance(value, dict):
        return {
            str(k): _json_value(v) for k, v in cast(dict[object, object], value).items()
        }
    return value


def serialize_seat_view(view: SeatView) -> dict[str, Any]:
    """Convert a `SeatView` into a JSON-ready dict for the wire."""
    return {
        "change_counter": view.change_counter,
        "info": _json_value(dict(view.info)),
        "records": [
            {
                "kind": rec.kind,
                "version": rec.version,
                "fields": _json_value(dict(rec.fields)),
            }
            for rec in view.records
        ],
        "pictures": sorted(view.pictures),
        "diary": [
            {
                "year": entry.year,
                "season": entry.season,
                "actor": entry.actor,
                "words": entry.words,
            }
            for entry in view.diary
        ],
    }


class ErrorServerMsg(_WireModel):
    type: Literal["error"] = "error"
    code: ErrorCode
    message: str
    request_id: str | None = None


class PendingApprovalMsg(_WireModel):
    type: Literal["pending_approval"] = "pending_approval"
    seat_id: str


class ApprovedMsg(_WireModel):
    type: Literal["approved"] = "approved"
    seat_id: str
    credential: str


class ChunkMsg(_WireModel):
    type: Literal["chunk"] = "chunk"
    chunk_id: str
    index: int
    total: int
    data_b64: str


class ChallengeMsg(_WireModel):
    type: Literal["challenge"] = "challenge"
    salt: str
    nonce: str


class WelcomeMsg(_WireModel):
    type: Literal["welcome"] = "welcome"
    seat_id: str
    role: Role
    view: dict[str, Any]


class ViewMsg(_WireModel):
    type: Literal["view"] = "view"
    request_id: str
    view: dict[str, Any]


class ViewUpdateMsg(_WireModel):
    type: Literal["view_update"] = "view_update"
    view: dict[str, Any]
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


class RollSummary(_WireModel):
    total: int
    botches: int
    mode: DieMode


class CommandAppliedMsg(_WireModel):
    type: Literal["command_result"] = "command_result"
    request_id: str
    status: Literal["applied"] = "applied"
    change_counter: int | None
    created_id: str | None = None
    rolls: list[RollSummary] | None = None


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
    reason: str
    words: str


ServerMessage = (
    ErrorServerMsg
    | PendingApprovalMsg
    | ApprovedMsg
    | ChunkMsg
    | ChallengeMsg
    | WelcomeMsg
    | ViewMsg
    | ViewUpdateMsg
    | ResetRequestedMsg
    | PictureMsg
    | PictureErrorMsg
    | CommandAppliedMsg
    | CommandNeedsConfirmationMsg
    | CommandRefusedMsg
)


def encode_server_message(message: ServerMessage) -> bytes:
    """Serialize a typed server response or push event to compact UTF-8 JSON."""
    fields = type(message).model_fields
    payload = {
        key: value
        for key, value in message.model_dump(mode="json").items()
        if value is not None or fields[key].is_required()
    }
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
