# m12_21 report: alarm episodes between the detection and false-alarm windows

Post hoc (plan `artifacts/decisions/m12_21_plan.md`). SIMULATED_SENSOR nodes; GPM rain HISTORICAL_REMOTE_SENSING. Experimental prototype; no operational claim.

Gates: G1_INPUTS PASS, G2_EQUALS_M12_20 PASS, G3_PARTITION PASS.

## Episode classes (per 30 node-days in brackets)

| Rain, thresholds | Group | Det | Episodes | DETECT | FA | MID_DANGER | MID_POST | Late events | FA/30 d | FA'/30 d |
|---|---|---|---|---|---|---|---|---|---|---|
| markov M | TEST_IN | W1 | 62 | 35 | 14 | 13 (0.36) | 0 (0.00) | 3/47 | 0.39 | 0.39 |
| markov M | TEST_IN | W2 | 69 | 39 | 16 | 14 (0.39) | 0 (0.00) | 2/47 | 0.44 | 0.44 |
| markov M | TEST_OUT | W1 | 49 | 37 | 7 | 5 (0.14) | 0 (0.00) | 3/45 | 0.20 | 0.20 |
| markov M | TEST_OUT | W2 | 56 | 38 | 5 | 13 (0.37) | 0 (0.00) | 1/45 | 0.14 | 0.14 |
| gpm QV1 | TEST_IN | W1 | 52 | 30 | 17 | 5 (0.16) | 0 (0.00) | 1/45 | 0.56 | 0.56 |
| gpm QV1 | TEST_IN | W2 | 69 | 30 | 27 | 12 (0.40) | 0 (0.00) | 2/45 | 0.89 | 0.89 |
| gpm QV1 | TEST_OUT | W1 | 85 | 49 | 25 | 10 (0.31) | 1 (0.03) | 2/57 | 0.77 | 0.80 |
| gpm QV1 | TEST_OUT | W2 | 142 | 54 | 61 | 24 (0.74) | 3 (0.09) | 3/57 | 1.88 | 1.97 |
| gpm QV2 | TEST_IN | W1 | 47 | 29 | 15 | 3 (0.10) | 0 (0.00) | 2/45 | 0.49 | 0.49 |
| gpm QV2 | TEST_IN | W2 | 69 | 31 | 31 | 7 (0.23) | 0 (0.00) | 1/45 | 1.02 | 1.02 |
| gpm QV2 | TEST_OUT | W1 | 71 | 42 | 21 | 7 (0.22) | 1 (0.03) | 1/57 | 0.65 | 0.68 |
| gpm QV2 | TEST_OUT | W2 | 131 | 51 | 53 | 24 (0.74) | 3 (0.09) | 4/57 | 1.63 | 1.72 |

## Q2' with FA' = FA + MID_POST (descriptive)

| Rain, thresholds | Group | n | Median diff (h) | FA ok | FA' ok | Verdict | Verdict FA' |
|---|---|---|---|---|---|---|---|
| markov M | TEST_IN | 34 | 1.42 | True | True | W2_EARLIER | W2_EARLIER |
| markov M | TEST_OUT | 33 | 1.33 | True | True | W2_EARLIER | W2_EARLIER |
| gpm QV1 | TEST_IN | 29 | 0.00 | False | False | W2_NOT_EARLIER | W2_NOT_EARLIER |
| gpm QV1 | TEST_OUT | 42 | 1.58 | False | False | W2_NOT_EARLIER | W2_NOT_EARLIER |
| gpm QV2 | TEST_IN | 28 | 0.00 | False | False | W2_NOT_EARLIER | W2_NOT_EARLIER |
| gpm QV2 | TEST_OUT | 36 | 1.58 | False | False | W2_NOT_EARLIER | W2_NOT_EARLIER |

## Reading (fixed in the plan)

Counting post-danger alarms as false alarms does not change any verdict.

