import io
import os
import tempfile
import unittest
from contextlib import redirect_stdout

from tableqa.__main__ import main as cli_main
from tableqa.baseline import baseline_answer
from tableqa.benchmark import make_big_table
from tableqa.engine import TableQA
from tableqa.evalset import QUESTIONS, TABLES, evaluate


class TestEvalSet(unittest.TestCase):
    def test_at_least_40_questions_3_tables(self):
        self.assertGreaterEqual(len(QUESTIONS), 40)
        self.assertEqual(len(TABLES), 3)

    def test_every_operation_covered(self):
        ops = {op for _, op, _, _ in QUESTIONS}
        self.assertEqual(ops, {"lookup", "filter", "aggregate", "count",
                               "group_by", "top_n", "abstain"})

    def test_engine_scores_full_marks_on_labelled_set(self):
        stats, failures = evaluate()
        self.assertEqual(failures, [])
        self.assertEqual(stats["tableqa"]["correct"],
                         stats["tableqa"]["answerable"])
        self.assertEqual(stats["tableqa"]["abstained"],
                         stats["tableqa"]["unanswerable"])

    def test_baseline_is_far_worse(self):
        stats, _ = evaluate()
        self.assertLess(stats["baseline"]["correct"],
                        stats["tableqa"]["correct"] // 4)

    def test_baseline_returns_first_substring_match(self):
        # "engineering" first appears in Alice's row; the baseline returns
        # the first cell containing any question token, not an answer.
        got = baseline_answer(TABLES["employees"],
                              "What is the total salary where department "
                              "is Engineering?")
        self.assertNotEqual(got, 460000)


class TestBigTable(unittest.TestCase):
    def test_generated_table_shape_and_types(self):
        big = make_big_table(1000)
        self.assertEqual(big.n_rows, 1000)
        self.assertEqual(big.types["amount"], "float")
        self.assertEqual(big.types["opened"], "date")

    def test_big_table_questions_answer(self):
        qa = TableQA(make_big_table(5000))
        for q in ("What is the total amount where region is North?",
                  "Average amount by region",
                  "Top 5 account by amount",
                  "How many rows where amount > 900?"):
            self.assertFalse(qa.answer(q).abstained, q)


class TestCli(unittest.TestCase):
    def _run_cli(self, argv):
        buf = io.StringIO()
        with redirect_stdout(buf):
            code = cli_main(argv)
        return code, buf.getvalue()

    def test_cli_schema_and_ask(self):
        with tempfile.NamedTemporaryFile(
                "w", suffix=".csv", delete=False) as fh:
            fh.write("name,salary\nAlice,120000\nBob,95000\n")
            path = fh.name
        try:
            code, out = self._run_cli([path])
            self.assertEqual(code, 0)
            self.assertIn("salary: int", out)
            code, out = self._run_cli(
                [path, "--ask", "What is the total salary?"])
            self.assertEqual(code, 0)
            self.assertIn("215000", out)
            code, out = self._run_cli(
                [path, "--ask", "What is the total age?"])
            self.assertEqual(code, 2)
            self.assertIn("ABSTAIN", out)
        finally:
            os.unlink(path)


if __name__ == "__main__":
    unittest.main()
