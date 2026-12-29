# JSONL Lint

A zero-runtime-dependency checker for machine learning datasets, application logs, and JSON Lines exports. Runs locally, streams a single physical line at a time, and reports errors without exposing raw records.

## Quick start

Python 3.10+.

```sh
python -m pip install .
jsonl-lint check examples/events.jsonl
jsonl-lint check examples/events.jsonl --schema examples/events.schema.json
```

Without installation use `python -m jsonl_lint` from the project directory. The schema example finds two valid records and three invalid lines: one blank, one syntax error and one incorrect property type.

Check exit status: 0 = all lines valid; 1 = invalid records found; 2 = usage/input/schema error. Empty files contain zero invalid records.

## Lightweight schema rules

```json
{
  "type": "object",
  "properties": {
    "id": {"type": "integer"},
    "labels": {"type": "array", "items": {"type": "string"}}
  },
  "required": ["id"],
  "additionalProperties": false
}
```

Supported types: object, array, string, integer (JSON integer literal), number (integer or decimal/scientific literal), boolean, null. Booleans are not integers. Recursively validate known properties or array items. Missing required properties and unexpected properties are reported; additional properties are allowed by default. This is a deliberately small schema subset, **not full JSON Schema**. Unsupported keys fail early. Every rule requires a type. Required keys must also have property rules.

Reports contain physical 1-based line number, 0-based byte offset of the line, JSON pointer for schema errors, and 1-based character column for syntax errors (byte column for invalid UTF-8). Unknown property names and raw values are not printed. Schema names may appear in diagnostic pointers. Duplicate object keys, NaN and Infinity are rejected. Only UTF-8 is accepted; a BOM is treated as invalid JSON. Each line is limited to 8 MiB including the newline; configure via `--max-line-bytes`. Longer lines are drained in bounded chunks, then scanning continues. The first 20 issues are detailed by default; change with `--max-issues`. Total counts still cover all scanned lines.

## Safe repair

```sh
jsonl-lint repair examples/events.jsonl cleaned.jsonl --schema examples/events.schema.json --drop-blank --drop-invalid
jsonl-lint check cleaned.jsonl --schema examples/events.schema.json
```

Repair never overwrites the source or any existing destination. `--drop-blank` explicitly permits deleting whitespace-only lines; `--drop-invalid` separately permits deleting malformed, oversized, invalid UTF-8, duplicate-key, or schema-invalid lines. If any invalid class was not permitted, no destination is published (status 1). If repair succeeds, status is 0 and the report gives counts of written and dropped records; the original records remain untouched. Valid record bytes are copied exactly, including their line endings. There is no guessing or correction of missing values.

Output is first written to a temporary file in the destination directory and atomically published with a hard link. A filesystem supporting hard links is required for repair; if unavailable an error is returned and no destination is published. Abrupt process termination may leave a temporary file. Choose an output path with sufficient free disk space.

## Python library

```python
from jsonl_lint import lint, load_schema
schema = load_schema("examples/events.schema.json")
print(lint("examples/events.jsonl", schema=schema)["issue_counts"])
```

Tests: `python -m unittest discover -s tests -v`.

MIT licensed. No network access, no telemetry, no third-party runtime dependencies. Memory scales with longest allowed record, parsed structure, and issue limit; highly nested or huge numeric literals may hit Python parser limits and be marked unsupported.
