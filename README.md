# Tolstoy

**Tolstoy** is an open-source, local-first web app for writing serial fiction with AI. You direct, the AI drafts, and plain code checks each chapter against what has already happened in your story.

It is new and rough. Keep your own copy of anything you care about.

## What it does

- **AI drafts, you direct.** Your edits are the canon.
- **Continuity checks without tokens:** who is alive, skills used before they are learned, impossible travel, inventory and more.
- **Story bible:** characters, world, power systems, plot and timeline in plain `.json` and `.md` files.
- **History per novel:** each novel is its own git repository, with diffs, branches and rollback.
- **Your choice of model:** Ollama (local), OpenAI, Anthropic, Gemini, OpenRouter, Fireworks, Together, LM Studio or any OpenAI-compatible endpoint.
- **Export:** Markdown, TXT, HTML, EPUB, JSON.

## Requirements

- Linux or macOS. The scripts do not support native Windows. Docker may work there; it has not been tested.
- Python 3.12 or newer, [uv](https://docs.astral.sh/uv/), Node.js 18 or newer, git.
- A model. The default is local: install [Ollama](https://ollama.com), then `ollama pull llama3.1:8b`. Or add a cloud API key in **AI & Settings** and pick it for every role.

## Quick start

```bash
git clone https://github.com/Ruthvik-Anne/Tolstoy.git
cd Tolstoy
./setup.sh    # installs the backend and builds the frontend
./tolstoy     # http://localhost:8000
```

### Docker

```bash
docker compose up --build
```

This uses the Ollama running on your machine. On Linux, Ollama only listens on localhost by default, so use the bundled one instead:

```bash
TOLSTOY_OLLAMA_URL=http://ollama:11434 docker compose --profile ollama up --build -d
docker compose exec ollama ollama pull llama3.1:8b
```

## Security

There is **no login**. Tolstoy listens on localhost and refuses requests for other host names. To reach it over a LAN or Tailscale, set `TOLSTOY_ALLOWED_HOSTS` and put authentication in front of it. Anyone who can reach the app can read your novels and spend your API credit.

## Privacy

Usage events and writing contribution are both optional and off by default. See [PRIVACY.md](./PRIVACY.md) and the draft [TERMS.md](./TERMS.md).

## Development

```bash
(cd backend && .venv/bin/pytest)
(cd frontend && npm run dev)
```

See [plan.md](./plan.md) for the design.

## License

Dual-licensed: **GNU AGPL-3.0** ([LICENSE](./LICENSE)), or a separate [commercial license](./COMMERCIAL.md). Stories you write with Tolstoy are yours.
