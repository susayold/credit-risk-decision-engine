"""Use invented predictions to test held-out evaluation and aggregation."""
import importlib.util
from pathlib import Path
import unittest

import pandas as pd

PATH = Path(__file__).resolve().parents[1] / "scripts" / "09_replay_enriched_oot.py"
spec = importlib.util.spec_from_file_location("review_oot", PATH)
review = importlib.util.module_from_spec(spec)
spec.loader.exec_module(review)


class EnrichedOotReplay(unittest.TestCase):
    def setUp(self):
        self.frame = pd.DataFrame({
            "id": ["synthetic-train", "synthetic-a", "synthetic-b", "synthetic-c", "synthetic-d"],
            "application_month": ["2015-12-01", "2017-01-01", "2017-02-01", "2017-03-01", "2017-04-01"],
            "bad_flag": [1, 0, 1, 0, 1],
            **{col: [.99, .1, .5, .5, .9] for col in review.MODELS.values()},
        })
        self.reference = pd.DataFrame([
            dict(model=model, sample="test_2017", rows=100, auc=.75, ks=.4,
                 brier=.15, calibration_gap=.10) for model in review.MODELS
        ])

    def test_oot_only_and_score_ties(self):
        out = review.replay(self.frame, self.reference)
        self.assertEqual((out["packaged_sample_rows"], out["subset_rows"], out["subset_defaults"]),
                         (5, 4, 2))
        self.assertNotIn("synthetic-a", repr(out))
        metrics = out["models"][0]["replayed_on_packaged_subset"]
        self.assertAlmostEqual(metrics["roc_auc"], .875)
        self.assertAlmostEqual(metrics["ks"], .5)
        self.assertAlmostEqual(metrics["brier"], .13)
        self.assertAlmostEqual(metrics["observed_minus_average_pd"], 0.)
        self.assertEqual(out["models"][0]["frozen_full_oot_reference"]["rows"], 100)

    def test_invalid_inputs_fail_before_publishing_metrics(self):
        for col, value, message in [
            ("id", "synthetic-b", "unique"),
            ("application_month", "2017-01-20", "month"),
            ("bad_flag", 2, "binary"),
            (next(iter(review.MODELS.values())), float("inf"), "probabilities"),
        ]:
            case = self.frame.copy()
            case.at[1, col] = value
            with self.subTest(column=col), self.assertRaisesRegex(ValueError, message):
                review.replay(case, self.reference)
