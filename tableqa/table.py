"""CSV table loading with per-column type inference and null handling."""
from __future__ import annotations

import csv
import io
import re
from dataclasses import dataclass, field
from datetime import date

NULL_TOKENS = {"", "null", "none", "na", "n/a", "nan", "-"}
_INT_RE = re.compile(r"^[+-]?\d+$")
_FLOAT_RE = re.compile(r"^[+-]?(\d+\.\d*|\.\d+|\d+)([eE][+-]?\d+)?$")
_DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")


def is_null(raw: str) -> bool:
    return raw.strip().lower() in NULL_TOKENS


def _try_date(raw: str):
    if not _DATE_RE.match(raw):
        return None
    try:
        return date.fromisoformat(raw)
    except ValueError:
        return None


def infer_type(values: list[str]) -> str:
    """Infer 'int' | 'float' | 'date' | 'string' from raw non-null strings.

    A column is numeric/date only if *every* non-null value parses as such;
    one stray label makes the whole column a string column. That is
    deliberate: silently dropping or coercing the stray value would make
    aggregates quietly wrong.
    """
    if not values:
        return "string"
    if all(_INT_RE.match(v) for v in values):
        return "int"
    if all(_FLOAT_RE.match(v) for v in values):
        return "float"
    if all(_try_date(v) is not None for v in values):
        return "date"
    return "string"


def coerce(raw: str, col_type: str):
    """Coerce a raw string to a column type. Returns (ok, value)."""
    raw = raw.strip()
    if col_type == "int":
        if _INT_RE.match(raw):
            return True, int(raw)
        if _FLOAT_RE.match(raw) and float(raw).is_integer():
            return True, int(float(raw))
        return False, None
    if col_type == "float":
        # Allow thousands separators and a leading currency symbol in
        # questions ("$1,200"), but not in stored data (see infer_type).
        cleaned = raw.replace(",", "").lstrip("$")
        if _FLOAT_RE.match(cleaned):
            return True, float(cleaned)
        return False, None
    if col_type == "date":
        parsed = _try_date(raw)
        return (parsed is not None), parsed
    return True, raw


def convert(raw: str, col_type: str):
    if is_null(raw):
        return None
    ok, value = coerce(raw.strip(), col_type)
    # Stored values were used for inference, so conversion cannot fail for
    # int/float/date columns; fall back to the raw string defensively.
    return value if ok else raw.strip()


@dataclass
class Table:
    name: str
    columns: list[str]
    types: dict[str, str]
    rows: list[dict] = field(default_factory=list)

    @property
    def n_rows(self) -> int:
        return len(self.rows)

    def column_values(self, column: str) -> list:
        return [row[column] for row in self.rows]

    def null_count(self, column: str) -> int:
        return sum(1 for row in self.rows if row[column] is None)

    @classmethod
    def from_csv_text(cls, name: str, text: str) -> "Table":
        reader = csv.reader(io.StringIO(text))
        records = [r for r in reader if r and any(c.strip() for c in r)]
        if not records:
            raise ValueError(f"table {name!r}: empty CSV")
        header = [h.strip() for h in records[0]]
        if len(set(header)) != len(header):
            raise ValueError(f"table {name!r}: duplicate column names {header}")
        body = records[1:]
        for i, rec in enumerate(body):
            if len(rec) != len(header):
                raise ValueError(
                    f"table {name!r}: row {i} has {len(rec)} fields, "
                    f"expected {len(header)}"
                )
        types = {}
        for j, col in enumerate(header):
            non_null = [rec[j].strip() for rec in body if not is_null(rec[j])]
            types[col] = infer_type(non_null)
        rows = [
            {col: convert(rec[j], types[col]) for j, col in enumerate(header)}
            for rec in body
        ]
        return cls(name=name, columns=header, types=types, rows=rows)

    @classmethod
    def from_csv_file(cls, path: str, name: str | None = None) -> "Table":
        import os

        with open(path, newline="", encoding="utf-8") as fh:
            text = fh.read()
        if name is None:
            name = os.path.splitext(os.path.basename(path))[0]
        return cls.from_csv_text(name, text)
