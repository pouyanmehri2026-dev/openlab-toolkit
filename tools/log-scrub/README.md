# Log Scrub

A small, dependency-free Python command-line utility to prepare a **separate copy** of a text log for review before sharing it with a bug report or support request.

It runs locally, makes no network requests, and does not change the source file. You choose which categories to redact. Replacements use fixed, non-reversible markers; the JSON report contains counts only.

## Quick start

Requirements: Python 3.11 or newer. No runtime packages are required. Open a terminal in this project folder:

```sh
python log_scrub.py examples/sample.log --output sample.redacted.log --redact all
```

This writes a new file, `sample.redacted.log`. It refuses to overwrite an existing destination, including the original log. Use a new filename next time.

Example redacted text (all example data is synthetic):

```text
2027-01-03 INFO contact [EMAIL] host=[IP]
2027-01-03 INFO server=[[IP]] port=443
2027-01-03 WARN token="[TOKEN]" status=denied
2027-01-03 WARN Authorization: [TOKEN]
```

The terminal prints a JSON summary on standard output:

```json
{"redactions": {"email": 1, "ip": 2, "token": 2}, "total": 5}
```

A privacy warning is written to standard error. The source remains untouched, including its original newline style.

To scrub only selected categories:

```sh
python log_scrub.py examples/sample.log -o network.redacted.log --redact email ip
```

To save the count report as well (choose a new report filename):

```sh
python log_scrub.py examples/sample.log -o sharing.redacted.log --redact all > counts.json
```

The shell's `>` creates or truncates its destination independently of Log Scrub; never point that redirection at the source log.

Optional installation from local source (requires a working Python package build environment):

```sh
python -m pip install .
log-scrub --help
```

## What is detected?

| Category | Detection | Replacement |
| --- | --- | --- |
| `email` | Common ASCII email addresses | `[EMAIL]` |
| `ip` | Common IPv4 and IPv6 text, validated using Python's IP parser | `[IP]` |
| `token` | Named secret assignments, bearer/basic authorization, JWT-shaped strings, selected provider-token prefixes | `[TOKEN]` |
| `all` | All three | As above |

Rules are heuristic; the order is token, email, then IP. Counts describe replacements made, not the number of unique people or secrets. Repeated matches are counted separately.

Exit status: **0** for a successfully written file, **2** for invalid usage, unsupported encoding, inaccessible files, existing destinations, or too-large input.

## Privacy and limitations

**Do not treat this tool as a privacy guarantee.** Review the entire redacted copy before sharing. It can miss secrets, names, phone numbers, addresses, identifiers in file paths, unusual email/IP forms, encoded or escaped data, multiline secret values, and unknown token formats. It may also replace harmless values that resemble secrets or addresses. It is intended for ordinary UTF-8 logs up to 32 MiB, not compressed logs, binaries, or structured JSON documents that must remain valid JSON. The resulting copy can still expose identifying context and filenames. Protect the original and redacted files appropriately.

The output is created exclusively, with owner-only permissions where supported by the OS. There is no in-place mode. Redaction markers intentionally do not preserve which occurrences refer to the same original value.

## Development

```sh
python -m unittest discover -s tests -v
```

The included GitHub Actions workflow defines tests for Ubuntu and Windows on Python 3.11–3.13. Local verification was performed on the provided Linux Python 3.12 environment; the remote CI matrix has not been run.

MIT licensed. See [LICENSE](LICENSE).
