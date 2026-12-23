# Tolstoy — Features Checklist (`features.md`)

Tracks every capability in Tolstoy against [plan.md](./plan.md).

## A. Onboarding & Auto-Setup
- [x] Novel creation modal & Story Architect clarifying questions (`POST /api/ai/setup/questions`, `POST /api/novels/{id}/ai/setup/apply`)
- [x] Open existing novel folder from UI (`POST /api/novels/open`)
- [x] Auto-discovered `sample-novel` (*The Inkward Chronicle*)
- [x] Ollama auto-detect & live Test Connection for any provider

## B. Dynamic Story Systems
- [x] **Storyboard**: `Brief → Drafting → Auto-Check → In Review → Fixing → Approved → Backlog → Published`, tension curve strip, regression/AI-tell badges, inline brief/metadata editor
- [x] **Character DB**: Ghost/Wound/Lie/Truth/Want/Need, voice quirks, physical continuity, chapter-gated knowledge facts, relationships, edit drawer
- [x] **Progress Trackers**: Event-sourced deltas + **Effective State Simulator** at Chapter N / Day D
- [x] **Power Systems**: Ranks, scaling curves, hard limits, skills with costs/cooldowns/prerequisites
- [x] **World**: Locations, travel graph edges, factions, layered rules (`hard_invariant`/`soft_norm`/`secret`), items
- [x] **Plot**: MICE threads, Promise–Progress–Payoff, Try/Fail cycles, open threads & thread-debt scoring
- [x] **Timeline**: Dual-axis events, custom calendar, causal DAG (`causes`/`requires`/`blocks`/`deadline`), Dijkstra travel math, DAG validation
- [x] **Living Style Sheet & Feedback Memory**: US/UK dictionary, preferred spellings, banned clichés, voice anchors, learned rules from fix pins
- [x] **Release & Backlog Ops**: Backlog target, cadence, Safe Retcon Window, beta feedback triage
- [x] **Notes & Research**: Freeform scratchpad indexed by SQLite FTS5

## C. Zero-Token Deterministic Engines
- [x] **Context Compiler + Triggered Lorebook**: Stable cacheable prefix hash, priority tiers, token budgeting, Inspector with exclude toggles
- [x] **Story Regression Tests**: Life/absent, knowledge leak, skill unlock, silent rank regression, travel feasibility, inventory overdraft, MICE nesting, **physical trait drift**, custom rules
- [x] **Structural AI-Tell Detector**: Contrast templates, em-dash chains, floating dialogue, buzzwords, cadence symmetry, direct emotion-telling
- [x] **Whole-Novel Health Audit**: Combines regression, AI tells, style sheet, plugin linters, timeline DAG, thread debt, and recommendations

## D. AI-First Writer, Multi-Agent Harness & Director Review Loop
- [x] **Full Multi-Agent Pipeline (`Run Harness`)**: Subtext Primer → Primary Writer → Deterministic Checks → Auto-Repair Loop → Critic, with snapshots, semantic Git commit, and execution trace
- [x] **Roleplay Rehearsal**, **Subtext Primer**, **Hostile Beta-Reader**, **World Referee**
- [x] **Primary Writer** + SSE streaming endpoint (`/ai/draft-stream/{chapter_id}`)
- [x] **Review Studio (`Pin → Patch → Learn`)**: Inline fix pins, delta patch agent, Feedback Memory learning, DPO pair recording, locked spans
- [x] **Director Spark Menu** + dynamic plugin Spark actions (`★`)
- [x] **Multi-Pass Editorial Pipeline**: Dev Edit, Line Edit, Copyedit, Proofread
- [x] **Post-Approval Dynamic State Updater**: `Extract State` + one-click `Apply Extracted State` + regression re-run
- [x] **Per-Novel Internal Git VC**: Auto-init, semantic commits, diffs, What-If branches (create/switch/merge), non-destructive rollback, optional remote
- [x] **Exports**: Markdown, TXT, JSON bundle, HTML, EPUB 3, JSONL DPO voice dataset

## E. Provider-Agnostic AI & Cost Guardrails
- [x] OpenAI, Anthropic, Google Gemini, OpenRouter, Fireworks AI, Together AI, Ollama / LM Studio, **OpenCode Go**, custom OpenAI-compatible
- [x] Per-role model routing, cost preview, cache-savings tracking, spend caps, Economy Mode
- [x] Local masked key store (`~/.tolstoy/config.json`) + env overrides + legacy config auto-migration

## F. Plugin Ecosystem
- [x] Local-first JSON manifest plugins (`plugins/` & `~/.tolstoy/plugins/`)
- [x] Built-in plugins: `pacing-tightener`, `litrpg-stat-guard`
- [x] Enable/disable toggle, install/uninstall UI, live linter sandbox, Audit/Review Studio/Spark Menu integration

## Future Roadmap
- [ ] `@dnd-kit` drag-and-drop Storyboard cards
- [ ] TipTap / ProseMirror rich editor for inline visual locked spans
- [ ] Interactive zoomable Timeline canvas & World travel map graph
- [ ] Optional `sqlite-vec` semantic vector retrieval (500k–10M words)
- [ ] Side-by-side What-If branch prose diff view
