"""Local scans using the standard CSV parser."""
import csv
import json
import re
from collections import Counter
from decimal import Decimal, InvalidOperation
from datetime import date

TYPES = {"string", "integer", "number", "boolean", "date"}
INTEGER = re.compile(r"[+-]?[0-9]+\Z")
NUMBER = re.compile(r"[+-]?(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)(?:[eE][+-]?[0-9]+)?\Z")
DATE = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}\Z")


def matches(value, kind):
    if kind == "string":
        return True
    if kind == "integer":
        return bool(INTEGER.fullmatch(value))
    if kind == "number":
        if not NUMBER.fullmatch(value):
            return False
        try:
            return Decimal(value).is_finite()
        except InvalidOperation:
            return False
    if kind == "boolean":
        return value.lower() in {"true", "false"}
    if kind == "date":
        try:
            return bool(DATE.fullmatch(value)) and bool(date.fromisoformat(value))
        except ValueError:
            return False
    return False


def infer(value):
    for kind in ("boolean", "integer", "number", "date"):
        if matches(value, kind):
            return kind
    return "string"


def check_schema(schema):
    if not isinstance(schema, dict) or set(schema) - {"columns", "allow_extra"}:
        raise ValueError("schema must be an object with columns and optional allow_extra")
    if type(schema.get("allow_extra", True)) is not bool:
        raise ValueError("allow_extra must be a boolean")
    columns = schema.get("columns")
    if not isinstance(columns, dict) or not columns:
        raise ValueError("schema columns must be a non-empty object")
    for name, rule in columns.items():
        if not isinstance(name, str) or not name or not isinstance(rule, dict):
            raise ValueError("invalid column rule")
        if set(rule) - {"type", "required", "nullable", "max_length"}:
            raise ValueError(f"unknown rule in column {name!r}")
        if not isinstance(rule.get("type", "string"), str) or rule.get("type", "string") not in TYPES:
            raise ValueError(f"invalid type in column {name!r}")
        for flag in ("required", "nullable"):
            if flag in rule and type(rule[flag]) is not bool:
                raise ValueError(f"{flag} must be a boolean in column {name!r}")
        if "max_length" in rule and (type(rule["max_length"]) is not int or rule["max_length"] < 0):
            raise ValueError("max_length must be a nonnegative integer")
    return schema


def unique_object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("schema contains a duplicate key")
        result[key] = value
    return result


def load_schema(path):
    with open(path, encoding="utf-8") as file:
        return check_schema(json.load(file, object_pairs_hook=unique_object))


def scan(path, *, schema=None, delimiter=",", encoding="utf-8-sig",
         max_rows=None, max_issues=20):
    """Return a JSON-serializable profile and mismatch summary; no raw cell values."""
    if max_rows is not None and (type(max_rows) is not int or max_rows < 1):
        raise ValueError("max_rows must be a positive integer")
    if type(max_issues) is not int or max_issues < 0:
        raise ValueError("max_issues must be a nonnegative integer")
    if not isinstance(delimiter, str) or len(delimiter) != 1 or delimiter in '\r\n"\0':
        raise ValueError("delimiter must be one non-newline, non-quote character")
    if schema is not None:
        check_schema(schema)
    issues, counts = [], Counter()

    def issue(code, row, line, column=None):
        counts[code] += 1
        if len(issues) < max_issues:
            item = {"code": code, "row": row, "line": line}
            if column is not None:
                item["column"] = column
            issues.append(item)

    rows = valid_width_rows = 0
    truncated = False
    with open(path, encoding=encoding, newline="") as file:
        reader = csv.reader(file, delimiter=delimiter, strict=True)
        try:
            header = next(reader, None)
        except csv.Error:
            raise ValueError("malformed CSV header") from None
        if not header or any(not h.strip() for h in header):
            raise ValueError("CSV needs a non-empty header with no blank column names")
        if len(set(header)) != len(header):
            raise ValueError("CSV header contains duplicate column names")
        profiles = {h: {"blank": 0, "max_length": 0, "types": Counter()}
                    for h in header}
        if schema is not None:
            cols = schema["columns"]
            for name, rule in cols.items():
                if rule.get("required", True) and name not in profiles:
                    issue("missing_column", 0, reader.line_num, name)
            if not schema.get("allow_extra", True):
                for name in header:
                    if name not in cols:
                        issue("extra_column", 0, reader.line_num, name)
        while max_rows is None or rows < max_rows:
            start = reader.line_num + 1
            try:
                values = next(reader)
            except StopIteration:
                break
            except csv.Error:
                rows += 1
                issue("malformed_csv", rows, start)
                # Record boundaries cannot be trusted after a quote error.
                truncated = True
                break
            rows += 1
            if len(values) != len(header):
                issue("row_width", rows, start)
                continue
            valid_width_rows += 1
            for name, value in zip(header, values):
                p = profiles[name]
                p["max_length"] = max(p["max_length"], len(value))
                if not value.strip():
                    p["blank"] += 1
                else:
                    p["types"][infer(value)] += 1
                if schema is None or name not in schema["columns"]:
                    continue
                rule = schema["columns"][name]
                if not value.strip():
                    if not rule.get("nullable", False):
                        issue("null_not_allowed", rows, start, name)
                    continue
                if not matches(value, rule.get("type", "string")):
                    issue("type_mismatch", rows, start, name)
                if "max_length" in rule and len(value) > rule["max_length"]:
                    issue("max_length", rows, start, name)
        else:
            # Do not consume a record above the explicitly requested bound.
            truncated = True
    return {"rows_scanned": rows, "valid_width_rows": valid_width_rows,
            "scan_may_be_incomplete": truncated, "columns": profiles,
            "issue_count": sum(counts.values()), "issue_counts": dict(counts),
            "issues": issues, "issues_omitted": sum(counts.values()) - len(issues)}
