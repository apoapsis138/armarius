"""Who may have a voting sigil, or hold another's.

Book cited: Ars Magica Fifth Edition: Definitive Edition, pp. 15, 16, 22, 224
"""

from __future__ import annotations

from dataclasses import replace
from pathlib import Path
from typing import Any

from conftest import bare, made_up_pack, new_saga, writer_on

from armarius.catalog import load_definitive_edition
from armarius.commands import (
    Applied,
    Command,
    Create,
    Put,
    RecordsRead,
    Refused,
    Seat,
)
from armarius.records import Character, Grant, TakenEntry
from armarius.store import SagaReader

SG = Seat("sg")


def test_only_members_of_the_order_have_a_voting_sigil_or_hold_one(tmp_path: Path):
    """Magi and Redcaps are its members (DE pp. 15, 16, 22 and 224). What an
    entry opens says who is a Redcap, so a homebrew one can too."""
    virtue = {"kind": "virtue", "size": "minor", "category": "general"}
    ours = made_up_pack(
        tmp_path / "ours",
        *(
            {"id": key, "name": key, **virtue}
            | {"facts": [{"name": "opens", "target": target}]}
            for key, target in (
                ("vf_courier", "house_mercere"),
                ("vf_chosen", "kind_devil_child"),
            )
        ),
        base=load_definitive_edition(),
    )

    def made(name: str, **has: Any) -> Character:
        return Character(id=name, name=name, storyguide_id="sg", **has)

    def holding(name: str, entry: str) -> Character:
        return made(name, virtues_and_flaws=(TakenEntry(id=entry, copy_id=name),))

    magus, other = made("magus", type="magus"), made("other", type="magus")
    redcap, courier = holding("redcap", "vf_redcap"), holding("courier", "vf_courier")
    grog, chosen = made("grog", type="grog"), holding("chosen", "vf_chosen")
    # What a House gave doesn't make them a member once they are no magus.
    by_house = Grant(
        by="house_ex_miscellanea",
        by_house=True,
        reason="House A",
        book="House Rules",
        page=9,
    )
    freed = TakenEntry(id="vf_redcap", grant=by_house, copy_id="given")
    given = made("given", virtues_and_flaws=(freed,))
    # A saga may hold links that an edit may not make.
    lent = made("lent", type="magus", sigil_holder_id="grog")
    lender = made("lender", type="grog", sigil_holder_id="magus")
    everyone = (magus, other, redcap, courier, grog, chosen, given, lent, lender)
    path = new_saga(tmp_path, *everyone)

    def asks(record: Character, holder: str | None) -> tuple[Command, Command]:
        with SagaReader.open(path) as saga:
            kept = {each.record.id: each.version for each in saga.find(Character)}
        named = replace(record, sigil_holder_id=holder)
        read = RecordsRead(kept)
        # A new character's copies have no ids yet.
        new = replace(named, id="", virtues_and_flaws=bare(named.virtues_and_flaws))
        return (
            Put(actor=SG, read=read, record=named, words="Set."),
            Create(actor=SG, record=new, words="Made."),
        )

    with writer_on(path, catalog=ours) as writer:
        writer.admit("sg", "storyguide")
        for record, holder in (
            *((magus, holder) for holder in ("grog", "chosen", "given")),
            *((record, "other") for record in (grog, chosen, given)),
            (lent, "chosen"),
            (lender, "other"),
        ):
            for ask in asks(record, holder):
                with SagaReader.open(path) as saga:
                    before = saga.change_counter, saga.find(Character), saga.diary()
                    refused = writer.submit(ask).result(10)
                    assert isinstance(refused, Refused)
                    assert "member of the Order" in refused.words
                    now = saga.change_counter, saga.find(Character), saga.diary()
                    assert now == before
        for record, holder in (
            *((magus, holder) for holder in ("redcap", "courier", "other", None)),
            *((record, "magus") for record in (redcap, courier)),
            # What was saved stays through another edit, and can be cleared.
            *(
                (replace(record, name="Changed"), record.sigil_holder_id)
                for record in (lent, lender)
            ),
            *((record, None) for record in (lent, lender)),
        ):
            applied = writer.submit(asks(record, holder)[0]).result(10)
            assert isinstance(applied, Applied)
            with SagaReader.open(path) as saga:
                kept = saga.get(Character, record.id).record
            assert kept == replace(record, sigil_holder_id=holder)
        refused = writer.submit(asks(lent, "grog")[0]).result(10)
        assert isinstance(refused, Refused) and refused.reason == "invalid"
