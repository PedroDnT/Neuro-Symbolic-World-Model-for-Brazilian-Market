"""Fit both historical families on artificial inputs in a temporary directory."""
import io
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

import numpy as np
import pandas as pd
from threadpoolctl import threadpool_limits
from synthetic.src import panel
from . import train


def fixture(folder):
    funds, edges = panel.simulate(True)
    funds = funds[funds.fund.isin([f"F{i:03}" for i in range(1, 31)] + ["F240"])]
    raw = funds[["fund", "month"]].copy()
    for side, fraction in [("V", 0.3), ("VI", 0.7)]:
        rate = funds.d * (1 if side == "VI" else 0.3)
        raw[side + "_od"] = fraction * funds.recv * rate
        raw[side + "_due"] = fraction * funds.recv * (1 - rate)
        raw[side + "_od90"] = raw[side + "_od"] * funds.over90_share
        raw[side + "_due30"] = raw[side + "_due"] * funds.due30_share
    raw.to_csv(folder / "aging.csv", index=False)
    edges[edges.fund.isin(funds.fund)].to_csv(folder / "edges.csv", index=False)
    extra = raw[["fund", "month"]].copy()
    for col in train.fields("VVI", "complete"):
        extra[col] = 0.1
    extra.to_csv(folder / "extra.csv", index=False)


class TrainingTests(unittest.TestCase):
    def test_families_and_universes(self):
        self.addCleanup(train.prepare.cache_clear)
        train.prepare.cache_clear()
        with TemporaryDirectory() as tmp, threadpool_limits(limits=1), redirect_stdout(io.StringIO()):
            folder = Path(tmp)
            fixture(folder)
            with patch.object(train, "work", folder), patch.object(train, "out", folder):
                self.assertNotIn("early_retained_nav", train.fields("VI", "complete"))
                self.assertEqual(len(train.fields("VVI", "all")), 19)
                rates = []
                for u in ["VVI", "VI"]:
                    tr, te, cols = train.read(u, "complete")
                    self.assertLessEqual(tr[0].month.max(), "2023-05")
                    self.assertGreaterEqual(te[0].month.min(), "2024-01")
                    rates.append(te[0].d.mean())
                    for fn, family in [(train.boosted, "lgb"), (train.neural, "demo")]:
                        fn(u, "base")
                        summary = pd.read_csv(folder / u / family / "base_overview.csv")
                        self.assertEqual(summary.model.tolist(), ["A", "B", "C"])
                        self.assertTrue(summary.reviews.eq(27 * 4).all())
                        self.assertTrue(np.isfinite(summary.gini).all())
                self.assertLess(rates[0], rates[1])
