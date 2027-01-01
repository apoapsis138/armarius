"""The strict decoder of a seat's messages at the Wire seam (ADR 0048,
docs/threat-model-remote-seats.md)."""

from __future__ import annotations

import json
from typing import Any

import pytest
from hypothesis import given
from hypothesis import strategies as st

from armarius.remote.protocol import (
    WireProtocolError,
    build_command,
    decode_client_message,
)


@given(
    payload=st.binary(max_size=512),
    fields=st.dictionaries(
        st.text(max_size=12),
        st.one_of(
            st.none(),
            st.booleans(),
            st.integers(-10, 10),
            st.text(max_size=12),
            st.lists(st.integers(0, 5), max_size=3),
        ),
        max_size=5,
    ),
)
def test_wire_decoder_fuzz_never_raises_outside_protocol_error(
    payload: bytes, fields: dict[str, Any]
) -> None:
    try:
        decode_client_message(payload, max_bytes=256)
    except WireProtocolError as exc:
        assert exc.code in ("oversized", "malformed", "other_version")
    raw_create = json.dumps(
        {
            "type": "create",
            "request_id": "fuzz-1",
            "kind": "character",
            "fields": fields,
            "words": "Fuzz.",
            "as_role": "player",
        }
    ).encode("utf-8")
    try:
        msg = decode_client_message(raw_create)
        assert msg.type == "create"
        build_command(msg, "ana")
    except WireProtocolError as exc:
        assert exc.code in ("oversized", "malformed")


_PORTRAIT = {
    "type": "set_portrait",
    "request_id": "up",
    "character_id": "ch-ana",
    "read": {"ch-ana": 1},
    "size": 3,
    "piece": "QUJD",
    "as_role": "player",
}
_PIECE = {
    "type": "portrait_part",
    "request_id": "up-1",
    "upload": "up",
    "at": 1,
    "piece": "QUJD",
    "as_role": "player",
}


def test_wire_decoder_refuses_bad_ids_and_id_in_create_fields() -> None:
    for bad in (
        {
            "type": "create",
            "request_id": "r1",
            "kind": "covenant",
            "fields": {"id": "x", "name": "A"},
            "words": "W.",
            "as_role": "storyguide",
        },
        {
            "type": "put",
            "request_id": "r1",
            "kind": "covenant",
            "id": "../etc",
            "fields": {"name": "A"},
            "read": {},
            "words": "W.",
            "as_role": "storyguide",
        },
        {
            "type": "put",
            "request_id": "r1",
            "kind": "covenant",
            "id": "cov-1",
            "fields": {"name": "A"},
            "read": {"BAD ID": 1},
            "words": "W.",
            "as_role": "storyguide",
        },
        {
            "type": "create",
            "request_id": "r1",
            "kind": "covenant",
            "fields": {"name": "A"},
            "words": "W.",
            "actor": "host",
            "as_role": "storyguide",
        },
        {
            "type": "create",
            "request_id": "r1",
            "kind": "covenant",
            "fields": {"name": "A"},
            "words": "W.",
        },
        {**_PORTRAIT, "character_id": "../ch-ana", "read": {"../ch-ana": 1}},
        {**_PORTRAIT, "request_id": "../up"},
        {**_PIECE, "upload": "..\\up"},
        {**_PIECE, "request_id": "a/b"},
    ):
        with pytest.raises(WireProtocolError) as caught:
            decode_client_message(json.dumps(bad).encode("utf-8"))
        assert caught.value.code == "malformed"
    for good in (_PORTRAIT, _PIECE):
        decode_client_message(json.dumps(good).encode("utf-8"))
