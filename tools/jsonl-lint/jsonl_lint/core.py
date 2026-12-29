"""Validate JSON Lines locally without including raw record values in reports."""
import json
import os
import tempfile
from collections import Counter
from decimal import Decimal
from pathlib import Path

TYPES = {"object", "array", "string", "integer", "number", "boolean", "null"}
DEFAULT_LIMIT = 8 * 1024 * 1024


class RecordError(ValueError):
    def __init__(self, code, column=None):
        super().__init__(code)
        self.code, self.column = code, column


def unique_object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise RecordError("duplicate_key")
        result[key] = value
    return result


def nonstandard_constant(value):
    raise RecordError("nonfinite_number")


def parse(raw):
    try:
        text = raw.decode("utf-8")
    except UnicodeDecodeError as exc:
        # A decoding error's column is a byte offset, unlike syntax columns.
        raise RecordError("invalid_utf8", exc.start + 1) from None
    if not text.strip():
        raise RecordError("blank_line")
    try:
        return json.loads(text, object_pairs_hook=unique_object, parse_float=Decimal,
                          parse_constant=nonstandard_constant)
    except json.JSONDecodeError as exc:
        raise RecordError("invalid_json", exc.pos + 1) from None
    except (RecursionError, ValueError, ArithmeticError) as exc:
        if isinstance(exc, RecordError):
            raise
        raise RecordError("unsupported_json") from None


def check_schema(rule, depth=0):
    if not isinstance(rule, dict) or depth > 64:
        raise ValueError("schema rules must be objects, at most 64 layers deep")
    if set(rule) - {"type", "properties", "required", "additionalProperties", "items"}:
        raise ValueError("unsupported schema rule")
    kind = rule.get("type")
    if not isinstance(kind, str) or kind not in TYPES:
        raise ValueError("every schema rule needs a supported type")
    if any(key in rule for key in ("properties", "required", "additionalProperties")) and kind != "object":
        raise ValueError("object rules can only be used with object type")
    if "items" in rule and kind != "array":
        raise ValueError("items can only be used with array type")
    properties = rule.get("properties", {})
    if not isinstance(properties, dict) or any(not isinstance(key, str) for key in properties):
        raise ValueError("properties must be an object")
    required = rule.get("required", [])
    if not isinstance(required, list) or any(not isinstance(key, str) for key in required):
        raise ValueError("required must be a list of strings")
    if len(set(required)) != len(required):
        raise ValueError("required must not contain duplicates")
    if not set(required).issubset(properties):
        raise ValueError("required keys must have property rules")
    if type(rule.get("additionalProperties", True)) is not bool:
        raise ValueError("additionalProperties must be boolean")
    for child in properties.values():
        check_schema(child, depth + 1)
    if "items" in rule:
        check_schema(rule["items"], depth + 1)
    return rule


def load_schema(path):
    with open(path, encoding="utf-8") as file:
        return check_schema(json.load(file, object_pairs_hook=unique_object))


def is_type(value, kind):
    if kind == "object":
        return isinstance(value, dict)
    if kind == "array":
        return isinstance(value, list)
    if kind == "string":
        return isinstance(value, str)
    if kind == "integer":
        return type(value) is int
    if kind == "number":
        return type(value) is int or (isinstance(value, Decimal) and value.is_finite())
    if kind == "boolean":
        return type(value) is bool
    return value is None


def child_path(path, key):
    return path + "/" + str(key).replace("~", "~0").replace("/", "~1")


def mismatches(value, rule, path=""):
    if not is_type(value, rule["type"]):
        yield ("type_mismatch", path)
        return
    if isinstance(value, dict):
        properties = rule.get("properties", {})
        for key in rule.get("required", []):
            if key not in value:
                yield ("missing_property", child_path(path, key))
        for key, child in value.items():
            if key in properties:
                yield from mismatches(child, properties[key], child_path(path, key))
            elif not rule.get("additionalProperties", True):
                # Do not expose unknown input keys in diagnostic output.
                yield ("unexpected_property", path)
    elif isinstance(value, list) and "items" in rule:
        for index, child in enumerate(value):
            yield from mismatches(child, rule["items"], child_path(path, index))


