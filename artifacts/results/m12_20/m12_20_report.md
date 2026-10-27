# m12_20 report: cumulative-rain threshold W0 next to W1 and W2

Post hoc (plan `artifacts/decisions/m12_20_plan.md`). SIMULATED_SENSOR nodes; GPM rain HISTORICAL_REMOTE_SENSING. Experimental prototype; no operational claim. The danger state is defined on simulated 60 cm moisture, so W1/W2 have a structural advantage over W0.

Gates: G1_INPUTS PASS, G3_RAIN_ESTIMATE PASS, G2_W1_EQUALS_M12_19 PASS, G4_THRESHOLDS_BEFORE_TEST PASS.

Thresholds (VAL): markov: W1 11, W2 14, W0 60 mm/72 h, W0_24 50 mm/24 h (no_feasible {'W1': False, 'W2': False, 'W0': False, 'W0_24': False}); gpm: W1 12, W2 15, W0 55 mm/72 h, W0_24 36 mm/24 h (no_feasible {'W1': False, 'W2': False, 'W0': False, 'W0_24': False})

## Danger-state target

| Rain, thresholds | Group | Detector | Detected | Median lead (h) | FA/30 d | FA time |
|---|---|---|---|---|---|---|
| markov M | TEST_IN | W1 | 35.0/47.0 | 3.17 | 0.39 | 0.042 |
| markov M | TEST_IN | W2 | 37.0/47.0 | 6.33 | 0.44 | 0.027 |
| markov M | TEST_IN | W0 | 30.0/47.0 | 8.33 | 0.11 | 0.018 |
| markov M | TEST_IN | W0_24 | 31.0/47.0 | 8.33 | 0.17 | 0.007 |
| markov M | TEST_OUT | W1 | 35.0/45.0 | 1.50 | 0.20 | 0.008 |
| markov M | TEST_OUT | W2 | 37.0/45.0 | 2.83 | 0.14 | 0.003 |
| markov M | TEST_OUT | W0 | 38.0/45.0 | 2.17 | 0.40 | 0.080 |
| markov M | TEST_OUT | W0_24 | 37.0/45.0 | 1.33 | 0.57 | 0.032 |
| gpm QV1 | TEST_IN | W1 | 30.0/45.0 | 10.17 | 0.56 | 0.074 |
| gpm QV1 | TEST_IN | W2 | 29.0/45.0 | 10.33 | 0.89 | 0.047 |
| gpm QV1 | TEST_IN | W0 | 14.0/45.0 | 5.92 | 0.33 | 0.024 |
| gpm QV1 | TEST_IN | W0_24 | 12.0/45.0 | 4.75 | 0.23 | 0.008 |
| gpm QV1 | TEST_OUT | W1 | 45.0/57.0 | 2.00 | 0.77 | 0.037 |
| gpm QV1 | TEST_OUT | W2 | 48.0/57.0 | 3.25 | 1.88 | 0.023 |
| gpm QV1 | TEST_OUT | W0 | 25.0/57.0 | 2.83 | 0.34 | 0.031 |
| gpm QV1 | TEST_OUT | W0_24 | 15.0/57.0 | 1.00 | 0.18 | 0.006 |
| gpm QV2 | TEST_IN | W1 | 29.0/45.0 | 9.00 | 0.49 | 0.063 |
| gpm QV2 | TEST_IN | W2 | 29.0/45.0 | 8.00 | 1.02 | 0.037 |
| gpm QV2 | TEST_IN | W0 | 17.0/45.0 | 6.50 | 0.26 | 0.033 |
| gpm QV2 | TEST_IN | W0_24 | 21.0/45.0 | 9.83 | 0.33 | 0.017 |
| gpm QV2 | TEST_OUT | W1 | 41.0/57.0 | 1.67 | 0.65 | 0.028 |
| gpm QV2 | TEST_OUT | W2 | 46.0/57.0 | 2.50 | 1.63 | 0.017 |
| gpm QV2 | TEST_OUT | W0 | 31.0/57.0 | 2.83 | 0.37 | 0.039 |
| gpm QV2 | TEST_OUT | W0_24 | 31.0/57.0 | 2.33 | 0.43 | 0.014 |

## Paired comparisons

