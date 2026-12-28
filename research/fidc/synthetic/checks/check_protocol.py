"""Independent checks of temporal eligibility and the learned path aggregator.
Run from the project directory with python -m unittest discover -s tests.
"""
import unittest

import numpy as np
import pandas as pd
from pandas.testing import assert_frame_equal

from src import models, panel


def fixture():
    # Jan/24 is m. For i, a large increase is *only* in m+1 and m+8.
    # For j, the event occurs exactly at the threshold and at the far boundary.
    # u and v will be observed at m but have no future reports.
    dates = pd.period_range("2023-10", "2024-09", freq="M").astype(str)
    records = []
    for fund in ("i", "j", "u", "v", "s"):
        for k, month in enumerate(dates, -3):
            if k > 0 and fund in ("u", "v"):
                continue
            value = .05
            if fund == "i" and k in (1, 8):
                value = .55
            if fund == "j" and k == 7:
                value = .10
            if fund == "u" and k == 0:
                value = .12
            if fund == "v" and k == 0:
                value = .02
            records.append((month, fund, value, 10_000_000, .1, .2, .3))
    funds = pd.DataFrame(records, columns=panel.KEY + [
        "d", "recv", "over90_share", "due30_share", "retention_share"])
    edges = pd.DataFrame([
        ("2024-01", "i", "c1", 30),
        ("2024-01", "i", "c2", 20),
        ("2024-01", "u", "c1", 40),
        ("2024-01", "u", "c2", 10),
        ("2024-01", "v", "c1", 50),
        ("2024-01", "s", "solo", 60),
        ("2024-02", "j", "c2", 15),  # no link in January
    ], columns=panel.KEY + ["cedente", "share"])
    return funds, edges


def january(funds, edges):
    table, paths = panel.features(funds, edges)
    labeled = panel.targets(table)
    return panel.split(labeled, paths, ("2024-01", "2024-01"))


class ProtocolTests(unittest.TestCase):
    def test_horizon_and_threshold(self):
        rows, _ = january(*fixture())
        rows = rows.set_index("fund")
        self.assertEqual(rows.at["i", "y"], 0)
        self.assertEqual(rows.at["j", "y"], 1)
        self.assertEqual(rows.at["j", "known"], 6)
        self.assertAlmostEqual(rows.at["j", "rise"], .05)
        self.assertTrue(pd.isna(rows.at["i", "dchg6"]))
        # Earliest eligible month m+2 must be included, even when m+7 is unknown.
        funds, edges = fixture()
        funds.loc[funds.fund.eq("i") & funds.month.eq("2024-03"), "d"] = .101
        funds.loc[funds.fund.eq("i") & funds.month.eq("2024-08"), "d"] = np.nan
        rows, _ = january(funds, edges)
        self.assertEqual(rows.set_index("fund").at["i", "y"], 1)

    def test_missing_calendar_month_and_minimum_coverage(self):
        funds, edges = fixture()
        # Three known future periods, then two. A missing month is NOT a zero.
        for last, expected in (("2024-05", True), ("2024-04", False)):
            subset = funds.loc[~(funds.fund.eq("j") & funds.month.gt(last))]
            df = panel.targets(panel.features(subset, edges)[0])
            row = df.loc[df.fund.eq("j") & df.month.eq("2024-01")].iloc[0]
            self.assertEqual(bool(row.eligible), expected)
            self.assertEqual(bool(pd.isna(row.y)), not expected)
        # There are still three older observations, but none is exactly m-3.
        funds.loc[funds.month.eq("2023-10"), "month"] = "2023-09"
        df = panel.targets(panel.features(funds, edges)[0])
        self.assertFalse(df.loc[df.month.eq("2024-01"), "eligible"].any())

    def test_minimum_receivables(self):
        funds, edges = fixture()
        funds.loc[funds.fund.eq("i") & funds.month.eq("2024-01"), "recv"] -= 1
        rows, _ = january(funds, edges)
        self.assertEqual(set(rows.fund), {"j", "s"})

    def test_unlabeled_peers_unique_for_b_distinct_paths_for_c(self):
        df, paths = january(*fixture())
        # u and v have no y at m. Both are still observable as peers.
        self.assertEqual(set(df.fund), {"i", "j", "s"})
        i = df.set_index("fund").loc["i"]
        self.assertEqual(i.nb_n, 2)
        self.assertAlmostEqual(i.nb_dchg3_mean, (.07 - .03) / 2)
        self.assertAlmostEqual(i.nb_dchg3_max, .07)
        self.assertAlmostEqual(i.nb_d_mean, (.12 + .02) / 2)
        self.assertEqual(i.top_cedente_share, 30)
        self.assertEqual(i.n_cedentes, 2)
        self.assertEqual(len(paths), 3)
        self.assertFalse((paths.fund == paths.peer).any())
        self.assertEqual(set(paths.fund), {"i"})
        self.assertEqual(set(zip(paths.peer, paths.cedente, paths.share, paths.peer_share)),
                         {("u", "c1", 30, 40), ("u", "c2", 20, 10), ("v", "c1", 30, 50)})
        _, _, scales, _ = models.prepare((df, paths), "C")
        np.testing.assert_allclose(scales, 1 / np.sqrt(3))

    def test_edge_and_row_uniqueness(self):
        funds, edges = fixture()
        with self.assertRaises(ValueError):
            panel.features(pd.concat([funds, funds.iloc[:1]]), edges)
        with self.assertRaises(ValueError):
            panel.features(funds, pd.concat([edges, edges.iloc[:1]]))

    def test_no_change_in_features_or_paths_after_cutoff(self):
        funds, edges = fixture()
        date = "2024-01"
        full, paths = panel.features(funds, edges)
        past, past_paths = panel.features(funds[funds.month <= date], edges[edges.month <= date])
        assert_frame_equal(full[full.month <= date], past)
        assert_frame_equal(paths[paths.month <= date], past_paths)

    def test_temporal_splits_and_train_invariance(self):
        funds, edges = panel.simulate(False)
        table, paths = panel.features(funds, edges)
        labeled = panel.targets(table)
        train, tr_paths = panel.split(labeled, paths, panel.TRAIN)
        test, _ = panel.split(labeled, paths, panel.TEST)
        self.assertEqual((train.month.min(), train.month.max()), ("2021-04", "2023-05"))
        self.assertEqual((test.month.min(), test.month.max()), ("2024-01", "2026-03"))
        self.assertLess(train.t.max() + 7, test.t.min())
        self.assertEqual(test.known.min(), 6)
        # Rebuild with no test-period information, even for the last training outcome.
        past, pp = panel.features(funds[funds.month < "2024-01"], edges[edges.month < "2024-01"])
        alt, alt_paths = panel.split(panel.targets(past), pp, panel.TRAIN)
        assert_frame_equal(train, alt)
        assert_frame_equal(tr_paths, alt_paths)

    def test_paired_generator_has_no_instantaneous_transmission(self):
        base, e0 = panel.simulate(False)
        shock, e1 = panel.simulate(True)
        assert_frame_equal(e0, e1)
        assert_frame_equal(base.drop(columns="d"), shock.drop(columns="d"))
        diff = shock.d - base.d
        self.assertTrue((diff[base.month < "2021-04"] == 0).all())
        self.assertGreater((diff > 0).sum(), 0)
        self.assertTrue((diff >= 0).all())
        # Each changed fund-month must have had a material link to another
        # material fund three months earlier, including across year boundaries.
        strong = e0[e0.share.ge(25)]
        links = strong.merge(strong, on=["month", "cedente"])
        pairs = links[links.fund_x.ne(links.fund_y)]
        allowed = set(zip(pairs.fund_x, pd.PeriodIndex(pairs.month, freq="M")+3))
        hit = base.loc[diff > 0]
        self.assertTrue(set(zip(hit.fund, pd.PeriodIndex(hit.month, freq="M"))) <= allowed)


