"""Written Handouts (handouts.py): the storyguide writes them ahead in a
Handouts list in Saga content, each a title, a Stationery, text in the
app's markup with the handout tags, up to four pictures, who found it,
where, and the Story it belongs to. Only the storyguide holds them until
they are Shown."""

from dataclasses import asdict
from pathlib import Path

import pytest

from ars_magica_manager import (
    commands,
    handout_access,
    handouts,
    packs,
    record_links,
    section_verbs,
    story_lines,
    transfer,
    viewing,
)
from ars_magica_manager import handout_layout as layout
from ars_magica_manager import page_lists as pls
from ars_magica_manager.filter_state import facet_options
from ars_magica_manager.forms import handouts as handout_forms
from ars_magica_manager.forms import more
from ars_magica_manager.forms.handouts import preview_handout
from ars_magica_manager.markup import escape
from ars_magica_manager.models import (
    PAGE,
    PROCLAMATION,
    STATIONERY,
    STORY_EVENT,
    VELLUM,
    AtlasMap,
    Character,
    Covenant,
    CovenantDiaryEntry,
    Handout,
    HandoutPicture,
    HandoutShow,
    Neighbour,
    Player,
    Saga,
)
from ars_magica_manager.paths import HANDOUTS, MAPS, PORTRAITS
from ars_magica_manager.references import Ref
from ars_magica_manager.seat_view import seat_view
from ars_magica_manager.sections import HANDOUTS_SECTION


def _saga() -> Saga:
    """Aelfric of Fengheld, the Drachenfels (a Place), a map with a
    picture, and an open story, The Black Tower."""
    saga = Saga(id="s", name="Saga")
    saga.players = [Player("ana", "Ana"), Player("sg", "Sue", "storyguide")]
    saga.covenants = [Covenant(id="c", saga_id="s", name="Fengheld", played=True)]
    saga.characters = [
        Character(
            id="aelfric",
            name="Aelfric",
            type="magus",
            covenant_id="c",
            portrait="aelfric.png",
        )
    ]
    saga.neighbours = [
        Neighbour(id="drachen", name="The Drachenfels", kind="place", realm="Magic")
    ]
    saga.maps = [AtlasMap(id="m", name="The Rhine", picture="rhine.png")]
    story_lines.make(saga, saga.covenants[0], "The Black Tower", when=(1220, "Spring"))
    return saga


def _ops(saga: Saga) -> commands.SectionOps:
    return section_verbs.ops_of(saga, saga)[HANDOUTS_SECTION]


def _fields(step: object) -> dict:
    assert isinstance(step, commands.Form)
    return {f.key: f for f in step.fields()}


def _values(step: object) -> dict:
    return {k: f.value for k, f in _fields(step).items() if f.kind != "info"}


def _problem(step: object, values: dict) -> str | None:
    assert isinstance(step, commands.Form)
    given = {**_values(step), **values}
    return step.validate(given) if step.validate else None


def _answer(step: object, values: dict) -> object:
    assert isinstance(step, commands.Form)
    given = {**_values(step), **values}
    problem = step.validate(given) if step.validate else None
    assert problem is None, problem
    return step.apply(given)


def _add(saga: Saga, **values: object) -> Handout:
    add = _ops(saga).add
    assert add is not None
    _answer(add(), {"title": "A letter", **values})
    return saga.handouts[-1]


# -- the record --


def test_the_saga_keeps_handouts_and_older_saves_load_with_none():
    saga = _saga()
    saga.handouts = [
        Handout(
            "h",
            title="A letter",
            stationery=PROCLAMATION,
            text="[heading] Hear ye",
            pictures=[HandoutPicture(MAPS, "rhine.png")],
            found_by_id="aelfric",
            place_id="drachen",
        )
    ]
    again = Saga.from_dict(asdict(saga))
    assert again.handouts == saga.handouts
    del_data = asdict(saga)
    del del_data["handouts"]
    assert Saga.from_dict(del_data).handouts == []


def test_there_are_four_stationeries():
    assert STATIONERY == ("vellum", "sealed letter", "proclamation", "page")


# -- links to records --

FENGHELD = Ref("covenants", "c", "Fengheld")
DRACHENFELS = Ref("neighbours", "drachen", "The Drachenfels")
SUE = viewing.viewer_for(Player("sg", "Sue", "storyguide"))
ANA = viewing.viewer_for(Player("ana", "Ana"))


def _linked() -> tuple[Saga, Handout]:
    """A page naming Fengheld (known) and the Drachenfels, which the
    players don't know of yet, each linked."""
    saga = _saga()
    drachenfels = saga.neighbour("drachen")
    assert drachenfels is not None
    drachenfels.known = False
    handout = Handout(
        "h",
        title="Notes",
        stationery=PAGE,
        text="Fengheld sent us to The Drachenfels.",
        links=["covenants:c", "neighbours:drachen"],
    )
    saga.handouts = [handout]
    return saga, handout


def test_a_handout_keeps_its_links_and_older_saves_load_with_none():
    saga, handout = _linked()
    assert Saga.from_dict(asdict(saga)).handouts == [handout]
    data = asdict(handout)
    del data["links"]
    assert Handout.from_dict(data).links == []


def test_a_reader_is_given_only_the_links_they_may_open():
    saga, handout = _linked()
    assert handouts.links_of(saga, handout, SUE) == (FENGHELD, DRACHENFELS)
    assert handouts.links_of(saga, handout, ANA) == (FENGHELD,)


