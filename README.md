# tableqa

Answer questions over CSV tables with a deterministic grammar — value plus evidence (table, rows used, columns), or an explicit abstention instead of a guess. Python standard library only.

## How it works

1. **Load** (`tableqa/table.py`) — CSV with a header row. Each column's type is inferred as `int`, `float`, `date` (ISO `YYYY-MM-DD`), or `string`: a column is numeric/date only if *every* non-null value parses as such, so one stray label makes the whole column text rather than being silently dropped. Null tokens (`""`, `null`, `none`, `na`, `n/a`, `nan`, `-`) become `None` and never match a condition; aggregates skip them.
2. **Parse** (`tableqa/engine.py`) — a defined question grammar, case-insensitive, column names with spaces or underscores (`hire date` = `hire_date`):
   - lookup: `what is the <col> where <condition>`
   - filter: `list <col> where <condition>` / `list rows where <condition>`
   - aggregate: `what is the total|average|maximum|minimum|count of <col> [where <condition>]`
   - count: `how many rows [where <condition>]`, `how many distinct <col>`
   - group-by: `total|average|count|max|min <col> by <col> [where <condition>]`, `count by <col>`
   - top-N: `top <N> <label col> by <metric col> [where <condition>]`
   - conditions: `<col> <op> <value> [and ...]` with `is`, `is not`, `>`, `<`, `>=`, `<=`, `greater than`, `at least`, `at most`, `contains`, …
3. **Answer with evidence** — every answer carries the table name, the exact row indices used, and the columns involved, so it can be checked against the source.
4. **Abstain** — unknown column, type mismatch (summing a text column, comparing a numeric column to a word, ranking by text), an ambiguous lookup (more than one matching row), a lookup with no match or a null cell, an aggregate over an empty selection, or any question outside the grammar produces `ABSTAIN: <reason>` instead of a guessed value. A count of zero is an answer, not an abstention.

## Results

Labelled set authored in code (`tableqa/evalset.py`): 3 tables (employees 10 rows, sales 12, inventory 8), 54 questions — 44 answerable covering lookup (6), filter (7), aggregate (14), count (8), group-by (5), top-N (4), plus 10 must-abstain (ambiguous lookup, no match, null cell, unknown column ×2, sum/average/rank of text, type mismatch, out-of-grammar). Gold values were computed by hand and cross-checked with independent plain-Python aggregation, not by running the engine. Baseline: **naive substring search** — tokenise the question, return the first cell containing any token; no parsing, no aggregation, no abstention logic.

| System | Accuracy (44 answerable) | Abstention on must-abstain (10) | Latency, 100k rows (mean/query) |
|---|---|---|---|
| **tableqa (grammar + abstain)** | **100.0%** (44/44) | **100.0%** (10/10) | ~50–60 ms |
| naive substring (first match) | 2.3% (1/44) | 70.0% (7/10) | ~150–260 ms |

Per-operation, the baseline scores 0 on every aggregate, count, filter, group-by, and top-N question, and 1/6 on lookups (the one case where the first substring match happens to be the answer cell). Its 7/10 "abstention" is not a decision: it returns nothing only when no question token appears in any cell. On the other 3 must-abstain questions it confidently returns a wrong cell.

Latency is measured on a generated 100,000-row table (5 columns), mean of 20 runs per question over 5 questions (filtered sum, group-by average, top-5, count, filtered list), on one shared machine; two runs gave tableqa means of ~51 ms and ~61 ms, baseline ~147 ms and ~263 ms, so treat absolutes as order-of-magnitude. The baseline's per-question latency is bimodal: ~0.01 ms when a token accidentally matches an early row (and the returned cell is wrong), ~380–545 ms when the question's tokens are column names that appear in no cell and it scans all 100k rows. tableqa scans the table per query (no index), so its ~35–120 ms per question at 100k rows is the honest cost of exact aggregation in pure Python.

Reading the table honestly: 100% here means the grammar, execution, evidence, and abstention paths are wired correctly on a small, clean, self-authored set — **not** that accuracy on real spreadsheets or free-form questions will be 100%. The questions were written to the grammar the engine implements; a user phrasing the same intent differently gets an abstention, which is the designed failure mode but still a failure to answer.

