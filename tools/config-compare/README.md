# Config Compare

A local Python command-line tool that compares two JSON or TOML configuration files by their content, without printing values by default. It ignores object key order and reports additions, removals, and modifications at precise, deterministic paths. Useful for comparing environment settings or investigating changes before deployment.

No runtime dependencies, network requests, or edits to either input file.

## Quick start

Requirements: Python 3.11 or newer. In this project's directory:

```sh
python config_compare.py examples/before.json examples/after.toml
```

The synthetic examples produce:

```text
CHANGED "/debug"
ADDED   "/features/2"
CHANGED "/integrations/api_key"
CHANGED "/server/port"
4 change(s)
```

For machine-readable output:

```sh
python config_compare.py examples/before.json examples/after.toml --format json
```

For review with values, enable them explicitly:

```sh
python config_compare.py examples/before.json examples/after.toml --show-values
```

Likely-secret fields are still masked with `[REDACTED]`, and the CLI warns that output may contain secrets. Only use `--show-values --no-redact` in a trusted, private environment that can safely display input secrets.

Optional installation from local source (requires a working Python package build environment):

```sh
python -m pip install .
config-compare --help
```

## Comparison rules

- Objects are compared recursively in sorted key order.
- Arrays are compared by their zero-based index. An insertion may produce several changes. Array reordering is not ignored.
- A newly added or removed subtree is reported at its own path, once; a replacement between distinct types is likewise a single change.
- The empty path means the document root. Paths use JSON Pointer escaping: `~` becomes `~0` and `/` becomes `~1`.
- Types matter: `true`, `1`, and `1.0` are distinct. TOML dates and non-finite floats are represented with explicit type tags if values are displayed.
- Duplicate JSON keys and non-finite JSON numbers are rejected. Only UTF-8 `.json` and `.toml` files up to 16 MiB each are supported. Comments, formatting, and whitespace are not compared.

### Exit codes

| Code | Meaning |
| --- | --- |
| 0 | Documents are equal |
| 1 | At least one difference, report written |
| 2 | Invalid input, file access, size, syntax or arguments |

The status 1 is intentional and makes configuration drift detectable in scripts and CI. It is not a crash.

## Privacy

**Value-free reports are the default, not a guarantee of anonymity.** Key names and paths can themselves disclose sensitive information. The optional value display uses heuristics for names such as password, API key, token, secret, credential, authorization and cookie. Nested paths beneath recognized secret keys are collapsed to one change by default. Unknown secret fields, values under innocuous names and secrets embedded in key names are not guaranteed redacted. Inspect all output before sharing. Neither documents nor values leave the machine through this application.

## Development

```sh
python -m unittest discover -s tests -v
```

The included GitHub Actions workflow defines tests for Ubuntu and Windows on Python 3.11–3.13. Local verification was performed on the provided Linux Python 3.12 environment; remote CI has not been run.

MIT licensed. See [LICENSE](LICENSE).
