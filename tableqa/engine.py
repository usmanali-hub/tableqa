"""Deterministic question grammar + execution over one Table.

Supported question shapes (case-insensitive; column names may be written
with spaces instead of underscores; values may be quoted):

  lookup        what is the <col> where <condition>
  filter list   list <col> where <condition>     /  list rows where <condition>
  aggregate     what is the total|sum|average|mean|maximum|minimum|count
                of <col> [where <condition>]
  count         how many rows [where <condition>]
                how many distinct <col> [where <condition>]
  group-by      total|average|count|max|min <col> by <col> [where <condition>]
                count by <col>
  top-N         top <N> <label col> by <metric col> [where <condition>]
                top <N> rows by <metric col>

  condition     <col> <op> <value> [and <col> <op> <value> ...]
  op            is | = | equals | is not | != | > | < | >= | <= |
                greater than | less than | at least | at most | contains

Anything outside this grammar, an unknown column, a type mismatch
(e.g. summing a text column, comparing a numeric column to a word), an
ambiguous lookup (more than one matching row), or a lookup with no match
produces an explicit abstention with a reason instead of a guessed answer.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field

from .table import Table, coerce

AGG_WORDS = {
    "total": "sum", "sum": "sum",
    "average": "avg", "mean": "avg", "avg": "avg",
    "maximum": "max", "max": "max", "highest": "max",
    "minimum": "min", "min": "min", "lowest": "min",
    "count": "count",
}

# Longest operator phrases first so "is not" wins over "is", ">=" over ">".
OPERATORS = [
    ("is not equal to", "!="), ("is not", "!="), ("!=", "!="), ("<>", "!="),
    ("greater than or equal to", ">="), ("at least", ">="), (">=", ">="),
    ("less than or equal to", "<="), ("at most", "<="), ("<=", "<="),
    ("greater than", ">"), ("more than", ">"), (">", ">"),
    ("less than", "<"), ("fewer than", "<"), ("<", "<"),
    ("contains", "contains"),
    ("is equal to", "="), ("equals", "="), ("equal to", "="),
    ("is", "="), ("=", "="),
]


@dataclass
class Answer:
    value: object = None
    abstained: bool = False
    reason: str = ""
    operation: str = ""
    table: str = ""
    rows_used: list[int] = field(default_factory=list)
    columns: list[str] = field(default_factory=list)

    def render(self) -> str:
        if self.abstained:
            return f"ABSTAIN: {self.reason}"
        rows = ",".join(str(r) for r in self.rows_used[:10])
        if len(self.rows_used) > 10:
            rows += f",... ({len(self.rows_used)} rows)"
        return (f"{self.value}  [{self.table} rows {rows}; "
                f"columns {', '.join(self.columns)}]")


class _Abstain(Exception):
    pass


def _norm(text: str) -> str:
    text = text.strip().lower().rstrip("?.! ")
    return re.sub(r"\s+", " ", text)


class TableQA:
    def __init__(self, table: Table):
        self.table = table
        # normalized name -> real column; "hire date" matches hire_date
        self._colmap = {c.lower().replace("_", " "): c for c in table.columns}
        self._colmap.update({c.lower(): c for c in table.columns})

    # -- column resolution -------------------------------------------------
    def _match_column_prefix(self, text: str):
        """Longest column name at the start of text -> (column, rest)."""
        best = None
        for norm_name, col in self._colmap.items():
            if text == norm_name or text.startswith(norm_name + " "):
                if best is None or len(norm_name) > len(best[0]):
                    best = (norm_name, col)
        if best is None:
            return None, text
        return best[1], text[len(best[0]):].strip()

    def _resolve_column(self, text: str) -> str:
        text = re.sub(r"^the\s+", "", text.strip())
        col, rest = self._match_column_prefix(text)
        if col is None or rest:
            raise _Abstain(
                f"unknown column {text!r}; columns are {self.table.columns}")
        return col

    # -- conditions ---------------------------------------------------------
    def _parse_conditions(self, text: str):
        """Parse '<col> <op> <value> [and ...]' -> list of (col, op, value)."""
        conds = []
        for part in re.split(r"\s+and\s+", text):
            part = part.strip()
            col, rest = self._match_column_prefix(part)
            if col is None:
                raise _Abstain(
                    f"unknown column in condition {part!r}; "
                    f"columns are {self.table.columns}")
            op = None
            for phrase, symbol in OPERATORS:
                if rest == phrase or rest.startswith(phrase + " "):
                    op = symbol
                    raw_value = rest[len(phrase):].strip()
                    break
            if op is None:
                raise _Abstain(f"no recognised operator in condition {part!r}")
            raw_value = raw_value.strip("'\"")
            col_type = self.table.types[col]
            if op == "contains":
                if col_type != "string":
                    raise _Abstain(
                        f"'contains' needs a text column; {col} is {col_type}")
                conds.append((col, op, raw_value))
                continue
            ok, value = coerce(raw_value, col_type)
            if not ok:
                raise _Abstain(
                    f"type mismatch: {col} is {col_type} but value "
                    f"{raw_value!r} is not")
            conds.append((col, op, value))
        return conds

    def _filter(self, conds) -> list[int]:
        out = []
        for i, row in enumerate(self.table.rows):
            keep = True
            for col, op, value in conds:
                cell = row[col]
                if cell is None:
                    keep = False
                    break
                if op == "=":
                    ok = self._eq(cell, value)
                elif op == "!=":
                    ok = not self._eq(cell, value)
                elif op == "contains":
                    ok = value.lower() in str(cell).lower()
                elif op == ">":
                    ok = cell > value
                elif op == "<":
                    ok = cell < value
                elif op == ">=":
                    ok = cell >= value
                else:  # <=
                    ok = cell <= value
                if not ok:
                    keep = False
                    break
            if keep:
                out.append(i)
        return out

    @staticmethod
    def _eq(cell, value) -> bool:
        if isinstance(cell, str) and isinstance(value, str):
            return cell.lower() == value.lower()
        return cell == value

    def _split_where(self, text: str):
        if " where " in text:
            head, cond_text = text.split(" where ", 1)
            return head.strip(), self._parse_conditions(cond_text.strip())
        return text.strip(), []

    # -- aggregates ---------------------------------------------------------
    def _aggregate(self, agg: str, col: str, row_idx: list[int]):
        col_type = self.table.types[col]
        if agg in ("sum", "avg") and col_type not in ("int", "float"):
            raise _Abstain(f"cannot compute {agg} of {col}: it is {col_type}, not numeric")
        if agg in ("max", "min") and col_type == "string":
            raise _Abstain(f"cannot compute {agg} of {col}: it is text; "
                           f"lexicographic extremes are rarely what was meant")
        values = [self.table.rows[i][col] for i in row_idx
                  if self.table.rows[i][col] is not None]
        if agg == "count":
            return len(values)
        if not values:
            raise _Abstain(f"no non-null {col} values in the selected rows")
        if agg == "sum":
            return sum(values)
        if agg == "avg":
            return sum(values) / len(values)
        if agg == "max":
            return max(values)
        return min(values)

    # -- main entry ---------------------------------------------------------
    def answer(self, question: str) -> Answer:
        q = _norm(question)
        try:
            return self._dispatch(q)
        except _Abstain as exc:
            return Answer(abstained=True, reason=str(exc), table=self.table.name)

    def _make(self, value, operation, rows, columns) -> Answer:
        return Answer(value=value, operation=operation, table=self.table.name,
                      rows_used=list(rows), columns=list(columns))

    def _dispatch(self, q: str) -> Answer:
        # top-N: "top 3 name by salary [where ...]"
        m = re.match(r"^top (\d+) (.+)$", q)
        if m:
            n, rest = int(m.group(1)), m.group(2)
            rest, conds = self._split_where(rest)
            if " by " not in rest:
                raise _Abstain("top-N needs 'top N <label> by <metric>'")
            label_text, metric_text = rest.split(" by ", 1)
            metric = self._resolve_column(metric_text)
            if self.table.types[metric] not in ("int", "float", "date"):
                raise _Abstain(f"cannot rank by {metric}: it is "
                               f"{self.table.types[metric]}")
            label = None if label_text.strip() == "rows" else \
                self._resolve_column(label_text)
            idx = [i for i in self._filter(conds)
                   if self.table.rows[i][metric] is not None]
            idx.sort(key=lambda i: self.table.rows[i][metric], reverse=True)
            chosen = idx[:n]
            if label is None:
                value = [(i, self.table.rows[i][metric]) for i in chosen]
                cols = [metric]
            else:
                value = [(self.table.rows[i][label],
                          self.table.rows[i][metric]) for i in chosen]
                cols = [label, metric]
            return self._make(value, "top_n", chosen, cols)

        # group-by count shorthand: "count by <col> [where ...]"
        m = re.match(r"^count by (.+)$", q)
        if m:
            rest, conds = self._split_where(m.group(1))
            group_col = self._resolve_column(rest)
            idx = self._filter(conds)
            groups: dict = {}
            for i in idx:
                key = self.table.rows[i][group_col]
                if key is not None:
                    groups[key] = groups.get(key, 0) + 1
            value = {k: groups[k] for k in sorted(groups, key=str)}
            return self._make(value, "group_by", idx, [group_col])

        # group-by: "<agg> <col> by <col> [where ...]"
        m = re.match(r"^(total|sum|average|mean|avg|maximum|max|minimum|min|count)"
                     r"\s+(.+)$", q)
        if m and " by " in m.group(2):
            agg = AGG_WORDS[m.group(1)]
            rest, conds = self._split_where(m.group(2))
            if " by " not in rest:
                raise _Abstain("group-by needs '<agg> <col> by <col>'")
            col_text, group_text = rest.split(" by ", 1)
            group_col = self._resolve_column(group_text)
            idx = self._filter(conds)
            groups: dict = {}
            for i in idx:
                key = self.table.rows[i][group_col]
                if key is not None:
                    groups.setdefault(key, []).append(i)
            if agg == "count" and col_text.strip() in ("", "rows"):
                value = {k: len(v) for k, v in sorted(groups.items(),
                                                       key=lambda kv: str(kv[0]))}
                return self._make(value, "group_by", idx, [group_col])
            col = self._resolve_column(col_text)
            value = {k: self._aggregate(agg, col, v)
                     for k, v in sorted(groups.items(), key=lambda kv: str(kv[0]))}
            return self._make(value, "group_by", idx, [col, group_col])

        # count: "how many rows [where ...]" / "how many distinct <col> ..."
        m = re.match(r"^how many (rows|distinct .+?)(?: where (.+))?$", q)
        if m:
            conds = self._parse_conditions(m.group(2)) if m.group(2) else []
            idx = self._filter(conds)
            if m.group(1) == "rows":
                cols = [c for c, _, _ in conds]
                return self._make(len(idx), "count", idx, cols)
            col = self._resolve_column(m.group(1)[len("distinct "):])
            distinct = {self.table.rows[i][col] for i in idx
                        if self.table.rows[i][col] is not None}
            return self._make(len(distinct), "count_distinct", idx, [col])

        # aggregate: "what is the total salary [where ...]" /
        #            "what is the average of salary ..."
        m = re.match(r"^what is the (total|sum|average|mean|maximum|minimum|"
                     r"count)(?: of)? (.+)$", q)
        if m:
            agg = AGG_WORDS[m.group(1)]
            rest, conds = self._split_where(m.group(2))
            if rest == "rows":
                if agg != "count":
                    raise _Abstain(f"cannot compute {agg} of rows")
                idx = self._filter(conds)
                return self._make(len(idx), "count", idx,
                                  [c for c, _, _ in conds])
            col = self._resolve_column(rest)
            idx = self._filter(conds)
            value = self._aggregate(agg, col, idx)
            cols = [col] + [c for c, _, _ in conds if c != col]
            return self._make(value, "aggregate", idx, cols)

        # filter list: "list name where ..." / "list rows where ..."
        m = re.match(r"^list (.+)$", q)
        if m:
            rest, conds = self._split_where(m.group(1))
            if not conds:
                raise _Abstain("list needs a 'where' condition")
            idx = self._filter(conds)
            if rest == "rows":
                return self._make(list(idx), "filter", idx,
                                  [c for c, _, _ in conds])
            col = self._resolve_column(rest)
            value = [self.table.rows[i][col] for i in idx]
            return self._make(value, "filter", idx,
                              [col] + [c for c, _, _ in conds if c != col])

        # lookup: "what is the salary where name is alice"
        m = re.match(r"^what is the (.+)$", q)
        if m and " where " in m.group(1):
            col_text, cond_text = m.group(1).split(" where ", 1)
            col = self._resolve_column(col_text)
            conds = self._parse_conditions(cond_text)
            idx = self._filter(conds)
            if not idx:
                raise _Abstain("no row matches the condition")
            if len(idx) > 1:
                raise _Abstain(
                    f"ambiguous: {len(idx)} rows match; add a condition "
                    f"to pick one")
            value = self.table.rows[idx[0]][col]
            if value is None:
                raise _Abstain(f"{col} is null in the matching row {idx[0]}")
            return self._make(value, "lookup", idx,
                              [col] + [c for c, _, _ in conds if c != col])

        raise _Abstain(
            "question is outside the supported grammar (lookup / list / "
            "aggregate / count / group-by / top-N); not guessing")
