# m12_23 report: forecaster-vs-P0 tests with the rain site-year as unit

Post hoc (plan `artifacts/decisions/m12_23_plan.md`). SIMULATED_SENSOR; GPM rain HISTORICAL_REMOTE_SENSING. No operational claim.

Gates: G1_INPUTS PASS, G2_NODE_LABELS_EQUAL_M12_15 PASS. Clusters: 21.

| Forecaster | Pooled diff vs P0 | 95% CI (cluster boot) | Clusters better | p Holm | Label (cluster) | Label (node, m12_15) |
|---|---|---|---|---|---|---|
| P1 | 1.545 | [1.431; 1.670] | 0/21 | 1.05e-05 | WORSE_THAN_P0 | WORSE_THAN_P0 |
| Ridge | 0.078 | [0.049; 0.109] | 1/21 | 2.57e-05 | WORSE_THAN_P0 | WORSE_THAN_P0 |
| RF | 0.061 | [0.038; 0.088] | 1/21 | 0.000252 | WORSE_THAN_P0 | WORSE_THAN_P0 |
| HGB | 0.043 | [0.019; 0.072] | 4/21 | 0.00962 | WORSE_THAN_P0 | WORSE_THAN_P0 |
| XGB | 0.044 | [0.018; 0.074] | 4/21 | 0.00962 | WORSE_THAN_P0 | WORSE_THAN_P0 |
| LGBM | 0.046 | [0.021; 0.075] | 5/21 | 0.00962 | WORSE_THAN_P0 | WORSE_THAN_P0 |
| HGB-L1 | -0.030 | [-0.049; -0.008] | 12/21 | 0.358 | NO_DIFFERENCE | NO_DIFFERENCE |
| MLP | 0.104 | [0.077; 0.133] | 0/21 | 1.05e-05 | WORSE_THAN_P0 | WORSE_THAN_P0 |
| LSTM | 0.015 | [-0.013; 0.044] | 10/21 | 0.358 | NO_DIFFERENCE | NO_DIFFERENCE |
| GRU | 0.009 | [-0.022; 0.043] | 10/21 | 0.358 | NO_DIFFERENCE | NO_DIFFERENCE |
| TCN | 0.032 | [0.003; 0.064] | 8/21 | 0.0954 | NO_DIFFERENCE | NO_DIFFERENCE |

Friedman (clusters): p = 4.53e-28, CD = 3.64; mean rank P0 = 3.62; not distinguishable from best: P0, HGB-L1, LSTM, GRU, TCN.

Leave-one-site-out labels: LaiChau_001: P1 WORSE_THAN_P0, Ridge WORSE_THAN_P0, RF WORSE_THAN_P0, MLP WORSE_THAN_P0; SonLa_001: P1 WORSE_THAN_P0, Ridge WORSE_THAN_P0, RF WORSE_THAN_P0, MLP WORSE_THAN_P0; YenBai_001: P1 WORSE_THAN_P0, Ridge WORSE_THAN_P0, RF WORSE_THAN_P0, HGB WORSE_THAN_P0, XGB WORSE_THAN_P0, LGBM WORSE_THAN_P0, MLP WORSE_THAN_P0, TCN WORSE_THAN_P0

## Reading (fixed in the plan)

No forecaster is better than P0 with the site-year as unit.
Labels unchanged from m12_15.

