from __future__ import annotations

from datetime import UTC, datetime
from enum import Enum
from typing import Any, Literal
from uuid import uuid4

from pydantic import BaseModel, Field


def utc_now_iso() -> str:
    return datetime.now(UTC).isoformat()


def new_id(prefix: str = "") -> str:
    short = uuid4().hex[:10]
    return f"{prefix}_{short}" if prefix else short


# ---------------------------------------------------------------------------
# Novel & Storyboard
# ---------------------------------------------------------------------------


class NarrativeShape(str, Enum):
    WEAK_TO_STRONG = "weak_to_strong"
    OP_PROTAGONIST = "op_protagonist"
    FLAT_STEADFAST = "flat_steadfast"
    CORRUPTION_NEGATIVE = "corruption_negative"
    VILLAIN_ANTIHERO = "villain_antihero"
    ENSEMBLE = "ensemble"
    SLICE_OF_LIFE = "slice_of_life"
    TIME_LOOP = "time_loop"
    MYSTERY_THRILLER = "mystery_thriller"
    CUSTOM = "custom"


class ChapterStatus(str, Enum):
    BRIEF = "brief"
    DRAFTING = "drafting"
    AUTO_CHECK = "auto_check"
    IN_REVIEW = "in_review"
    FIXING = "fixing"
    APPROVED = "approved"
    BACKLOG = "backlog"
    PUBLISHED = "published"


class SceneMode(str, Enum):
    SCENE = "scene"
    SEQUEL = "sequel"
    HYBRID = "hybrid"


class NovelMetadata(BaseModel):
    id: str = Field(default_factory=lambda: new_id("nvl"))
    title: str
    subtitle: str = ""
    author: str = "Director"
    genre: str = "Web Novel"
    premise: str = ""
    tone: str = ""
    narrative_shape: NarrativeShape = NarrativeShape.CUSTOM
    has_power_system: bool = False
    target_chapter_words: int = 2000
    release_cadence: str = "daily"
    created_at: str = Field(default_factory=utc_now_iso)
    updated_at: str = Field(default_factory=utc_now_iso)
    tags: list[str] = Field(default_factory=list)


class SceneCard(BaseModel):
    id: str = Field(default_factory=lambda: new_id("scn"))
    title: str
    summary: str = ""
    pov_character_id: str | None = None
    location_id: str | None = None
    character_ids: list[str] = Field(default_factory=list)
    mode: SceneMode = SceneMode.SCENE
    psychic_distance: int = Field(default=3, ge=1, le=5)
    tension: int = Field(default=5, ge=1, le=10)
    goal: str = ""
    conflict: str = ""
    disaster_or_outcome: str = ""
    reaction_anchor: str = ""
    subtext_note: str = ""
    word_count: int = 0
    order: int = 0


class ChapterCard(BaseModel):
    id: str = Field(default_factory=lambda: new_id("ch"))
    number: int
    title: str
    arc_id: str | None = None
    volume_id: str | None = None
    status: ChapterStatus = ChapterStatus.BRIEF
    brief: str = ""
    pov_character_id: str | None = None
    location_id: str | None = None
    present_character_ids: list[str] = Field(default_factory=list)
    mode: SceneMode = SceneMode.SCENE
    tension: int = Field(default=5, ge=1, le=10)
    cliffhanger_tag: str = ""
    hook_note: str = ""
    story_day: float = 0.0
    story_hour: float = 0.0
    release_order: int = 0
    word_count: int = 0
    regression_status: Literal["untested", "pass", "warn", "fail"] = "untested"
    regression_issues: int = 0
    ai_tell_score: int = 0
    locked_spans: list[str] = Field(default_factory=list)
    scenes: list[SceneCard] = Field(default_factory=list)
    # "What happened", carried into later chapters. The hash marks which prose it describes.
    summary: str = ""
    summary_hash: str = ""
    updated_at: str = Field(default_factory=utc_now_iso)


class ArcCard(BaseModel):
    id: str = Field(default_factory=lambda: new_id("arc"))
    volume_id: str | None = None
    title: str
    summary: str = ""
    order: int = 0


