# Tolstoy — Implementation Plan (`plan.md`)

**Tolstoy** is an **open-source, provider-agnostic, local-first, ultra-low-cost web application** for writing serialized web novels (and later traditional novels & other formats).

**Core Philosophy:**
- **AI is the primary writer; the human is the Director / Editor-in-Chief.**
- **Constrain the AI, free the human:** zero mandatory forms, zero nagging switches; human edits and directions are always supreme canon.
- **No hardcoded story formula:** supports weak-to-strong, OP/strong-from-chapter-1, flat/steadfast arcs, negative/corruption arcs, villain/anti-hero MCs, ensemble casts, cozy slice-of-life, time loops, or anything experimental.
- **Auto-configured by AI:** user shares a rough idea in plain language → AI asks a few sharp clarifying questions → AI automatically builds and updates all story systems.
- **Dynamic active systems, not passive trackers:** every module actively constrains, simulates, suggests, or tests writing.
- **Deterministic-first & ultra-low-cost:** everything solvable in plain code costs **\$0**; internal helpers use cheap/flash or free local Ollama models; delta patching & cacheable prefixes keep even a 5,000-chapter novel affordable (~\$0 local, ~\$22–\$30 ultra-budget cloud, ~\$170–\$185 hybrid).

---

## 1. Environment & Production-Grade Stack

**Principle:** *Never simplify the stack—simplify the setup.* Tolstoy uses a rock-solid, strictly typed architecture with a **one-command setup** for both developers and non-technical writers.

### Backend (`backend/`)
- **Python 3.12+ · FastAPI · Pydantic v2 · httpx (async)** — strict typed schemas across all Story Systems, validated LLM structured outputs, SSE streaming for live drafting/auto-repair progress, and clean async provider routing.
- **Dependency Management:** `uv` (fast, reproducible `pyproject.toml` + lockfile).
### Storage & Database Architecture (Right Tool per Job, Zero Extra Daemons)

| Data Job | Default (Local-First) | Why | Optional Self-Hosted / Scale Swap |
| :--- | :--- | :--- | :--- |
| **Canonical Prose & Story Source** | **Plain files** (`.md` + `.json`, atomic write + fsync + rolling backups) | True user ownership, Git-diffable, readable without Tolstoy, immune to DB lock-in | S3 / object sync *(optional later)* |
| **Structured Queries, Search & Ledger** | **SQLite (WAL + FTS5)** *(strictly rebuildable from files)* | Zero daemon, single file, handles 5,000+ chapters / 100k+ events in milliseconds + fast full-text search | **PostgreSQL** *(for multi-user / hosted teams)* |
| **Story Graphs** *(knowledge, factions, travel map, causal timeline DAG)* | **SQLite temporal edge table + recursive CTEs** | Clean temporal queries (`valid_from_ch` → `valid_to_ch`) & shortest-path/cycle math without running Neo4j | Same in **PostgreSQL** |
| **Semantic / Vector Retrieval** *(500k–10M words)* | **`sqlite-vec`** *(embedded, zero extra setup)* | Lives inside the same SQLite index; hybrid FTS5 + vector search | **LanceDB** *(embedded scale)* or **Qdrant / pgvector** |
| **Secrets & API Keys** | **Local OS keyring / `~/.tolstoy/config`** *(never inside novel folder)* | Safe to share or Git-commit novel folders without leaking keys | Environment variables (`.env`) |

- **No forced Neo4j/MongoDB/Qdrant daemons** for default installs—all backends sit behind clean repository interfaces (`IndexStore`, `VectorStore`, `FileStore`) so power users can swap in Postgres/pgvector or Qdrant later without rewriting story logic.
- **Quality Gates:** `pytest` + `ruff` + `mypy`.

### Frontend (`frontend/`)
- **React · TypeScript (strict) · Vite · Tailwind CSS · TanStack Query · Zustand** — fast SPA with rich state caching, zero-lag local navigation, and **production static build served directly by FastAPI** (one local port, zero CORS headaches).
- **Core UI Primitives:** `@dnd-kit` for Storyboard drag-and-drop, ProseMirror/TipTap (or structured span editor) for Review Studio inline fix pins & locked paragraphs, side-by-side/inline diff viewer, and interactive zoomable Timeline canvas.
- **Quality Gates:** `tsc --noEmit` + `vitest` + `eslint`.

