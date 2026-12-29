# CSV Sentry

Local-first CSV profiling and schema validation with no runtime dependencies. Useful before importing a CSV into a database, analyzing a spreadsheet, or feeding a batch pipeline.

## Quick start

Python 3.10+.

```sh
python -m pip install .
csv-sentry profile examples/orders.csv
csv-sentry validate examples/orders.csv --schema examples/orders.schema.json
```

Without installation use `python -m csv_sentry` from the project directory.

The example validation deliberately reports 3 issues: quantity type, invalid date and blank quantity. Reports are JSON; row 1 is the first data record, row 0 refers to the header, and line is the physical starting line (including multiline records). Exit 0 = no issues found; 1 = issues found; 2 = usage/input/schema error.

### Profiling and safe reporting

```sh
csv-sentry profile data.csv --max-rows 1000 --max-issues 10
csv-sentry validate data.tsv --delimiter "$(printf '\t')" --schema schema.json
```

Profiles count blank cells, inferred types, and maximum cell lengths per column. Raw cell values are never included. Issue examples are bounded (20 by default); counts are complete for scanned records. `--max-rows` bounds scanned data records, and reaching the exact bound conservatively flags the report as possibly incomplete. Header names are shown, so review before sharing sensitive reports. Invalid-width records are counted but excluded from column statistics; a malformed CSV record stops the scan because subsequent record boundaries cannot be trusted. CSV must include unique, nonblank headers. The default encoding accepts a UTF-8 BOM; specify another via `--encoding`.

### Schema format

```json
{
  "allow_extra": false,
  "columns": {
    "id": {"type": "string", "max_length": 12},
    "quantity": {"type": "integer", "nullable": true},
    "date": {"type": "date", "required": false}
  }
}
```

Types: string, integer (decimal digits with optional sign), number (finite decimal/scientific notation), boolean (true/false, case-insensitive), date (valid YYYY-MM-DD). The column is required unless `required:false`. Blank or whitespace-only cells are allowed only with `nullable:true`. No implicit whitespace trimming or type coercion. Max length counts Unicode code points. Extra columns are allowed by default. Schema is intentionally small, not a standardized data-schema format.

### Python library

```python
from csv_sentry import scan, load_schema
report = scan("examples/orders.csv", schema=load_schema("examples/orders.schema.json"))
print(report["issue_counts"])
```

### Development

```sh
python -m unittest discover -s tests -v
```

The scanner streams records; memory scales with column count, longest CSV record, and issue limit, not total row count. Python's CSV field length safety limit still applies. No network or data upload, no file mutation, no dependency on pandas. Profiling is descriptive and does not guarantee semantic data correctness.

MIT licensed.