class VolumeCard(BaseModel):
    id: str = Field(default_factory=lambda: new_id("vol"))
    title: str
    summary: str = ""
    order: int = 0


class Storyboard(BaseModel):
    volumes: list[VolumeCard] = Field(default_factory=list)
    arcs: list[ArcCard] = Field(default_factory=list)
    chapters: list[ChapterCard] = Field(default_factory=list)


# ---------------------------------------------------------------------------
# Characters & Progress
# ---------------------------------------------------------------------------


class PhysicalTraits(BaseModel):
    eye_color: str = ""
    hair: str = ""
    build: str = ""
    scars: list[str] = Field(default_factory=list)
    clothing_default: str = ""
    other: dict[str, str] = Field(default_factory=dict)


class KnowledgeFact(BaseModel):
    id: str = Field(default_factory=lambda: new_id("knw"))
    fact: str
    keywords: list[str] = Field(default_factory=list)
    truth_status: Literal["true", "rumor", "lie", "belief"] = "true"
    learned_in_chapter: int = 1
    source: str = ""


class Relationship(BaseModel):
    target_character_id: str
    label: str = "neutral"
    trust: int = Field(default=0, ge=-10, le=10)
    tension: int = Field(default=0, ge=0, le=10)
    notes: str = ""
    since_chapter: int = 1


class Character(BaseModel):
    id: str = Field(default_factory=lambda: new_id("chr"))
    name: str
    aliases: list[str] = Field(default_factory=list)
    role: str = "supporting"
    summary: str = ""
    persona: str = ""
    backstory: str = ""
    capabilities: str = ""
    status: Literal["alive", "dead", "unconscious", "missing", "imprisoned"] = "alive"
    status_changed_chapter: int | None = None
    current_location_id: str | None = None
    ghost: str = ""
    wound: str = ""
    lie: str = ""
    truth: str = ""
    want: str = ""
    need: str = ""
    voice_quirks: list[str] = Field(default_factory=list)
    subtext_rules: list[str] = Field(default_factory=list)
    physical: PhysicalTraits = Field(default_factory=PhysicalTraits)
    knowledge: list[KnowledgeFact] = Field(default_factory=list)
    relationships: list[Relationship] = Field(default_factory=list)
    trigger_keywords: list[str] = Field(default_factory=list)
    always_include: bool = False


class NpcGroup(BaseModel):
    """Background NPCs tracked by class/group (e.g. academy co-students, townsfolk) rather than individual cards."""

    id: str = Field(default_factory=lambda: new_id("npc"))
    name: str
    description: str = ""
    location_id: str | None = None
    trigger_keywords: list[str] = Field(default_factory=list)


class InjuryRecord(BaseModel):
    id: str = Field(default_factory=lambda: new_id("inj"))
    description: str
    severity: Literal["minor", "moderate", "severe", "critical"] = "moderate"
    incurred_chapter: int = 1
    incurred_day: float = 0.0
    recovery_days: float = 3.0
    healed: bool = False


class ProgressDelta(BaseModel):
    id: str = Field(default_factory=lambda: new_id("prg"))
    character_id: str
    chapter_number: int
    story_day: float = 0.0
    summary: str = ""
    rank_change: str | None = None
    rank_numeric_delta: int = 0
    rank_reason: str = ""
    skills_unlocked: list[str] = Field(default_factory=list)
    skills_lost: list[str] = Field(default_factory=list)
    resource_deltas: dict[str, float] = Field(default_factory=dict)
    fatigue_delta: float = 0.0
    arc_momentum_delta: float = 0.0
    injury_added: InjuryRecord | None = None
    injuries_healed: list[str] = Field(default_factory=list)
    status_change: Literal["alive", "dead", "unconscious", "missing", "imprisoned"] | None = None
    location_id: str | None = None
    knowledge_added: list[KnowledgeFact] = Field(default_factory=list)
    trait_updates: dict[str, str] = Field(default_factory=dict)