### Simplified Setup (One Command for Everyone)
- **Developers / Self-hosters:** `./setup.sh && ./tolstoy` (auto-provisions Python via `uv`, frontend via `bun`/`npm`, builds UI, starts server) **or** `docker compose up`.
- **Non-technical writers (roadmap):** Tauri desktop wrapper shipping the exact same stack with zero terminal steps.
- **Observed local machine:** `python3`, `git`, `~/.bun`, `~/.ollama`, `~/.cargo`, `go`, `~/.npm`.

---

## 2. Repository Layout

```text
tolstoy/
├── LICENSE                     # Official GNU AGPL-3.0
├── COMMERCIAL.md               # Dual-license note for proprietary / commercial use
├── plan.md                     # This implementation plan
├── backend/
│   ├── app/
│   │   ├── main.py             # Server entrypoint & static UI serving
│   │   ├── config.py           # Local app settings, encrypted/local key store
│   │   ├── storage/
│   │   │   ├── fs_store.py     # Atomic read/write for portable novel folders
│   │   │   ├── git_repo.py     # Internal per-novel Git repo (auto-commit, diff, branches, rollback, optional remote)
│   │   │   ├── snapshots.py    # Immutable chapter snapshots & diff/restore
│   │   │   ├── index_db.py     # Rebuildable SQLite cache/search index
│   │   │   └── export.py       # Markdown, TXT, JSON, HTML, EPUB & JSONL dataset export
│   │   ├── models/             # Schemas for novel, storyboard, characters, progress, world, systems, plot, timeline, tests, style, reviews, release
│   │   ├── engines/            # ZERO-TOKEN deterministic engines
│   │   │   ├── context_compiler.py   # Triggered Lorebook + tiered budget + cacheable prefix
│   │   │   ├── timeline_engine.py    # Dual-axis, custom calendars, causal DAG, travel & recovery math
│   │   │   ├── progress_sim.py       # Effective character state at any Chapter N / timeline point
│   │   │   ├── regression_tests.py   # Deterministic canon, unlock, life, inventory, knowledge & MICE checks
│   │   │   ├── ai_tell_linter.py     # Structural AI tells ("It wasn't X, it was Y", em-dashes, floating dialogue, buzzwords, cadence symmetry)
│   │   │   ├── style_sheet_lint.py   # Living Style Sheet enforcement (spellings, capitalization, italics, punctuation)
│   │   │   └── plot_health.py        # Thread-debt scoring, pacing rhythm & whole-novel audit
│   │   ├── ai/
│   │   │   ├── router.py             # Provider-agnostic adapter + per-role model routing + fallback
│   │   │   ├── providers/            # OpenAI, Anthropic, Gemini, OpenRouter, Fireworks/Together, Ollama/OpenAI-compatible
│   │   │   ├── cost.py               # Pre-run token/cost estimator, cache savings tracker, spend caps
│   │   │   └── agents/
│   │   │       ├── setup_wizard.py   # Conversational auto-setup (idea → Qs → populated story systems)
│   │   │       ├── rehearsal.py      # In-character roleplay rehearsal (isolated knowledge per actor)
│   │   │       ├── subtext_primer.py # 3-line Method-Acting primer (wants / hiding / physical leak)
│   │   │       ├── writer.py         # Scene-by-scene primary drafter (Scene/Sequel, Psychic Distance, hooks, anti-slop)
│   │   │       ├── patch_agent.py    # Delta patcher for inline human fix pins (Pin → Patch → Learn)
│   │   │       ├── critics.py        # Hostile Beta-Reader, World/Power Referee, semantic regression assertions
│   │   │       ├── editorial.py      # Dev Edit / Line Edit / Copyedit / Proofread passes
│   │   │       └── state_updater.py  # Post-approval dynamic state extractor (updates all systems + re-runs tests)
│   │   └── api/                # REST + streaming SSE endpoints
│   └── tests/                  # Unit tests for deterministic engines & storage
├── frontend/
│   └── src/
│       ├── app/                # Shell, project switcher, settings, 30s guided setup wizard
│       ├── components/
│       │   ├── Storyboard/     # Divisions (Volume/Arc/Chapter/Scene), status board, tension & badges
│       │   ├── ReviewStudio/   # Reading desk, inline fix pins, delta diffs, Spark Menu, locked spans, What-If branches
│       │   ├── ContextPanel/   # Transparent compiled Context Packet inspector + cost preview
│       │   ├── Modules/        # Character DB, Progress Trackers, Power Systems, World, Plot, Timeline, Tests, Style Sheet, Release Ops, Notes
│       │   └── Audit/          # Whole-novel health audit & AI-Tell report
│       └── lib/                # API client, diff viewer, types
└── sample-novel/               # Optional starter story for 30-second first run
```

