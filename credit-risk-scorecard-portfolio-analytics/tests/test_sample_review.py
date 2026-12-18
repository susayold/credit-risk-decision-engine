"""Synthetic tests of the reviewer entry point; no external source data needed."""
import contextlib
import importlib.util
import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import pandas as pd

p = Path(__file__).resolve().parents[1] / "scripts/06_quick_review_from_sample.py"
spec = importlib.util.spec_from_file_location("review", p)
review = importlib.util.module_from_spec(spec)
spec.loader.exec_module(review)


class SampleReview(unittest.TestCase):
    def run_rows(self, flags):
        with tempfile.TemporaryDirectory() as work:
            root = Path(work)
            src, out = root / "sample.csv.gz", root / "reports"
            rows = []
            for i, (mature, bad, group) in enumerate(flags):
                row = dict.fromkeys(review.REQUIRED_COLUMNS, 1)
                row.update(loan_id=i, matured_flag=mature, bad_flag=bad,
                           risk_grade=group, risk_decile=group, policy_action="A")
                rows.append(row)
            pd.DataFrame(rows).to_csv(src, index=False)
            with patch.multiple(review, PROJECT=root, SAMPLE_PATH=src, REPORT_DIR=out):
                with contextlib.redirect_stdout(io.StringIO()):
                    review.main()
            return (json.loads((out / "34_sample_quick_review_summary.json").read_text()),
                    *[pd.read_csv(out / f"34_sample_quick_review_by_{key}.csv") for key in ("grade", "decile")])

    def test_outcomes_count_only_matured_but_exposure_counts_all(self):
        summary, grade, decile = self.run_rows([(1, 1, 1), (1, 0, 1), (0, 0, 1), (0, 0, 2)])
        self.assertEqual((summary["observed_defaults"], summary["matured_rows"], summary["monitor_only_rows"]), (1, 2, 2))
        self.assertEqual(summary["observed_default_rate"], .5)
        self.assertEqual(summary["ead_proxy"], 4)
        for frame, key in [(grade, "risk_grade"), (decile, "risk_decile")]:
            f = frame.set_index(key)
            self.assertEqual(tuple(f.loc[1, ["accounts", "matured_accounts", "observed_defaults", "observed_default_rate"]]), (3, 2, 1, .5))
            self.assertTrue(pd.isna(f.loc[2, "observed_default_rate"]))

    def test_monitor_only_report_has_no_observed_rate(self):
        summary, *_ = self.run_rows([(0, 0, 1)])
        self.assertIsNone(summary["observed_default_rate"])

    def test_invalid_or_missing_matured_labels_are_not_silently_dropped(self):
        for flags in [[(1, 2, 1)], [(1, None, 1)], [(2, 0, 1)]]:
            with self.subTest(flags=flags), self.assertRaises(ValueError):
                self.run_rows(flags)


if __name__ == "__main__":
    unittest.main()