class EffectiveCharacterState(BaseModel):
    character_id: str
    character_name: str
    at_chapter: int
    at_story_day: float
    status: str = "alive"
    location_id: str | None = None
    rank: str = "Base"
    rank_numeric: int = 0
    skills_unlocked: list[str] = Field(default_factory=list)
    active_injuries: list[InjuryRecord] = Field(default_factory=list)
    resources: dict[str, float] = Field(default_factory=dict)
    fatigue: float = 0.0
    arc_momentum: float = 0.0
    physical: PhysicalTraits = Field(default_factory=PhysicalTraits)
    known_facts: list[KnowledgeFact] = Field(default_factory=list)


# ---------------------------------------------------------------------------
# Power Systems
# ---------------------------------------------------------------------------


class PowerSkill(BaseModel):
    id: str = Field(default_factory=lambda: new_id("skl"))
    name: str
    description: str = ""
    min_rank_numeric: int = 0
    prerequisites: list[str] = Field(default_factory=list)
    cost: str = ""
    cooldown: str = ""
    counters: list[str] = Field(default_factory=list)
    hard_limit: str = ""
    keywords: list[str] = Field(default_factory=list)


class PowerSystem(BaseModel):
    id: str = Field(default_factory=lambda: new_id("sys"))
    name: str
    description: str = ""
    ranks: list[str] = Field(default_factory=list)
    scaling_curve: str = ""
    hard_limits: list[str] = Field(default_factory=list)
    skills: list[PowerSkill] = Field(default_factory=list)


# ---------------------------------------------------------------------------
# World
# ---------------------------------------------------------------------------


class WorldLocation(BaseModel):
    id: str = Field(default_factory=lambda: new_id("loc"))
    name: str
    region: str = ""
    climate: str = ""
    description: str = ""
    sensory_texture: list[str] = Field(default_factory=list)
    controlling_faction_id: str | None = None
    trigger_keywords: list[str] = Field(default_factory=list)


class LocationEdge(BaseModel):
    id: str = Field(default_factory=lambda: new_id("edg"))
    from_location_id: str
    to_location_id: str
    distance_km: float = 10.0
    travel_mode: str = "foot"
    travel_days: float = 1.0
    bidirectional: bool = True
    notes: str = ""


class Faction(BaseModel):
    id: str = Field(default_factory=lambda: new_id("fac"))
    name: str
    agenda: str = ""
    power_level: int = Field(default=5, ge=1, le=10)
    territory: str = ""
    allies: list[str] = Field(default_factory=list)
    enemies: list[str] = Field(default_factory=list)
    trigger_keywords: list[str] = Field(default_factory=list)


class WorldRule(BaseModel):
    id: str = Field(default_factory=lambda: new_id("rul"))
    title: str
    layer: Literal["hard_invariant", "soft_norm", "secret"] = "hard_invariant"
    description: str
    keywords: list[str] = Field(default_factory=list)
    always_include: bool = False


class WorldItem(BaseModel):
    id: str = Field(default_factory=lambda: new_id("itm"))
    name: str
    description: str = ""
    owner_character_id: str | None = None
    location_id: str | None = None
    significance: str = ""
    trigger_keywords: list[str] = Field(default_factory=list)


class WorldData(BaseModel):
    locations: list[WorldLocation] = Field(default_factory=list)
    edges: list[LocationEdge] = Field(default_factory=list)
    factions: list[Faction] = Field(default_factory=list)
    rules: list[WorldRule] = Field(default_factory=list)
    items: list[WorldItem] = Field(default_factory=list)


# ---------------------------------------------------------------------------
# Plot & Timeline
# ---------------------------------------------------------------------------


class MiceThread(BaseModel):
    id: str = Field(default_factory=lambda: new_id("mice"))
    type: Literal["milieu", "inquiry", "character", "event"] = "event"
    title: str
    description: str = ""
    opened_chapter: int = 1
    closed_chapter: int | None = None
    status: Literal["open", "progressing", "closed", "dormant"] = "open"


class PromisePayoff(BaseModel):
    id: str = Field(default_factory=lambda: new_id("prp"))
    title: str
    promise_text: str
    planted_chapter: int = 1
    progress_chapters: list[int] = Field(default_factory=list)
    payoff_chapter: int | None = None
    status: Literal["promised", "progressing", "paid", "overdue"] = "promised"


