# Anki Deck Builder

Anki Deck Builder is a local Streamlit app that turns Oxford Learner's
Dictionaries entries into English-English Anki notes and uploads them through
AnkiConnect. It is also a teaching project for the Harness Methodology: the
product is useful, but the main lesson is how clear docs, commands, checks,
agent rules, and QA keep AI-assisted development predictable.

[Anki](https://apps.ankiweb.net/) is a flashcard app for spaced repetition. It
is excellent for vocabulary because it schedules reviews, stores audio, syncs
across devices, and can handle large study decks without manual planning.

[Oxford 3000/5000](https://www.oxfordlearnersdictionaries.com/us/wordlists/oxford3000-5000)
is Oxford's curated list of important English words for learners, grouped by
CEFR level and linked to Oxford dictionary entries. Although the name says 5000,
this app currently parses 5,943 catalog entries as of May 11, 2026, because the
catalog includes word and part-of-speech combinations.

![Build Deck screen with word selection, card content, and Anki target settings](docs/assets/build-deck.png)

## What It Does

- Loads and caches the Oxford 3000/5000 catalog.
- Lets you choose CEFR levels, a 1-based range, definitions, examples, shuffle
  seed, American or British IPA/audio, and synonyms when available.
- Shows a required preview before upload.
- Uploads notes into `English::Oxford 5000::<subdeck>` through AnkiConnect v6.
- Deduplicates by `word + part_of_speech` inside `English::Oxford 5000`.
- Creates two cards per note: `Word -> Meaning` and `Meaning -> Word`.
- Orders new cards by CEFR block: A1, A2, B1, B2, then C1, with deterministic
  shuffle inside each level.

## Harness Methodology

In this project, the harness is part of the product. It is the managed system of
rules, constraints, commands, checks, and documentation around the code. The
goal is simple: make human and AI-agent work reproducible instead of improvised.

The harness keeps scope explicit, ties behavior to acceptance criteria, gives
agents stable instructions, centralizes commands in `just`, runs Python through
`uv`, fails fast on invalid states, and requires both automated checks and
manual QA through Chrome DevTools MCP for UI changes.

Key harness files:

- [AGENTS.md](AGENTS.md): agent rules, workflow, language policy, and required
  commands.
- [docs/prd.md](docs/prd.md): product goal and V1 behavior.
- [docs/system-design.md](docs/system-design.md): module boundaries and data
  flow.
- [docs/implementation-contract.md](docs/implementation-contract.md): cache,
  Oxford, Streamlit, and AnkiConnect contracts.
- [docs/acceptance-scenario.md](docs/acceptance-scenario.md): measurable smoke
  scenario.
- [docs/non-goals.md](docs/non-goals.md): scope boundaries.
- [docs/definition-of-done.md](docs/definition-of-done.md): quality bar before
  work is considered complete.

The public README and the Streamlit interface are written in American English.
Project planning and harness docs are kept in Russian for local development.

## Run Locally

Install `uv`, `just`, and Anki with the AnkiConnect add-on enabled.

```bash
just setup
just verify
just app
```

Open the app and follow the two-step flow:

1. `Oxford 5000 Catalog`: load or refresh the word list.
2. `Build Deck`: choose notes, preview them, and upload to Anki.

## Quality Commands

Use project commands instead of ad hoc commands:

```bash
just fmt
just test-one tests/test_anki_connect.py
just check
```

`just check` runs the full harness: lock-file checks, `justfile` formatting,
Codex config checks, linting, formatting, Markdown limits, harness checks, type
checks, and tests.
