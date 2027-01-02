"""Which fields of a kept record or an authored shape name a catalog entry."""

from __future__ import annotations

from collections.abc import Mapping
from types import MappingProxyType
from typing import Final, Literal

from .. import records
from ..records import CHARACTERISTICS, Kept
from .abilities import Ability, AbilityGroup, AbilityTypeEntry, ScoreOf
from .asking import Answer
from .conditions import (
    AggravatedByBotch,
    AnyOf,
    AttunedTo,
    BarredFrom,
    BarsPositiveReputation,
    BoundToAura,
    CannotOwnVis,
    CantDieUntilMet,
    Closes,
    CreatedAsAnotherHouse,
    DecidedRollTeaches,
    FeltAs,
    GivesInsight,
    HalvedOutsideSpecialty,
    HasCharacteristic,
    HasFact,
    HasScore,
    HasTheGift,
    HeldByTurns,
    Holds,
    HoldsKindVirtue,
    HoldsShare,
    HungersForVis,
    IgnoresSpecialties,
    IgnoresTheGift,
    ImprovesOnceAYear,
    IsAged,
    IsOfHouse,
    IsOfType,
    JudgedAtTable,
    MayEnter,
    MayStartWith,
    Not,
    NoUntrainedUse,
    Opens,
    PondersUnreadBooks,
    PracticesTheirCraft,
    RemovesConfidence,
    ReservesOfStrength,
    SickUnlessOnFoot,
    SleepsPoorly,
    StopsAt,
    StudiesTogether,
    TeachesForWork,
    TerrorsAtNight,
    TrainedIn,
    UsesUntrained,
    WasAnswered,
    WeakenedByCircumstances,
    ZeroAlwaysBotches,
)
from .contents import PackInfo
from .creation import (
    AbilityCap,
    AlsoSpentOn,
    CreationRules,
    CreationStage,
    CreationXp,
    KnownAdvice,
    LabWork,
    MustSpend,
    SharedXp,
    StageAdvice,
    XpIncrease,
)
from .effects import (
    HasState,
    InCircumstance,
    Modifier,
    OtherPersonIs,
    Ratio,
    Studying,
    Unstacked,
    UsesGear,
)
from .entries import (
    ArtEntry,
    CharacteristicEntry,
    Culture,
    House,
    KindPoints,
    MagicalTradition,
    MythicCompanionKind,
    PendingWarping,
    Spell,
    TraditionGift,
)
from .events import Event
from .gear import Armor, Coverage, Weapon
from .grants import (
    GivenAbility,
    GivenReputation,
    GivenTrait,
    Grants,
    OpenSlot,
    PickOne,
    RequiredFlaw,
    TraitLimit,
)
from .quick_starts import (
    ChildhoodAbility,
    QuickBlank,
    QuickSlot,
    QuickStart,
    QuickVersion,
    SampleChildhood,
)
from .requirements import Requirement
from .shapes import Authored, CatalogEntry, Citation, EntryRef, NotApplied
from .tables import CitedTable, TableRow
from .taints import Taint
from .templates import (
    CharacterTemplate,
    TemplateAbility,
    TemplateArt,
    TemplateBlank,
    TemplateGear,
    TemplatePick,
    TemplateTrait,
)
from .virtues import (
    Blank,
    CitedWords,
    GainAdvice,
    Option,
    VirtueFlawAllowance,
    VirtueOrFlaw,
)

#: How each field on a kept record or authored catalog model relates to catalog
#: entry ids: `"entry_id"` is wired into holder/dependency extraction, `"nested"`
#: holds classified sub-models, and `"plain"` is never walked as an entry id.
FieldRole = Literal["entry_id", "nested", "plain"]

_HEAD: Final = "id name"
_FACT: Final = "when if_chosen"


def _f(
    entry_id: str = "", nested: str = "", plain: str = ""
) -> Mapping[str, FieldRole]:
    roles: dict[str, FieldRole] = {}
    pairs: tuple[tuple[FieldRole, str], ...] = (
        ("entry_id", entry_id),
        ("nested", nested),
        ("plain", plain),
    )
    for role, names in pairs:
        for name in names.split():
            roles[name] = role
    return MappingProxyType(roles)


