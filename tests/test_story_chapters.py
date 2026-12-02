"""A story's chapters: Take Up the Tale on any story under way, from its
own page, a covenant's Diary line naming it or Needs You; Resolve
asks for the last; a stage's optional chapter; a line told before
stories were records keeps its own chapters."""

from __future__ import annotations

from support import everything_saga, strip_markup

from ars_magica_manager import (
    attention,
    covenant_diary,
    stories,
    story_chapters,
    story_filter,
    story_lines,
)
from ars_magica_manager.commands import Act, Confirm, Form, Go, Refuse, Then
from ars_magica_manager.forms import diary as diary_forms
from ars_magica_manager.forms import take_up
from ars_magica_manager.models import CHAPTER, STORY_EVENT, CovenantDiaryEntry
from ars_magica_manager.sections import (
    ATTENTION_SECTION,
    COV_DIARY_TAB,
    STORIES_SECTION,
)


def _saga():
    """The sample saga with its covenant played and one Tale, begun by a
    Story Event line in its Diary."""
    saga = everything_saga()
    covenant = saga.covenants[0]
    covenant.played = True
    story, line = story_lines.make(
        saga,
        covenant,
        "Mother Agathe's silence",
        "She knows.",
        when=(1219, "Spring"),
    )
    return saga, covenant, story, line


def _write(form, **values):
    assert isinstance(form, Form)
    shown = {f.key: f.value for f in form.fields()}
    return form.apply({**shown, **values})


def test_taking_up_a_story_writes_a_dated_chapter_in_its_diary_and_the_troupe_s():
    saga, covenant, story, _line = _saga()
    form = story_chapters.take_up(saga, story)
    assert isinstance(form, Form) and story_chapters.TAKE_UP in form.title
    fields = {f.key: f.value for f in form.fields()}
    assert (fields["year"], fields["season"]) == (
        saga.current_year,
        saga.current_season,
    )
    _write(form, year=1220, season="Summer", words="We sent Leandro to her.")
    chapter = covenant.diary[-1]
    assert chapter.category == CHAPTER and chapter.story_id == story.id
    assert (chapter.year, chapter.season) == (1220, "Summer")
    assert [c.words for c in story_chapters.chapters(story)] == [
        "We sent Leandro to her."
    ]
    shown = strip_markup(
        covenant_diary.info_text(covenant, len(covenant.diary) - 1, saga)
    )
    assert f"Chapter of: {story.name}" in shown


def test_any_story_under_way_is_taken_up_a_threat_too():
    saga, covenant, _story, _line = _saga()
    crown = saga.neighbour("crown")
    assert crown is not None and stories.is_story(crown)
    _write(story_chapters.take_up(saga, crown), words="We rode to the ford.")
    assert crown.details["diary"][-1]["chapter"] is True
    assert covenant.diary[-1].category == CHAPTER
    assert covenant.diary[-1].story_id == crown.id
    assert [c.words for c in story_chapters.chapters(crown)] == ["We rode to the ford."]
    shown = strip_markup(
        covenant_diary.info_text(covenant, len(covenant.diary) - 1, saga)
    )
    # Any story is taken up, so the line names it a story, of whatever kind.
    assert f"Chapter of: {crown.name} (the saga's Stories)" in shown


def test_a_told_or_dormant_story_is_not_taken_up():
    saga, covenant, story, line = _saga()
    index = covenant.diary.index(line)
    story.details["dormant"] = True
    refused = story_chapters.take_up(saga, story)
    assert isinstance(refused, Refuse) and "Begin This Story" in refused.why
    assert not take_up.offered(saga, COV_DIARY_TAB, index, covenant)
    story.details["dormant"] = False
    story_chapters.tell(saga, story)
    assert isinstance(story_chapters.take_up(saga, story), Refuse)
    assert not take_up.offered(saga, COV_DIARY_TAB, index, covenant)
    # Telling the story resolves the line that started it.
    assert line.status == "Resolved"


def test_resolve_is_told_and_asks_how_it_ended():
    saga, covenant, story, _line = _saga()
    asked = story_chapters.resolve_command(saga, story)
    assert isinstance(asked, Confirm)
    end = asked.apply()
    assert isinstance(end, Then) and story_chapters.ENDING in end.step.title
    assert stories.is_told(story)
    _write(end.step, words="She spoke at last.")
    assert covenant.diary[-1].story_id == story.id