def test_a_link_takes_its_record_s_name_now():
    saga, handout = _linked()
    saga.covenants[0].name = "New Fengheld"
    (found, _) = handouts.links_of(saga, handout, SUE)
    assert found.name == "New Fengheld"


def test_a_deleted_record_s_link_is_dropped():
    saga, handout = _linked()
    gone = saga.neighbour("drachen")
    assert gone is not None
    saga.neighbours.remove(gone)
    record_links.forget(saga, record_links.NEIGHBOURS, gone)
    assert handout.links == ["covenants:c"]


def test_the_list_s_preview_draws_the_links_the_reader_may_open():
    saga, handout = _linked()
    shown = handouts.preview_reading(saga, handout, viewer=ANA)
    assert shown.laid.blocks[0].links == (FENGHELD,)


def test_following_a_link_from_the_list_s_preview_opens_the_record():
    saga, _handout = _linked()
    form = preview_handout(saga, 0)
    assert isinstance(form, commands.Form)
    assert form.apply({layout.FOLLOW: FENGHELD}) == commands.Go(FENGHELD)
    assert form.apply({}) is None


def _fill_links(saga: Saga, text: str) -> str:
    """The text once the add form's Link records has Fengheld chosen."""
    add = _ops(saga).add
    assert add is not None
    fills = _fields(add())["links"].fills
    assert fills is not None
    return fills({"text": text, "links": ["covenants:c"]})["text"]


def test_linking_a_record_writes_its_name_into_the_text():
    assert _fill_links(_saga(), "We went") == "We went\nFengheld"
    assert _fill_links(_saga(), "Fengheld it is.") == "Fengheld it is."


def test_a_name_linked_after_a_tag_s_line_starts_its_own_line():
    assert _fill_links(_saga(), "[picture 1]") == "[picture 1]\nFengheld"


def test_linking_a_record_with_no_name_writes_nothing():
    saga = _saga()
    saga.covenants[0].name = ""
    assert _fill_links(saga, "We went") == "We went"


def test_a_record_renamed_since_it_was_linked_does_not_stop_an_edit():
    saga, _handout = _linked()
    saga.covenants[0].name = "New Fengheld"
    edit = _ops(saga).edit
    assert edit is not None
    assert _problem(edit(0), {"title": "Renamed notes"}) is None


def test_the_form_keeps_the_links_chosen():
    saga = _saga()
    handout = _add(
        saga,
        stationery=PAGE,
        text="To The Drachenfels.",
        links=["neighbours:drachen"],
    )
    assert handout.links == ["neighbours:drachen"]
    edit = _ops(saga).edit
    assert edit is not None
    assert _values(edit(0))["links"] == ["neighbours:drachen"]


def test_a_linked_record_s_name_must_be_in_the_text():
    saga = _saga()
    add = _ops(saga).add
    assert add is not None
    problem = _problem(add(), {"title": "A", "text": "x", "links": ["covenants:c"]})
    assert problem == "A linked record's name must be in the text: Fengheld."


def test_a_missing_name_is_written_in_the_refusal_as_typed():
    saga = _saga()
    saga.covenants[0].name = "[Tower] Guard"
    add = _ops(saga).add
    assert add is not None
    problem = _problem(add(), {"title": "A", "text": "x", "links": ["covenants:c"]})
    assert problem == (
        f"A linked record's name must be in the text: {escape('[Tower] Guard')}."
    )


def test_a_handout_links_at_most_so_many_records():
    many = [Ref("characters", str(n), "A") for n in range(handouts.MOST_LINKS + 1)]
    assert handouts.why_not("A", "A", 0, many) == (
        f"A Handout links at most {handouts.MOST_LINKS} records."
    )


def test_page_is_one_of_the_stationery_choices():
    add = _ops(_saga()).add
    assert add is not None
    fields = _fields(add())
    assert ("Page", PAGE) in fields["stationery"].options


# -- the form --


def test_add_writes_a_handout_with_its_stationery_text_finder_place_and_story():
    saga = _saga()
    add = _ops(saga).add
    assert add is not None
    form = add()
    fields = _fields(form)
    assert list(fields) == [
        "title",
        "stationery",
        "text",
        "links",
        "pictures",
        "found_by",
        "place",
        "story",
        "about",
        f"{handout_forms.GRANT}ana",
        f"{handout_forms.GRANT}sg",
    ]
    assert fields["stationery"].value == VELLUM
    assert [v for _l, v in fields["found_by"].options] == ["aelfric"]
    assert [v for _l, v in fields["place"].options] == ["drachen"]
    assert [label for label, _v in fields["story"].options] == ["The Black Tower"]
    _answer(
        form,
        {
            "title": "The Count's Proclamation",
            "stationery": PROCLAMATION,
            "text": "[heading] Hear ye\nThe ford is closed.",
            "found_by": "aelfric",
            "place": "drachen",
            "story": fields["story"].options[0][1],
        },
    )
    (handout,) = saga.handouts
    assert handout.title == "The Count's Proclamation"
    assert handout.stationery == PROCLAMATION
    assert handout.text == "[heading] Hear ye\nThe ford is closed."
    assert (handout.found_by_id, handout.place_id) == ("aelfric", "drachen")
    assert handout.story_id == saga.covenants[0].diary[0].story_id != ""


