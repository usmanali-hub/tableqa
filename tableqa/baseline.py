"""Naive baseline: keyword/substring row search.

Tokenises the question, scans rows top to bottom, and returns the first
cell that contains any question token as a substring. No parsing, no
aggregation, no abstention: it always returns something if any token
matches anywhere, which is exactly the failure mode the grammar engine
is built to avoid.
"""
from __future__ import annotations

import re

from .table import Table

STOPWORDS = {
    "what", "is", "the", "where", "how", "many", "list", "top", "by",
    "total", "sum", "average", "mean", "maximum", "minimum", "count",
    "rows", "row", "distinct", "greater", "than", "less", "at", "least",
    "most", "contains", "and", "of", "a", "an",
}


def baseline_answer(table: Table, question: str):
    tokens = [t for t in re.findall(r"[a-z0-9_.]+", question.lower())
              if t not in STOPWORDS and len(t) > 2]
    for row in table.rows:
        for col in table.columns:
            cell = row[col]
            if cell is None:
                continue
            text = str(cell).lower()
            if any(tok in text for tok in tokens):
                return cell
    return None
