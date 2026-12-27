"""CLI: python3 -m tableqa data.csv --ask "What is the total salary?"

Without --ask, prints the inferred schema (columns, types, null counts).
"""
from __future__ import annotations

import argparse
import sys

from .engine import TableQA
from .table import Table


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(prog="tableqa")
    parser.add_argument("csv", help="path to a CSV file with a header row")
    parser.add_argument("--ask", help="question in the supported grammar")
    args = parser.parse_args(argv)

    table = Table.from_csv_file(args.csv)
    if not args.ask:
        print(f"{table.name}: {table.n_rows} rows")
        for col in table.columns:
            print(f"  {col}: {table.types[col]} "
                  f"({table.null_count(col)} nulls)")
        return 0
    answer = TableQA(table).answer(args.ask)
    print(answer.render())
    return 0 if not answer.abstained else 2


if __name__ == "__main__":
    sys.exit(main())
