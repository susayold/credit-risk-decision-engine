# Reviewer replay: 2017 out-of-time predictions

Run from `credit-risk-scorecard-portfolio-analytics/` with the installed project requirements:

```sh
python scripts/09_replay_enriched_oot.py
python -m unittest discover -s tests -p test_enriched_oot_replay.py
```

The script reads the included **enriched accepted-loan sample**, uses only the rows originated in **2017**, and prints aggregates with the input SHA-256. The package contains 100,000 sampled rows across the development, validation and out-of-time periods. The replay evaluates **14,737 2017 accounts**, with **2,312 defaults (15.69%)**. It does not use the separate baseline portfolio sample, train a model, modify any release artifact, or read raw sources. No identifier or individual prediction is emitted.

| Model | Sample ROC AUC | Sample KS | Full released 2017 ROC AUC | Full released 2017 KS |
|---|---:|---:|---:|---:|
| Final clean WOE-logistic | 0.7862 | 0.4326 | 0.7808 | 0.4176 |
| Raw logistic challenger | 0.7982 | 0.4561 | 0.7932 | 0.4398 |

The frozen reference uses **46,369** accounts, as recorded in [the released model stack](../reports/40_post_coarse_model_stack_performance.csv). Differences do not imply a model improvement or degradation; the calculations use different denominators. The package stores both final logistic predictions; the expanded formula probability in the same CSV is from an earlier stage and is not substituted for the coarse formula in the frozen stack.

For the clean scorecard, observed minus mean predicted PD in the subset is **+1.83 percentage points**, so the reported average PD is lower than the observed rate. The corresponding gap for the raw challenger is **+1.45 points**. The checkpoint reports ROC AUC (higher is better), KS (maximum true-positive rate minus false-positive rate at an observed threshold), and the Brier score (mean squared probability error; lower is better). These are descriptive evaluations on historical accepted/booked loans. They do not validate calibration on future or rejected applicants or authorize an underwriting threshold.
