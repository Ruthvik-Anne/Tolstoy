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

## Using a cloud model

Paste one API key in **AI & Settings** and save. If you have not changed the per-role routing, every
role moves to that provider:

**Cheap options (DeepSeek and other open models)**

| Provider | How you pay | Default model for all roles | Watch out for |
|---|---|---|---|
| OpenRouter | per use | `deepseek/deepseek-v4.1-flash` | `deepseek/deepseek-v4-pro-0813` costs more and may write better; test it on your own prose |
| NanoGPT | $12/month | `deepseek/deepseek-v4.1-flash-1214` | 60M input tokens a week; use beyond the plan can be billed to your balance |
| OpenCode Go | $10/month | `deepseek-v4.1-flash` | meant for coding agents and monitored for abuse; needs the Global region enabled |

Where a request is processed, and whether it is kept, depends on the gateway and the model host. Check
those policies before sending an unpublished manuscript.

**Frontier models (higher cost)**

| Provider | Writing, planning, repair, critique | Summaries and state |
|---|---|---|
| Anthropic | `claude-sonnet-5-6` | `claude-haiku-5-5` |
| OpenAI | `gpt-6.2-sol` | `gpt-6-luna` |
| Gemini | `gemini-3.8-flash` | `gemini-3.5-flash-lite` |

- A chat subscription is not an API key. ChatGPT Pro and Business can claim monthly API credit; ChatGPT Plus cannot.
- Gemini's free tier costs nothing, but Google may use what you send, including your manuscript, to improve its products.
- Spend caps default to $5 a day and $0.50 a chapter. Redrafting one chapter several times can reach the chapter cap.
- On Claude, a request the safety classifier refuses is retried on a fallback model, billed at that model's price.
- Keys set through environment variables do not move routing; choose the provider in Settings.

## Long-form drafting

- **Story memory:** earlier chapters are summarised (by the `state_updater` model) before a new draft, so the writer knows more than the last page. This adds up to 5 short calls the first time.
- **Scene by scene:** a chapter with no scene cards gets a scene plan first, saved to the card so you can edit it. Chapters of 1,200 words or more are then drafted one scene at a time, which means more model calls per chapter.
- **Safe rewrites:** auto-repair and revision keep your text if the reply is cut off, loses or adds much length, changes a locked passage or scores worse on the built-in checks. These checks do not judge literary quality.
- **Ollama memory:** Tolstoy asks for an 8k or 16k context window. Set `TOLSTOY_OLLAMA_MAX_CTX` to 8192 if your machine struggles, or higher if it has room.
