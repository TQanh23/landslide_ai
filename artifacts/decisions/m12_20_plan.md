# m12_20 plan: antecedent-rain threshold baseline (W0) next to W1 and W2, Markov and GPM rain

Status: plan, committed before any code is written or run. Base: branch `claude/project-thread-dni6oa` at `3858609`.
Provenance: every node, event and alarm is `SIMULATED_SENSOR`; GPM rain is `HISTORICAL_REMOTE_SENSING`. Experimental prototype; no operational claim.

## Why (post hoc)

An external review of paper `168ab05` (27/10/2026) noted that the paper compares W2 with W1 and with forecasters but not with a rain-threshold warning, the current practice. A full intensity–duration threshold needs real landslide events and cannot be fitted here. A cumulative-rain threshold, selected on VAL by the same rule as W1/W2, can. This step is **post hoc**: it is set after m12_8, m12_10, m12_18 and m12_19 results were seen. It reports its outcome whatever it is.

The same review asked for W1/W2 scored against the simulated failure time. That already exists (`m12_8_failure_descriptive.csv`, `m12_10_failure_descriptive.csv`) and is not re-run here; m12_20 adds the same descriptive table for W0.

## Question

Q20: does a cumulative-rain threshold W0, using only the node's own rain channel, detect danger states earlier than W1 with no more false alarms (the Q2′ conditions, with W0 in place of W2), under Markov rain (m12_8 nodes) and GPM rain (m12_10 nodes, triangle split)?

## Design (no new simulation code)

- Nodes, H, W1/W2 scores, thresholds for W1/W2 and all scoring: exactly as m12_19 at k = 1 (m12_8 / m12_10 functions, unchanged). W1/W2 thresholds are the m12_19 k = 1 values (Markov VAL; GPM VAL for QV2).
- Rain estimate from the measured raindrop channel only: the simulator writes `raindrop = clip(round(5 + 20·mm), 1, 100)` on wet bins and 0 on dry bins, NaN when lost. W0 inverts it: `mm̂ = max(raindrop − 5, 0) / 20` (saturates at 4.75 mm/10 min); lost bins count as 0 mm.
- W0 score: sum of `mm̂` over the trailing 72 h (432 bins, including the current bin). Alarm when score ≥ R (`m7.alarm`, unchanged). One window only; a 24 h window is reported as descriptive W0_24 and does not enter any verdict.
- Threshold grid R ∈ {5, 10, …, 300} mm (24 h window: {2, 4, …, 150} mm). Selection with `m8.pick` and the m12_8 VAL constraint (FA ≤ 0.5/30 d and FA time ≤ 5 %): max detection, max median lead, lower FA, higher threshold.
  - Markov: on m12_8 VAL nodes → used on Markov TEST and as GPM "QV1".
  - GPM "QV2": on m12_10 VAL-VN nodes.
  - Thresholds are written to file before any TEST evaluation.
- Decision rule (Q20): `m8.q2p_verdict` logic with W0 in place of W2: in both TEST groups, median paired lead W0 − W1 ≥ 1 h, detection not lower, FA ≤ W1 + 0.1 /30 d and FA time ≤ W1 + 1 point → `W0_EARLIER`, else `W0_NOT_EARLIER`. Also reported, descriptive: W2 − W0 paired, and W0 detection / lead / FA per group.
- Failure target (descriptive): W0 scored with `m7.run_detector` rules (detected if an episode starts in the 72 h before failure), next to the existing W1/W2/W3 rows.

## Outputs (results/m12_20/, mirrored to artifacts/results/m12_20/)

`m12_20_thresholds.json`, `m12_20_warning_summary.csv`, `m12_20_failure_descriptive.csv`, `m12_20_gate_result.json`, `m12_20_environment.json`, `m12_20_report.md`, `reports/m12_20_report.md`.

## Gates

- G1 inputs: as m12_19 G1.
- G2 reproduction: W1 TEST detection counts and FA counts equal `m12_19_warning_summary.csv` at k = 1 (W1 only; W2 differs by scikit-learn version, m12_19 D2).
- G3 rain estimate: on every node, `mm̂` equals the simulator rain input (clipped at 4.75 mm/bin) on non-lost bins to rounding (|error| ≤ 0.025 mm).
- G4 order: thresholds written before the first TEST evaluation (log order).

## Reading, fixed now

- If W0 meets Q20 under either rain (either threshold set for GPM), the paper must say a cumulative-rain threshold detects the danger state earlier than the moisture threshold W1 in that case.
- If W0 is not earlier than W1 under both rains, the paper may say a 72 h cumulative-rain threshold selected the same way was not earlier than W1.
- W0 vs W2 is reported either way, descriptively.
- The danger state is defined on simulated 60 cm moisture, so W1/W2 have a structural advantage over W0; the paper must say this next to any W0 result.
