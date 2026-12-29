# RTL Guard

**Make invisible Unicode reviewable.**

RTL Guard is a small, offline, read-only Python scanner for code and text repositories. It reports bidirectional formatting controls and selected lookalike letters that may cause visual confusion during review. It does not treat right-to-left languages as suspicious: ordinary Persian, Arabic, and Hebrew text is welcome.

**Status:** 0.1.0 alpha · Python 3.9+ · no runtime dependencies · MIT

## Quick start

Download or clone this repository. From its root, without installing anything:

```sh
python -m rtl_guard --version
python -m rtl_guard path/to/repository
python -m rtl_guard --format json path/to/repository
python -m rtl_guard --bidi-only src
```

Optional: install from the checked-out source using a Python environment with setuptools and pip available:

```sh
python -m pip install .
rtl-guard src
```

The tool has no telemetry, accounts, API calls or external data downloads. Running from source requires only Python.

## Try it safely

Create a temporary sample with an escaped Unicode control, leaving your existing files untouched:

```sh
python -c "from pathlib import Path; Path('rtl-guard-demo.txt').open('x', encoding='utf-8').write('first\nexample' + chr(0x202E) + '\n' + 'p' + chr(0x0430) + 'ssword\n')"
python -m rtl_guard rtl-guard-demo.txt
```

Expected findings:

```text
"rtl-guard-demo.txt":2:8: RG001 U+202E RIGHT-TO-LEFT OVERRIDE
"rtl-guard-demo.txt":3:2: RG002 U+0430 CYRILLIC SMALL LETTER A resembles ASCII 'a'
```

These are review signals, not proof of malicious code. Paths and diagnostics are escaped; source snippets are never echoed. No files are modified.

## Rules

| ID | Detection | Why review it? |
| --- | --- | --- |
| RG001 | All 12 Unicode Bidi_Control characters | Text may display in an order different from its stored order. Some controls are also used legitimately for formatting. |
| RG002 | Selected Greek/Cyrillic letters resembling ASCII letters, within a word that also contains an ASCII letter | An identifier-like word may visually resemble another word. Legitimate mixed-script text is possible. |

The scanner reports one-based line and Unicode code-point column locations. CRLF, CR and LF are recognized as newlines. Locations are not visual glyph positions, byte offsets or grapheme indices.

Arabic/Persian joiners (ZWNJ/ZWJ), ordinary RTL letters, accents and non-ASCII text are not inherently problems; this tool does not report them merely for being non-ASCII.

## CLI options and CI

| Option | Effect |
| --- | --- |
| --format json | Structured findings, skips, errors and scanned count; paths escaped as JSON. |
| --bidi-only | Disable RG002 lookalike heuristic. |
| --max-bytes N | Scan each file up to N bytes (default 2 MiB). |
| --exclude-dir NAME | Add a directory basename exclusion; repeat to add more. |
| --fail-on-skipped | Treat any recorded skip as an incomplete scan (exit 2). |

Exit codes:

- 0: scanned eligible files without findings (skips may exist).
- 1: at least one finding, no scan errors.
- 2: invalid arguments, inaccessible paths, or any skip when running with --fail-on-skipped.

Use the CLI in CI wherever Python is installed. For a strict scan of a known source directory:

```sh
python -m rtl_guard --fail-on-skipped src
```

By default, recursive scans skip version-control metadata, virtual environments, node_modules and Python caches; explicitly supplied directory roots override basename exclusions. The tool skips file and directory symlink entries; avoid explicitly passing paths with symlinked ancestor directories. Binary-like files containing NUL, invalid UTF-8, files above the size limit and non-regular files are skipped and reported. There is no .gitignore parser; pass precise source directories when needed. UTF-8 BOM bytes, when present, are decoded as a leading character and included in code-point columns; BOM itself is not a finding.

## Limitations

This is a repository-review helper, **not a security audit or Unicode conformance implementation**.

- RG001 reports control presence regardless of legitimate use, context, nesting or balance. It does not interpret the bidi algorithm.
- RG002 is a deliberately small, manually curated, font-dependent lookalike table. It is not the Unicode TR39 confusables dataset and will miss many lookalikes, including entirely non-ASCII names. It does not parse languages or compare symbols across files.
- Comments, strings, prose and code are scanned alike; lexers, normalization and escaped literals are out of scope.
- Only valid UTF-8 regular files are supported; large and unsupported files are skipped.
- Directory and file mutation during scanning is not a supported security boundary. Do not rely on the scanner for hostile, concurrently changing filesystems.
- A clean result does not mean text is free of deceptive or dangerous Unicode. Always review findings in context.

References for further reading: [Unicode Standard Annex #9](https://unicode.org/reports/tr9/) and [Unicode Technical Standard #39](https://unicode.org/reports/tr39/). RTL Guard is not affiliated with Unicode.

## Development

```sh
python -m unittest discover -s tests -v
```

Changes to detection rules should include tests demonstrating both detections and false-positive avoidance. Please use escaped Unicode literals for test inputs, keeping the scanner's own source easy to review.

See [LICENSE](LICENSE).