def test_edit_opens_the_chosen_handout_as_it_is():
    saga = _saga()
    _add(saga, text="First words.")
    edit = _ops(saga).edit
    assert edit is not None
    form = edit(0)
    assert _values(form)["text"] == "First words."
    _answer(form, {"title": "A better letter"})
    assert saga.handouts[0].title == "A better letter"


def test_a_handout_needs_a_title():
    saga = _saga()
    add = _ops(saga).add
    assert add is not None
    assert _fields(add())["title"].required


def test_the_text_is_at_most_twenty_thousand_characters():
    saga = _saga()
    add = _ops(saga).add
    assert add is not None
    form = add()
    assert _problem(form, {"title": "x", "text": "a" * 20_000}) is None
    assert _problem(form, {"title": "x", "text": "a" * 20_001}) == (
        "A Handout's text is at most 20,000 characters (this is 20,001)."
    )


def test_the_text_keeps_the_character_rule():
    saga = _saga()
    add = _ops(saga).add
    assert add is not None
    problem = _problem(add(), {"title": "x", "text": "A seal \u200b here"})
    assert problem is not None and "U+200B" in problem
    problem = _problem(add(), {"title": f"A {chr(0x202E)} title", "text": ""})
    assert problem is not None and "U+202E" in problem


def test_a_handout_has_at_most_four_pictures():
    saga = _saga()
    add = _ops(saga).add
    assert add is not None
    form = add()
    four = [f"{MAPS}:{n}.png" for n in ("a", "b", "c", "d")]
    assert _problem(form, {"title": "x", "pictures": four}) is None
    assert _problem(form, {"title": "x", "pictures": [*four, f"{MAPS}:x.png"]}) == (
        "A Handout has at most 4 pictures."
    )


def test_pictures_come_from_those_in_the_saga():
    saga = _saga()
    saga.handouts = [Handout("old", pictures=[HandoutPicture(HANDOUTS, "seal.png")])]
    assert handouts.picture_choices(saga) == [
        ("Maps", "The Rhine (map)", f"{MAPS}:rhine.png:m"),
        ("Portraits", "Aelfric (portrait)", f"{PORTRAITS}:aelfric.png:aelfric"),
        ("Handout pictures", "seal.png (handout picture)", f"{HANDOUTS}:seal.png"),
    ]
    handout = _add(saga, pictures=[f"{MAPS}:rhine.png:m", f"{HANDOUTS}:seal.png"])
    assert handout.pictures == [
        HandoutPicture(MAPS, "rhine.png", "m"),
        HandoutPicture(HANDOUTS, "seal.png"),
    ]


def test_two_characters_sharing_a_portrait_are_each_listed_and_named():
    saga = _saga()
    saga.characters.append(
        Character(id="bertha", name="Bertha", type="companion", portrait="aelfric.png")
    )
    portraits = [
        (label, ref)
        for kind, label, ref in handouts.picture_choices(saga)
        if kind == "Portraits"
    ]
    assert [label for label, _ in portraits] == [
        "Aelfric (portrait)",
        "Bertha (portrait)",
    ]
    handout = _add(saga, pictures=[portraits[1][1]])
    (picture,) = handout.pictures
    assert handouts.picture_name(saga, picture) == "Bertha"
    assert handouts.ref_label(saga, handouts.picture_ref(picture)) == (
        "Bertha (portrait)"
    )


def test_one_file_is_kept_once_however_it_was_chosen():
    saga = _saga()
    saga.characters.append(
        Character(id="bertha", name="Bertha", type="companion", portrait="aelfric.png")
    )
    # An older save's picture, then the same file chosen as Aelfric's and
    # as Bertha's: one picture, Aelfric's.
    handout = _add(
        saga,
        pictures=[
            f"{PORTRAITS}:aelfric.png",
            f"{PORTRAITS}:aelfric.png:aelfric",
            f"{PORTRAITS}:aelfric.png:bertha",
        ],
    )
    assert handout.pictures == [HandoutPicture(PORTRAITS, "aelfric.png", "aelfric")]


def test_a_picture_is_chosen_from_the_saga_or_a_new_file():
    add = _ops(_saga()).add
    assert add is not None
    pictures = _fields(add())["pictures"]
    assert pictures.items is not None
    chooser = pictures.items.entry(None)
    assert isinstance(chooser, commands.Choose)
    rhine = f"{MAPS}:rhine.png"
    assert chooser.apply(rhine) == commands.Picked(rhine)
    # The host's own copy may copy a new file in instead.
    [new] = [c for c in chooser.choices() if c.action]
    assert isinstance(chooser.apply(new.value), commands.ChooseFile)


def test_a_linked_record_is_listed_by_its_name_now():
    saga = _saga()
    add = _ops(saga).add
    assert add is not None
    links = _fields(add())["links"]
    assert links.items is not None and links.display is not None
    assert links.items.row("covenants:c") == "Fengheld"
    assert links.display([]) == "(none)"
    # A record deleted since it was linked.
    assert links.items.row("covenants:gone") == "(a record with no name)"