Reproduce: `python3 -m tableqa.benchmark`

## Failure modes

- **Grammar limits**: only the shapes above parse. No joins, no nested/sub-questions ("average salary of the department with the most people"), no arithmetic between columns, no `or` conditions, no negation beyond `is not`, no relative dates ("last month"). Anything else abstains.
- **No free-form or LLM parsing**: synonyms for column names ("pay" for `salary`), pronouns, and paraphrases are not understood. This is deliberate — determinism and auditability over coverage — but it caps real-world usefulness without a translation layer in front.
- **Synthetic labelled set**: 3 small authored tables and 54 questions written by the same author as the grammar. It verifies correctness of the operations, not robustness to messy real data (merged cells, units inside numbers like `120k`, inconsistent date formats, duplicate headers — the last is rejected outright).
- **Type inference is all-or-nothing**: one non-numeric value turns a numeric column into text, after which sums abstain. Safe, but a single dirty cell disables aggregation for that column until the data is cleaned.
- **Ambiguity handling is strict**: a lookup matching 2+ rows abstains even if all matches hold the same value. Correct-but-refused is possible.
- **No index**: every query is a full scan, and top-N sorts all matching rows. Fine at 100k rows (~50–60 ms mean); the wrong tool for millions of rows or interactive latency budgets.
- **Value matching is literal**: string equality is case-insensitive but not fuzzy; `Engineering ` with a trailing space in the data, or `Eng.` in the question, will not match (and a lookup then abstains with "no row matches").

## Design decisions

- **Deterministic grammar instead of an LLM**: the same question over the same table always gives the same answer with the same evidence, and every refusal names its reason. The cost is coverage, stated above.
- **Abstention as a first-class output**: for table QA a confident wrong number is worse than no number, so unknown columns, type mismatches, and ambiguity refuse rather than guess.
- **Evidence on every answer**: table, row indices, and columns travel with the value, mirroring a citation. Aggregates list every row that fed them.
- **Strict type inference**: a column is numeric only if all non-null values are. Silently coercing or dropping the odd value would make aggregates quietly wrong; abstaining makes the data problem visible.
- **Standard library only**: `csv`, `re`, `datetime`, `statistics`-free hand-rolled aggregates. Nothing to install; the whole engine is auditable in two files.
- **Hand-labelled benchmark with a naive baseline**: exact gold answers and must-abstain cases with no external dataset, at the cost of realism — which is why the results section says what the numbers do not prove.

## How to run

Requires Python 3.10+. No dependencies to install.

```bash
# Schema (columns, inferred types, null counts)
python3 -m tableqa examples/employees.csv

# Ask a question (exit code 2 on abstention)
python3 -m tableqa examples/employees.csv --ask "What is the total salary where department is Engineering?"
# 460000  [employees rows 0,1,4,8; columns salary, department]

python3 -m tableqa examples/employees.csv --ask "What is the total age?"
# ABSTAIN: unknown column 'age'; columns are ['name', 'department', 'salary', 'hire_date', 'bonus']

# Benchmark vs baseline (accuracy + 100k-row latency)
python3 -m tableqa.benchmark

# Tests (56)
python3 -m unittest discover -s tests
```

As a library:

```python
from tableqa import Table, TableQA

qa = TableQA(Table.from_csv_file("examples/employees.csv"))
print(qa.answer("Top 3 name by salary").render())
# [('Erin', 135000), ('Alice', 120000), ('Ivan', 110000)]  [employees rows 4,0,8; columns name, salary]
```

## Layout

```
tableqa/
  table.py      CSV loading, type inference, null handling
  engine.py     question grammar, execution, evidence, abstention
  baseline.py   naive substring-search baseline
  evalset.py    3 authored tables + 54 labelled questions + scoring
  benchmark.py  accuracy vs baseline + 100k-row latency
  __main__.py   CLI
examples/       employees.csv, sales.csv, inventory.csv
tests/          56 unittest tests
```
