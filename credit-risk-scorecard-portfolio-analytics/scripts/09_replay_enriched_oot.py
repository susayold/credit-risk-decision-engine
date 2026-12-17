"""Evaluate packaged, frozen predictions on their 2017 holdout subset.

No model fit, raw-data rebuild, or account-level output.
"""
from __future__ import annotations

import json
from hashlib import sha256
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.metrics import brier_score_loss, roc_auc_score, roc_curve

PROJECT = Path(__file__).resolve().parents[1]
SAMPLE = PROJECT / "data/processed/enriched_scorecard_challenger_sample.csv.gz"
REFERENCE = PROJECT / "reports/40_post_coarse_model_stack_performance.csv"
MODELS = {
    "Final clean WOE-logistic scorecard": "woe_logistic_scorecard_pd",
    "Raw logistic challenger": "logistic_challenger_pd",
}
SAMPLE_COLUMNS = ["id", "application_month", "bad_flag", *MODELS.values()]


def score_metrics(outcome, pd_score) -> dict:
    if not outcome.isin([0, 1]).all() or outcome.nunique() != 2:
        raise ValueError("2017 outcomes must be binary and include both classes")
    if not pd_score.between(0, 1).all():
        raise ValueError("2017 probabilities must be finite and within [0, 1]")
    observed = float(outcome.mean())
    average_pd = float(pd_score.mean())
    fpr, tpr, _ = roc_curve(outcome, pd_score, drop_intermediate=False)
    return {
        "roc_auc": float(roc_auc_score(outcome, pd_score)),
        "ks": float(np.max(tpr - fpr)),
        "brier": float(brier_score_loss(outcome, pd_score)),
        "average_pd": average_pd,
        "observed_minus_average_pd": observed - average_pd,
    }


def replay(frame: pd.DataFrame, reference: pd.DataFrame) -> dict:
    ids = frame["id"].astype("string").str.strip()
    months = pd.to_datetime(frame["application_month"], format="%Y-%m-%d", errors="coerce")
    if ids.isna().any() or ids.eq("").any() or not ids.is_unique:
        raise ValueError("Sample must have unique, nonempty account identifiers")
    if months.isna().any() or months.dt.day.ne(1).any():
        raise ValueError("Invalid application month")
    oot = frame.loc[months.dt.year.eq(2017)]
    outcome = pd.to_numeric(oot["bad_flag"], errors="coerce")
    if oot.empty:
        raise ValueError("There are no 2017 out-of-time observations")
    frozen = reference.loc[
        reference["sample"].eq("test_2017") & reference["model"].isin(MODELS)
    ].set_index("model")
    if not frozen.index.is_unique or set(frozen.index) != set(MODELS):
        raise ValueError("Expected a single frozen full-OOT reference row per model")

    models = []
    for name, column in MODELS.items():
        metrics = score_metrics(outcome, pd.to_numeric(oot[column], errors="coerce"))
        row = frozen.loc[name]
        models.append({
            "model": name,
            "replayed_on_packaged_subset": metrics,
            "frozen_full_oot_reference": {
                "rows": int(row["rows"]),
                "roc_auc": float(row["auc"]),
                "ks": float(row["ks"]),
                "brier": float(row["brier"]),
                "observed_minus_average_pd": float(row["calibration_gap"]),
            },
        })
    return {
        "mode": "frozen_probability_out_of_time_replay",
        "population": "historical enriched accepted/booked accounts only",
        "packaged_sample_rows": len(frame),
        "subset_year": 2017,
        "subset_rows": len(oot),
        "subset_defaults": int(outcome.sum()),
        "subset_observed_default_rate": float(outcome.mean()),
        "models": models,
        "boundary": "Subset is not the full released OOT population; no fit, calibration, or policy change.",
    }


def main() -> None:
    frame = pd.read_csv(SAMPLE, usecols=SAMPLE_COLUMNS, dtype={"id": "string"})
    result = replay(frame, pd.read_csv(REFERENCE))
    result["sample_sha256"] = sha256(SAMPLE.read_bytes()).hexdigest()
    print(json.dumps(result, indent=2, allow_nan=False))


if __name__ == "__main__":
    main()