| Rain, thresholds | Group | Pair | n | Median diff (h) | 95% CI | Group ok | Verdict | Role |
|---|---|---|---|---|---|---|---|---|
| markov M | TEST_IN | W0_vs_W1 | 21.0 | 4.00 | [0.00; 8.00] | False | W0_NOT_EARLIER | verdict |
| markov M | TEST_OUT | W0_vs_W1 | 31.0 | 0.33 | [-0.50; 0.67] | False | W0_NOT_EARLIER | verdict |
| markov M | TEST_IN | W2_vs_W0 | 24.0 | -1.17 | [-6.67; 0.67] | False | W2_NOT_EARLIER | descriptive |
| markov M | TEST_OUT | W2_vs_W0 | 33.0 | 0.83 | [0.50; 1.67] | False | W2_NOT_EARLIER | descriptive |
| markov M | TEST_IN | W0_24_vs_W1 | 23.0 | 5.50 | [2.00; 9.50] | False | W0_24_NOT_EARLIER | descriptive |
| markov M | TEST_OUT | W0_24_vs_W1 | 31.0 | 0.00 | [-0.33; 1.00] | False | W0_24_NOT_EARLIER | descriptive |
| gpm QV1 | TEST_IN | W0_vs_W1 | 13.0 | 0.00 | [-3.33; 0.83] | False | W0_NOT_EARLIER | verdict |
| gpm QV1 | TEST_OUT | W0_vs_W1 | 24.0 | 0.50 | [-2.42; 2.42] | False | W0_NOT_EARLIER | verdict |
| gpm QV1 | TEST_IN | W2_vs_W0 | 13.0 | 2.17 | [0.00; 3.17] | False | W2_NOT_EARLIER | descriptive |
| gpm QV1 | TEST_OUT | W2_vs_W0 | 24.0 | 0.75 | [-1.17; 1.67] | False | W2_NOT_EARLIER | descriptive |
| gpm QV1 | TEST_IN | W0_24_vs_W1 | 11.0 | -1.50 | [-14.17; 4.83] | False | W0_24_NOT_EARLIER | descriptive |
| gpm QV1 | TEST_OUT | W0_24_vs_W1 | 14.0 | -0.58 | [-9.17; 0.33] | False | W0_24_NOT_EARLIER | descriptive |
| gpm QV2 | TEST_IN | W0_vs_W1 | 15.0 | 0.00 | [-13.00; 1.67] | False | W0_NOT_EARLIER | verdict |
| gpm QV2 | TEST_OUT | W0_vs_W1 | 27.0 | 0.83 | [-0.17; 2.50] | False | W0_NOT_EARLIER | verdict |
| gpm QV2 | TEST_IN | W2_vs_W0 | 15.0 | 0.17 | [-1.33; 4.17] | False | W2_NOT_EARLIER | descriptive |
| gpm QV2 | TEST_OUT | W2_vs_W0 | 27.0 | 0.50 | [-0.50; 1.17] | False | W2_NOT_EARLIER | descriptive |
| gpm QV2 | TEST_IN | W0_24_vs_W1 | 18.0 | 0.83 | [-12.50; 7.83] | False | W0_24_NOT_EARLIER | descriptive |
| gpm QV2 | TEST_OUT | W0_24_vs_W1 | 26.0 | 0.58 | [-0.58; 1.83] | False | W0_24_NOT_EARLIER | descriptive |

## Failure target (descriptive, m12_7 rules)

| Rain, thresholds | Group | Detector | Detected | Median lead (h) |
|---|---|---|---|---|
| markov M | TEST_IN | W0 | 2/11 | 27.3 |
| markov M | TEST_IN | W1 | 6/11 | 27.8 |
| markov M | TEST_IN | W2 | 6/11 | 31.2 |
| markov M | TEST_OUT | W0 | 2/10 | 28.8 |
| markov M | TEST_OUT | W1 | 2/10 | 59.5 |
| markov M | TEST_OUT | W2 | 2/10 | 37.2 |
| gpm QV1 | TEST_IN | W0 | 3/13 | 44.2 |
| gpm QV1 | TEST_IN | W1 | 4/13 | 33.6 |
| gpm QV1 | TEST_IN | W2 | 3/13 | 36.8 |
| gpm QV1 | TEST_OUT | W0 | 4/14 | 40.2 |
| gpm QV1 | TEST_OUT | W1 | 6/14 | 40.4 |
| gpm QV1 | TEST_OUT | W2 | 7/14 | 55.3 |
| gpm QV2 | TEST_IN | W0 | 3/13 | 44.8 |
| gpm QV2 | TEST_IN | W1 | 3/13 | 30.8 |
| gpm QV2 | TEST_IN | W2 | 3/13 | 36.3 |
| gpm QV2 | TEST_OUT | W0 | 3/14 | 54.8 |
| gpm QV2 | TEST_OUT | W1 | 4/14 | 33.1 |
| gpm QV2 | TEST_OUT | W2 | 6/14 | 55.1 |

## Reading (fixed in the plan)

W0 is not earlier than W1 under either rain: a 72 h cumulative-rain threshold selected the same way was not earlier than W1.

