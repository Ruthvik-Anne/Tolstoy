export type ChapterStatus =
  | "brief"
  | "drafting"
  | "auto_check"
  | "in_review"
  | "fixing"
  | "approved"
  | "backlog"
  | "published";

export const CHAPTER_STATUSES: { key: ChapterStatus; label: string }[] = [
  { key: "brief", label: "Brief" },
  { key: "drafting", label: "Drafting" },
  { key: "auto_check", label: "Auto-Check" },
  { key: "in_review", label: "In Review" },
  { key: "fixing", label: "Fixing" },
  { key: "approved", label: "Approved" },
  { key: "backlog", label: "Backlog" },
  { key: "published", label: "Published" },
];

export interface NovelMetadata {
  id: string;
  title: string;
  subtitle: string;
  author: string;
  genre: string;
  premise: string;
  tone: string;
  narrative_shape: string;
  has_power_system: boolean;
  target_chapter_words: number;
  release_cadence: string;
  created_at: string;
  updated_at: string;
}

export interface NovelSummary {
  id: string;
  path: string;
  metadata: NovelMetadata;
  chapter_count: number;
  total_words: number;
}

export interface SceneCard {
  id: string;
  title: string;
  summary: string;
  pov_character_id?: string | null;
  location_id?: string | null;
  character_ids: string[];
  mode: "scene" | "sequel" | "hybrid";
  psychic_distance: number;
  tension: number;
  goal: string;
  conflict: string;
  disaster_or_outcome: string;
  word_count: number;
  order: number;
}

export interface ChapterCard {
  id: string;
  number: number;
  title: string;
  arc_id?: string | null;
  volume_id?: string | null;
  status: ChapterStatus;
  brief: string;
  pov_character_id?: string | null;
  location_id?: string | null;
  present_character_ids: string[];
  mode: "scene" | "sequel" | "hybrid";
  tension: number;
  cliffhanger_tag: string;
  hook_note: string;
  story_day: number;
  story_hour: number;
  release_order: number;
  word_count: number;
  regression_status: "untested" | "pass" | "warn" | "fail";
  regression_issues: number;
  ai_tell_score: number;
  locked_spans: string[];
  scenes: SceneCard[];
  updated_at: string;
  summary?: string;
  summary_hash?: string;
}

export interface Storyboard {
  volumes: { id: string; title: string; summary: string; order: number }[];
  arcs: { id: string; volume_id?: string | null; title: string; summary: string; order: number }[];
  chapters: ChapterCard[];
}

export interface KnowledgeFact {
  id: string;
  fact: string;
  keywords: string[];
  truth_status: "true" | "rumor" | "lie" | "belief";
  learned_in_chapter: number;
  source: string;
}

export interface Character {
  id: string;
  name: string;
  aliases: string[];
  role: string;
  summary: string;
  persona?: string;
  backstory?: string;
  capabilities?: string;
  status: "alive" | "dead" | "unconscious" | "missing" | "imprisoned";
  current_location_id?: string | null;
  ghost: string;
  wound: string;
  lie: string;
  truth: string;
  want: string;
  need: string;
  voice_quirks: string[];
  subtext_rules: string[];
  physical: {
    eye_color: string;
    hair: string;
    build: string;
    scars: string[];
    clothing_default: string;
    other: Record<string, string>;
  };
  knowledge: KnowledgeFact[];
  relationships: { target_character_id: string; label: string; trust: number; tension: number; notes: string; since_chapter: number }[];
  trigger_keywords: string[];
  always_include: boolean;
}

export interface NpcGroup {
  id: string;
  name: string;
  description: string;
  location_id?: string | null;
  trigger_keywords: string[];
}

export interface ProgressDelta {
  id: string;
  character_id: string;
  chapter_number: number;
  story_day: number;
  summary: string;
  rank_change?: string | null;
  rank_numeric_delta: number;
  rank_reason: string;
  skills_unlocked: string[];
  skills_lost: string[];
  resource_deltas: Record<string, number>;
  fatigue_delta: number;
  arc_momentum_delta: number;
  status_change?: "alive" | "dead" | "unconscious" | "missing" | "imprisoned" | null;
  location_id?: string | null;
}

export interface PowerSkill {
  id: string;
  name: string;
  description: string;
  min_rank_numeric: number;
  prerequisites: string[];
  cost: string;
  cooldown: string;
  counters: string[];
  hard_limit: string;
  keywords: string[];
}

export interface PowerSystem {
  id: string;
  name: string;
  description: string;
  ranks: string[];
  scaling_curve: string;
  hard_limits: string[];
  skills: PowerSkill[];
}

export interface WorldLocation {
  id: string;
  name: string;
  region: string;
  climate: string;
  description: string;
  sensory_texture: string[];
  trigger_keywords: string[];
}

export interface LocationEdge {
  id: string;
  from_location_id: string;
  to_location_id: string;
  distance_km: number;
  travel_mode: string;
  travel_days: number;
  bidirectional: boolean;
  notes: string;
}

export interface Faction {
  id: string;
  name: string;
  agenda: string;
  power_level: number;
  territory: string;
  trigger_keywords: string[];
}

export interface WorldRule {
  id: string;
  title: string;
  layer: "hard_invariant" | "soft_norm" | "secret";
  description: string;
  keywords: string[];
  always_include: boolean;
}