def test_a_stage_s_outcome_can_take_a_chapter_not_kept_on_the_stage():
    saga, _covenant, _story, _line = _saga()
    crown = saga.neighbour("crown")
    assert crown is not None
    ops = stories.stage_ops(saga, crown)
    assert ops.edit is not None
    form = ops.edit(0)
    assert isinstance(form, Form)
    values = {f.key: f.value for f in form.fields()}
    form.apply({**values, "outcome": "Stopped", "chapter": "We drove the cattle home."})
    assert "chapter" not in stories.stages(crown)[0]
    assert [c.words for c in story_chapters.chapters(crown)] == [
        "Cattle go missing: We drove the cattle home."
    ]


def test_take_up_is_offered_on_a_story_s_row_in_each_list():
    saga, covenant, story, line = _saga()
    index = covenant.diary.index(line)
    assert take_up.offered(saga, COV_DIARY_TAB, index, covenant)
    covenant.diary.append(CovenantDiaryEntry(1219, "Summer", "Bought a mill"))
    other = len(covenant.diary) - 1
    assert not take_up.offered(saga, COV_DIARY_TAB, other, covenant)
    # The saga's Stories draws cards, each opening its story, whose own
    # page takes it up; the chapter has no chosen row to take up.
    row = [s.id for s in story_filter.shown(saga)].index(story.id)
    assert not take_up.offered(saga, STORIES_SECTION, row, None)
    row = next(
        i for i, item in enumerate(attention.items(saga)) if item.title == story.name
    )
    assert take_up.offered(saga, ATTENTION_SECTION, row, None)
    assert isinstance(take_up.command(saga, ATTENTION_SECTION, row, None), Form)
    assert isinstance(take_up.command(saga, "section-nowhere", 0, None), Refuse)


def test_a_diary_line_opens_the_story_it_names():
    saga, covenant, story, line = _saga()
    index = covenant.diary.index(line)
    assert take_up.opens_story(saga, covenant, index)
    opened = take_up.open_story(saga, covenant, index)
    assert isinstance(opened, Act)
    went = opened.apply()
    assert isinstance(went, Go) and went.ref.id == story.id
    covenant.diary.append(CovenantDiaryEntry(1219, "Summer", "Bought a mill"))
    assert not take_up.opens_story(saga, covenant, len(covenant.diary) - 1)
    assert isinstance(
        take_up.open_story(saga, covenant, len(covenant.diary) - 1), Refuse
    )


def _old_line(covenant) -> CovenantDiaryEntry:
    """A Story Event line told before stories were records (Resolved, so
    it starts no story), with an id its chapters name."""
    line = CovenantDiaryEntry(
        1218, "Spring", "The old feud", "", STORY_EVENT, status="Resolved", id="old"
    )
    covenant.diary.append(line)
    covenant.diary.append(
        CovenantDiaryEntry(
            1218, "Summer", "Chapter", "A visit", category=CHAPTER, story_id="old"
        )
    )
    return line


def test_deleting_an_old_line_with_chapters_asks_what_becomes_of_them():
    saga, covenant, _story, _line = _saga()
    old = _old_line(covenant)
    ops = diary_forms.covenant_diary_ops(saga, covenant)
    assert ops.remove is not None
    asked = ops.remove(covenant.diary.index(old))
    assert isinstance(asked, Confirm) and "1 chapter" in asked.question
    assert asked.labels == ("Delete Both", "Keep Chapters")
    asked.others[0].apply()
    assert old not in covenant.diary
    assert covenant.diary[-1].category == CHAPTER
    shown = strip_markup(
        covenant_diary.info_text(covenant, len(covenant.diary) - 1, saga)
    )
    assert "Chapter of: a story since deleted" in shown


def test_deleting_an_old_line_can_take_its_chapters_too():
    saga, covenant, _story, _line = _saga()
    old = _old_line(covenant)
    before = len(covenant.diary)
    ops = diary_forms.covenant_diary_ops(saga, covenant)
    assert ops.remove is not None
    asked = ops.remove(covenant.diary.index(old))
    assert isinstance(asked, Confirm) and asked.yes_label == "Delete Both"
    asked.apply()
    assert len(covenant.diary) == before - 2
    # A line naming a story is deleted after the usual confirmation; the
    # story stays in the saga's Stories.
    plain = ops.remove(0)
    assert isinstance(plain, Confirm)
