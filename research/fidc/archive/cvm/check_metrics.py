"""Offline checks for pooled discrimination and monthly selections."""
import unittest

import numpy as np
import pandas as pd
from pandas.testing import assert_frame_equal

from .metrics import summarize


def cohort():
    # 11 funds in January, 9 in February. Monthly budgets = 2+1, pooled = 2.
    rows = []
    for month, n, hits in [("2024-01", 11, {2, 4}), ("2024-02", 9, {1, 3, 9})]:
        for fund in range(n, 0, -1):
            rows.append([f"F{fund:02}", month, int(fund in hits),
                         (n-fund)/n, fund/n, .5])
    return pd.DataFrame(rows, columns=["fund", "month", "y", "A", "B", "C"])


class MetricsTests(unittest.TestCase):
    def test_budget_and_aggregate_ratios(self):
        data = cohort()
        original = data.copy()
        overview, monthly = summarize(data)
        assert_frame_equal(data, original)
        self.assertEqual(len(overview), 3)
        self.assertEqual(len(monthly), 6)
        self.assertEqual(set(overview.model), {"A", "B", "C"})
        for row in overview.itertuples():
            self.assertEqual((row.n, row.events, row.reviews), (20, 5, 3))
            self.assertEqual(row.captured, {"A": 2, "B": 1, "C": 2}[row.model])
            self.assertEqual(row.misses, row.events - row.captured)
            self.assertEqual(row.false_alerts, row.reviews - row.captured)
            self.assertAlmostEqual(row.precision, row.captured / 3)
            self.assertAlmostEqual(row.recall, row.captured / 5)
            # Direct enumeration of all positive/negative pairs, across months.
            pos = data.loc[data.y.eq(1), row.model]
            neg = data.loc[data.y.eq(0), row.model]
            expected = np.mean([float(a > b) + .5 * (a == b) for a in pos for b in neg])
            self.assertAlmostEqual(row.auc, expected)
            self.assertAlmostEqual(row.gini, 2 * expected - 1)
        for row in monthly.itertuples():
            self.assertEqual(row.reviews, 2 if row.month == "2024-01" else 1)
            if row.model == "C":  # tied scores, ordered by fund rather than original row order
                self.assertEqual((row.auc, row.gini, row.captured), (.5, 0, 1))

    def test_ties_and_row_order(self):
        # Lexicographic "10" before "2", y=0 before the positive case.
        data = pd.DataFrame({"fund": [2, 10], "month": "2026-03", "y": [1, 0],
                             "A": 0, "B": .7, "C": 1}, index=[4, 4])
        overview, monthly = summarize(data)
        self.assertTrue(overview.captured.eq(0).all())
        self.assertTrue(monthly.reviews.eq(1).all())
        self.assertTrue(monthly.auc.eq(.5).all())
        for first, second in zip(summarize(cohort()), summarize(cohort().sample(frac=1, random_state=4))):
            assert_frame_equal(first, second)

    def test_single_class_and_exact_decile(self):
        data = cohort().iloc[:10].copy()
        for label in (0, 1):
            data["y"] = label
            for out in summarize(data):
                self.assertTrue(out.reviews.eq(1).all())
                self.assertTrue(out.auc.isna().all() and out.gini.isna().all())
                self.assertTrue(out.precision.eq(label).all())
                if label == 0:
                    self.assertTrue(out.recall.isna().all())
                else:
                    self.assertTrue(out.recall.eq(.1).all())

    def test_pooled_discrimination_with_single_class_months(self):
        data = cohort()
        data["y"] = data.month.eq("2024-02").astype(int)
        data["A"] = data.y
        data["B"] = 1-data.y
        overview, monthly = summarize(data)
        self.assertTrue(monthly.auc.isna().all())
        self.assertEqual(overview.auc.tolist(), [1., 0., .5])
        self.assertEqual(overview.gini.tolist(), [1., -1., 0.])

    def test_later_month_cannot_change_earlier_selections(self):
        data = cohort()
        _, monthly = summarize(data)
        data.loc[data.month.eq("2024-02"), ["y", "A", "B", "C"]] = [0, 999, -999, .1]
        _, changed = summarize(data)
        assert_frame_equal(monthly[monthly.month.eq("2024-01")],
                           changed[changed.month.eq("2024-01")])

    def test_incomplete_or_invalid_cohort_is_never_silently_filtered(self):
        valid = cohort()
        invalid = [valid.iloc[:0], valid.drop(columns="C"), pd.concat([valid, valid.iloc[:1]])]
        for column, value in [
                ("fund", " "), ("month", "2024-13"), ("month", "2024-1"),
                ("y", np.nan), ("y", -.1), ("y", 2), ("y", "no"),
                ("A", np.nan), ("B", np.inf), ("C", -np.inf), ("C", "missing")]:
            data = valid.copy()
            data[column] = data[column].astype(object)
            data.loc[0, column] = value
            invalid.append(data)
        for i, bad in enumerate(invalid):
            with self.subTest(i=i), self.assertRaises(ValueError):
                summarize(bad)


if __name__ == "__main__":
    unittest.main()
