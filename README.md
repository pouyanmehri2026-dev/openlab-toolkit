# OpenLab Toolkit

> Local-first, open-source utilities for everyday development, data quality, privacy and learning.

**11 independently usable tools · MIT-licensed · 218 local automated tests passed (189 individual tools + 29 Workbench)**

## Tools

| Tool | Purpose |
|---|---|
| [farsi-pdf-toolkit](tools/farsi-pdf-toolkit) | Persian PDF extraction, Unicode normalization and text quality diagnostics |
| [rtl-guard](tools/rtl-guard) | Bidirectional Unicode and mixed-script text scanner |
| [chess-study](tools/chess-study) | PGN study, search and opening-prefix statistics |
| [markdown-link-doctor](tools/markdown-link-doctor) | Offline Markdown link and anchor checker |
| [patchscope](tools/patchscope) | Unified diff inspection and change summaries |
| [ics-timetable](tools/ics-timetable) | CSV timetable to calendar with conflict detection |
| [offline-studycards](tools/offline-studycards) | Offline spaced-repetition flashcards |
| [log-scrub](tools/log-scrub) | Local sensitive-pattern redaction |
| [config-compare](tools/config-compare) | JSON and TOML comparison with values hidden by default |
| [csv-sentry](tools/csv-sentry) | Streaming CSV profiling and schema validation |
| [jsonl-lint](tools/jsonl-lint) | JSON Lines validation and explicit repair |

## Browser Workbench

Run `python workbench.py` (Python 3.11+) and open http://127.0.0.1:8765. The local-only interface integrates all eleven utilities with sample inputs, real CLI execution, and downloads. Read [Workbench documentation](WORKBENCH.md) for precise capabilities and limits.

## Getting started

Each tool has its own README, examples and tests. Follow its installation and CLI instructions. Most use Python 3.11+ and the standard library; FarsiPDF requires pypdf and optionally Poppler.

## Project status

Development was AI-assisted; these are new releases, not claims of existing adoption or production certification. Tests were run locally on Linux; hosted CI and Windows are not yet verified. Privacy scanners are helpful heuristics, not security guarantees.

## Contributing

Report reproducible issues with synthetic examples rather than private records. Please include the tool, version, operating system and expected versus actual output.

The individual tools include MIT licenses.
