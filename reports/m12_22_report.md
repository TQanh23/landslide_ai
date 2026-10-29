# m12_22 report: W2-vs-W1 verdict across event-merge gap and detection window

Post hoc (plan `artifacts/decisions/m12_22_plan.md`). Thresholds fixed at m12_20 values. SIMULATED_SENSOR nodes; GPM rain HISTORICAL_REMOTE_SENSING. Experimental prototype; no operational claim.

Gates: G1_INPUTS PASS, G2_BASE_EQUALS_M12_21 PASS.

| Gap (h) | POST (h) | Rain, thr | Group | Events | W1 det | W2 det | W1 FA/30 d | W2 FA/30 d | n | Median diff (h) | Group ok | Verdict |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 12 | 3 | markov M | TEST_IN | 47 | 31 | 36 | 0.39 | 0.44 | 31 | 1.00 | True | W2_EARLIER |
| 12 | 3 | markov M | TEST_OUT | 48 | 34 | 38 | 0.20 | 0.14 | 32 | 1.33 | True | W2_EARLIER |
| 12 | 3 | gpm QV1 | TEST_IN | 49 | 29 | 28 | 0.56 | 0.89 | 28 | 0.00 | False | W2_NOT_EARLIER |
| 12 | 3 | gpm QV1 | TEST_OUT | 64 | 49 | 53 | 0.77 | 1.88 | 46 | 1.25 | False | W2_NOT_EARLIER |
| 12 | 3 | gpm QV2 | TEST_IN | 49 | 28 | 28 | 0.49 | 1.02 | 27 | 0.00 | False | W2_NOT_EARLIER |
| 12 | 3 | gpm QV2 | TEST_OUT | 64 | 43 | 51 | 0.65 | 1.63 | 38 | 1.25 | False | W2_NOT_EARLIER |
| 12 | 6 | markov M | TEST_IN | 47 | 35 | 37 | 0.39 | 0.44 | 34 | 1.42 | True | W2_EARLIER |
| 12 | 6 | markov M | TEST_OUT | 48 | 35 | 38 | 0.20 | 0.14 | 33 | 1.33 | True | W2_EARLIER |
| 12 | 6 | gpm QV1 | TEST_IN | 49 | 31 | 30 | 0.56 | 0.89 | 30 | 0.00 | False | W2_NOT_EARLIER |
| 12 | 6 | gpm QV1 | TEST_OUT | 64 | 49 | 53 | 0.77 | 1.88 | 46 | 1.25 | False | W2_NOT_EARLIER |
| 12 | 6 | gpm QV2 | TEST_IN | 49 | 30 | 30 | 0.49 | 1.02 | 29 | 0.00 | False | W2_NOT_EARLIER |
| 12 | 6 | gpm QV2 | TEST_OUT | 64 | 45 | 51 | 0.65 | 1.63 | 40 | 1.33 | False | W2_NOT_EARLIER |
| 12 | 12 | markov M | TEST_IN | 47 | 36 | 38 | 0.39 | 0.44 | 36 | 1.42 | True | W2_EARLIER |
| 12 | 12 | markov M | TEST_OUT | 48 | 36 | 38 | 0.20 | 0.14 | 34 | 1.42 | True | W2_EARLIER |
| 12 | 12 | gpm QV1 | TEST_IN | 49 | 31 | 31 | 0.56 | 0.89 | 30 | 0.00 | False | W2_NOT_EARLIER |
| 12 | 12 | gpm QV1 | TEST_OUT | 64 | 49 | 53 | 0.77 | 1.88 | 46 | 1.25 | False | W2_NOT_EARLIER |
| 12 | 12 | gpm QV2 | TEST_IN | 49 | 31 | 30 | 0.49 | 1.02 | 30 | 0.00 | False | W2_NOT_EARLIER |
| 12 | 12 | gpm QV2 | TEST_OUT | 64 | 45 | 52 | 0.65 | 1.63 | 41 | 1.33 | False | W2_NOT_EARLIER |
| 24 | 3 | markov M | TEST_IN | 47 | 31 | 36 | 0.39 | 0.44 | 31 | 1.00 | True | W2_EARLIER |
| 24 | 3 | markov M | TEST_OUT | 45 | 34 | 37 | 0.20 | 0.14 | 32 | 1.33 | True | W2_EARLIER |
| 24 | 3 | gpm QV1 | TEST_IN | 45 | 28 | 27 | 0.56 | 0.89 | 27 | 0.00 | False | W2_NOT_EARLIER |
| 24 | 3 | gpm QV1 | TEST_OUT | 57 | 45 | 48 | 0.77 | 1.88 | 42 | 1.58 | False | W2_NOT_EARLIER |
| 24 | 3 | gpm QV2 | TEST_IN | 45 | 27 | 27 | 0.49 | 1.02 | 26 | 0.00 | False | W2_NOT_EARLIER |
| 24 | 3 | gpm QV2 | TEST_OUT | 57 | 39 | 46 | 0.65 | 1.63 | 34 | 1.42 | False | W2_NOT_EARLIER |
| 24 | 6 | markov M | TEST_IN | 47 | 35 | 37 | 0.39 | 0.44 | 34 | 1.42 | True | W2_EARLIER |
| 24 | 6 | markov M | TEST_OUT | 45 | 35 | 37 | 0.20 | 0.14 | 33 | 1.33 | True | W2_EARLIER |
| 24 | 6 | gpm QV1 | TEST_IN | 45 | 30 | 29 | 0.56 | 0.89 | 29 | 0.00 | False | W2_NOT_EARLIER |
| 24 | 6 | gpm QV1 | TEST_OUT | 57 | 45 | 48 | 0.77 | 1.88 | 42 | 1.58 | False | W2_NOT_EARLIER |
| 24 | 6 | gpm QV2 | TEST_IN | 45 | 29 | 29 | 0.49 | 1.02 | 28 | 0.00 | False | W2_NOT_EARLIER |
| 24 | 6 | gpm QV2 | TEST_OUT | 57 | 41 | 46 | 0.65 | 1.63 | 36 | 1.58 | False | W2_NOT_EARLIER |
| 24 | 12 | markov M | TEST_IN | 47 | 36 | 38 | 0.39 | 0.44 | 36 | 1.42 | True | W2_EARLIER |
| 24 | 12 | markov M | TEST_OUT | 45 | 36 | 37 | 0.20 | 0.14 | 34 | 1.42 | True | W2_EARLIER |
| 24 | 12 | gpm QV1 | TEST_IN | 45 | 30 | 30 | 0.56 | 0.89 | 29 | 0.00 | False | W2_NOT_EARLIER |
| 24 | 12 | gpm QV1 | TEST_OUT | 57 | 45 | 48 | 0.77 | 1.88 | 42 | 1.58 | False | W2_NOT_EARLIER |
| 24 | 12 | gpm QV2 | TEST_IN | 45 | 30 | 29 | 0.49 | 1.02 | 29 | 0.00 | False | W2_NOT_EARLIER |
| 24 | 12 | gpm QV2 | TEST_OUT | 57 | 41 | 47 | 0.65 | 1.63 | 37 | 1.50 | False | W2_NOT_EARLIER |
| 48 | 3 | markov M | TEST_IN | 44 | 29 | 34 | 0.39 | 0.44 | 29 | 1.00 | True | W2_EARLIER |
| 48 | 3 | markov M | TEST_OUT | 41 | 33 | 34 | 0.20 | 0.14 | 31 | 1.33 | True | W2_EARLIER |
| 48 | 3 | gpm QV1 | TEST_IN | 41 | 27 | 26 | 0.56 | 0.89 | 26 | 0.00 | False | W2_NOT_EARLIER |
| 48 | 3 | gpm QV1 | TEST_OUT | 53 | 43 | 44 | 0.77 | 1.88 | 40 | 1.42 | False | W2_NOT_EARLIER |
| 48 | 3 | gpm QV2 | TEST_IN | 41 | 26 | 26 | 0.49 | 1.02 | 25 | 0.00 | False | W2_NOT_EARLIER |
| 48 | 3 | gpm QV2 | TEST_OUT | 53 | 38 | 42 | 0.65 | 1.63 | 33 | 1.33 | False | W2_NOT_EARLIER |
| 48 | 6 | markov M | TEST_IN | 44 | 33 | 35 | 0.39 | 0.44 | 32 | 1.42 | True | W2_EARLIER |
| 48 | 6 | markov M | TEST_OUT | 41 | 34 | 34 | 0.20 | 0.14 | 32 | 1.42 | True | W2_EARLIER |
| 48 | 6 | gpm QV1 | TEST_IN | 41 | 29 | 28 | 0.56 | 0.89 | 28 | 0.00 | False | W2_NOT_EARLIER |
| 48 | 6 | gpm QV1 | TEST_OUT | 53 | 43 | 44 | 0.77 | 1.88 | 40 | 1.42 | False | W2_NOT_EARLIER |
| 48 | 6 | gpm QV2 | TEST_IN | 41 | 28 | 28 | 0.49 | 1.02 | 27 | 0.00 | False | W2_NOT_EARLIER |
| 48 | 6 | gpm QV2 | TEST_OUT | 53 | 39 | 42 | 0.65 | 1.63 | 34 | 1.42 | False | W2_NOT_EARLIER |
| 48 | 12 | markov M | TEST_IN | 44 | 34 | 36 | 0.39 | 0.44 | 34 | 1.42 | True | W2_NOT_EARLIER |
| 48 | 12 | markov M | TEST_OUT | 41 | 35 | 34 | 0.20 | 0.14 | 33 | 1.50 | False | W2_NOT_EARLIER |
| 48 | 12 | gpm QV1 | TEST_IN | 41 | 29 | 29 | 0.56 | 0.89 | 28 | 0.00 | False | W2_NOT_EARLIER |
| 48 | 12 | gpm QV1 | TEST_OUT | 53 | 43 | 44 | 0.77 | 1.88 | 40 | 1.42 | False | W2_NOT_EARLIER |
| 48 | 12 | gpm QV2 | TEST_IN | 41 | 29 | 28 | 0.49 | 1.02 | 28 | 0.00 | False | W2_NOT_EARLIER |
| 48 | 12 | gpm QV2 | TEST_OUT | 53 | 39 | 43 | 0.65 | 1.63 | 35 | 1.33 | False | W2_NOT_EARLIER |

## Reading (fixed in the plan)

Verdict differs from the base in: 48 h/12 h markov M: W2_NOT_EARLIER.

