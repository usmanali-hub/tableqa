"""Labelled evaluation set: 3 authored tables, 54 questions.

Gold values were computed by hand from the tables below (and cross-checked
with independent plain-Python aggregation, not by running the engine).
``gold=None`` with ``abstain=True`` marks questions the system must refuse:
ambiguous lookups, unknown columns, type mismatches, null cells, and
questions outside the grammar.
"""
from __future__ import annotations

from datetime import date

from .table import Table

EMPLOYEES_CSV = """name,department,salary,hire_date,bonus
Alice,Engineering,120000,2021-03-15,5000
Bob,Engineering,95000,2022-07-01,3000
Carol,Sales,80000,2020-01-20,8000
Dave,Sales,75000,2023-02-10,
Erin,Engineering,135000,2019-11-05,7000
Frank,Support,60000,2021-09-13,1500
Grace,Support,62000,2022-04-18,1500
Heidi,Sales,88000,2021-06-30,6000
Ivan,Engineering,110000,2024-01-08,
Judy,Support,58000,2020-08-24,1000
"""

SALES_CSV = """region,product,units,revenue,sale_date
North,Widget,10,1000.50,2026-01-05
North,Gadget,5,750.25,2026-01-06
South,Widget,20,2000.00,2026-01-07
South,Gadget,3,450.00,2026-01-08
East,Widget,7,700.00,2026-01-09
East,Gadget,12,1800.00,2026-01-10
West,Widget,15,1500.00,2026-01-11
West,Gadget,9,1350.00,2026-01-12
North,Widget,4,400.00,2026-02-01
South,Widget,6,600.00,2026-02-02
East,Gizmo,2,300.00,2026-02-03
West,Gizmo,,250.00,2026-02-04
"""

INVENTORY_CSV = """sku,warehouse,stock,price
A-100,North,50,9.99
A-101,North,0,19.99
B-200,South,120,4.50
B-201,South,35,4.50
C-300,East,8,99.00
C-301,East,64,49.50
D-400,West,200,1.25
D-401,West,15,12.75
"""

TABLES = {
    "employees": Table.from_csv_text("employees", EMPLOYEES_CSV),
    "sales": Table.from_csv_text("sales", SALES_CSV),
    "inventory": Table.from_csv_text("inventory", INVENTORY_CSV),
}

ABSTAIN = object()  # gold marker: system must abstain