class TryFailCycle(BaseModel):
    id: str = Field(default_factory=lambda: new_id("tfc"))
    goal: str
    chapter_number: int = 1
    outcome: Literal["yes_but", "no_and", "yes", "no"] = "no_and"
    notes: str = ""


class OpenThread(BaseModel):
    id: str = Field(default_factory=lambda: new_id("thr"))
    title: str
    description: str = ""
    opened_chapter: int = 1
    last_touched_chapter: int = 1
    urgency: int = Field(default=5, ge=1, le=10)
    resolved: bool = False
    keywords: list[str] = Field(default_factory=list)


class PlotData(BaseModel):
    mice_threads: list[MiceThread] = Field(default_factory=list)
    promises: list[PromisePayoff] = Field(default_factory=list)
    try_fail_cycles: list[TryFailCycle] = Field(default_factory=list)
    open_threads: list[OpenThread] = Field(default_factory=list)


class CalendarConfig(BaseModel):
    name: str = "Standard Calendar"
    era_label: str = "Year 1"
    days_per_year: int = 365
    months: list[str] = Field(
        default_factory=lambda: [
            "Month 1", "Month 2", "Month 3", "Month 4",
            "Month 5", "Month 6", "Month 7", "Month 8",
            "Month 9", "Month 10", "Month 11", "Month 12",
        ]
    )
    countdown_label: str = ""
    countdown_target_day: float | None = None


class TimelineEvent(BaseModel):
    id: str = Field(default_factory=lambda: new_id("evt"))
    title: str
    description: str = ""
    story_day: float = 0.0
    story_hour: float = 0.0
    era: str = "Year 1"
    release_order: int = 1
    chapter_id: str | None = None
    chapter_number: int | None = None
    swimlane: str = "main"
    character_ids: list[str] = Field(default_factory=list)
    location_id: str | None = None
    is_flashback: bool = False


class CausalEdge(BaseModel):
    id: str = Field(default_factory=lambda: new_id("csl"))
    from_event_id: str
    to_event_id: str
    relation: Literal["causes", "requires", "blocks", "deadline"] = "causes"
    notes: str = ""


class TimelineData(BaseModel):
    calendar: CalendarConfig = Field(default_factory=CalendarConfig)
    events: list[TimelineEvent] = Field(default_factory=list)
    causal_edges: list[CausalEdge] = Field(default_factory=list)


# ---------------------------------------------------------------------------
# Regression Tests, Style Sheet, Reviews, Release, Notes
# ---------------------------------------------------------------------------


class RegressionTest(BaseModel):
    id: str = Field(default_factory=lambda: new_id("tst"))
    name: str
    category: Literal[
        "unlock", "rank", "life", "travel", "inventory",
        "knowledge", "trait", "mice", "custom",
    ] = "custom"
    description: str = ""
    rule_type: Literal["builtin", "must_contain", "must_not_contain", "regex_forbidden"] = "builtin"
    pattern: str = ""
    applies_from_chapter: int = 1
    applies_to_chapter: int | None = None
    severity: Literal["error", "warning"] = "error"
    enabled: bool = True


class RegressionIssue(BaseModel):
    test_id: str
    test_name: str
    category: str
    severity: Literal["error", "warning"]
    chapter_number: int
    message: str
    evidence: str = ""
    suggestion: str = ""


class AiTellFinding(BaseModel):
    rule: str
    severity: Literal["error", "warning", "info"]
    message: str
    excerpt: str = ""
    line_number: int | None = None
    count: int = 1


class StyleSheet(BaseModel):
    dictionary: Literal["US", "UK", "CA", "AU", "custom"] = "US"
    preferred_spellings: dict[str, str] = Field(default_factory=dict)
    capitalization_rules: list[str] = Field(default_factory=list)
    punctuation_rules: list[str] = Field(default_factory=list)
    voice_anchors: list[str] = Field(default_factory=list)
    banned_cliches: list[str] = Field(
        default_factory=lambda: [
            "delve", "testament", "tapestry", "beacon",
            "shadows danced", "heart skipped a beat", "shiver down",
            "breath she didn't know", "breath he didn't know",
            "couldn't help but", "symphony of", "kaleidoscope",
        ]
    )
    feedback_memory: list[str] = Field(default_factory=list)
    max_em_dashes_per_1000_words: int = 8