#: Single-source classification for every `Kept` record dataclass in
#: `armarius/records.py` and every authored `Authored` catalog dataclass in
#: `armarius/catalog/`.
FIELD_ROLES: Final[Mapping[type[Kept | Authored], Mapping[str, FieldRole]]] = (
    MappingProxyType(
        {
            records.SagaDate: _f(plain="year month day night"),
            records.Recurrence: _f(
                plain="recurs year month day weekday which easter_offset first_year last_year"
            ),
            records.RuleChoice: _f(plain="key on"),
            records.AuraChange: _f(plain="realm day_kind amount"),
            records.SagaInfo: _f(
                "unoffered_traditions",
                "rule_choices date aura_changes default_plans",
                "name storyguide description medallions who_rolls",
            ),
            records.SourceEntry: _f(plain="id entry delivered"),
            records.SagaSource: _f(
                nested="entries",
                plain="id prefix title abbreviation in_play deleted_ids",
            ),
            records.Secret: _f(nested="revealed", plain="id title text"),
            records.DayRating: _f("event", plain="rating day_kind entry_id"),
            records.Aura: _f(nested="day_ratings", plain="realm rating known"),
            records.Place: _f(
                nested="auras",
                plain="id name parent_id relation mundane known storyguide_id",
            ),
            records.Covenant: _f(
                nested="secrets", plain="id name known storyguide_id place_id"
            ),
            records.CalendarEntry: _f(
                nested="recurrence", plain="id name day_kind known storyguide_id"
            ),
            records.PlanSubject: _f("ability_id", plain="art detail"),
            records.Activity: _f(
                nested="subjects exposure vis spells",
                plain="name with_specialty in_their_subject secondary_insight_arts "
                "in_presence_of_art shares what",
            ),
            records.VisPawns: _f(plain="lot_id pawns"),
            records.DefaultPlans: _f(nested="magi companions grogs"),
            records.PlanGain: _f(nested="subject", plain="xp"),
            records.Book: _f(
                nested="subject",
                plain="id title kind quality level language author author_id "
                "character_id covenant_id corrupted points maker_id is_copy "
                "known storyguide_id",
            ),
            records.NewBook: _f(
                nested="subject", plain="title kind level language in_their_subject"
            ),
            records.BookWork: _f(
                nested="exposure begins", plain="goes_on quickly until_done"
            ),
            records.TypedTeacher: _f(
                nested="lab_totals",
                plain="name score communication teaching has_parma below_five",
            ),
            records.TypedLabTotal: _f(plain="technique form total"),
            records.ScoresThen: _f(nested="scores", plain="year"),
            records.ScoreThen: _f(nested="subject", plain="score"),
            records.TypedBook: _f(plain="title kind quality level"),
            records.SeasonPlan: _f(
                nested="activity gains gains_kept work typed_teacher typed_book",
                plain="id character_id year season place_id teacher_id book_id "
                "making_id source_ids stress_die botched "
                "run_id goal applied missed days_away days_away_settled work_excused "
                "parma_covers_students book_shared source_quality limit_lifted known "
                "storyguide_id",
            ),
            records.TeachingRequest: _f(
                nested="activity",
                plain="id student_id teacher_id year season status known storyguide_id",
            ),
            records.Grant: _f(
                "by",
                plain="gained by_house by_kind by_tradition by_copy choice reason book page",
            ),
            records.Chosen: _f("value", plain="blank detail"),
            records.TakenEntry: _f(
                "id", "choices grant", "detail copy_id realm within_focus"
            ),
            records.ArtXp: _f(plain="art xp"),
            records.AbilityXp: _f("id", "grants", "detail xp specialty granted_xp"),
            records.CreationSpend: _f(
                "budget target", plain="buys detail amount age note"
            ),
            records.LabSeasons: _f("budget", plain="age seasons"),
            records.GearItem: _f(
                "entry", plain="id name load quantity description place coverage"
            ),
            records.Wound: _f(
                nested="day_taken interval_from",
                plain="id level cause bonus",
            ),
            records.Medic: _f(plain="character_id name score specialization_fits"),
            records.MagicalAid: _f(nested="first_day last_day", plain="name bonus"),
            records.BoundCheck: _f(plain="season year failed"),
            records.PersonalityTrait: _f(plain="name score"),
            records.Reputation: _f(
                "type replaces_type", plain="content bad xp reach replaces"
            ),
            records.Condition: _f(nested="last_day", plain="id name note"),
            records.Goal: _f(
                nested="subject", plain="id words shared target_score target_year"
            ),
            records.DaysHurt: _f(plain="moderate severe", nested="until"),
            records.VisLot: _f("taint", plain="id art pawns words taint_known"),
            records.TaintedVisUsed: _f("taint", plain="pawns"),
            records.SeasonYear: _f(plain="season year"),
            records.VisHunger: _f(
                nested="last_season_covered last_season_hungry",
                plain="form levels_lost",
            ),
            records.Character: _f(
                "house tradition_id mythic_kind parens_house",
                "arts abilities creation_ledger spells virtues_and_flaws gear "
                "personality_traits reputations conditions raw_vis tainted_vis_used "
                "vis_hungers secrets fatigue_counts_from "
                "night_terrors_sleeping_until reserves_used_on wounds chirurgeon "
                "physician magical_aid lingering_injury_aggravated dead_on "
                "last_bound_check default_plan days_hurt goals scores_then",
                f"id name covenant_id owner portrait concept type play_state "
                f"tradition_name "
                f"year_of_birth apprenticed_at abandoned_at seasons_start_age {' '.join(CHARACTERISTICS)} "
                "sigil_holder_id wizard_sigil parens_id parens_name "
                "confidence_gained "
                "confidence_spent confidence_raises short_term_fatigue "
                "long_term_fatigue not_resting travelling_hard travelling_on_foot "
                "tonights_sleep reserves_on "
                "baneful_circumstances incapacitated_penalty death_cause death_past_soak epitaph "
                "death_prophecy_met states known storyguide_id "
                "private_notes player_name birth_name race_nationality "
                "place_of_origin religion title_profession height weight hair "
                "eyes handedness appearance biography",
            ),
            Citation: _f(plain="book page verified pack"),
            HasState: _f(plain="state"),
            InCircumstance: _f(plain="circumstance"),
            OtherPersonIs: _f("of_house", plain="is_a or_trained_in parma_protects"),
            UsesGear: _f(plain="gear cost_other_than"),
            Studying: _f(plain="sources role in_presence_of_art"),
            Answer: _f("value", plain="blank"),
            Modifier: _f(
                "target",
                "when if_chosen",
                "total detail affects amount amount_to floor chosen least_score most_score",
            ),
            Unstacked: _f(
                "target", "when if_chosen", "total detail affects amount chosen among"
            ),
            Ratio: _f(
                "ability_groups",
                "when if_chosen",
                "total change numerator denominator chosen all_but",
            ),
            CatalogEntry: _f(nested="citation", plain=_HEAD),
            GivenReputation: _f(
                "type", "if_chosen when", "bad score content type_chosen score_chosen"
            ),
            GivenTrait: _f(plain="name score or_more"),
            TraitLimit: _f(plain="least most most_roll"),
            VirtueFlawAllowance: _f(
                nested="citation requires grants no_confidence gain_advice",
                plain=f"{_HEAD} joins_a_house is_of_a_kind gift_is_hermetic "
                "character_type flaw_points minor_flaws "
                "virtue_points_per_flaw_point virtue_points tainted_flaw_points "
                "tainted_virtue_points barred_sizes barred_categories "
                "seasons_of_work",
            ),
            Ability: _f(
                "house",
                "citation not_applied",
                f"{_HEAD} type needs_experience specialties takes_specialization "
                "realm is_language never_rolled protects_from_the_gift magus_default "
                "is_teaching is_literacy is_craft lore_of copying_detail "
                "practice_qualities is_worship worship_detail "
                "may_penetrate opened_by_penetrating tends text summary",
            ),
            AbilityTypeEntry: _f(
                nested="citation",
                plain=f"{_HEAD} type character_types languages language_score "
                "takes_specialization text summary",
            ),
            AbilityGroup: _f("abilities adds_to", "citation", _HEAD),
            EntryRef: _f("id", "choices", "detail"),
            GivenAbility: _f("id", "choices", "detail chosen"),
            PickOne: _f(nested="options", plain="key name"),
            OpenSlot: _f(
                "entry",
                plain="key name kind size category outside_category or_minors about",
            ),
            RequiredFlaw: _f(nested="entry", plain="key name size substitute"),
            Grants: _f(nested="entries picks slots flaws abilities reputations traits"),
            **dict.fromkeys(
                (
                    RemovesConfidence,
                    HasTheGift,
                    UsesUntrained,
                    NoUntrainedUse,
                    IgnoresSpecialties,
                    CantDieUntilMet,
                    IgnoresTheGift,
                    SickUnlessOnFoot,
                    WeakenedByCircumstances,
                    TerrorsAtNight,
                    SleepsPoorly,
                    TeachesForWork,
                    PracticesTheirCraft,
                    ImprovesOnceAYear,
                ),
                _f(nested=_FACT),
            ),
            ReservesOfStrength: _f(nested=_FACT, plain="amount"),
            AggravatedByBotch: _f(nested=_FACT, plain="circumstance amount"),
            **dict.fromkeys(
                (MayEnter, TrainedIn, BarredFrom), _f(nested=_FACT, plain="target")
            ),
            **dict.fromkeys(
                (MayStartWith, CannotOwnVis), _f(nested=_FACT, plain="words")
            ),
            HungersForVis: _f(nested=_FACT, plain="chosen"),
            StudiesTogether: _f(nested=_FACT, plain="arts abilities"),
            GivesInsight: _f(nested=_FACT, plain="forms techniques"),
            HeldByTurns: _f("entries", _FACT),
            PondersUnreadBooks: _f(nested=f"{_FACT} subjects"),
            BarsPositiveReputation: _f("of_type in_house", _FACT),
            AttunedTo: _f(nested=_FACT, plain="realm"),
            BoundToAura: _f(nested=_FACT, plain="chosen"),
            FeltAs: _f(nested=_FACT, plain="manner amount to"),
            CreatedAsAnotherHouse: _f("house", _FACT, "chosen"),
            DecidedRollTeaches: _f("target", _FACT, "detail chosen amount"),
            StopsAt: _f("target", _FACT, "detail most unless"),
            Opens: _f("target stage", _FACT, "detail most_score share detail_chosen"),
            Closes: _f(
                "target apart_from",
                _FACT,
                "detail chosen creation_only all_but_chosen taught_in_play",
            ),
            **dict.fromkeys(
                (ZeroAlwaysBotches, HalvedOutsideSpecialty),
                _f("target", _FACT, "detail chosen"),
            ),
            IsOfType: _f(plain="type"),
            HasFact: _f(nested="fact"),
            Holds: _f(
                "entry",
                "if_chosen",
                "of_kind size category outside_category status_class changes gives "
                "realm least most",
            ),
            HoldsShare: _f("entry", plain="share"),
            WasAnswered: _f(nested="answer"),
            IsOfHouse: _f("house"),
            HoldsKindVirtue: _f(),
            Not: _f(nested="condition"),
            AnyOf: _f(nested="conditions"),
            IsAged: _f(plain="least most less"),
            HasScore: _f(nested="any_of"),
            HasCharacteristic: _f(plain="characteristic least"),
            JudgedAtTable: _f(),
            Requirement: _f(
                nested="condition if_chosen citation",
                plain="strength if_answered words name",
            ),
            CitedWords: _f(nested="citation", plain="words"),
            KnownAdvice: _f(entry_id="ability", plain="words"),
            GainAdvice: _f(nested="gained citation", plain="called words"),
            Option: _f(plain="id name"),
            Blank: _f(
                "leaves_out",
                "options if_chosen",
                "name kind types no_languages tells_apart several count or_none starts",
            ),
            NotApplied: _f(plain="effect moment rules at_table"),
            MustSpend: _f(nested="abilities", plain="xp"),
            CreationXp: _f(
                "ability_groups",
                "abilities also",
                "xp yearly_xp years years_chosen ability_types",
            ),
            AlsoSpentOn: _f(nested="if_chosen abilities", plain="chosen"),
            XpIncrease: _f(
                "ability_groups apart_from", plain="numerator denominator chosen"
            ),
            AbilityCap: _f(
                "ability_groups apart_from", plain="most halved lifted chosen"
            ),
            SharedXp: _f(plain="arts numerator denominator"),
            CreationRules: _f(
                nested="xp_increases shared_xp ability_caps", plain="halves_xp"
            ),
            VirtueOrFlaw: _f(
                "replaces_stages same_as",
                "citation blanks not_applied modifiers grants facts requires "
                "creation_xp must_spend trait_limit creation advise_if_known",
                f"{_HEAD} kind size category and_categories or_categories "
                "beside_name choices_differ choice_groups text summary status_class most_copies "
                "most_alike realm realm_blank usual_realm tainted handler",
            ),
            PendingWarping: _f(nested="citation", plain="points condition"),
            House: _f(
                nested="citation grants warping",
                plain=f"{_HEAD} leader_title leader domus_magna tribunal "
                "has_traditions text_page text summary",
            ),
            TraditionGift: _f(nested="entry", plain="slot or_similar"),
            MagicalTradition: _f(
                nested="citation house_gifts required suggested",
                plain=f"{_HEAD} text summary founder history year_founded "
                "culture favored_tribunals",
            ),
            ScoreOf: _f("id", "choices", "detail score"),
            KindPoints: _f(
                plain="free_virtue_points flaws_owed further_flaws virtue_points_per_flaw_point"
            ),
            MythicCompanionKind: _f(
                "type_virtue",
                "citation free required minimums points",
                f"{_HEAD} text summary",
            ),
            Culture: _f("statuses", "citation", _HEAD),
            StageAdvice: _f(nested="citation recommended seldom_above"),
            LabWork: _f(nested="citation", plain="season_points vis_per_score"),
            CreationStage: _f(
                "until follows interrupts during abilities apart_from lab_ability",
                "citation lab_work minimums advice",
                f"{_HEAD} character_types only_if_opened short buys xp yearly_xp "
                "after_age years ability_types one_ability refused_details lab_specialty",
            ),
            CharacteristicEntry: _f(nested="citation", plain=f"{_HEAD} description"),
            ArtEntry: _f(
                nested="citation",
                plain=f"{_HEAD} art type abbreviation meaning pronunciation text summary",
            ),
            Spell: _f(
                nested="citation",
                plain=f"{_HEAD} technique form requisites level range duration "
                "target ritual text summary",
            ),
            Weapon: _f(
                "ability",
                "citation",
                f"{_HEAD} type initiative attack defense damage min_strength load "
                "cost range text summary",
            ),
            Coverage: _f(plain="protection load"),
            Armor: _f(
                nested="citation partial full", plain=f"{_HEAD} cost text summary"
            ),
            Event: _f(nested="citation recurrence", plain=f"{_HEAD} day_kind"),
            Taint: _f(nested="citation not_applied", plain=f"{_HEAD} text warning"),
            TableRow: _f(plain="low high values"),
            CitedTable: _f(nested="citation rows", plain=f"{_HEAD} measures columns"),
            TemplateBlank: _f(plain="key label example"),
            TemplateAbility: _f("id", plain="score specialty detail xp"),
            TemplateArt: _f(plain="art score xp spent"),
            TemplateTrait: _f(plain="name score"),
            TemplateGear: _f("entry", plain="name description place coverage"),
            TemplatePick: _f(nested="entry", plain="choice"),
            CharacterTemplate: _f(
                "house spells within_focus",
                "citation house_picks virtues_and_flaws abilities arts traits gear asks",
                f"{_HEAD} type age apprenticed_at characteristics advice",
            ),
            QuickSlot: _f("options beside", plain="name kind size categories"),
            QuickBlank: _f(
                "takes ability_groups", plain="name kind types differs_from note"
            ),
            QuickVersion: _f("entries", "blanks", "name"),
            QuickStart: _f(
                "mythic_kind social_status",
                "citation versions slots",
                f"{_HEAD} type concept advice flaw_notes version_label "
                "more_virtues more_flaws",
            ),
            ChildhoodAbility: _f("id", plain="score detail"),
            SampleChildhood: _f("stage", "citation abilities asks", _HEAD),
            PackInfo: _f(plain="name format_version"),
        }
    )
)
