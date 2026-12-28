"""Offline verification of published aggregate transcription and synthetic scores."""
import unittest
import json
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.metrics import roc_auc_score

from src import evaluate
ROOT = Path(__file__).resolve().parents[1]

class EvaluationTests(unittest.TestCase):
    def test_weighted_bootstrap_matches_sklearn_with_ties_and_zero_weights(self):
        g=np.random.default_rng(2)
        for _ in range(20):
            y=g.integers(0,2,100)
            p=g.integers(0,5,100)
            w=g.integers(0,4,100)
            self.assertAlmostEqual(evaluate.weighted_gini(evaluate.rank_data(y,p),w),
                2*roc_auc_score(y,p,sample_weight=w)-1)

    def test_original_result_and_models_are_separate(self):
        js=(ROOT/'src/app.js').read_text(encoding='utf8')
        for s in ['-.001,[-.004,.002]','gini:.610','gini:.609','51.827','Fora do estudo original']:
            self.assertIn(s,js)
        self.assertEqual(set(json.loads((ROOT/'results/synthetic.json').read_text())),
                         {'controle','transmissao','alerta'})

    def test_all_generated_scores(self):
        for scenario in ['controle','transmissao','alerta']:
            df=pd.read_csv(ROOT/f'results/{scenario}_scores.csv')
            meta=json.loads((ROOT/f'results/{scenario}_results.json').read_text())
            self.assertTrue(meta['synthetic'])
            self.assertEqual(df.month.min(),'2024-01')
            self.assertEqual(df.month.max(),'2026-03')
            self.assertEqual(len(df),6480)
            self.assertFalse(df.duplicated(['fund','month']).any())
            np.testing.assert_array_equal(df.y,(df.rise>=.05).astype(int))
            for k in ['A','B','C','blind']:
                self.assertTrue(meta['models'][k]['status'].startswith('CONVERGENCE'))
                self.assertTrue(df[k].between(0,1).all())
                for key,value in evaluate.metrics(df.y,df[k]).items():
                    self.assertAlmostEqual(meta['summary']['test']['metrics'][k][key],value,places=8)
                np.testing.assert_allclose(df[k][df.nb_n==0],df.A[df.nb_n==0])

if __name__=='__main__':
    unittest.main()
