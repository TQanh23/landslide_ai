# m12_19 plan: debounce (persistence) rule for W1 and W2 under Markov and GPM rain

Status: plan, committed before any code is written or run. Base: branch `claude/project-thread-dni6oa` at `043249e`.
Provenance: every node, event and alarm is `SIMULATED_SENSOR`; GPM rain is `HISTORICAL_REMOTE_SENSING`. Experimental prototype; no operational claim.

## Why (post hoc)

An external review of paper `0c80909` (27/10/2026) argued that W2 fails the pre-specified rule Q2′ under GPM rain at TEST-out only because it fires many short false-alarm episodes, and that a debounce rule (alarm only after the score has stayed above threshold for several consecutive bins) is the cheapest fix that could change the reading. The paper lists debounce as untested. This step is **post hoc**: it is set after m12_8, m12_10 and m12_18 results were seen. It reports its outcome whatever it is.

## Question

Q19: with a debounce rule applied identically to W1 and W2, and thresholds re-selected on VAL under the unchanged m12_8 rule, does W2 meet Q2′ under GPM rain (m12_10 nodes), and does it still meet Q2′ under Markov rain (m12_8 nodes)?

## Design (no new simulation code)

- Nodes: regenerate exactly the m12_8 nodes (Markov; VAL, TEST_IN, TEST_OUT) and the m12_10 nodes (GPM, triangle split; VAL 2017–2018, TEST 2019–2023) with the m12_8 / m12_10 functions, unchanged. H (HGB, S1, 6 h, 60 cm) refit on the same 24 TRAIN nodes.
- Scores: `m8.rel_scores`, unchanged.
- Debounce with k bins: `a_k[t] = a[t] & a[t-1] & ... & a[t-k+1]`, where `a` is the existing `m7.alarm` output (hold-last-valid-decision unchanged); `a_k[t] = False` for t < k-1. Episodes, detection window, lead, false-alarm definition, FA time and the 6 h episode gap are unchanged.
- k ∈ {1, 3, 6} (0, 30, 60 min). k = 1 is the reproduction check; k = 3 and k = 6 are the two tested rules. No other k is tried.
- Thresholds for each k: re-selected with `m8.select_thresholds` (unchanged rule: FA ≤ 0.5/30 d and FA time ≤ 5 % on VAL; max detection, max median lead, lower FA, higher threshold).
  - Markov: on m12_8 VAL nodes → used on Markov TEST and as GPM "QV1" (thresholds kept from Markov).
  - GPM "QV2": on m12_10 VAL-VN nodes.
  - Thresholds are written to file before any TEST evaluation.
- Decision rule: `m8.q2p_verdict` (Q2′) unchanged: in both TEST groups, median paired lead W2 − W1 ≥ 1 h, detection not lower, FA ≤ W1 + 0.1 /30 d and FA time ≤ W1 + 1 point.

## Outputs (results/m12_19/, mirrored to artifacts/results/m12_19/)

- `m12_19_thresholds.json` (per k, Markov and GPM-VAL), `m12_19_warning_summary.csv` (per rain × threshold set × k × group × detector: detection, median lead, FA/30 d, FA time; paired n, median difference, verdict), `m12_19_gate_result.json`, `m12_19_environment.json`, `m12_19_report.md`, `reports/m12_19_report.md`.

## Gates

- G1 inputs: Pukrongta SHA256 and GPM files as in m12_10; noise ranges equal m12_7.
- G2 reproduction: with k = 1, thresholds equal m12_8 (Markov) and m12_10 QV2 (GPM), and TEST W1/W2 detection counts, FA counts and Q2′ verdicts equal `m12_8_warning_summary.csv` and `m12_10_warning_summary.csv` (triangle, QV1 and QV2).
- G3 debounce logic: unit checks (a k-bin run fires at its k-th bin; runs shorter than k never fire; k = 1 is identity).
- G4 order: thresholds for every k written before the first TEST evaluation (log order).

## Reading, fixed now

- If W2 meets Q2′ under GPM for any k ∈ {3, 6} with either threshold set, the paper must say the GPM "fail" depends on the absence of a debounce rule, and report which k.
- If W2 fails Q2′ under GPM for both k and both threshold sets, the paper may say the conclusion holds with a 30 or 60 min debounce rule.
- The Markov result at k = 3 and k = 6 is reported either way; if Markov also fails, say so.
- k = 3 and k = 6 are two looks; no correction for multiplicity is applied, and the paper must say this step was set after seeing the results.