export interface WorldData {
  locations: WorldLocation[];
  edges: LocationEdge[];
  factions: Faction[];
  rules: WorldRule[];
  items: { id: string; name: string; description: string; significance: string; trigger_keywords: string[] }[];
}

export interface PlotData {
  mice_threads: { id: string; type: "milieu" | "inquiry" | "character" | "event"; title: string; description: string; opened_chapter: number; closed_chapter?: number | null; status: string }[];
  promises: { id: string; title: string; promise_text: string; planted_chapter: number; progress_chapters: number[]; payoff_chapter?: number | null; status: string }[];
  try_fail_cycles: { id: string; goal: string; chapter_number: number; outcome: string; notes: string }[];
  open_threads: { id: string; title: string; description: string; opened_chapter: number; last_touched_chapter: number; urgency: number; resolved: boolean; keywords: string[] }[];
}

export interface TimelineEvent {
  id: string;
  title: string;
  description: string;
  story_day: number;
  story_hour: number;
  era: string;
  release_order: number;
  chapter_number?: number | null;
  swimlane: string;
  character_ids: string[];
  location_id?: string | null;
  is_flashback: boolean;
  formatted_date?: string;
}

export interface TimelineData {
  calendar: { name: string; era_label: string; days_per_year: number; months: string[]; countdown_label: string; countdown_target_day?: number | null };
  events: TimelineEvent[];
  causal_edges: { id: string; from_event_id: string; to_event_id: string; relation: "causes" | "requires" | "blocks" | "deadline"; notes: string }[];
}

export interface RegressionTest {
  id: string;
  name: string;
  category: string;
  description: string;
  rule_type: "builtin" | "must_contain" | "must_not_contain" | "regex_forbidden";
  pattern: string;
  applies_from_chapter: number;
  severity: "error" | "warning";
  enabled: boolean;
}

export interface RegressionIssue {
  test_id: string;
  test_name: string;
  category: string;
  severity: "error" | "warning";
  chapter_number: number;
  message: string;
  evidence: string;
  suggestion: string;
}

export interface StyleSheet {
  dictionary: "US" | "UK" | "CA" | "AU" | "custom";
  preferred_spellings: Record<string, string>;
  capitalization_rules: string[];
  punctuation_rules: string[];
  voice_anchors: string[];
  banned_cliches: string[];
  feedback_memory: string[];
  max_em_dashes_per_1000_words: number;
}

export interface ReleaseConfig {
  backlog_target_chapters: number;
  cadence_days: number;
  safe_retcon_window_chapters: number;
  next_release_note: string;
  feedback: { id: string; source: string; chapter_number?: number | null; comment: string; severity: string; triaged: boolean; created_at: string }[];
}

export interface NoteItem {
  id: string;
  title: string;
  content: string;
  tags: string[];
  pinned: boolean;
  updated_at: string;
}

export interface ReviewPin {
  id: string;
  chapter_id: string;
  selected_text: string;
  instruction: string;
  before_patch: string;
  after_patch: string;
  status: "open" | "patched" | "accepted" | "rejected";
  learned_rule: string;
  created_at: string;
}

export interface ChapterSnapshot {
  id: string;
  chapter_id: string;
  label: string;
  word_count: number;
  created_at: string;
}

export interface ContextPacket {
  chapter_id: string;
  chapter_number: number;
  token_budget: number;
  total_tokens: number;
  cacheable_tokens: number;
  cacheable_prefix_hash: string;
  items: { source: string; title: string; tier: string; cacheable: boolean; reason: string; tokens: number; content: string; included: boolean }[];
}

export interface AiTellResult {
  score: number;
  word_count: number;
  findings: { rule: string; severity: string; message: string; excerpt: string; line_number?: number | null; count: number }[];
}

export interface AuditReport {
  novel_id: string;
  total_chapters: number;
  total_words: number;
  health_score: number;
  regression_issues: RegressionIssue[];
  ai_tell_summary: { average_score: number; chapters_scanned: number };
  style_warnings: { chapter_number: number; rule: string; message: string }[];
  thread_debt: { thread_id: string; title: string; last_touched_chapter: number; chapters_dormant: number; urgency: number; debt_score: number }[];
  unfired_promises: { id: string; title: string; promise_text: string; planted_chapter: number; status: string }[];
  tension_curve: { chapter_number: number; title: string; tension: number; word_count: number; ai_tell_score: number }[];
  timeline_issues: string[];
  recommendations: string[];
}

export interface ProviderConfig {
  id: string;
  name: string;
  kind: string;
  base_url: string;
  api_key?: string;
  api_key_masked?: string;
  has_api_key?: boolean;
  default_model: string;
  enabled: boolean;
}

export interface RoleRouting {
  provider_id: string;
  model: string;
  temperature: number;
  max_tokens: number;
}

export interface AppSettings {
  providers: Record<string, ProviderConfig>;
  routing: Record<string, RoleRouting>;
  economy_mode: boolean;
  daily_spend_cap_usd: number;
  per_chapter_spend_cap_usd: number;
  active_novel_id?: string | null;
}

export interface SpendSummary {
  total_usd: number;
  today_usd: number;
  daily_cap_usd: number;
  per_chapter_cap_usd: number;
  total_tokens: number;
  total_cached_tokens: number;
  call_count: number;
  economy_mode: boolean;
}
