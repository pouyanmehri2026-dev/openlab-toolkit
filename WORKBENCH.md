# OpenLab Workbench

A local browser interface for **11 actual OpenLab command-line tools**. The server and all adapters use Python's standard library; no dependency installation, cloud account, API key, or external traffic is required. Python **3.11+** is needed for TOML comparison. The timetable tool may need a local IANA timezone database for named timezones (explicit date-time offsets work without one).

## Start

In the root of the extracted toolkit:

```sh
python workbench.py
```

Open **http://127.0.0.1:8765** in your browser. To select a different local port:

```sh
python workbench.py --port 8890
```

Use the exact address printed by the server, not localhost or a network IP. Stop with Ctrl+C. Run the server on the computer where you want to process your inputs; it does not host a public website.

## Included operations

| Tool | Browser operation |
| --- | --- |
| CSV Sentry | Profile CSV, or validate with an optional JSON schema |
| JSONL Lint | Check JSON Lines, optionally with a JSON schema |
| Config Compare | Compare JSON/TOML paths without displaying values by default |
| Patchscope | Generate a Git diff review summary and warn at a line limit |
| Markdown Link Doctor | Inspect a temporary README.md and optional docs/guide.md tree |
| RTL Guard | Detect directional controls and selected mixed-script lookalikes |
| FarsiPDF Text | Normalize pasted Persian text and export a normalization report; **not PDF extraction** |
| Log Scrub | Produce a downloadable redacted copy with counts |
| ICS Timetable | Create downloadable .ics from CSV, optionally reject event overlaps |
| ChessStudy | Summarize PGN or generate next-recorded-move recall cards (not an engine) |
| Offline StudyCards | Import flashcard CSV into a downloadable new JSON deck (not a persistent review UI) |

Each form starts with a bundled example. Replace it with UTF-8 text or choose a text file. The examples for validation tools may intentionally contain issues. An exit code of 1 can mean findings/differences rather than a failure; timetable conflict-rejection exits 3. The actual stdout and stderr are shown with text-only rendering. Save a report or download generated files when available.

## Privacy and safety

- The HTTP server binds only to IPv4 loopback; validates exact Host and Origin plus a session-specific CSRF header for execution. No public host, permissive CORS, external assets, analytics, or uploads.
- A fixed allowlist constructs argument arrays for the bundled Python CLIs, without a shell or arbitrary command strings. Inputs and outputs are isolated in per-request temporary directories using predetermined filenames; no arbitrary local path or repository scan is exposed. Processes use isolated Python mode, a restricted environment, and stdin closed.
- The server caps each input field at 128 KiB, requests at 1 MiB, each process output stream at 192 KiB, downloadable artifacts at 256 KiB, and encoded responses at 2 MiB; it also limits concurrent execution and has a 12-second process-chain deadline. Temporary files are cleaned up after ordinary processing (not guaranteed after a crash).
- Reports can contain sensitive content, especially logs and flashcards. Redaction is heuristic; inspect copies before sharing. Inputs and generated output stay in page memory until you refresh/close it or choose to save. The browser and OS can retain memory, downloads, or history. This tool is not a hardened isolation sandbox; do not run it to process deliberately hostile inputs or expose it via port forwarding, proxies, or a shared network.
- The bundled CLIs remain usable independently and have their own documented limitations.

## Test

```sh
python -m unittest discover -s workbench_tests -v
```

These tests exercise all 11 adapters using real bundled CLI entry points and the HTTP access controls. No network service is required beyond local loopback for HTTP integration tests.
