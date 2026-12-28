# Privacy and contribution notice

**DRAFT. Not reviewed by a lawyer. Version 1.** Read with `TERMS.md`.

Written with India's Digital Personal Data Protection Act 2023 and the EU General Data Protection Regulation in mind. That is a goal, not a statement of compliance.

Tolstoy runs on your computer. Both programmes below are **off** until you turn them on, and the app works the same if you never do.

## Who decides how data is used (controller, or data fiduciary)

Name: ______ (GitHub: `Ruthvik-Anne`). Contact for requests and complaints: ______ .

## Always local

Your novels, API keys (`~/.tolstoy/config.json`) and settings stay on your computer. If you use a cloud AI provider, your prompts and story context go to that provider under its own terms. A git remote, if you add one and push, receives your novel.

To keep model text out of contributions, Tolstoy also keeps one-way fingerprints (hashes) of AI output in `~/.tolstoy/training/`. They are never sent.

## Usage events (optional)

- **Purpose:** find out what breaks and what gets used.
- **Legal basis:** your consent.
- **Collected:** app version, operating system name, Python minor version, days since you opted in, that a novel was created, provider connection tests (provider name, success), and AI calls (role, provider name, success, error category, duration, token counts). A random ID links events from one install.
- **Never collected:** story text, prompts, API keys, file paths, model names, error messages.
- **Where:** `~/.tolstoy/telemetry_log.jsonl`, which you can read and delete in the app. Events are sent only if a receiver is configured, and only to the address shown when you agreed. A receiver also sees your IP address.
- **Retention:** on your computer, the newest 2,000 events. On a receiver, no more than 12 months.
- **Off switch:** AI & Settings, or `DO_NOT_TRACK=1`, or `TOLSTOY_TELEMETRY=0`. Opting out discards the random ID.

## Writing contribution (optional)

- **Purpose:** to train and evaluate writing models. **Models trained on your writing may be sold.**
- **Legal basis:** your consent. You can refuse with no loss of features.
- **Collected:** paragraphs you write or rewrite by hand after including a novel; the date; a random contributor code; a credit name if you give one. Story text can contain personal data, including about other people. Do not include private facts about real people.
- **Left out:** text from before you included the novel, and AI text. A rewrite of an AI draft is kept, with the draft, only if the draft came from a local Ollama model whose licence allows it (currently the `gemma4` and `qwen3` families). Things that look like API keys, email addresses, phone numbers and file paths are removed. These filters are automatic and can miss things, so check the records before you send them.
- **Where:** a file on your computer until you export it and send it. No files are accepted until a private channel is published in this repository.
- **Who receives it:** the controller, and the computing services that run the training. Your stories as written are never sold or published.
- **Retention:** a file you send is deleted no later than 24 months after it arrives, or sooner if you ask.
- **Other countries:** training services may be outside your country. Sending a file from another country transfers your data to India and possibly elsewhere, where data protection law differs from yours.
- **A limit you should know:** text already used to train a model cannot be removed from its weights, and a model can sometimes repeat passages it learned from.

## Your rights

Depending on where you live, you can ask to access, correct, delete, restrict or get a copy of your data, object to its use, name someone to act for you, and withdraw consent at any time. In the app you can do most of this yourself: see, delete and export records, and stop. Withdrawal does not undo use made before it. Requests are answered within one month.

You can complain to a data protection authority, for example the Data Protection Board of India or the authority in your EU country or the UK, after or without contacting the controller, as your law allows.

## Adults only

Do not turn on either programme if you are under 18.