class MessageTests(unittest.TestCase):
    def test_gradient_grouped_messages_against_central_differences(self):
        rng = np.random.default_rng(8)
        h, p = 3, 4
        x = rng.normal(size=(5, p))
        groups = np.array([0, 2, 0, 0, 2])
        scale = 1 / np.sqrt(np.bincount(groups)[groups])
        args = (x, groups, scale, np.array([.1, -.5, .3]), np.array([1, 1, 0]), h, .0008)
        params = rng.normal(size=(p+2)*h+1)
        _, analytical = models.objective(params, *args)
        step = 1e-6
        def loss(w):
            return models.objective(w, *args)[0]
        numeric = [(loss(params + e) - loss(params - e)) / (2 * step)
                   for e in np.eye(len(params)) * step]
        np.testing.assert_allclose(analytical, numeric, rtol=1e-5, atol=1e-8)

    def test_no_test_refitting_and_missing_values(self):
        _, stats = models.standardize([[1, 4], [3, 6]])
        x, _ = models.standardize([[3, np.nan], [1e8, -1e8]], stats)
        np.testing.assert_allclose(x, [[1, 0], [6, -6]])

    def test_path_order_invariance_and_fallback(self):
        df, paths = january(*fixture())
        for mode in ("B", "C", "blind"):
            model = models.fit((df, paths), mode, np.zeros(len(df)))
            scores = models.forward((df, paths), model)
            reverse = models.forward((df, paths.iloc[::-1]), model)
            np.testing.assert_allclose(scores, reverse, atol=1e-12)
            # Zero correction for rows w/o any path and for a fully masked graph.
            np.testing.assert_array_equal(scores[df.nb_n.eq(0)], 0.)
            masked = df.assign(nb_n=0), paths.iloc[:0]
            np.testing.assert_array_equal(models.forward(masked, model), np.zeros(len(df)))


if __name__ == "__main__":
    unittest.main()