---

## 3. Portable Per-Novel Folder Layout

```text
<novel-folder>/
├── novel.json          # Metadata, template, release cadence, narrative shape
├── storyboard/         # Volumes, arcs, chapters, scenes, board layout & statuses
├── chapters/           # Markdown prose + frontmatter + immutable snapshots/
├── branches/           # Safe What-If alternate scene/chapter branches
├── reviews/            # Inline fix pins, adaptation diffs, DPO training pairs, beta feedback
├── characters/         # Ghost/Wound/Lie/Truth/Want/Need, voice, subtext, knowledge, relationships
├── progress/           # State deltas & computed effective-state snapshots
├── world/              # Location graph (distances/travel speeds), factions, layered rules, items
├── systems/            # Optional executable power systems, ranks, skills, costs, cooldowns
├── plot/               # MICE arcs, Promise–Progress–Payoff, Try/Fail cycles, open threads
├── timeline/           # Dual-axis events, custom calendars, causal edges, travel/recovery rules
├── tests/              # Regression test suite (auto-generated + custom) & run logs
├── style/              # Living Style Sheet, voice anchors, banned clichés & learned Feedback Memory
├── release/            # Backlog buffer, schedule & Safe Retcon Window
└── notes/              # Freeform scratchpad (opt-in pinning only)
```

---

## 4. Core Feature Checklist Mapped to Implementation

### A. Conversational Auto-Setup & Zero-Friction Onboarding
- [ ] **30-second first-run wizard:** Create/open novel folder, auto-detect local Ollama, live *Test Connection* button for any API key, optional sample story.
- [ ] **Conversational Story Architect:** Plain-language pitch → AI asks 3–5 sharp clarifying questions (detects premise, tone, stakes, narrative shape including OP/flat/villain/slice-of-life/ensemble, whether power system is needed) → auto-generates initial Storyboard, Characters, World, Plot, Timeline, Style Sheet, and starter Regression Tests.
- [ ] **No hardcoded formula:** Craft heuristics adapt to the detected story shape instead of forcing weak-to-strong or Hero's Journey.

### B. Dynamic Story Systems (Active Engines)
- [ ] **Storyboard:** `Volume → Arc → Chapter → Scene` hierarchy; status columns (`Brief → Drafting → Auto-Check → In Review → Fixing → Approved → Backlog → Published`); live Regression Badge, Scene/Sequel rhythm, tension curve, cliffhanger tag.
- [ ] **Character DB:** Static traits + physical continuity (scars, eyes, clothes) + **Ghost/Wound/Lie/Truth/Want/Need** + voice quirks & subtext rules + **knowledge propagation** (*who knows what, when, truth vs. rumor/lie*) + **relationship trajectories**.
- [ ] **Progress Trackers:** Event-sourced deltas → computes **effective state at any Timeline point / Chapter N** (rank, skills, injuries + recovery timers, fatigue, resources, arc momentum).
- [ ] **Power Systems:** Executable prerequisites, costs, cooldowns, counters, scaling curves, and hard limits (automatically created only when the story uses one).
- [ ] **World:** Connected **location graph** (distances, travel speeds, climates, borders), evolving **faction agendas**, sensory texture packs, **layered rules** (hard invariants vs. soft norms vs. secrets).
- [ ] **Plot:** **MICE Quotient** nesting checks, **Promise–Progress–Payoff** status, **Try/Fail cycles**, tension curve, and **thread-debt heatmap** proposing dormant threads for upcoming briefs.
- [ ] **Timeline (Advanced, Progressive Disclosure):** Starts clean & simple; unlocks **multi-track swimlanes** (POV/faction/location/subplot), **dual axis** (custom in-story calendars/eras/countdowns vs. release order for flashbacks/time loops), **causal dependency edges** (`causes`, `requires`, `blocks`, `deadline`), **travel-time & injury recovery math**, and *Era → Year → Arc → Day → Hour* zoom.
- [ ] **Living Style Sheet & Feedback Memory:** Dictionary preference, invented-term spellings, capitalization, italics, punctuation rules, voice anchors, and **learned preferences from past human fix pins**.
- [ ] **Release & Backlog Ops:** Buffer tracking, release cadence, **Safe Retcon Window** (unpublished backlog editable for foreshadowing fixes), and beta/reader feedback triage.
- [ ] **Notes & Research:** Freeform scratchpad (opt-in pinning only).

