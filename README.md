# Tolstoy

**Tolstoy** is an open-source, provider-agnostic, local-first, ultra-low-cost web application for writing serialized web novels (and later traditional novels and other formats).

- **AI is the primary writer; the human is the Director / Editor-in-Chief.**
- **Constrain the AI, free the human:** zero mandatory forms, human edits are always supreme canon.
- **Auto-configured by AI:** pitch your story in plain language, answer a few clarifying questions, and let Tolstoy build the Storyboard, Character DB, World, Power Systems, Plot, Timeline, Style Sheet, and Regression Tests automatically.
- **Dynamic active systems + zero-token deterministic checks:** triggered Lorebook context, Story Regression Tests with auto-repair, Structural AI-Tell Detector, and dual-axis causal Timeline math.
- **Per-novel internal Git version control:** every novel folder is its own Git repo with automatic semantic commits, visual diffs, What-If branches, and one-click rollback.
- **Provider-agnostic & cheap by design:** OpenAI, Anthropic, Gemini, OpenRouter, Fireworks, Together, Ollama / LM Studio, or any OpenAI-compatible endpoint.

See [plan.md](./plan.md) for the full architecture and phased implementation plan.

## Quick Start

```bash
./setup.sh    # Provisions Python backend (uv) & builds React frontend
./tolstoy     # Launches Tolstoy at http://localhost:8000
```

Run backend tests:
```bash
cd backend && .venv/bin/pytest
```

## License

Tolstoy is **dual-licensed**:
- Open source under **GNU AGPL-3.0** — see [LICENSE](./LICENSE).
- Separate **Commercial License** available for proprietary/closed-source use — see [COMMERCIAL.md](./COMMERCIAL.md).

Manuscripts and story data created *with* Tolstoy belong solely to you.
