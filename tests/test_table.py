import unittest
from datetime import date

from tableqa.table import Table, coerce, infer_type, is_null


class TestInference(unittest.TestCase):
    def test_int_column(self):
        self.assertEqual(infer_type(["1", "-2", "300"]), "int")

    def test_float_column_mixed_int_and_decimal(self):
        self.assertEqual(infer_type(["1", "2.5", "3"]), "float")

    def test_date_column(self):
        self.assertEqual(infer_type(["2026-01-05", "2025-12-31"]), "date")

    def test_invalid_date_is_string(self):
        self.assertEqual(infer_type(["2026-13-40"]), "string")

    def test_one_label_makes_string_column(self):
        self.assertEqual(infer_type(["10", "20", "unknown"]), "string")

    def test_empty_column_is_string(self):
        self.assertEqual(infer_type([]), "string")

    def test_null_tokens(self):
        for tok in ("", "NULL", "n/a", "NA", "None", "-"):
            self.assertTrue(is_null(tok), tok)
        self.assertFalse(is_null("0"))


class TestLoading(unittest.TestCase):
    def setUp(self):
        self.table = Table.from_csv_text(
            "t", "name,salary,hire_date,bonus\n"
                 "Alice,120000,2021-03-15,5000\n"
                 "Dave,75000,2023-02-10,\n")

    def test_types(self):
        self.assertEqual(self.table.types,
                         {"name": "string", "salary": "int",
                          "hire_date": "date", "bonus": "int"})

    def test_values_converted(self):
        self.assertEqual(self.table.rows[0]["salary"], 120000)
        self.assertEqual(self.table.rows[0]["hire_date"], date(2021, 3, 15))

    def test_null_cell_is_none(self):
        self.assertIsNone(self.table.rows[1]["bonus"])
        self.assertEqual(self.table.null_count("bonus"), 1)

    def test_ragged_row_rejected(self):
        with self.assertRaises(ValueError):
            Table.from_csv_text("t", "a,b\n1\n")

    def test_duplicate_columns_rejected(self):
        with self.assertRaises(ValueError):
            Table.from_csv_text("t", "a,a\n1,2\n")

    def test_empty_csv_rejected(self):
        with self.assertRaises(ValueError):
            Table.from_csv_text("t", "")

    def test_quoted_commas(self):
        t = Table.from_csv_text("t", 'name,note\nAlice,"hi, there"\n')
        self.assertEqual(t.rows[0]["note"], "hi, there")


class TestCoerce(unittest.TestCase):
    def test_int_from_float_string(self):
        self.assertEqual(coerce("5.0", "int"), (True, 5))

    def test_int_rejects_word(self):
        self.assertEqual(coerce("banana", "int"), (False, None))

    def test_float_accepts_currency_and_commas(self):
        self.assertEqual(coerce("$1,200.50", "float"), (True, 1200.50))

    def test_date_coerce(self):
        self.assertEqual(coerce("2026-01-05", "date"),
                         (True, date(2026, 1, 5)))
        self.assertEqual(coerce("Jan 5", "date"), (False, None))


if __name__ == "__main__":
    unittest.main()
