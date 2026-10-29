# m12_19 report: debounce rule for W1 and W2

Post hoc (plan `artifacts/decisions/m12_19_plan.md`). SIMULATED_SENSOR nodes; GPM rain HISTORICAL_REMOTE_SENSING. Experimental prototype; no operational claim.

Gates: G3_DEBOUNCE_LOGIC PASS, G1_INPUTS PASS, G2_REPRODUCE_K1 FAIL, G4_THRESHOLDS_BEFORE_TEST PASS.

| Rain, thresholds | k (min) | ρ W1/W2 | Group | Det. W1→W2 | FA/30 d W1→W2 | FA time W1→W2 | Paired n | Median W2−W1 (h) | Q2′ group | Verdict |
|---|---|---|---|---|---|---|---|---|---|---|
| markov M | 0 | 11/14 | TEST_IN | 35.0/47.0→37.0/47.0 | 0.39→0.44 | 0.042→0.027 | 34.0 | 1.42 | ok | EARLIER |
| markov M | 0 | 11/14 | TEST_OUT | 35.0/45.0→37.0/45.0 | 0.20→0.14 | 0.008→0.003 | 33.0 | 1.33 | ok | EARLIER |
| gpm QV1 | 0 | 11/14 | TEST_IN | 30.0/45.0→29.0/45.0 | 0.56→0.89 | 0.074→0.047 | 29.0 | 0.0 | fail | NOT_EARLIER |
| gpm QV1 | 0 | 11/14 | TEST_OUT | 45.0/57.0→48.0/57.0 | 0.77→1.88 | 0.037→0.023 | 42.0 | 1.58 | fail | NOT_EARLIER |
| gpm QV2 | 0 | 12/15 | TEST_IN | 29.0/45.0→29.0/45.0 | 0.49→1.02 | 0.063→0.037 | 28.0 | 0.0 | fail | NOT_EARLIER |
| gpm QV2 | 0 | 12/15 | TEST_OUT | 41.0/57.0→46.0/57.0 | 0.65→1.63 | 0.028→0.017 | 36.0 | 1.58 | fail | NOT_EARLIER |
| markov M | 30 | 11/12 | TEST_IN | 35.0/47.0→37.0/47.0 | 0.44→0.47 | 0.041→0.036 | 34.0 | 2.25 | ok | EARLIER |
| markov M | 30 | 11/12 | TEST_OUT | 35.0/45.0→38.0/45.0 | 0.17→0.25 | 0.008→0.005 | 34.0 | 1.75 | ok | EARLIER |
| gpm QV1 | 30 | 11/12 | TEST_IN | 29.0/45.0→31.0/45.0 | 0.53→0.92 | 0.072→0.064 | 29.0 | 0.0 | fail | NOT_EARLIER |
| gpm QV1 | 30 | 11/12 | TEST_OUT | 45.0/57.0→52.0/57.0 | 0.74→2.00 | 0.035→0.036 | 45.0 | 1.83 | fail | NOT_EARLIER |
| gpm QV2 | 30 | 12/14 | TEST_IN | 28.0/45.0→29.0/45.0 | 0.46→0.86 | 0.062→0.044 | 27.0 | 0.0 | fail | NOT_EARLIER |
| gpm QV2 | 30 | 12/14 | TEST_OUT | 40.0/57.0→46.0/57.0 | 0.62→1.54 | 0.027→0.020 | 35.0 | 1.83 | fail | NOT_EARLIER |
| markov M | 60 | 10/11 | TEST_IN | 37.0/47.0→37.0/47.0 | 0.33→0.39 | 0.047→0.040 | 35.0 | 1.83 | ok | EARLIER |
| markov M | 60 | 10/11 | TEST_OUT | 37.0/45.0→39.0/45.0 | 0.23→0.17 | 0.010→0.006 | 36.0 | 1.67 | ok | EARLIER |
| gpm QV1 | 60 | 10/11 | TEST_IN | 30.0/45.0→30.0/45.0 | 0.59→0.86 | 0.084→0.070 | 29.0 | 0.0 | fail | NOT_EARLIER |
| gpm QV1 | 60 | 10/11 | TEST_OUT | 48.0/57.0→52.0/57.0 | 0.86→1.97 | 0.044→0.041 | 48.0 | 1.42 | fail | NOT_EARLIER |
| gpm QV2 | 60 | 12/13 | TEST_IN | 27.0/45.0→30.0/45.0 | 0.46→0.56 | 0.060→0.052 | 27.0 | 0.0 | fail | NOT_EARLIER |
| gpm QV2 | 60 | 12/13 | TEST_OUT | 39.0/57.0→46.0/57.0 | 0.55→1.42 | 0.026→0.023 | 35.0 | 1.83 | fail | NOT_EARLIER |

## Reading (fixed in the plan)

W2 fails Q2' under GPM for k = 3 and k = 6 with both threshold sets: the conclusion holds with a 30 or 60 min debounce rule.

## Gate note

G2 FAIL is explained in D2 (`artifacts/decisions/m12_19_deviations.md`): W1 reproduces m12_8/m12_10 exactly; W2 differs slightly because H is refit with scikit-learn 1.9.1 instead of 1.8.0. Debounce effects are read against the k = 1 rows of this run. k = 3 and k = 6 mean the score must stay above threshold for 3 or 6 consecutive 10-min bins (30 or 60 min).