def lines(file, limit):
    """Yield physical line number, byte offset, bytes or None for oversize."""
    line = offset = 0
    while True:
        raw = file.readline(limit + 1)
        if not raw:
            break
        line += 1
        start = offset
        offset += len(raw)
        if len(raw) > limit:
            while not raw.endswith(b"\n"):
                raw = file.readline(limit + 1)
                if not raw:
                    break
                offset += len(raw)
            yield line, start, None
        else:
            yield line, start, raw


def _scan(source, schema, max_issues, max_line_bytes, output=None,
          drop_blank=False, drop_invalid=False):
    if schema is not None:
        check_schema(schema)
    if type(max_issues) is not int or max_issues < 0:
        raise ValueError("max_issues must be nonnegative")
    if type(max_line_bytes) is not int or max_line_bytes < 1:
        raise ValueError("max_line_bytes must be positive")
    counts, examples = Counter(), []
    total = valid = invalid = omitted = written = dropped = blocked = 0
    with open(source, "rb") as file:
        for line, offset, raw in lines(file, max_line_bytes):
            total += 1
            record_errors = 0
            is_blank = False

            def issue(code, *, column=None, path=None):
                nonlocal record_errors, omitted
                record_errors += 1
                counts[code] += 1
                if len(examples) >= max_issues:
                    omitted += 1
                    return
                item = {"line": line, "byte_offset": offset, "code": code}
                if column is not None:
                    item["column"] = column
                    item["column_unit"] = "byte" if code == "invalid_utf8" else "character"
                if path is not None:
                    item["path"] = path
                examples.append(item)

            if raw is None:
                issue("line_too_large")
            else:
                try:
                    value = parse(raw)
                except RecordError as exc:
                    issue(exc.code, column=exc.column)
                    is_blank = exc.code == "blank_line"
                else:
                    if schema is not None:
                        for code, path in mismatches(value, schema):
                            issue(code, path=path)
            if record_errors:
                invalid += 1
                if output is not None:
                    if (is_blank and drop_blank) or (not is_blank and drop_invalid):
                        dropped += 1
                    else:
                        blocked += 1
            else:
                valid += 1
                if output is not None:
                    output.write(raw)
                    written += 1
    result = {"lines_scanned": total, "valid_records": valid, "invalid_records": invalid,
              "issue_count": sum(counts.values()), "issue_counts": dict(counts),
              "issues": examples, "issues_omitted": omitted}
    if output is not None:
        result.update(records_written=written, records_dropped=dropped, records_blocking_repair=blocked)
    return result


def lint(source, *, schema=None, max_issues=20, max_line_bytes=DEFAULT_LIMIT):
    """Return bounded diagnostics with 1-based physical lines and 0-based byte offsets."""
    return _scan(source, schema, max_issues, max_line_bytes)


def repair(source, destination, *, schema=None, drop_blank=False, drop_invalid=False,
           max_issues=20, max_line_bytes=DEFAULT_LIMIT):
    """Copy only valid records to a new file, but only drop explicitly authorized classes.

    If any invalid class is not authorized, publish no file. Existing destinations
    and aliases of the source cannot be overwritten.
    """
    if not (drop_blank or drop_invalid):
        raise ValueError("repair requires explicit drop_blank or drop_invalid")
    destination = Path(destination)
    if destination.exists() or destination.is_symlink():
        raise FileExistsError("destination already exists; choose an unused path")
    temp = None
    try:
        with tempfile.NamedTemporaryFile(mode="wb", prefix=".jsonl-lint-",
                                         dir=destination.parent, delete=False) as output:
            temp = Path(output.name)
            report = _scan(source, schema, max_issues, max_line_bytes, output,
                           drop_blank, drop_invalid)
            output.flush()
            os.fsync(output.fileno())
        if report["records_blocking_repair"]:
            report["records_would_write"] = report["records_written"]
            report["records_would_drop"] = report["records_dropped"]
            report["records_written"] = 0
            report["records_dropped"] = 0
            report["output_created"] = False
        else:
            # Linking creates the destination atomically and cannot overwrite a
            # competing destination created after the initial existence check.
            os.link(temp, destination)
            report["output_created"] = True
        return report
    finally:
        if temp is not None:
            temp.unlink(missing_ok=True)
