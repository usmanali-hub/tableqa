import unittest
from datetime import date

from tableqa import Table, TableQA
from tableqa.evalset import TABLES


class TestLookup(unittest.TestCase):
    def setUp(self):
        self.qa = TableQA(TABLES["employees"])

    def test_lookup_value_and_evidence(self):
        ans = self.qa.answer("What is the salary where name is Alice?")
        self.assertFalse(ans.abstained)
        self.assertEqual(ans.value, 120000)
        self.assertEqual(ans.table, "employees")
        self.assertEqual(ans.rows_used, [0])
        self.assertEqual(ans.columns, ["salary", "name"])

    def test_lookup_case_insensitive_value(self):
        ans = self.qa.answer("what is the salary where name is alice")
        self.assertEqual(ans.value, 120000)

    def test_lookup_column_with_space_for_underscore(self):
        ans = self.qa.answer("What is the hire date where name is Carol?")
        self.assertEqual(ans.value, date(2020, 1, 20))

    def test_ambiguous_lookup_abstains(self):
        ans = self.qa.answer(
            "What is the salary where department is Engineering?")
        self.assertTrue(ans.abstained)
        self.assertIn("ambiguous", ans.reason)

    def test_no_match_lookup_abstains(self):
        ans = self.qa.answer("What is the salary where name is Zed?")
        self.assertTrue(ans.abstained)

    def test_null_cell_lookup_abstains(self):
        ans = self.qa.answer("What is the bonus where name is Dave?")
        self.assertTrue(ans.abstained)
        self.assertIn("null", ans.reason)


class TestFilter(unittest.TestCase):
    def setUp(self):
        self.qa = TableQA(TABLES["employees"])

    def test_list_column(self):
        ans = self.qa.answer("List name where department is Sales")
        self.assertEqual(ans.value, ["Carol", "Dave", "Heidi"])

    def test_list_rows_numeric_condition(self):
        ans = self.qa.answer("List rows where salary > 100000")
        self.assertEqual(ans.value, [0, 4, 8])

    def test_and_conditions(self):
        ans = self.qa.answer(
            "List name where department is Sales and salary >= 80000")
        self.assertEqual(ans.value, ["Carol", "Heidi"])

    def test_contains(self):
        ans = self.qa.answer("List name where name contains li")
        self.assertEqual(ans.value, ["Alice"])

    def test_at_least_and_at_most(self):
        ans = self.qa.answer("How many rows where salary at least 110000?")
        self.assertEqual(ans.value, 3)
        ans = self.qa.answer("How many rows where salary at most 60000?")
        self.assertEqual(ans.value, 2)

    def test_not_equal(self):
        ans = self.qa.answer("How many rows where department is not Sales?")
        self.assertEqual(ans.value, 7)

    def test_date_condition(self):
        ans = self.qa.answer("How many rows where hire_date < 2021-01-01?")
        self.assertEqual(ans.value, 3)  # Carol, Erin, Judy

    def test_null_rows_never_match(self):
        # Dave and Ivan have null bonus; bonus >= 0 must exclude them.
        ans = self.qa.answer("How many rows where bonus >= 0?")
        self.assertEqual(ans.value, 8)


class TestAggregateCountGroupTop(unittest.TestCase):
    def setUp(self):
        self.qa = TableQA(TABLES["employees"])

    def test_sum_avg_max_min(self):
        self.assertEqual(self.qa.answer("What is the total salary?").value,
                         883000)
        self.assertEqual(self.qa.answer("What is the average salary?").value,
                         88300.0)
        self.assertEqual(self.qa.answer("What is the maximum salary?").value,
                         135000)
        self.assertEqual(self.qa.answer("What is the minimum salary?").value,
                         58000)

    def test_aggregate_with_filter(self):
        ans = self.qa.answer(
            "What is the total salary where department is Engineering?")
        self.assertEqual(ans.value, 460000)
        self.assertEqual(ans.rows_used, [0, 1, 4, 8])

    def test_average_ignores_nulls(self):
        self.assertEqual(self.qa.answer("What is the average bonus?").value,
                         4125.0)

    def test_count_of_column_counts_non_null(self):
        self.assertEqual(self.qa.answer("What is the count of bonus?").value, 8)

    def test_count_rows_and_distinct(self):
        self.assertEqual(self.qa.answer("How many rows?").value, 10)
        self.assertEqual(
            self.qa.answer("How many distinct department?").value, 3)

    def test_count_zero_is_an_answer_not_abstention(self):
        ans = self.qa.answer("How many rows where salary > 999999?")
        self.assertFalse(ans.abstained)
        self.assertEqual(ans.value, 0)

    def test_group_by_sum_and_count(self):
        ans = self.qa.answer("Total salary by department")
        self.assertEqual(ans.value, {"Engineering": 460000, "Sales": 243000,
                                     "Support": 180000})
        ans = self.qa.answer("Count by department")
        self.assertEqual(ans.value,
                         {"Engineering": 4, "Sales": 3, "Support": 3})

    def test_top_n(self):
        ans = self.qa.answer("Top 3 name by salary")
        self.assertEqual(ans.value, [("Erin", 135000), ("Alice", 120000),
                                     ("Ivan", 110000)])
        self.assertEqual(ans.rows_used, [4, 0, 8])

    def test_top_n_excludes_null_metric(self):
        ans = self.qa.answer("Top 10 name by bonus")
        self.assertEqual(len(ans.value), 8)


class TestAbstention(unittest.TestCase):
    def setUp(self):
        self.qa = TableQA(TABLES["employees"])

    def test_unknown_column(self):
        ans = self.qa.answer("What is the total age?")
        self.assertTrue(ans.abstained)
        self.assertIn("unknown column", ans.reason)

    def test_sum_of_text(self):
        self.assertTrue(self.qa.answer("What is the total name?").abstained)

    def test_max_of_text(self):
        ans = self.qa.answer("What is the maximum name?")
        self.assertTrue(ans.abstained)

    def test_type_mismatch_condition(self):
        ans = self.qa.answer("How many rows where salary > banana?")
        self.assertTrue(ans.abstained)
        self.assertIn("type mismatch", ans.reason)

    def test_outside_grammar(self):
        ans = self.qa.answer("Why is Alice paid so much?")
        self.assertTrue(ans.abstained)
        self.assertIn("grammar", ans.reason)

    def test_average_of_empty_selection_abstains(self):
        ans = self.qa.answer(
            "What is the average salary where department is Legal?")
        self.assertTrue(ans.abstained)

    def test_render_abstention(self):
        ans = self.qa.answer("What is the total age?")
        self.assertTrue(ans.render().startswith("ABSTAIN:"))


if __name__ == "__main__":
    unittest.main()
