# Anki Deck Builder

Anki Deck Builder is a local Streamlit app that turns Oxford Learner's
Dictionaries entries into English-English Anki notes and uploads them through
AnkiConnect. The flashcard workflow is useful on its own, but the project is
mainly a public proof of the Harness Methodology for AI-assisted development.

In this repo, the harness is treated as product code: rules, docs, commands,
checks, config, tests, and acceptance criteria all work together so a human and
AI agents can develop without improvising the process from scratch each time.

## Product Snapshot

- Loads and caches the Oxford 3000/5000 catalog.
- Parses Oxford entries into English definitions, examples, IPA, audio, and
  per-definition synonyms.
- Builds a required 5-20 note preview before upload.
- Uploads notes into `English::Oxford 5000::<subdeck>` through AnkiConnect v6.
- Deduplicates by `word + part_of_speech` inside `English::Oxford 5000`.
- Creates two cards per note: `Word -> Meaning` and `Meaning -> Word`.
- Orders new cards by CEFR block with deterministic shuffle inside each level.

[Oxford 3000/5000](https://www.oxfordlearnersdictionaries.com/us/wordlists/oxford3000-5000)
is Oxford's curated list of important English words for learners. Although the
name says 5000, this app currently parses 5,943 catalog entries as of May 11,
2026, because the catalog includes word and part-of-speech combinations.

![Build Deck screen with word selection, card content, and Anki target settings](docs/assets/build-deck.png)

<p align="center">
  <img src="docs/assets/anki-card-example.png" alt="Anki card showing the Oxford 5000 activity note with examples and definitions" width="560">
</p>

## Harness Methodology

Harness means the managed boundary around development: what the project is, what
it is not, which commands are allowed, which checks decide readiness, and how an
agent should behave when requirements, code, and tests disagree.

This project demonstrates that methodology in a small but complete product. The
Anki app exercises real integration work: an external site, local caching,
normalization, a browser UI, AnkiConnect, generated HTML, and manual QA. The
harness makes those moving parts stable enough for AI agents to change them
without silently drifting outside the product contract.

The harness gives concrete guarantees:

- Scope is explicit in the PRD, non-goals, acceptance scenario, and
  implementation contract.
- Commands are centralized in `just`, while Python and dependencies run through
  `uv`.
- Agent behavior is governed by `AGENTS.md`: read first, make small changes,
  avoid fallback implementations, and run `just check` after file edits.
- Invalid states fail fast instead of switching to hidden backup paths.
- Local data stays local: cache, audio, `.apkg`, secrets, and exports are kept
  out of Git by `.gitignore` and artifact checks.
- UI work requires manual browser QA through Chrome DevTools MCP, not just
  passing unit tests.

## Harness Map

- [AGENTS.md](AGENTS.md): agent workflow, language policy, scope rules, and
  required commands.
- [docs/prd.md](docs/prd.md): product goal and V1 behavior.
- [docs/system-design.md](docs/system-design.md): module boundaries and data
  flow.
- [docs/implementation-contract.md](docs/implementation-contract.md): cache,
  Oxford, Streamlit, and AnkiConnect contracts.
- [docs/acceptance-scenario.md](docs/acceptance-scenario.md): measurable smoke
  scenario.
- [docs/non-goals.md](docs/non-goals.md): explicit scope boundaries.
- [docs/definition-of-done.md](docs/definition-of-done.md): release quality bar.
- [.codex/config.toml](.codex/config.toml): Codex permissions and MCP settings.
- [.streamlit/config.toml](.streamlit/config.toml): local Streamlit guardrails
  with usage telemetry disabled.
- [scripts/](scripts): automated harness checks for docs, config, and local
  artifacts.

## Quality Gates

`just check` is the release gate. It verifies the lock file, `justfile`,
pre-commit config, linting, formatting, Markdown limits, harness contracts,
Codex config, Streamlit config, local artifact rules, type checks, and tests.

`just harness-check` focuses on the development harness itself: document
markers, Codex permissions, local Streamlit behavior, and Git artifact safety.
It does not replace human review; it catches the durable invariants that should
not regress between agent sessions.

Release work follows this loop:

1. Read `AGENTS.md`, PRD, system design, implementation contract, acceptance
   scenario, non-goals, and the touched source files.
2. Make the smallest change that satisfies the current contract.
3. Update docs in the same change when behavior or scope changes.
4. Run `just check`.
5. For UI changes, run the app and complete the Chrome DevTools MCP QA checklist
   from the Definition of Done.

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

```bash
just fmt
just check
```