class ReviewPin(BaseModel):
    id: str = Field(default_factory=lambda: new_id("pin"))
    chapter_id: str
    selected_text: str
    instruction: str
    before_patch: str = ""
    after_patch: str = ""
    status: Literal["open", "patched", "accepted", "rejected"] = "open"
    learned_rule: str = ""
    created_at: str = Field(default_factory=utc_now_iso)


class DpoPair(BaseModel):
    id: str = Field(default_factory=lambda: new_id("dpo"))
    chapter_id: str
    instruction: str
    rejected: str
    chosen: str
    created_at: str = Field(default_factory=utc_now_iso)


class BetaFeedback(BaseModel):
    id: str = Field(default_factory=lambda: new_id("bfb"))
    source: str = "reader"
    chapter_number: int | None = None
    comment: str
    severity: Literal["praise", "minor", "major"] = "minor"
    triaged: bool = False
    created_at: str = Field(default_factory=utc_now_iso)


class ReleaseConfig(BaseModel):
    backlog_target_chapters: int = 10
    cadence_days: int = 1
    safe_retcon_window_chapters: int = 5
    next_release_note: str = ""
    feedback: list[BetaFeedback] = Field(default_factory=list)


class NoteItem(BaseModel):
    id: str = Field(default_factory=lambda: new_id("not"))
    title: str
    content: str = ""
    tags: list[str] = Field(default_factory=list)
    pinned: bool = False
    updated_at: str = Field(default_factory=utc_now_iso)


# ---------------------------------------------------------------------------
# Snapshots, Context Compiler, Audit
# ---------------------------------------------------------------------------


class ChapterSnapshot(BaseModel):
    id: str
    chapter_id: str
    label: str
    word_count: int
    created_at: str


class ContextItem(BaseModel):
    source: str
    title: str
    tier: Literal["must_have", "relevant", "optional"]
    cacheable: bool = False
    reason: str = ""
    tokens: int = 0
    content: str = ""
    included: bool = True


class ContextPacket(BaseModel):
    chapter_id: str
    chapter_number: int
    token_budget: int
    total_tokens: int
    cacheable_tokens: int
    cacheable_prefix_hash: str
    cacheable_prefix: str
    dynamic_context: str
    items: list[ContextItem] = Field(default_factory=list)


class AuditReport(BaseModel):
    novel_id: str
    total_chapters: int
    total_words: int
    health_score: int
    regression_issues: list[RegressionIssue] = Field(default_factory=list)
    ai_tell_summary: dict[str, Any] = Field(default_factory=dict)
    style_warnings: list[dict[str, Any]] = Field(default_factory=list)
    thread_debt: list[dict[str, Any]] = Field(default_factory=list)
    unfired_promises: list[PromisePayoff] = Field(default_factory=list)
    tension_curve: list[dict[str, Any]] = Field(default_factory=list)
    timeline_issues: list[str] = Field(default_factory=list)
    recommendations: list[str] = Field(default_factory=list)


# ---------------------------------------------------------------------------
# AI Providers, Routing & Cost
# ---------------------------------------------------------------------------


class ProviderConfig(BaseModel):
    id: str
    name: str
    kind: Literal["openai", "anthropic", "gemini", "ollama", "openai_compatible"] = "openai_compatible"
    base_url: str = ""
    api_key: str = ""
    default_model: str = ""
    enabled: bool = False


class RoleRouting(BaseModel):
    provider_id: str = "ollama"
    model: str = "llama3.1:8b"
    temperature: float = 0.7
    max_tokens: int = 2048


class SpendRecord(BaseModel):
    id: str = Field(default_factory=lambda: new_id("spd"))
    timestamp: str = Field(default_factory=utc_now_iso)
    novel_id: str = ""
    chapter_id: str = ""
    role: str = ""
    provider_id: str = ""
    model: str = ""
    input_tokens: int = 0
    output_tokens: int = 0
    cached_tokens: int = 0
    cost_usd: float = 0.0


