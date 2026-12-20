"""Optional rules for Learning and books."""

from __future__ import annotations

from .base import LIBRARY, RuleOption, Subject, de

SOURCE = "Covenants, pp. 87-90, 102; Transforming Mythic Europe, pp. 103-105"

#: Covenants' extended rules for the Quality of books (book_kinds.CRAFT).
EXTENDED_BOOK_QUALITY = "extended_book_quality"
#: A realia collection's +1 and an expert correspondence's level both
#: raise a library's research on one subject (the book doesn't say).
RESEARCH_AIDS_STACK = "research_aids_stack"
#: Copying Lab Texts by magic (Transforming Mythic Europe pp. 103-104): an
#: imperfect copy is hazardous rather than useless; or, alternatively, none
#: may be copied.
HAZARDOUS_LAB_TEXTS = "hazardous_lab_texts"
NO_MAGICAL_LAB_TEXTS = "no_magical_lab_texts"
#: Rules for a Large Library (Transforming Mythic Europe p. 105): each
#: subject's books summed as one Level and Quality, studied as one.
LARGE_LIBRARY = "large_library"

SUBJECTS: dict[str, Subject] = {
    "book_quality": Subject("A book's Quality", de("Books, p. 378")),
    "research_aids": Subject(
        "Realia and expert correspondence on one subject together", ""
    ),
    "magical_lab_text_copies": Subject(
        "Laboratory Texts copied by magic, and what a flawed copy is worth", ""
    ),
    "library_holdings": Subject(
        "Studying a library's books on one subject", de("Summae, p. 379")
    ),
}

OPTIONS: tuple[RuleOption, ...] = (
    RuleOption(
        key=EXTENDED_BOOK_QUALITY,
        chapter="Chapter Seven: Library",
        pages="87-90",
        family="Learning and books",
        kind="replaces",
        subject="book_quality",
        label="Extended book Quality",
        brief="A book's Quality is built up from its makers and materials.",
        group=LIBRARY,
        effect=(
            "A book's Quality is built from parts: the author gives "
            "Communication + 3 instead of + 6, and a skilled scribe, binder "
            "and illuminator, resonant materials, clarification and glossing "
            "each add to it."
        ),
        source=(
            "Covenants, Chapter Seven: Library, Extended Suggestions on the "
            "Quality of Books, pp. 87-90"
        ),
        book="Covenants",
    ),
    RuleOption(
        key=RESEARCH_AIDS_STACK,
        chapter="Chapter Seven: Library",
        pages="90, 102",
        family="Learning and books",
        kind="adds",
        subject="research_aids",
        label="Research aids stack",
        brief="Realia and expert correspondence both add to research.",
        group=LIBRARY,
        effect=(
            "A realia collection's +1 and an expert correspondence's level "
            "both add to a library's research on the same subject; off, the "
            "two together add one."
        ),
        source=(
            "Covenants, Chapter Seven: Library, Other Opus Types, p. 90, and "
            "Realia, p. 102 (a house rule: the book doesn't say)"
        ),
        book="Covenants",
        own_reading=True,
    ),
    # Copying Lab Texts by magic (Transforming Mythic Europe).
    RuleOption(
        key=HAZARDOUS_LAB_TEXTS,
        chapter="Chapter Four: Magic as Technology",
        pages="103",
        family="Learning and books",
        kind="adds",
        subject="magical_lab_text_copies",
        label="Hazardous Laboratory Texts",
        brief="A Lab Text badly copied by magic is risky rather than useless.",
        group=LIBRARY,
        effect=(
            "A Lab Text copied by magic below the Finesse Total that copies it "
            "flawlessly isn't useless: each use makes an extra Experimentation "
            "roll, its risk modifier half the pages spoiled in ten."
        ),
        source=(
            "Transforming Mythic Europe, Optional Rule: Hazardous Laboratory "
            "Texts, p. 103"
        ),
        book="TME",
    ),
    RuleOption(
        key=NO_MAGICAL_LAB_TEXTS,
        chapter="Chapter Four: Magic as Technology",
        pages="104",
        family="Learning and books",
        kind="adds",
        subject="magical_lab_text_copies",
        label="No magical copying of Lab Texts",
        brief="Every Lab Text is copied by hand.",
        group=LIBRARY,
        effect=(
            "Lab Texts are too sensitive to scribal errors to copy with Rego "
            "craft magic: each is written by hand."
        ),
        source=(
            "Transforming Mythic Europe, Optional Rule: No Magical Copying of "
            "Laboratory Texts, p. 104"
        ),
        book="TME",
    ),
    RuleOption(
        key=LARGE_LIBRARY,
        chapter="Chapter Four: Magic as Technology",
        pages="105",
        family="Learning and books",
        kind="extends",
        subject="library_holdings",
        label="Rules for a Large Library",
        brief="A library's holding of a subject is one Level and Quality.",
        group=LIBRARY,
        effect=(
            "Each subject of a covenant's library has one Level and Quality, "
            "its best summa raised by the other books near it; Read a book "
            "can study the library's whole holding of a subject: Quality + 3 "
            "below its Level, its Quality for Quality more seasons at it."
        ),
        source="Transforming Mythic Europe, Rules for a Large Library, p. 105",
        book="TME",
    ),
)
