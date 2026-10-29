# m12_21 plan: alarm episodes between the detection window and the false-alarm window (W1, W2)

Status: plan, committed before any code is written or run. Base: branch `claude/project-thread-dni6oa` at `3fb884c`.
Provenance: every node, event and alarm is `SIMULATED_SENSOR`; GPM rain is `HISTORICAL_REMOTE_SENSING`. Experimental prototype; no operational claim.

## Why (post hoc)

A review of the paper (28/10/2026, "Major Revision", item 3.4) notes that the detection window ([t_c − 24 h, t_c + 6 h]) and the false-alarm window ([t_c − 24 h, t_e + 24 h)) differ, so an alarm episode can be neither a detection nor a false alarm. It asks whether this favours W1 or W2. This step is **post hoc**, set after m12_8, m12_10, m12_19 and m12_20 results were seen, and reports its outcome whatever it is.

## Question

Q21: how many W1 and W2 alarm episodes fall in the intermediate zone, and does counting the post-danger part of it as false alarms change any Q2′ verdict (Markov M; GPM QV1, QV2)?

## Design (no new simulation code)

- Nodes, scores, W1/W2 thresholds and scoring exactly as m12_20 (m12_19 at k = 1; m12_8 / m12_10 functions unchanged).
- Each alarm episode (`m8.episodes`) on a TEST node is put in one class, using all events of the node (excluded ones included, as `m8.score_events`):
  - `DETECT`: overlaps some [t_c − 24 h, t_c + 6 h];
  - `FA`: overlaps no [t_c − 24 h, t_e + 24 h) (the m12_8 false alarm);
  - `MID_DANGER`: neither, and starts at or before some t_e it overlaps (alarm starting > 6 h after onset, during the danger state);
  - `MID_POST`: neither, and starts after the danger state ended (within the 24 h tail).
- Per event (non-excluded): `LATE` = not detected but an episode starts in (t_c + 6 h, t_e]; these are already counted as misses.
- Reported per rain / threshold set / group / detector: episode counts per class and per 30 node-days, LATE count.
- Sensitivity (descriptive, does not replace any earlier verdict): FA′ = FA + MID_POST. Recompute the Q2′ FA condition (FA′ W2 ≤ FA′ W1 + 0.1 /30 d; FA time unchanged) and the resulting verdict for W2 vs W1 in each set.

## Outputs (results/m12_21/, mirrored to artifacts/results/m12_21/)

`m12_21_episode_classes.csv`, `m12_21_sensitivity.csv`, `m12_21_gate_result.json`, `m12_21_environment.json`, `m12_21_report.md`, `reports/m12_21_report.md`.

## Gates

- G1 inputs: as m12_20 G1.
- G2 reproduction: W1 detected and FA counts equal `m12_20_warning_summary.csv` (W1 rows); W2 FA counts equal m12_20 (same environment).
- G3 partition: DETECT + FA + MID_DANGER + MID_POST = number of episodes on every node and detector.

## Reading, fixed now

- If the FA′ verdict equals the original verdict in every set, the paper may say counting post-danger alarms as false alarms does not change any conclusion, giving the MID counts.
- If any verdict changes, the paper must say so for that set.