class CostEstimate(BaseModel):
    role: str
    provider_id: str
    model: str
    input_tokens: int
    cached_tokens: int
    estimated_output_tokens: int
    estimated_cost_usd: float
    estimated_savings_usd: float
    within_caps: bool = True
    cap_warning: str = ""


def default_providers() -> dict[str, ProviderConfig]:
    return {
        "ollama": ProviderConfig(
            id="ollama",
            name="Ollama (Local Free)",
            kind="ollama",
            base_url="http://localhost:11434",
            default_model="llama3.1:8b",
            enabled=True,
        ),
        "openai": ProviderConfig(
            id="openai",
            name="OpenAI",
            kind="openai",
            base_url="https://api.openai.com/v1",
            default_model="gpt-6.2-sol",
        ),
        "anthropic": ProviderConfig(
            id="anthropic",
            name="Anthropic Claude",
            kind="anthropic",
            base_url="https://api.anthropic.com",
            default_model="claude-sonnet-5-6",
        ),
        "gemini": ProviderConfig(
            id="gemini",
            name="Google Gemini",
            kind="gemini",
            base_url="https://generativelanguage.googleapis.com/v1beta",
            default_model="gemini-3.8-flash",
        ),
        "openrouter": ProviderConfig(
            id="openrouter",
            name="OpenRouter",
            kind="openai_compatible",
            base_url="https://openrouter.ai/api/v1",
            default_model="deepseek/deepseek-v4.1-flash",
        ),
        "nanogpt": ProviderConfig(
            id="nanogpt",
            name="NanoGPT (subscription)",
            kind="openai_compatible",
            base_url="https://api.nano-gpt.com/api/subscription/v1",
            default_model="deepseek/deepseek-v4.1-flash-1214",
        ),
        "fireworks": ProviderConfig(
            id="fireworks",
            name="Fireworks AI",
            kind="openai_compatible",
            base_url="https://api.fireworks.ai/inference/v1",
            default_model="accounts/fireworks/models/llama-v3p3-70b-instruct",
        ),
        "together": ProviderConfig(
            id="together",
            name="Together AI",
            kind="openai_compatible",
            base_url="https://api.together.xyz/v1",
            default_model="meta-llama/Llama-3.3-70B-Instruct-Turbo",
        ),
        "opencode_go": ProviderConfig(
            id="opencode_go",
            name="OpenCode Go",
            kind="openai_compatible",
            base_url="https://opencode.ai/inference/go/v1",
            default_model="deepseek-v4.1-flash",
        ),
        "custom": ProviderConfig(
            id="custom",
            name="Custom OpenAI-Compatible / LM Studio",
            kind="openai_compatible",
            base_url="http://localhost:1234/v1",
            default_model="local-model",
        ),
    }


def default_role_routing() -> dict[str, RoleRouting]:
    return {
        "writer": RoleRouting(provider_id="ollama", model="llama3.1:8b", temperature=0.8, max_tokens=2800),
        "patch": RoleRouting(provider_id="ollama", model="llama3.1:8b", temperature=0.5, max_tokens=1200),
        "planner": RoleRouting(provider_id="ollama", model="llama3.1:8b", temperature=0.7, max_tokens=2400),
        "critic": RoleRouting(provider_id="ollama", model="llama3.1:8b", temperature=0.4, max_tokens=1400),
        "state_updater": RoleRouting(provider_id="ollama", model="llama3.1:8b", temperature=0.2, max_tokens=1800),
    }


class AppSettings(BaseModel):
    providers: dict[str, ProviderConfig] = Field(default_factory=default_providers)
    routing: dict[str, RoleRouting] = Field(default_factory=default_role_routing)
    economy_mode: bool = False
    daily_spend_cap_usd: float = 5.0
    per_chapter_spend_cap_usd: float = 0.50
    registered_novels: list[str] = Field(default_factory=list)
    active_novel_id: str | None = None
    spend_log: list[SpendRecord] = Field(default_factory=list)
