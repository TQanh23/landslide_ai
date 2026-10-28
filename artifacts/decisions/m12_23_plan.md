# m12_23 plan: forecaster-vs-P0 comparison with the rain site-year as the independent unit

Status: plan, committed before any code is written or run. Base: branch `claude/project-thread-dni6oa` at `2fb7ff2`.
Provenance: every node and forecast error is `SIMULATED_SENSOR`; GPM rain is `HISTORICAL_REMOTE_SENSING`. Experimental prototype; no operational claim.

## Why (post hoc)

A review of the paper (28/10/2026, item 3.1) notes that the m12_15 Wilcoxon–Holm and Friedman–Nemenyi tests treat the 48 TEST nodes as independent although nodes share GPM rain site-years. This step re-runs the comparison with the site-year as the unit, from the stored m12_15 per-node errors. It is **post hoc**, set after m12_15 results were seen, and reports its outcome whatever it is.

## Question

Q23: does the m12_15 label of each forecaster versus P0 (BETTER / WORSE / NO_DIFFERENCE, source G, subset all, TEST-in + TEST-out) and the conclusion "no forecaster is better than P0" hold when the independent unit is the rain site-year?

## Design (no new simulation, no refit)

- Input: `artifacts/results/m12_15/m12_15_node_mae.csv` (rows as m12_15 `final`: stochastic models seed `mean`, others seed `-`/`17`; source G for learned models; subset `all`), and the site/year of each TEST node from `artifacts/results/m12_11/m12_11_rain_windows.csv`.
- Cluster = (site, year) of the node's rain window. Per cluster and forecaster: pooled MAE = Σ abs error / Σ pairs over the cluster's nodes.
- Tests per forecaster c ≠ P0: Wilcoxon signed-rank (two-sided) on the cluster differences MAE_c − MAE_P0; Holm over the 11; label as m12_15 (p_holm < 0.05 and sign of the median difference). Cluster bootstrap 95 % CI of the pooled difference (2000 resamples of clusters, rng 17).
- Friedman on the cluster × 12 MAE matrix; Nemenyi critical difference as m12_15 with N = number of clusters.
- Leave-one-site-out (descriptive): the same Wilcoxon–Holm labels with each of the three sites removed.

## Outputs (results/m12_23/, mirrored to artifacts/results/m12_23/)

`m12_23_cluster_comparison.csv`, `m12_23_loso.csv`, `m12_23_friedman.json`, `m12_23_gate_result.json`, `m12_23_environment.json`, `m12_23_report.md`, `reports/m12_23_report.md`.

## Gates

- G1 inputs: every TEST node of node_mae has exactly one site-year; 48 nodes, 12 forecasters, no missing MAE.
- G2 reproduction: node-level Wilcoxon–Holm labels recomputed here equal `m12_15_model_comparison.csv` (`label_vs_p0`, source G, group ALL).

## Reading, fixed now

- If no forecaster is BETTER at cluster level, the paper may say the conclusion that none beats P0 holds with the site-year as unit, stating the number of clusters.
- Any change in a BETTER/WORSE label is reported by name.