### C. Zero-Token Deterministic Engines (Run Free, Before & After AI)
- [ ] **Context Compiler + Triggered Lorebook:**
  - SillyTavern-style keyword/alias/cascading triggers inject *only* relevant canon.
  - **Stable cacheable prefix** (immutable style sheet, voice anchors, core world rules) sits at the front of prompts for 50–90% prompt-cache savings.
  - Priority tiers (`Must-Have` / `Relevant` / `Optional`) packed cleanly within a token budget.
  - Transparent **Context Inspector** UI (pin/exclude/edit any item before generating).
- [ ] **Story Regression Tests:**
  - Skill/ability used before unlock
  - Silent rank/tier regression without injury/sealing event
  - Dead/unconscious/absent character acting or speaking
  - Impossible travel between locations given timeline gap
  - Resource/inventory overdraft
  - Knowledge leak (character references secret learned in a later chapter)
  - Physical trait drift (eye color, scar, clothing)
  - MICE nesting order violation
  - Human edits/overrides automatically win and update baseline constraints.
- [ ] **Structural AI-Tell Detector:**
  - `"It wasn't X, it was Y"` contrast-template density
  - Excessive em-dash chains
  - Unattributed floating dialogue chains
  - Buzzword list (*delve, testament, tapestry, beacon, shadows danced, heart skipped a beat*)
  - Symmetrical "textbook" paragraph/sentence cadence check
  - Direct emotion-telling warnings
- [ ] **Whole-Novel Health Audit:** Scans entire manuscript for unfired Chekhov's guns, pacing plateaus, crutch words, character drift, and timeline anomalies.

### D. AI-First Writer, Internal Multi-Agent Harness & Director's Review Loop
- [ ] **Internal Multi-Agent Rehearsal (cost-smart, selective):**
  - *In-Character Roleplay Rehearsal* on pivotal/dialogue-heavy scenes (isolated knowledge per character → real friction, evasions, subtext).
  - *Method-Acting Subtext Primer* (3-line card: wants / hiding / physical leak).
  - *World & Power Referee* (rules-lawyer check + rule-consistent tactical ideas).
  - *Hostile Beta-Reader Persona* (flags boring spots, fake-out hooks, convenient wins, AI tells).
- [ ] **Primary Writer:** Scene-by-scene drafting guided by Scene/Sequel mode, Psychic Distance (1–5), first-300-word hook, Reaction Anchor, classified cliffhangers, Voice Grit & asymmetric cadence.
- [ ] **Auto-Repair Loop:** If Regression Tests or AI-Tell checks fail, feed failure traces back to the AI to repair *before* showing the draft to the human.
- [ ] **Review Studio (`Pin → Patch → Learn`):**
  - Highlight any text → drop an inline fix pin (no chat-arguing!).
  - **Delta Patch Agent** sends only surrounding paragraph window + pin, preserves locked/approved spans, returns clean before/after diff.
  - Recurring preferences silently update **Feedback Memory / Living Style Sheet**.
- [ ] **Director Spark Menu:** One-click *Sensory Texture*, *Sharpen Subtext*, *Escalate Tension*, *3 Alternate Twists*, *Punch Up Cliffhanger*.
- [ ] **Multi-Pass Editorial Pipeline:** Distinct *Developmental Edit*, *Line Edit*, *Copyedit* (against Style Sheet), and *Proofread* passes.
- [ ] **Internal Per-Novel Git Version Control (Zero Terminal Required):**
  - Every novel folder is its own **isolated Git repository** (auto-initialized on creation with a safe `.gitignore` excluding API keys, caches, and temp files).
  - **Automatic semantic commits** on chapter approval, Story System state updates, human edits, and *before* AI bulk edits / auto-repair loops.
  - **Git-backed What-If Branches:** Create, switch, compare side-by-side, and merge/promote alternate scene or arc timelines safely.
  - **Visual History & One-Click Rollback:** Browse chapter/canon diffs and restore any previous version inside the UI—plus optional remote backup (GitHub/GitLab/custom Git URL).