# (table, operation, question, gold)
QUESTIONS = [
    # --- lookup ---
    ("employees", "lookup", "What is the salary where name is Alice?", 120000),
    ("employees", "lookup", "What is the department where name is Erin?", "Engineering"),
    ("employees", "lookup", "What is the hire date where name is Carol?", date(2020, 1, 20)),
    ("sales", "lookup", "What is the revenue where sale_date is 2026-01-07?", 2000.0),
    ("inventory", "lookup", "What is the price where sku is C-300?", 99.0),
    ("inventory", "lookup", "What is the stock where sku is B-201?", 35),
    # --- filter list ---
    ("employees", "filter", "List name where department is Engineering",
     ["Alice", "Bob", "Erin", "Ivan"]),
    ("employees", "filter", "List rows where salary > 100000", [0, 4, 8]),
    ("employees", "filter",
     "List name where department is Sales and salary >= 80000",
     ["Carol", "Heidi"]),
    ("employees", "filter", "List name where name contains li", ["Alice"]),
    ("sales", "filter", "List product where region is East",
     ["Widget", "Gadget", "Gizmo"]),
    ("inventory", "filter", "List sku where stock < 10", ["A-101", "C-300"]),
    ("inventory", "filter",
     "List sku where warehouse is West and price > 10", ["D-401"]),
    # --- aggregate ---
    ("employees", "aggregate", "What is the total salary?", 883000),
    ("employees", "aggregate", "What is the average salary?", 88300.0),
    ("employees", "aggregate", "What is the maximum salary?", 135000),
    ("employees", "aggregate", "What is the minimum salary?", 58000),
    ("employees", "aggregate",
     "What is the total salary where department is Engineering?", 460000),
    ("employees", "aggregate", "What is the average bonus?", 4125.0),
    ("employees", "aggregate", "What is the count of bonus?", 8),
    ("sales", "aggregate", "What is the total revenue?", 11100.75),
    ("sales", "aggregate", "What is the total units?", 93),
    ("sales", "aggregate",
     "What is the average units where product is Widget?", 62 / 6),
    ("sales", "aggregate", "What is the maximum revenue?", 2000.0),
    ("sales", "aggregate", "What is the minimum units?", 2),
    ("inventory", "aggregate", "What is the total stock?", 492),
    ("inventory", "aggregate", "What is the average price?", 25.185),
    # --- count ---
    ("employees", "count", "How many rows?", 10),
    ("employees", "count", "How many rows where department is Support?", 3),
    ("employees", "count", "How many rows where salary >= 100000?", 3),
    ("employees", "count", "How many distinct department?", 3),
    ("sales", "count", "How many rows where region is North?", 3),
    ("sales", "count", "How many rows where revenue > 1000?", 5),
    ("inventory", "count", "How many distinct warehouse?", 4),
    ("inventory", "count", "How many rows where stock is 0?", 1),
    # --- group-by ---
    ("employees", "group_by", "Total salary by department",
     {"Engineering": 460000, "Sales": 243000, "Support": 180000}),
    ("employees", "group_by", "Average salary by department",
     {"Engineering": 115000.0, "Sales": 81000.0, "Support": 60000.0}),
    ("employees", "group_by", "Count by department",
     {"Engineering": 4, "Sales": 3, "Support": 3}),
    ("sales", "group_by", "Total revenue by region",
     {"East": 2800.0, "North": 2150.75, "South": 3050.0, "West": 3100.0}),
    ("inventory", "group_by", "Total stock by warehouse",
     {"East": 72, "North": 50, "South": 155, "West": 215}),
    # --- top-N ---
    ("employees", "top_n", "Top 3 name by salary",
     [("Erin", 135000), ("Alice", 120000), ("Ivan", 110000)]),
    ("employees", "top_n", "Top 2 rows by bonus", [(2, 8000), (4, 7000)]),
    ("sales", "top_n", "Top 2 product by revenue",
     [("Widget", 2000.0), ("Gadget", 1800.0)]),
    ("inventory", "top_n", "Top 3 sku by stock",
     [("D-400", 200), ("B-200", 120), ("C-301", 64)]),
    # --- must abstain ---
    ("employees", "abstain",
     "What is the salary where department is Engineering?", ABSTAIN),  # ambiguous
    ("employees", "abstain",
     "What is the salary where name is Zed?", ABSTAIN),  # no match
    ("employees", "abstain", "What is the total name?", ABSTAIN),  # sum of text
    ("employees", "abstain", "What is the average department?", ABSTAIN),
    ("employees", "abstain", "What is the total age?", ABSTAIN),  # unknown col
    ("employees", "abstain",
     "How many rows where salary > banana?", ABSTAIN),  # type mismatch
    ("employees", "abstain",
     "What is the bonus where name is Dave?", ABSTAIN),  # null cell
    ("employees", "abstain", "Why is Alice paid so much?", ABSTAIN),  # no grammar
    ("employees", "abstain",
     "List name where nickname is Al", ABSTAIN),  # unknown col
    ("employees", "abstain", "Top 3 name by department", ABSTAIN),  # rank by text
]


def _matches(got, gold) -> bool:
    if isinstance(gold, float) and isinstance(got, (int, float)):
        return abs(got - gold) < 1e-9
    if isinstance(gold, dict) and isinstance(got, dict):
        return set(got) == set(gold) and all(
            _matches(got[k], gold[k]) for k in gold)
    if isinstance(gold, list) and isinstance(got, list):
        return len(got) == len(gold) and all(
            _matches(g, w) for g, w in zip(got, gold))
    if isinstance(gold, tuple) and isinstance(got, tuple):
        return len(got) == len(gold) and all(
            _matches(g, w) for g, w in zip(got, gold))
    return got == gold


def evaluate():
    """Score the grammar engine and the naive baseline on QUESTIONS."""
    from .baseline import baseline_answer
    from .engine import TableQA

    engines = {name: TableQA(t) for name, t in TABLES.items()}
    stats = {}
    for system in ("tableqa", "baseline"):
        stats[system] = {"answerable": 0, "correct": 0,
                         "unanswerable": 0, "abstained": 0, "by_op": {}}
    failures = []
    for table_name, op, question, gold in QUESTIONS:
        table = TABLES[table_name]
        ans = engines[table_name].answer(question)
        base = baseline_answer(table, question)
        for system, got, abstained in (
                ("tableqa", ans.value, ans.abstained),
                ("baseline", base, base is None)):
            s = stats[system]
            bucket = s["by_op"].setdefault(op, [0, 0])
            bucket[1] += 1
            if gold is ABSTAIN:
                s["unanswerable"] += 1
                if abstained:
                    s["abstained"] += 1
                    bucket[0] += 1
            else:
                s["answerable"] += 1
                if not abstained and _matches(got, gold):
                    s["correct"] += 1
                    bucket[0] += 1
                elif system == "tableqa":
                    failures.append((question, gold, got, ans.reason))
    return stats, failures
