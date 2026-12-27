"""Accuracy vs baseline on the labelled set + latency on a 100k-row table.

Run: python3 -m tableqa.benchmark
"""
from __future__ import annotations

import random
import time

from .baseline import baseline_answer
from .engine import TableQA
from .evalset import QUESTIONS, TABLES, evaluate
from .table import Table

BIG_QUESTIONS = [
    "What is the total amount where region is North?",
    "Average amount by region",
    "Top 5 account by amount",
    "How many rows where amount > 900?",
    "List account where region is South and amount >= 950",
]


def make_big_table(n_rows: int = 100_000, seed: int = 7) -> Table:
    rng = random.Random(seed)
    regions = ["North", "South", "East", "West", "Central"]
    lines = ["account,region,amount,quantity,opened"]
    for i in range(n_rows):
        lines.append(
            f"acct-{i:06d},{regions[i % len(regions)]},"
            f"{rng.uniform(1, 1000):.2f},{rng.randint(1, 50)},"
            f"20{rng.randint(18, 25)}-{rng.randint(1, 12):02d}-"
            f"{rng.randint(1, 28):02d}")
    return Table.from_csv_text("big", "\n".join(lines))


def _time_ms(fn, repeats: int) -> float:
    start = time.perf_counter()
    for _ in range(repeats):
        fn()
    return (time.perf_counter() - start) / repeats * 1000


def main() -> None:
    stats, failures = evaluate()
    n_answerable = stats["tableqa"]["answerable"]
    n_unanswerable = stats["tableqa"]["unanswerable"]
    print(f"Labelled set: {len(TABLES)} tables, {len(QUESTIONS)} questions "
          f"({n_answerable} answerable, {n_unanswerable} must-abstain)")
    for system in ("tableqa", "baseline"):
        s = stats[system]
        print(f"{system:9s} accuracy {s['correct']}/{s['answerable']} "
              f"({100 * s['correct'] / s['answerable']:.1f}%)  "
              f"abstention {s['abstained']}/{s['unanswerable']} "
              f"({100 * s['abstained'] / s['unanswerable']:.1f}%)")
        for op in sorted(s["by_op"]):
            ok, total = s["by_op"][op]
            print(f"    {op:10s} {ok}/{total}")
    for question, gold, got, reason in failures:
        print(f"FAIL {question!r} gold={gold!r} got={got!r} {reason}")

    big = make_big_table()
    engine = TableQA(big)
    repeats = 20
    print(f"\nLatency on generated {big.n_rows:,}-row table "
          f"(mean of {repeats} runs per question):")
    for q in BIG_QUESTIONS:
        engine_ms = _time_ms(lambda: engine.answer(q), repeats)
        base_ms = _time_ms(lambda: baseline_answer(big, q), repeats)
        print(f"  {q:55s} tableqa {engine_ms:8.2f} ms   "
              f"baseline {base_ms:8.2f} ms")
    engine_ms = _time_ms(
        lambda: [engine.answer(q) for q in BIG_QUESTIONS], repeats) \
        / len(BIG_QUESTIONS)
    base_ms = _time_ms(
        lambda: [baseline_answer(big, q) for q in BIG_QUESTIONS], repeats) \
        / len(BIG_QUESTIONS)
    print(f"  mean per query: tableqa {engine_ms:.2f} ms, "
          f"baseline {base_ms:.2f} ms")


if __name__ == "__main__":
    main()