- [ ] **Safe What-If Branches:** Fork any scene/chapter into 2–3 alternate paths (backed by per-novel Git branches) without touching master canon/timeline; compare side-by-side and promote winner in one click.
- [ ] **Post-Approval Dynamic State Updater:** Extracts proposed deltas across all modules (Characters, Progress, World, Systems, Plot, Timeline, Style Sheet), runs Regression Tests on the proposed state, and updates canon cleanly.
- [ ] **Voice Dataset Export (JSONL):** Export `(before-fix draft, fix pin, approved after-fix draft)` pairs for optional personal **LoRA / DPO fine-tuning** (hostable per-token on Fireworks/Together/OpenAI or free locally in Ollama).

### E. Provider-Agnostic AI & Cost Guardrails (Day 1)
- [ ] **Providers:** OpenAI, Anthropic, Google Gemini, OpenRouter, Fireworks AI, Together AI, Ollama / LM Studio, and any custom OpenAI-compatible endpoint.
- [ ] **Per-Role Model Routing:** Assign different models for *Primary Writer*, *Patch Agent*, *Rehearsal / Critics / State Extractor*, and *Planner*.
- [ ] **Cost Visibility & Guardrails:** Live **estimated token/cost preview before every Generate**, per-chapter & daily spend caps, cache-hit tracking, and one-click **Economy Mode**.
- [ ] **Zero-Env Setup:** API keys stored locally in Settings (never inside novel folders); `.env` supported for self-hosters.

---

## 5. Phased Build Milestones

| Phase | Goal | Concrete Deliverables | Verification |
| :--- | :--- | :--- | :--- |
| **Phase 1: Core Workspace & Storage** | Runnable Tolstoy web app | Atomic portable folder store, rebuildable SQLite index, snapshots, project switcher, **Storyboard** (divisions + status board), **Review Studio** shell, navigation for all dynamic modules, **Provider-Agnostic AI Router + Settings UI** (Ollama auto-detect + Test button) | Create/open novel on disk; add Volume/Arc/Chapter/Scene; move cards; edit & snapshot prose; test live provider connection |
| **Phase 2: Dynamic Systems & Zero-Token Engines** | Solve continuity & cost | Full schemas/UIs for **Character DB, Progress Trackers, Power Systems, World, Plot, Timeline, Living Style Sheet, Release Ops, Notes**; **Context Compiler + Triggered Lorebook + Inspector**; **Regression Tests**; **AI-Tell Linter**; **Whole-Novel Audit** | Unit tests covering travel math, unlock/rank/life/knowledge/MICE checks, AI-Tell detection, and cacheable prefix packing |
| **Phase 3: AI-First Writing & Review Loop** | Core director experience | **Conversational Auto-Setup Wizard**; **Roleplay Rehearsal + Subtext Primer + Hostile Beta-Reader + Referee**; **Primary Writer** with **Auto-Repair Loop**; **Pin → Patch → Learn** with inline diffs; **Spark Menu**; **Dev/Line/Copyedit/Proofread** passes; **What-If Branches** | End-to-end flow: pitch → auto-setup → brief → draft → auto-repair → inline fix pin → delta patch diff → approve |
| **Phase 4: State Loop, Export & OSS Release** | Ship-ready open source | **Dynamic State Updater** (updates all modules + re-runs tests); **Markdown/TXT/JSON/HTML/EPUB** export; **JSONL DPO/SFT Voice Dataset export**; sample starter novel; `docker-compose.yml`, README & contributor guide | Clean fresh install test; export round-trip; full 50-chapter synthetic regression stress test |

---

## 6. Verification Strategy
- **Deterministic engines:** Automated unit tests for Context Compiler budgeting, Lorebook triggering, Timeline travel/recovery math, Progress state replay at Chapter N, Regression Test assertions, MICE nesting, and AI-Tell detection.
- **Storage safety:** Test atomic write crash recovery, snapshot restore, and deleting/rebuilding the SQLite index from raw novel folders.
- **Cost & provider layer:** Test mock providers + live Ollama (if running), verify cacheable prefix ordering stays stable across scenes, verify spend cap blocks accidental runaway calls.
- **UX smoke check:** Complete pitch-to-approved-chapter flow in the browser with zero console errors.
