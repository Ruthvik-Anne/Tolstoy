# Product

<!-- impeccable:product-schema 1 -->

## Platform

web

## Users

Serialized web-novel authors acting as **Director / Editor-in-Chief**, directing AI as the primary writer to draft, verify, review, and ship long-running multi-arc stories without juggling passive spreadsheets or fighting AI continuity drift.

## Product Purpose

Tolstoy turns a rough story pitch into a living, active writing studio where AI drafts scenes against strictly compiled canon, zero-token deterministic engines catch continuity and AI-tell errors before the human reads, and every human edit becomes supreme canon.

Success means an author can take a serialized web novel from idea to hundreds or thousands of chapters with tight continuity, consistent voice, safe experimentation, and ultra-low inference cost.

## Positioning

Local-first plain files (`.md` + `.json`) with an internal per-novel Git repository, zero-token deterministic engines (Triggered Lorebook context compiler, Story Regression Tests, AI-Tell Detector, dual-axis causal Timeline math), and provider-agnostic ultra-low-cost AI routing (local Ollama, OpenCode Go, OpenRouter, OpenAI, Anthropic, Gemini, Fireworks, Together, custom OpenAI-compatible).

Optional cloud-synced studio capabilities are planned **later**, without compromising local plain-file ownership.

## Operating Context

- Single-port local web app served by FastAPI (`uvicorn`) with a React/TypeScript SPA, accessed via browser (`localhost`, LAN, or direct Tailscale IP).
- Portable per-novel folders containing prose, storyboard, characters, progress deltas, power systems, world, plot, timeline, regression tests, style sheet, release ops, notes, and internal `.git` history.
- Local SQLite (WAL + FTS5) search index and temporal edge table, strictly rebuildable from plain files.
- Local-first JSON manifest Plugin Ecosystem (`plugins/` and `~/.tolstoy/plugins/`) extending linters, banned phrases, and Director Spark actions safely without arbitrary code execution.

## Capabilities and Constraints

- **Never leak API keys into novel folders:** secrets live exclusively in `~/.tolstoy/config.json` (or env vars), masked in API responses, and never committed inside a novel repo.
- **Plain-file user ownership:** manuscripts and story data belong solely to the author and remain readable/diffable without Tolstoy.
- **No hardcoded story formula:** craft heuristics must adapt to weak-to-strong, OP protagonists, flat/steadfast arcs, corruption/negative arcs, villain/anti-hero leads, ensemble casts, cozy slice-of-life, time loops, and custom shapes.
- **Dual licensing clarity:** open source under **GNU AGPL-3.0** (`LICENSE`) with a separate **Commercial License** (`COMMERCIAL.md`).
- **Deterministic-first & cost-conscious:** solve everything possible in plain code at `$0`, keep prompt prefixes cacheable, track spend caps and Economy Mode.
- **Human edits are supreme canon:** no mandatory forms, no nagging switches; `Pin → Patch → Learn` records director preferences into Feedback Memory and optional DPO voice datasets.

## Brand Commitments

- Name: **Tolstoy** ("Director's Web Novel Studio").
- License files: `LICENSE` (GNU AGPL-3.0), `COMMERCIAL.md`.
- Core philosophy: *AI is the primary writer; the human is the Director / Editor-in-Chief. Constrain the AI, free the human.*

## Evidence on Hand

- Full working implementation in `/code/Tolstoy` (`backend/`, `frontend/`, `plugins/`).
- Starter sample novel: `sample-novel/` (*The Inkward Chronicle*, 3 chapters with full story systems, style sheet, timeline, and world graph).
- Feature checklist: `features.md` and architecture plan: `plan.md`.
- Automated verification: 19 pytest tests (unit, API, security/gap, 50-chapter stress), `mypy`, `tsc`, Vite build, and Playwright E2E screenshots.

## Product Principles

1. **Constrain the AI, free the human:** zero-friction workflows, clear Director flow (`Story Bible → Plan Chapters → Write & Review → Check & Export → History`), and no mandatory forms.
2. **Deterministic before generative:** run free local math, graph, continuity, and AI-tell checks before spending tokens.
3. **Own your words:** portable plain files + internal Git history + safe What-If branches + zero vendor lock-in.
4. **Provider-agnostic & cheap by design:** route each role to the right model from free local Ollama to OpenCode Go or frontier cloud APIs, with transparent cost previews and caps.
5. **Active systems, not passive trackers:** every story module actively compiles into prompts, simulates state, checks continuity, or informs editing.