def test_a_new_picture_is_copied_into_the_handouts_folder(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    monkeypatch.setattr("ars_magica_manager.paths.data_dir", lambda: tmp_path / "data")
    source = tmp_path / "seal.png"
    source.write_bytes(b"\x89PNG\r\n\x1a\n" + b"x" * 40)
    saga = _saga()
    handout = _add(saga, pictures=[handouts.new_picture_ref(source)])
    (picture,) = handout.pictures
    assert picture.folder == HANDOUTS and picture.name.endswith(".png")
    assert (tmp_path / "data" / HANDOUTS / picture.name).read_bytes() == (
        source.read_bytes()
    )


def test_a_picture_ref_that_isnt_a_picture_is_dropped():
    saga = _saga()
    handout = _add(
        saga,
        pictures=[f"{MAPS}:rhine.png", "sagas:x.png", f"{MAPS}:../up.png", "junk"],
    )
    assert handout.pictures == [HandoutPicture(MAPS, "rhine.png")]


# -- the list --


def test_delete_asks_first_and_takes_it_out():
    saga = _saga()
    _add(saga, title="A letter")
    remove = _ops(saga).remove
    assert remove is not None
    step = remove(0)
    assert isinstance(step, commands.Confirm)
    assert step.question == "Delete the Handout A letter?"
    step.apply()
    assert saga.handouts == []


def test_an_edit_that_clears_the_words_keeps_the_handout():
    saga = _saga()
    _add(saga, text="First words.")
    edit = _ops(saga).edit
    assert edit is not None
    _answer(edit(0), {"text": ""})
    assert len(saga.handouts) == 1
    assert saga.handouts[0].title == "A letter"
    assert saga.handouts[0].text == ""


def test_rows_name_each_handout_and_its_stationery():
    saga = _saga()
    _add(saga, title="A letter", stationery="sealed letter")
    assert _ops(saga).rows() == ["A letter (sealed letter)"]


def _two_stories(saga: Saga) -> str:
    """Of nothing, then Of the tower (The Black Tower's); The Black
    Tower's id."""
    story = _fields(_ops(saga).add())["story"].options[0][1]  # type: ignore[misc]
    _add(saga, title="Of nothing")
    return _add(saga, title="Of the tower", story=story).story_id


def test_each_handout_is_an_entry_with_its_story():
    saga = _saga()
    story = _two_stories(saga)
    entries = handouts.entries(saga)
    assert [(e.label, e.value) for e in entries] == [
        ("Of nothing", 0),
        ("Of the tower", 1),
    ]
    # The Story's id is chosen, its name shown.
    assert facet_options(pls.HANDOUTS.filters[0], entries) == [
        ("The Black Tower", story)
    ]
    assert [f.name for f in pls.HANDOUTS.filters] == [pls.STORY]


def _two_black_towers(saga: Saga) -> None:
    """Two covenants, each with its own The Black Tower told before
    stories were records, and a Handout of each covenant's."""
    saga.covenants.append(Covenant(id="crintera", saga_id="s", name="Crintera"))
    for covenant, line_id in zip(saga.covenants, ("t1", "t2"), strict=True):
        covenant.diary = [
            CovenantDiaryEntry(
                1220,
                id=line_id,
                name="The Black Tower",
                category=STORY_EVENT,
                status="Resolved",
            )
        ]
    saga.handouts = [
        Handout(id="h1", title="Of Fengheld's tower", story_id="t1"),
        Handout(id="h2", title="Of Crintera's tower", story_id="t2"),
    ]


def test_two_same_named_stories_are_two_choices_each_keeping_its_own():
    saga = _saga()
    _two_black_towers(saga)
    options = facet_options(pls.HANDOUTS.filters[0], handouts.entries(saga))
    # Each is told apart by the covenant whose Story it is.
    assert options == [
        ("The Black Tower (Crintera)", "t2"),
        ("The Black Tower (Fengheld)", "t1"),
    ]
    for story, title in (("t1", "Of Fengheld's tower"), ("t2", "Of Crintera's tower")):
        handouts.choose(saga, {pls.STORY: story})
        assert [h.title for h in handouts.shown(saga)] == [title]


def test_the_list_its_title_and_its_verbs_follow_the_chosen_story():
    saga = _saga()
    story = _two_stories(saga)
    assert handouts.title(saga) == "Handouts (2)"
    handouts.choose(saga, {pls.STORY: story})
    assert [h.title for h in handouts.shown(saga)] == ["Of the tower"]
    assert handouts.title(saga) == "Handouts (1 of 2)"
    ops = _ops(saga)
    assert ops.rows() == ["Of the tower (vellum)"]
    assert ops.edit is not None and ops.remove is not None
    assert "Of the tower" in _fields(ops.edit(0))["title"].value  # type: ignore[operator]
    step = ops.remove(0)
    assert isinstance(step, commands.Confirm)
    assert step.question == "Delete the Handout Of the tower?"


def test_the_search_narrows_the_list_by_title():
    saga = _saga()
    _two_stories(saga)
    handouts.choose(saga, {}, "NOTHING")
    assert [h.title for h in handouts.shown(saga)] == ["Of nothing"]
    assert handouts.title(saga) == "Handouts (1 of 2)"


def test_a_story_since_gone_no_longer_narrows_the_list():
    saga = _saga()
    story = _two_stories(saga)
    handouts.choose(saga, {pls.STORY: story})
    saga.neighbours = [n for n in saga.neighbours if n.id != story]
    assert len(handouts.shown(saga)) == 2


def test_the_list_starts_on_the_story_kept_from_last_time():
    saga = _saga()
    story = _two_stories(saga)
    pls.keep(pls.HANDOUTS, {pls.STORY: story})
    assert [h.title for h in handouts.shown(saga)] == ["Of the tower"]


def test_a_story_saved_by_its_name_finds_its_lone_story():
    # Before facets kept ids, the Story filter saved the Story's name.
    saga = _saga()
    _two_stories(saga)
    pls.keep(pls.HANDOUTS, {pls.STORY: "The Black Tower"})
    assert [h.title for h in handouts.shown(saga)] == ["Of the tower"]


def test_the_detail_shows_the_text_under_its_stationery_and_names_pictures():
    saga = _saga()
    handout = _add(
        saga,
        title="A letter",
        stationery="sealed letter",
        text="[heading] To Aelfric\n[picture 1]\nCome **at once**.",
        pictures=[f"{MAPS}:rhine.png"],
        found_by="aelfric",
        place="drachen",
    )
    detail = handouts.detail(saga, handout)
    assert detail.splitlines()[:4] == [
        "[b]A letter[/]",
        "[$label]Stationery:[/] Sealed letter",
        "[$label]Found by:[/] Aelfric, at The Drachenfels",
        "[$label]Pictures:[/] 1. The Rhine (map)",
    ]
    assert "[b]To Aelfric[/]\n(picture 1: The Rhine)\nCome [b]at once[/b]." in detail


def test_a_finder_or_place_since_deleted_is_named_as_kept():
    saga = _saga()
    handout = Handout("h", title="x", found_by="Brother Anselm", place_name="Ford")
    assert "Found by:[/] Brother Anselm, at Ford" in handouts.detail(saga, handout)


# -- exports and Content packs --


def _written(saga: Saga) -> Handout:
    """A letter Aelfric found at the Drachenfels, of The Black Tower."""
    story = _fields(_ops(saga).add())["story"].options[0][1]  # type: ignore[misc]
    return _add(
        saga,
        title="A letter",
        text="[heading] To Aelfric",
        pictures=[f"{MAPS}:rhine.png"],
        found_by="aelfric",
        place="drachen",
        story=story,
    )


def test_a_whole_saga_export_carries_its_handouts():
    saga = _saga()
    written = _written(saga)
    target = Saga(id="dst", name="Target")
    plan = transfer.plan_import(target, transfer.export_saga_data(saga))
    assert "  1 written Handout" in transfer.preview(plan)
    transfer.apply(target, plan)
    (imported,) = target.handouts
    assert (imported.title, imported.text) == ("A letter", "[heading] To Aelfric")
    assert imported.pictures == [HandoutPicture(MAPS, "rhine.png")]
    assert handouts.finder_name(target, imported) == "Aelfric"
    assert target.character(imported.found_by_id) is not None
    assert handouts.place_name(target, imported) == "The Drachenfels"
    assert imported.story_id == written.story_id


def test_a_story_given_a_new_id_on_import_is_still_named_by_handout_and_diary():
    saga = _saga()
    written = _written(saga)
    target = Saga(id="dst", name="Target")
    # The target already has another record under the story's id.
    target.neighbours.append(Neighbour(id=written.story_id, name="A Mill"))
    transfer.apply(
        target, transfer.plan_import(target, transfer.export_saga_data(saga))
    )
    (imported,) = target.handouts
    story = next(n for n in target.neighbours if n.kind == "story")
    assert story.id != written.story_id
    assert imported.story_id == story.id
    lines = [e for c in target.covenants for e in c.diary if e.story_id]
    assert lines and all(e.story_id == story.id for e in lines)


def test_a_handout_whose_finder_or_story_isnt_here_keeps_their_names_only():
    saga = _saga()
    _written(saga)
    data = transfer.export_saga_data(saga)
    data["saga"]["characters"] = []
    data["saga"]["neighbours"] = []
    data["saga"]["covenants"][0]["diary"] = []
    data["links"][transfer.CHARACTER] = {"aelfric": "Aelfric"}
    target = Saga(id="dst", name="Target")
    transfer.apply(target, transfer.plan_import(target, data))
    (imported,) = target.handouts
    assert (imported.found_by_id, imported.found_by) == ("", "Aelfric")
    assert imported.place_id == ""
    assert imported.story_id == ""


def test_a_pack_takes_the_handouts_of_what_it_takes_once():
    saga = _saga()
    _written(saga)
    saga.handouts.append(Handout("stray", title="Of nowhere"))
    data = packs.pack_data(saga, "Fengheld", [], [saga.covenants[0]], [])
    assert [h["title"] for h in data["saga"]["handouts"]] == ["A letter"]
    assert "1 written Handout" in packs.summary(data)
    bare = packs.pack_data(
        saga, "Fengheld", [], [saga.covenants[0]], [], with_handouts=False
    )
    assert bare["saga"]["handouts"] == []
    target = Saga(id="dst", name="Target")
    transfer.apply(target, transfer.plan_import(target, data))
    again = transfer.plan_import(target, data)
    assert "Handout A letter: already here" in again.skipped
    transfer.apply(target, again)
    assert [h.title for h in target.handouts] == ["A letter"]


def test_a_handouts_own_pictures_travel_with_an_export():
    saga = _saga()
    saga.handouts = [Handout("h", pictures=[HandoutPicture(HANDOUTS, "seal.png")])]
    assert (HANDOUTS, "seal.png") in transfer.pictures_named(
        transfer.export_saga_data(saga)
    )


# -- who may hold them --


def test_handouts_are_the_storyguides_until_shown():
    assert "section-handouts" in viewing.STORYGUIDE_ONLY
    assert "tab-content-handouts" in viewing.STORYGUIDE_ONLY


def test_a_players_seat_is_sent_no_handout_but_the_storyguides_is():
    saga = _saga()
    saga.handouts = [Handout("h", title="Secret letter")]
    ana = saga.players[0]
    assert seat_view(saga, viewing.viewer_for(ana, hosts=False)).handouts == []
    assert seat_view(saga, viewing.STORYGUIDE_VIEWER).handouts == saga.handouts


# -- owner, Reads and Edits (ADR 0038) --


def _people(saga: Saga) -> tuple[viewing.Viewer, viewing.Viewer, viewing.Viewer]:
    """Ana and Bo (players) and Sue (a Storyguide-role Player), as they sit."""
    saga.players.append(Player("bo", "Bo"))
    ana, sue, bo = saga.players
    return (viewing.viewer_for(ana), viewing.viewer_for(bo), viewing.viewer_for(sue))


def test_a_handout_keeps_its_owner_grants_and_about_and_older_saves_load_empty():
    saga = _saga()
    saga.handouts = [
        Handout(
            "h",
            owner="ana",
            grants={"bo": handout_access.EDITS},
            about="aelfric",
        )
    ]
    again = Saga.from_dict(asdict(saga))
    assert again.handouts == saga.handouts
    data = asdict(saga)
    for key in ("owner", "grants", "about"):
        del data["handouts"][0][key]
    older = Saga.from_dict(data).handouts[0]
    assert (older.owner, older.grants, older.about) == ("", {}, "")


def test_the_storyguides_handout_is_read_by_those_given_it_and_changed_by_editors():
    saga = _saga()
    ana, bo, sue = _people(saga)
    letter = Handout("h", grants={"ana": handout_access.READS})
    host = viewing.STORYGUIDE_VIEWER
    assert handout_access.may_read(host, letter)
    assert handout_access.may_edit(host, letter)
    assert handout_access.may_share(host, letter)
    assert handout_access.may_read(sue, letter)  # every storyguide reads it
    assert handout_access.may_read(ana, letter)
    assert not handout_access.may_edit(ana, letter)
    assert not handout_access.may_read(bo, letter)
    assert not handout_access.may_read(viewing.TABLE_VIEWER, letter)
    letter.grants["bo"] = handout_access.EDITS
    assert handout_access.may_edit(bo, letter)
    assert not handout_access.may_share(bo, letter)


def test_a_players_handout_is_theirs_to_share_and_the_storyguide_only_reads_it():
    saga = _saga()
    ana, bo, sue = _people(saga)
    notes = Handout("h", owner="ana")
    assert handout_access.may_share(ana, notes)
    assert handout_access.may_edit(ana, notes)
    assert not handout_access.may_read(bo, notes)
    for storyguide in (viewing.STORYGUIDE_VIEWER, sue):
        assert handout_access.may_read(storyguide, notes)
        assert not handout_access.may_edit(storyguide, notes)
        assert not handout_access.may_share(storyguide, notes)


def test_a_grant_is_reads_or_edits_for_a_player_of_the_saga():
    saga = _saga()
    _people(saga)
    ok = Handout("h", grants={"ana": "reads", "bo": "edits"})
    assert handout_access.why_not_handout(saga, ok, owner="") is None
    assert "Player" in (
        handout_access.why_not_handout(
            saga, Handout("h", grants={"zed": "reads"}), owner=""
        )
        or ""
    )
    assert handout_access.why_not_handout(
        saga, Handout("h", grants={"ana": "owns"}), owner=""
    )
    # The owner is given nothing; a storyguide reads every Handout anyway.
    assert handout_access.why_not_handout(
        saga, Handout("h", owner="ana", grants={"ana": "reads"}), owner="ana"
    )


def test_a_handout_from_another_computer_keeps_the_apps_own_stationery_and_pictures():
    saga = _saga()
    _people(saga)
    assert handout_access.why_not_handout(
        saga, Handout("h", stationery="parchment"), owner=""
    )
    assert handout_access.why_not_handout(
        saga, Handout("h", text="x" * 20_001), owner=""
    )
    known = Handout("h", pictures=[HandoutPicture(MAPS, "rhine.png")])
    assert handout_access.why_not_handout(saga, known, owner="") is None
    stray = Handout("h", pictures=[HandoutPicture(MAPS, "elsewhere.png")])
    assert handout_access.why_not_handout(saga, stray, owner="")
    # Chosen as the map's own; a holder that doesn't have the file is not.
    owned = Handout("h", pictures=[HandoutPicture(MAPS, "rhine.png", "m")])
    assert handout_access.why_not_handout(saga, owned, owner="") is None
    wrong = Handout("h", pictures=[HandoutPicture(MAPS, "rhine.png", "aelfric")])
    assert handout_access.why_not_handout(saga, wrong, owner="")


def test_an_older_seat_may_send_back_a_kept_picture_without_its_holder():
    saga = _saga()
    _people(saga)
    kept = Handout("h", pictures=[HandoutPicture(PORTRAITS, "old.png", "aelfric")])
    # Aelfric has a new portrait since; an older seat knows no holders.
    sent = Handout("h", text="x", pictures=[HandoutPicture(PORTRAITS, "old.png")])
    assert handout_access.why_not_handout(saga, sent, owner="", kept=kept) is None


def test_a_handout_about_a_character_says_so_and_offers_the_troupe():
    saga = _saga()
    handout = _add(saga, about="aelfric")
    assert handout.about == "aelfric"
    assert ("Aelfric", "aelfric") in handouts.about_options(saga)
    assert "About:" in handouts.detail(saga, handout)


def test_an_export_or_pack_carries_the_storyguides_handouts_without_grants():
    saga = _saga()
    saga.handouts = [
        Handout("sg", title="Letter", grants={"ana": "reads"}, about="aelfric"),
        Handout("pl", title="Ana's notes", owner="ana", found_by_id="aelfric"),
        # A Show's Handout of a record: its source is this saga's, so it stays.
        Handout("shown", title="Aelfric", source="characters:aelfric"),
    ]
    saga.handouts[0].found_by_id = "aelfric"
    saga.handouts[0].shows = [HandoutShow("s1", "2026-01-01", to=["ana"])]
    exported = transfer.export_saga_data(saga)["saga"]["handouts"]
    assert [(h["id"], h["grants"], h["owner"], h["shows"]) for h in exported] == [
        ("sg", {}, "", [])
    ]
    packed = packs.handouts_of(saga, [], saga.characters, [])
    assert [(h.id, h.grants, h.shows) for h in packed] == [("sg", {}, [])]
    assert saga.handouts[0].grants == {"ana": "reads"}  # the saga's own stays
    assert len(saga.handouts[0].shows) == 1


# -- Reads and Edits, from the host's window --


def test_the_handout_form_asks_reads_or_edits_for_each_player():
    saga = _saga()
    _people(saga)
    add = _ops(saga).add
    assert add is not None
    fields = _fields(add())
    asked = {k: f for k, f in fields.items() if k.startswith(handout_forms.GRANT)}
    assert [f.label for f in asked.values()] == ["Ana", "Sue", "Bo"]
    ana = asked[f"{handout_forms.GRANT}ana"]
    assert ana.options == [("Reads", "reads"), ("Edits", "edits")]
    assert ana.allow_blank and ana.value is None
    letter = _add(saga, **{f"{handout_forms.GRANT}ana": "reads"})
    assert letter.grants == {"ana": "reads"}
    edit = _ops(saga).edit
    assert edit is not None
    assert _fields(edit(0))[f"{handout_forms.GRANT}ana"].value == "reads"


def test_the_handout_form_asks_no_grants_of_one_its_viewer_may_not_share():
    saga = _saga()
    _people(saga)
    saga.handouts = [Handout("h", title="Ana's notes", owner="ana")]
    # As a seat given Edits opens it: the form itself, past the list's rule.
    step = handout_forms.handout_form(saga, saga.handouts[0])
    assert not [k for k in _fields(step) if k.startswith(handout_forms.GRANT)]
    _answer(step, {"text": "Read by the storyguide."})
    assert saga.handouts[0].grants == {}


def test_the_host_reads_a_players_handout_but_edits_or_deletes_it_only_as_owner():
    saga = _saga()
    _people(saga)
    saga.handouts = [Handout("h", title="Ana's notes", owner="ana")]
    ops = _ops(saga)
    assert ops.edit is not None and ops.remove is not None
    assert isinstance(ops.edit(0), commands.Refuse)
    assert isinstance(ops.remove(0), commands.Refuse)
    assert saga.handouts  # nothing taken out


def test_at_the_table_view_a_new_handout_asks_no_grants(
    monkeypatch: pytest.MonkeyPatch,
):
    saga = _saga()
    _people(saga)
    monkeypatch.setattr(viewing, "current", lambda: viewing.TABLE_VIEWER)
    add = _ops(saga).add
    assert add is not None
    assert not [k for k in _fields(add()) if k.startswith(handout_forms.GRANT)]


def test_the_handout_form_refuses_grants_it_may_not_keep_before_saving():
    saga = _saga()
    _people(saga)
    saga.handouts = [Handout("h", title="A letter")]
    edit = _ops(saga).edit
    assert edit is not None
    step = edit(0)
    # A Player since removed, say, from a stale form.
    assert _problem(step, {f"{handout_forms.GRANT}ana": "owns"})
    assert saga.handouts[0].grants == {}


def test_a_player_taken_out_leaves_their_handouts_to_the_storyguide():
    saga = _saga()
    _people(saga)
    ana = next(p for p in saga.players if p.id == "ana")
    saga.handouts = [
        Handout("mine", title="Ana's notes", owner="ana", grants={"sg": "reads"}),
        Handout("given", title="A letter", grants={"ana": "edits", "sg": "reads"}),
    ]
    saga.players.remove(ana)
    record_links.forget(saga, record_links.PLAYERS, ana)
    assert [(h.owner, h.grants) for h in saga.handouts] == [
        ("", {"sg": "reads"}),
        ("", {"sg": "reads"}),
    ]


def test_a_character_taken_out_is_no_longer_what_a_handout_is_about():
    saga = _saga()
    saga.handouts = [Handout("h", title="A portrait", about="aelfric")]
    gone = saga.character("aelfric")
    assert gone is not None
    saga.characters.remove(gone)
    record_links.forget(saga, record_links.CHARACTERS, gone)
    assert saga.handouts[0].about == ""


def test_a_portrait_s_character_taken_out_names_it_after_who_still_has_it():
    saga = _saga()
    saga.characters.append(
        Character(id="bertha", name="Bertha", type="companion", portrait="aelfric.png")
    )
    picture = HandoutPicture(PORTRAITS, "aelfric.png", "aelfric")
    saga.handouts = [Handout("h", pictures=[picture])]
    assert handouts.picture_name(saga, picture) == "Aelfric"
    gone = saga.character("aelfric")
    assert gone is not None
    saga.characters.remove(gone)
    record_links.forget(saga, record_links.CHARACTERS, gone)
    assert saga.handouts[0].pictures == [picture]
    assert handouts.picture_name(saga, picture) == "Bertha"


def test_a_picture_s_character_or_map_given_a_new_id_on_import_still_holds_it():
    saga = _saga()
    _written(saga)
    saga.handouts[0].pictures = [
        HandoutPicture(PORTRAITS, "aelfric.png", "aelfric"),
        HandoutPicture(MAPS, "rhine.png", "m"),
    ]
    target = Saga(id="dst", name="Target")
    # The target already has others under the character's and map's ids.
    target.characters.append(Character(id="aelfric", name="Other", type="grog"))
    target.maps.append(AtlasMap(id="m", name="Elsewhere"))
    transfer.apply(
        target, transfer.plan_import(target, transfer.export_saga_data(saga))
    )
    (imported,) = target.handouts
    aelfric = next(c for c in target.characters if c.name == "Aelfric")
    rhine = next(m for m in target.maps if m.name == "The Rhine")
    assert aelfric.id != "aelfric" and rhine.id != "m"
    assert [p.holder_id for p in imported.pictures] == [aelfric.id, rhine.id]


def test_an_imported_portrait_s_new_file_name_follows_into_its_handout(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    monkeypatch.setattr("ars_magica_manager.paths.data_dir", lambda: tmp_path / "data")
    saga = _saga()
    _written(saga)
    saga.handouts[0].pictures = [HandoutPicture(PORTRAITS, "aelfric.png", "aelfric")]
    data = transfer.export_saga_data(saga)
    plan = transfer.plan_import(Saga(id="dst", name="Target"), data)
    # The export's pictures, in folders beside its file.
    (tmp_path / "export" / PORTRAITS).mkdir(parents=True)
    (tmp_path / "export" / PORTRAITS / "aelfric.png").write_bytes(b"\x89PNG")
    plan.pictures = transfer.Pictures(tmp_path / "export" / "saga.json")
    target = Saga(id="dst", name="Target")
    transfer.apply(target, plan)
    (aelfric,) = target.characters
    (imported,) = target.handouts
    assert aelfric.portrait != "aelfric.png"
    assert imported.pictures == [
        HandoutPicture(PORTRAITS, aelfric.portrait, aelfric.id)
    ]
    assert handouts.picture_name(target, imported.pictures[0]) == "Aelfric"


def test_a_picture_s_character_not_imported_holds_it_no_longer():
    saga = _saga()
    _written(saga)
    saga.handouts[0].pictures = [HandoutPicture(PORTRAITS, "aelfric.png", "ghost")]
    target = Saga(id="dst", name="Target")
    transfer.apply(
        target, transfer.plan_import(target, transfer.export_saga_data(saga))
    )
    (imported,) = target.handouts
    assert imported.pictures == [HandoutPicture(PORTRAITS, "aelfric.png")]


def _shared_letter(saga: Saga) -> Handout:
    _people(saga)
    saga.handouts = [Handout("h", title="A letter", grants={"bo": "edits"})]
    return saga.handouts[0]


def test_share_sets_who_reads_the_chosen_handout():
    saga = _saga()
    letter = _shared_letter(saga)
    step = handout_forms.share_handout(saga, 0)
    fields = _fields(step)
    assert set(fields) == {f"{handout_forms.GRANT}{p}" for p in ("ana", "sg", "bo")}
    assert fields[f"{handout_forms.GRANT}bo"].value == "edits"
    _answer(
        step, {f"{handout_forms.GRANT}ana": "reads", f"{handout_forms.GRANT}bo": None}
    )
    assert letter.grants == {"ana": "reads"}


def test_share_is_offered_on_a_handout_its_viewer_owns():
    saga = _saga()
    _shared_letter(saga)
    saga.handouts.append(Handout("n", title="Ana's notes", owner="ana"))
    assert handout_forms.offers_share(saga, 0)
    assert not handout_forms.offers_share(saga, 1)  # Ana's to Share
    assert not handout_forms.offers_share(saga, None)
    assert isinstance(handout_forms.share_handout(saga, 1), commands.Refuse)
    assert isinstance(handout_forms.share_handout(saga, None), commands.Refuse)


def test_share_needs_another_player():
    saga = _saga()
    saga.players = []
    saga.handouts = [Handout("h", title="A letter")]
    assert isinstance(handout_forms.share_handout(saga, 0), commands.Refuse)


def test_share_is_one_more_entry_on_the_handouts_list():
    entry = more.REGISTRY["share_handout"]
    assert entry.section == HANDOUTS_SECTION and not entry.on_page
    assert entry.label == "Share"
    assert "share_handout" not in viewing.STORYGUIDE_ONLY_ACTIONS
