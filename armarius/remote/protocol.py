"""Strict pydantic wire message schemas and Command builder (ADR 0028, ADR 0048).

Every incoming wire frame is checked against `max_bytes` before UTF-8 or JSON
decoding. Every id field is checked as a plain id at the pydantic boundary
before any Command is constructed, and the Command's `actor` is always set by
the host from the authenticated connection, never from the message.
"""

from __future__ import annotations

import json
from typing import Annotated, Any, Literal, cast

from pydantic import (
    AfterValidator,
    BaseModel,
    ConfigDict,
    Field,
    TypeAdapter,
    ValidationError,
    field_validator,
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
from ..records import check_plain_id
from ..rules import DieMode, Place, Realm
from ..rules.options import RuleKey
from ..seats import SeatView
from ..store import InvalidRecord
from ..store.boundary import validate
from ..store.kinds import BY_NAME
from .limits import Limits

PlainId = Annotated[str, AfterValidator(check_plain_id)]
RecordKindName = Literal["covenant", "character"]

_STRICT = ConfigDict(extra="forbid", strict=True)


class WireProtocolError(ValueError):
    """A wire message failed size, shape, or state checks."""

    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code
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
    fields: dict[str, Any]
    read: dict[PlainId, int] = Field(default_factory=dict)
    words: str = Field(min_length=1, max_length=500)

    @field_validator("fields")
    @classmethod
    def _no_id_field(cls, value: dict[str, Any]) -> dict[str, Any]:
        if "id" in value:
            raise ValueError("A new record message must not carry an id.")
        return value


class PutRecordMsg(_WireModel):
    type: Literal["put"]
    request_id: PlainId
    kind: RecordKindName
    id: PlainId
    fields: dict[str, Any]
    read: dict[PlainId, int]
    words: str = Field(min_length=1, max_length=500)

    @field_validator("fields")
    @classmethod
    def _no_id_in_fields(cls, value: dict[str, Any]) -> dict[str, Any]:
        if "id" in value:
            raise ValueError("Put fields must not repeat id.")
        return value


class AdvanceSeasonMsg(_WireModel):
    type: Literal["advance_season"]
    request_id: PlainId
    change_counter: int = Field(ge=0)


class UndoSeasonMsg(_WireModel):
    type: Literal["undo_season"]
    request_id: PlainId
    confirm_at: int | None = Field(default=None, ge=0)


class SwitchRuleMsg(_WireModel):
    type: Literal["switch_rule"]
    request_id: PlainId
    key: PlainId
    on: bool


class CastSpellMsg(_WireModel):
    type: Literal["cast_spell"]
    request_id: PlainId
    character_id: PlainId
    spell_id: PlainId
    read: dict[PlainId, int]
    realm: Realm
    aura: int = Field(ge=0, le=10)
    mode: DieMode
    botch_dice: int = Field(ge=0, le=100)
    within_focus: bool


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
    RedeemInviteMsg
    | HelloMsg
    | ProveMsg
    | RequestResetMsg
    | CreateRecordMsg
    | PutRecordMsg
    | AdvanceSeasonMsg
    | UndoSeasonMsg
    | SwitchRuleMsg
    | CastSpellMsg
    | GetViewMsg
    | GetPictureMsg,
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
    except (ValidationError, UnicodeDecodeError, ValueError) as exc:
        raise WireProtocolError("malformed", "Message was not understood.") from exc


def build_command(message: CommandMessage, seat_id: str) -> Request:
    """Turn a validated wire message into a frozen Command for `seat_id`."""
    actor = Seat(seat_id)
    match message:
        case CreateRecordMsg():
            kind = BY_NAME[message.kind]
            try:
                record = validate(
                    kind, {**message.fields, "id": ""}, found_in="message"
                )
            except (InvalidRecord, ValueError) as exc:
                raise WireProtocolError("malformed", str(exc)) from exc
            return Create(
                actor=actor,
                read=RecordsRead(message.read),
                record=record,
                words=message.words,
            )
        case PutRecordMsg():
            kind = BY_NAME[message.kind]
            try:
                record = validate(
                    kind, {**message.fields, "id": message.id}, found_in="message"
                )
            except (InvalidRecord, ValueError) as exc:
                raise WireProtocolError("malformed", str(exc)) from exc
            return Put(
                actor=actor,
                read=RecordsRead(message.read),
                record=record,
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
                botch_dice=message.botch_dice,
                within_focus=message.within_focus,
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


def encode_server_message(payload: dict[str, Any]) -> bytes:
    """Serialize a server response or push event to compact UTF-8 JSON bytes."""
    return json.dumps(payload, ensure_ascii=False, separators=(",", ":")).encode(
        "utf-8"
    )
