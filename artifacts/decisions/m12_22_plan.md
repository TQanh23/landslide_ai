# m12_22 plan: sensitivity of the W2-vs-W1 verdict to the event-merge gap and the detection window

Status: plan, committed before any code is written or run. Base: branch `claude/project-thread-dni6oa` at `609ece7`.
Provenance: every node, event and alarm is `SIMULATED_SENSOR`; GPM rain is `HISTORICAL_REMOTE_SENSING`. Experimental prototype; no operational claim.

## Why (post hoc)

A further review of the paper (28/10/2026, item 2.2) asks whether the Q2′ verdict depends on the event-merge rule (danger runs < 24 h apart merged) and the detection window ([t_c − 24 h, t_c + 6 h]). m12_21 only examined the zone between the detection and false-alarm windows. This step is **post hoc**, set after m12_8, m12_10, m12_19–m12_21 results were seen, and reports its outcome whatever it is.

## Question

Q22: does the W2-vs-W1 Q2′ verdict (Markov M; GPM QV1, QV2) change across merge gap G ∈ {12, 24, 48} h × detection-window end POST ∈ {3, 6, 12} h (9 configurations, base = 24 h / 6 h)?

## Design (no new simulation code)

- Nodes, scores and scoring functions as m12_21 (m12_8 / m12_10 functions unchanged); only the module constants `m8.MERGE_GAP` and `m8.POST` are set per configuration. Pre-window (24 h), FA padding (24 h), lead cap and excluded-event rule unchanged.
- Thresholds are **fixed** at the m12_20 / m12_21 values (W1 11, W2 14 Markov; W1 12, W2 15 GPM), not re-selected per configuration. This isolates the scoring rule; it is stated as a limitation.
- Per configuration, rain / threshold set and group: n events, detected, missed, false alarms, FA/30 d, FA time, paired median lead W2 − W1, group ok, and the Q2′ verdict (`m8` rule as m12_20 `verdict` with W2 vs W1).

## Outputs (results/m12_22/, mirrored to artifacts/results/m12_22/)

`m12_22_sensitivity.csv`, `m12_22_gate_result.json`, `m12_22_environment.json`, `m12_22_report.md`, `reports/m12_22_report.md`.

## Gates

- G1 inputs: as m12_21 G1.
- G2 reproduction: the base configuration (24 h, 6 h) reproduces m12_21 W1/W2 detected and FA counts and the m12_21 original verdicts.

## Reading, fixed now

- If every configuration gives the base verdict in every set, the paper may say the verdicts do not change across the 9 merge/window configurations (thresholds fixed).
- Otherwise the paper must name the configurations and sets where the verdict changes.
