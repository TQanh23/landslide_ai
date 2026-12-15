# LandslideAI: Spatio-Temporal Landslide Early Warning System (research prototype)

A milestone-driven research codebase for landslide early warning in northern Vietnam. It pairs a spatial susceptibility layer (LSA v1.0 is **SUPERSEDED**; the WHERE layer is being rebuilt in the lsa2_x branch, see [the lsa2_1 decision record](artifacts/gates/lsa2_1_decision_record.md)) with **temporal-trigger** and **IoT sensor** research layers. The fusion, warning-engine and dashboard layers exist only as interfaces and placeholders.

> **Split on 2026-12-15:** the system part (src/, tests/, db/, Docker, dashboard) and the WHEN-side research it calls (experiments/iot, temporal/m14, fusion, dashboard, notify, pwp) continue in [`TQanh23/lews-system`](https://github.com/TQanh23/lews-system), split from this repo at `d48e7b9` with history. New system code goes there. This repo stays the archive: LSA v1/v2, NCKH, AI4CONS, notebooks, legacy data, and every commit or path cited before the split; its copy of the system code is frozen at `d48e7b9`.

> **Scope:** This is an experimental research prototype. It has **not** been field-validated and must not be used as an operational or life-safety warning system.

---

## Overview

The project separates two questions:

| Question | Layer | Where it lives |
|---|---|---|
| **WHERE** is the terrain susceptible? | LSA v1.0 (M2–M9) is SUPERSEDED; being rebuilt in the lsa2_x branch ([decision record](artifacts/gates/lsa2_1_decision_record.md)). `models/lsa/v1/` holds a legacy daily model, not LSA ([errata E4](artifacts/errata/lsa_v1_errata.md)) | `experiments/lsa/`, `experiments/lsa/v2/` |
| **WHEN** is risk rising? | Temporal EWS: event-aligned, zero-lookahead temporal validation | `experiments/temporal/m10/` |
| What do in-situ sensors say? | IoT: 10-minute sensor simulation, QC, sensor health and causal temporal features | `experiments/iot/m11/`, `src/iot/` |
| Combined risk and warning state | Fusion + warning engine (display states of a prototype) | `src/fusion/` (`fuse()` decision table, m15_1/m15_2), `experiments/fusion/m15/` |

Most of the working logic is in **standalone milestone scripts** under `experiments/`. The `src/` package holds the reusable parts: IoT ingestion, QC and health, the node simulator, the warning detectors, fusion, the dashboard and the PostgreSQL loader.

---

## Current Status

| Component | Status | Evidence |
|---|---|---|
| LSA v1.0 (M1–M9) | **FROZEN** after M9, **SUPERSEDED** by lsa2_1 (do not modify or retrain; new LSA work goes to lsa2_x). `models/lsa/v1/` holds daily single-location models, not the M6–M9 LSA model, and no fitted LSA model on M5 exists (errata E4) | `artifacts/gates/lsa2_1_decision_record.md`, `artifacts/errata/lsa_v1_errata.md` |
| LSA v2 shortcut probe (lsa2_1) | **CLOSED** | `experiments/lsa/v2/`, `artifacts/gates/lsa2_1_gate_result.json` |
| Temporal validation (M10–M10.6) | **CLOSED**, with limited scope (2017 and 2023 event horizons only) | `results/m10_6/m10_6_claim_scope.csv` |
| IoT simulation + QC contract (M11–M11.6) | **CLOSED**; interface frozen and handed off to M12 | `results/m11_6/m11_6_gate_result.json`, `results/m11_6/m11_6_m12_handoff_contract.md` |
| M12 physical-node ingestion | **IN PROGRESS**; m12_1 done (QC/health port + tests); m12_6 done (sensor contract v2, payload v2, ingestion pipeline, run on a simulated LoRa replay of the Pukrongta data); m12_28 done (G1–G5 PASS): pre-registered calibration of the QC STUCK rule (window W × coverage c, 12 pairs) on Pukrongta with injected stuck faults is `NOT_CALIBRATED` (only W = 24 h keeps false STUCK ≤ 1 %, and its 24 h stuck recall is 0.28–0.39 < 0.8), so `src/` and `PLACEHOLDER_UNCALIBRATED` are unchanged; m12_30 done (official run kept; G3 FAIL from clock resolution, PASS on the execution-order recheck, D5/D6): with exact equality (rolling max == min) instead of the residue-prone rolling variance, Q30 is `PARTIAL` (direction B only, A `NO_CANDIDATE`), giving the optional `CALIBRATED_THIRD_PARTY_M12_30` (STUCK 24 h, c 1.0, exact; R24 0.86–0.92 with a median latency of about 23 h), which lowers S1 `NODE_DEGRADED` from 56.5 % to 7.5 %; no lab hardware yet (G-lab not met) | `artifacts/gates/m12_1_gate_result.json`, `artifacts/gates/m12_6_gate_result.json`, `artifacts/gates/m12_28_gate_result.json`, `reports/m12_28_report.md`, `artifacts/gates/m12_30_gate_result.json`, `reports/m12_30_report.md` |
| M13 simulator and node detectors in `src/` | **m13_1 done** (G1–G5 PASS): the m12_14 node simulator (`src/iot/simulator/`, value-for-value equal to the script with the same seeds) and the W1/W3 detectors (`src/temporal/warning/detectors.py`) are in `src/`; output passes the m12_6 pipeline; replay scenario `MCC_2017-08-02` (simulated nodes, GPM rain). W2 forecasters not ported. **m13_2 done** (G1–G5 PASS): ensemble replay of `MCC_2017-08-02` (64 simulated nodes, GPM rain); Q13_2b `SPLIT_SENSITIVE` (triangle vs uniform24h, max daily Δp_danger 0.19); post-hoc addendum: the bucket model responds to rain intensity only through runoff. **m13_3 run** (G4, G5 FAIL; G0–G3, G6 PASS): LEWS-Sim v1, one simulated dataset (693 series, all `SIMULATED_SENSOR`) from simulated nodes (51), the pwp3_1 HYDRUS columns (635, by reference) and a re-implementation of Hoang Khac Anh Nhat's soil-box M1–M5 (6 scenarios, matches his code within 2e-14); G4 fails on 259 ψ ≥ 0 cells in 26 hysteresis columns (D18), G5 on a test bug fixed after the run (D17). Built for system tests and in-simulation baselines only; no model trained. | `artifacts/gates/m13_1_gate_result.json`, `reports/m13_1_report.md`, `artifacts/gates/m13_2_gate_result.json`, `reports/m13_2_report.md`, `reports/m13_2_report_addendum.md`, `artifacts/gates/m13_3_gate_result.json`, `reports/m13_3_report.md`, `artifacts/results/m13_3/` |
| M14 temporal trigger models | **IN PROGRESS** (m14_1: HYDRUS-1D cross-check of T\*; m14_2: infinite-slope FS with suction stress on HYDRUS-1D, two 2017 Yen Bai events. Main config B2′(150): Q14_2a `BELOW`, Q14_2b `PARTIAL` (TT hit, MCC missed); G1 FAIL (GPM re-download, D17). Model FS, not a landslide forecast; m14_3: W1 and a near-saturation rule WS on virtual sensors against the m14_2 FS < 1 truth: Q14_3a `W1_BLIND` (EVAL median detection 0.00), Q14_3b `WS_NOT_SELECTED` (no κ with ≤ 1.0 false alarms / 30 days on SELECT); G1-G5 PASS. Model failure, not a real landslide; m14_4: sensor at slip depth (WSz) and WS gated by 72 h GPM rain (WSR): Q14_4a `NO_CANDIDATE`, Q14_4b `PASS` (WSR κ = 1, r = 80 mm; EVAL detection 0.74, 0.36 false alarms / 30 days); G4 FAIL from clock resolution (D7, run kept). Model FS, not a validated installation recommendation; m14_5: ML forecast of FS < 1 on the virtual nodes (HGB on 21 causal features of the 20/40/60 cm channels and rain; TRAIN = new HYDRUS runs 2010–2016). Q14_5a `AI_BETTER` (EVAL detection 1.00 vs WSR 0.74, paired +0.15, 0.53 vs 0.36 false alarms / 30 days; same gain with 60 cm + rain only, and none on noiseless series), Q14_5b `NOT_TRANSFER` (Carsel–Parrish held out: ratio 0.40); G1–G6 PASS. Upper bound inside the simulation, not performance on measured data; m14_5a (descriptive appendix written after EVAL, verdict unchanged): the gain does not repeat on SELECT (pooled detection HGB 0.33 vs WSR 0.38) and vanishes without sensor noise (0.59 vs 0.60); HGB fires in more, shorter episodes (1049 vs 778 on EVAL), so WSR stays the main rule; the AI gains of m14_5 and m14_6 rest on daily rain spread evenly over 24 h, which tells the model the day's total in the first UTC hour: see the errata [m14_rain_shortcut](artifacts/errata/m14_rain_shortcut.md), re-checked in m14_7; m14_7: the m14_6 comparison on CONFIRM 2001–2009, 2024, 2025 with the rain within the day from IMERG V07 30 min and the m14_6 daily totals; HGB and RF retrained on TRAIN with this rain. Q14_7a `AI_EARLIER_CONFIRMED` through RF only, at the edge (ΔE_12 +0.0502 vs the +0.05 bound; lead median 6.0 h vs WSR 6.5 h, so more episodes caught at the same false-alarm rate, not earlier warning), HGB `EARLY_NOT_BETTER`; Q14_7b `NOT_REPLICATED`; gate L1 met (detections starting in the first UTC hour: HGB 8.3 %, RF 7.4 %, vs 67.5 % for HGB in m14_6). With real rain within the day the HGB lead median falls from 20 h to 5 h. R1 FAIL on the first rain download (projection, D12), PASS after a one-line fix (D13); G1–G6 PASS; 6/198 CONFIRM HYDRUS runs did not converge and were dropped. Upper bound inside the simulation, WSR stays the main rule; m14_8: the m14_7 CONFIRM results in the supervisor's table format (event recall, lead, false alarms, stable node-seasons with false alarms, and per-sample AUROC, PR-AUC, precision, recall, F1), no new training. One-variable rules (6/24/72 h rain, 60 cm moisture) chosen on SELECT with the AI's rule; best rule B* = 6 h rain ≥ 36.9 mm. Q14_8a: RF early `BEATS_RULES` (ΔD +0.104, 97.5 % CI by run +0.041 … +0.172), WSR and HGB early `NOT_BETTER_THAN_RULES` (WSR ΔD −0.012, CI −0.085 … +0.071). High AI level (FA ≤ half of WSR on SELECT): RF D 0.54 at 0.27 false alarms / 30 days. Per-sample metrics are secondary; G1–G5 PASS, the m14_7 counts are reproduced value for value; m14_9: SHAP feasibility (TreeExplainer) on the saved m14_5–m14_7 models, no training. Retrospective check of the 0h UTC rain shortcut found earlier by the m14_6 start-hour analysis: Q14_9a `SHORTCUT_VISIBLE` (A1 hour-0 onsets: rain_1h share 0.88, flip 0.99; RF6: 0.95, 0.99), Q14_9b `CONTRAST_CONFIRMED` (hourly-rain R7 0.35, H7 0.21 ≤ 0.44); fixed-template R7 explanation sentences (no LLM), not wired into the dashboard; G1–G4 PASS; m14_10: side branch, the main result stays m14_7 on the measured series. Same HYDRUS, rain, seeds and rule a at three sensor levels: M (measured), S1 (no faults: 100θ + offset0 + AR(1), rounded) and S0 (perfect 100θ); WSR re-selected on the 12-cell m14_4 grid per level, HGB / RF retrained per level, RR = RF on rain only. Q14_10a `S1_AI_EARLIER_NOT_CONFIRMED`; Q14_10b `S0_AI_EARLIER_CONFIRMED` (RF on S0 vs WSR κ 0 r 80: ΔE_12 +0.121, 97.5 % CI by run +0.061 … +0.183; only with a perfect sensor, and the S0 RF gives 4.15 false alarms / 30 days on measured series); Q14_10c `MOISTURE_ADDS_NOTHING` (RF − RR on S0, ΔD +0.036, cell CI −0.009 … +0.077). Price of faults for WSR at the same alarm budget: ΔD +0.077 (S1 − M); simulated sensors only; G1–G5 PASS) | `config/model_config.yaml` (`temporal_ews_v1: UNDER_DEVELOPMENT`), `reports/m14_2_report.md`, `reports/m14_3_report.md`, `reports/m14_4_report.md`, `reports/m14_5_report.md`, `reports/m14_5a_report.md`, `reports/m14_7_report.md`, `artifacts/gates/m14_7_gate_result.json`, `reports/m14_8_report.md`, `artifacts/gates/m14_8_gate_result.json`, `reports/m14_9_report.md`, `artifacts/gates/m14_9_gate_result.json`, `reports/m14_10_report.md`, `artifacts/gates/m14_10_gate_result.json` |
| M15 fusion | **m15_1 done** (G1–G4 PASS): technical check of the fusion of the lsa2_8 class map with the node temporal class (W1, W3, health). `src/fusion/spatial_temporal/spatial_lookup.py` (lsa2_8 rasters, SHA256 vs manifest), `fuse()` decision table in `matrix_fusion.py` (health first: a degraded node is `NODE_DEGRADED`, never `NORMAL`; W3 → at least `WARNING`), `src/fusion/warning/node_state.py`; `config/warning_config.yaml` now LSA v2 with neutral display actions. S1 nodes at 3 sites: 56.5% of bins `NODE_DEGRADED` (QC `STUCK` on 60 cm). **m15_2 done** (G1–G5 PASS, Q15_2b `WSR_VISIBLE`): WSR (m14_4, κ = 1, r = 80 mm) ported to `detectors.py` (`ws_score`, `rain_sum`, `wsr`, value for value equal to m14_3/m14_4) and `node_temporal_states(rain_mm, wsr, moisture_rule="wsr")` (Medium = WSR; missing rain → `NODE_DEGRADED`; default = m15_1). On the m14_2 main-config HYDRUS replay, WSR is on before all 4 model FS < 1 episodes and none is fully masked, but only 35–38% of WSR-on bins are `health_ok` (QC `STUCK` on 60 cm). Illustrative thresholds, model truth, no warning skill assessed. | `artifacts/gates/m15_1_gate_result.json`, `reports/m15_1_report.md`, `artifacts/results/m15_1/m15_1_fused_timeline.parquet`, `artifacts/gates/m15_2_gate_result.json`, `reports/m15_2_report.md`, `artifacts/results/m15_2/` |
| M16 system / dashboard | **m16_1 done** (G1–G7 PASS): data pack for the test dashboard, built from the existing chain (no new thresholds): 3 scenarios (`TT_2017` HYDRUS replay at 3 lsa2_8 class pixels near the Tram Tau centre, `MCC_S1`, `PUKRONGTA`) × 2 QC dicts (`PLACEHOLDER_UNCALIBRATED`, `CALIBRATED_THIRD_PARTY_M12_30`) × 2 rules (`wsr`, `w1`); timeline (697 366 rows), model FS truth, sites GeoJSON, lsa2_8 map PNG in WGS84, episodes, replay milestones. Reproduces m15_2 case A, the m12_30 reruns and m12_6. Fused levels are display states of a prototype; the truth is model FS < 1. **m16_2 done** (G1–G6 PASS): local Streamlit + Folium + Plotly test dashboard (`streamlit run src/dashboard/app.py`, extra `dashboard`), 4 pages (map, node, TT 10/2017 replay, about), reads only the m16_1 pack (SHA256-checked), recomputes nothing; no CDN or tile service (Leaflet/jQuery vendored); every page opens in ≤ 5 s after the app start. Display states of a prototype, not warnings. **m16_4** (G1–G3, G5, G6 PASS; **G4 FAIL**): PostgreSQL 16 copy of the m16_1 pack (15 normalized tables, composite FKs, CHECK lists tested against their sources, `v_node_timeline` = the pack's 42 columns, ERD and data dictionary from `COMMENT ON`), a repository layer (`LEWS_DB_URL` set → PostgreSQL over a read-only connection, else parquet as m16_2; 20/20 slices equal cell for cell) and `docker compose up -d --build` (db, loader, dashboard; ports on 127.0.0.1 only). G4: map, node and replay pages take 5.2–6.4 s in PostgreSQL mode (limit 5 s; parquet 3.3–4.7 s on the same run). **m16_4 A1** (label **`UNDETERMINED`**; G1–G3 PASS, **G4 FAIL**, G5 FAIL, G6 FAIL then PASS after `shm_size`): one pre-registered change, the materialized view `mv_node_part` (node part of `v_node_timeline`, refreshed in every load); measured once more, node 5.35 s and replay 5.32 s in PostgreSQL mode (map 4.92 s, about 2.55 s), still over 5 s; `TT_2017` slice 1.4–2.1 s → about 1.2–1.3 s; no further optimisation. `shm_size: 256mb` for `db` fixes a reload in Docker (parallel `REFRESH` ran out of the 64 MB `/dev/shm`). **m16_5** (label **`M16_5_FAIL`**; G1–G5 PASS, G6 FAIL, G7 FAIL): the m14_5 HGB (5 seeds, τ i = 27) run in shadow mode on node `HYD_TT_2017_k0` of `TT_2017` only, next to WSR: node-page switch "Hiện HGB chạy song song" (off by default), WSR/HGB lead on the replay page, verdict quoted on the about page; HGB never enters `fuse()` or the levels, WSR stays the main rule. p and alarm reproduce m14_5 exactly (0 difference); `004_model_score.sql` (`model`, `model_score`); pages ≤ 3.7 s with the switch on. G6 fails only on the m16_4 test that lists exactly migrations 001–003 (kept unchanged, D2); G7 also on two out-of-memory `tests/pwp` failures (diagnostic rerun clean). Descriptive, one node, one season: HGB lead 21 h, WSR 8.8 h at t_FS | `artifacts/gates/m16_5_gate_result.json`, `reports/m16_5_report.md`, `artifacts/results/m16_5/`, `artifacts/gates/m16_4_gate_result.json`, `reports/m16_4_report.md`, `artifacts/results/m16_4/`, `artifacts/gates/m16_4a1_gate_result.json`, `reports/m16_4a1_report.md`, `artifacts/results/m16_4a1/`, `artifacts/gates/m16_1_gate_result.json`, `reports/m16_1_report.md`, `artifacts/results/m16_1/`, `artifacts/gates/m16_2_gate_result.json`, `reports/m16_2_report.md`, `artifacts/results/m16_2/` |
| Firmware | **DOCUMENTATION ONLY**; `firmware/physical_node/README.md` | — |

The authoritative machine-readable status is [config/project.yaml](config/project.yaml).

---

## Architecture

M2–M11 run as milestone scripts. M12–M16 run in `src/` on simulated and third-party sensor data; no lab node, firmware or field validation exists:

```text
Remote sensing + landslide inventory (satelite_data/data/, data/)
        │
        ▼
M2  temporal admissibility / event-sample crosswalk
M3  source extraction (Google Earth Engine) + feature reconstruction   ← needs GEE for some steps
M4  reconstruction QA                        (outputs only; no script in repo)
M5  temporally valid dataset  ──► results/m5/temporally_valid_dataset.parquet  [FROZEN]
M6–M9  locked ExtraTrees spatial CV, audits, robustness, attribution
        │
        ▼
LSA v1.0 SUPERSEDED (lsa2_1; WHERE rebuilt in lsa2_x) · models/lsa/v1/*.joblib = legacy daily model, not LSA (errata E4)  [FROZEN]
        │
        ├──► M10  temporal validation on event-aligned data (2017, 2023 horizons)
        │
M11 IoT: synthetic scenarios → per-sensor QC → sensor health → causal temporal features
        │
        ▼
M12 ingestion, QC, health (src/iot) → M13/M14 node simulator, HYDRUS replay, W1/W3/WSR detectors (src/temporal)
  → M15 fuse() with the lsa2_8 class map (src/fusion) → M16 data pack, PostgreSQL, Streamlit test dashboard (src/db, src/dashboard)
─────────────── not built: lab sensor nodes, firmware, field validation ───────────────
```

---

## Repository Structure

```text
landslide_ai/
├── README.md, CLAUDE.md
├── requirements.txt           # full research dependency set
├── pyproject.toml             # installable `src` package + optional extras (dev, cv, physics)
├── .env.example               # API key / service placeholders
├── config/                    # project status, data sources, contracts, sensor schema, warning config
├── src/                       # reusable package
│   ├── lsa/                   #   legacy daily-model loader (not LSA, errata E4), shared spatial CV
│   ├── temporal/warning/      #   W1, W3, WSR detectors
│   ├── iot/                   #   payload codec, ingestion, QC, health, causal features, simulator, pipeline
│   ├── fusion/                #   fuse() decision table, spatial lookup, node temporal state
│   ├── dashboard/             #   Streamlit test dashboard (m16_2, m16_5)
│   ├── db/                    #   PostgreSQL copy of the m16_1 pack (m16_4)
│   └── notify/                #   test notifications to the operator: Zalo Bot / SMS Gateway, dry-run by default (m16_10)
├── experiments/               # milestone scripts (the real pipeline)
│   ├── lsa/m2 … m9/
│   ├── temporal/m10/
│   ├── iot/m11/
│   ├── auxiliary/computer_vision/   # DenseNet-121 segmentation notebooks
│   ├── iot/m12/, iot/m13/     # m12_x scripts; m13_1 port gates, fixture and config builders
│   ├── temporal/m14/, fusion/m15/, dashboard/m16/   # m14_x trigger studies, m15 fusion, m16 pack/dashboard/DB gates
│   └── pwp/                   # pore-water-pressure soft-sensor studies (pwp1–pwp3)
├── models/lsa/v1/             # FROZEN legacy daily single-point models + manifest (not LSA; errata E4)
├── artifacts/                 # contracts, schemas, gate files, migration hash manifest
├── notebooks/                 # exploration/crawling, lsa, iot notebooks
├── data/                      # raw/, external/, interim/, processed/, m3_6*/  (gitignored)
├── results/                   # per-milestone outputs (gitignored)
├── reports/                   # milestone markdown reports (gitignored)
├── scratch/                   # verification helpers (integrity check, src smoke test)
├── archive/legacy/            # superseded one-off scripts
├── dashboard/, firmware/      # documentation only
└── HN_data/, LSA_ensemble/, satelite_data/, sapa_data/, wsn_data/, image_data/,
    video_data/, trained_models/, shap_outputs/, prepared_data/, manifests/
                               # pre-reorganization directories (see note below)
```

| Directory | Purpose |
|---|---|
| `experiments/` | One script per milestone step. Each script is standalone: it reads earlier results and writes `results/<milestone>/`. |
| `config/` | Contracts and settings (see [Configuration](#configuration)). |
| `models/lsa/v1/` | Frozen `.joblib` models (ExtraTrees, XGBoost, LightGBM, RF, LogReg plus scaler), `lsa_v1_manifest.json`, `frozen_config.json`, test predictions. These are daily single-location models (50 features) copied from `trained_models/`, not an LSA model ([errata E4](artifacts/errata/lsa_v1_errata.md)). |
| `artifacts/` | Mirrored contracts (`contracts/`), schemas, M8/M9 gate files, `hashes/migration_manifest.json`. |
| `results/` | Milestone outputs in a **flat** layout (`results/m5/`, `results/m11_6/`, …). The layered `results/lsa/`, `results/temporal/` and `results/iot/` folders are copies made during the 2026-09-24 reorganization; scripts do not read them. `results/lsa/explainability/` holds the SHAP outputs. |
| `reports/` | Markdown reports for M2–M9 (flat, with copies in `reports/lsa/`) plus `repository_reorganization_report.md`. M10/M11 reports sit inside `results/m10*/`. |

**Notes on duplicates and legacy paths:**
- `satelite_data/data/` is still a **live input**. The M2, M3, M5 and M10.5 scripts read `satelite_data/data/master_dataset/YenBai_LSA_spatial_dataset.csv` and `satelite_data/data/landslide_inventory/...` from there. Do not delete it.

---

## Requirements

| Requirement | Detail |
|---|---|
| OS | Developed on Windows (PowerShell). Scripts are plain Python and use forward-slash relative paths. |
| Python | `>=3.10` (pyproject); the existing `.venv` uses Python 3.12 |
| Core libraries | numpy, pandas, pyarrow, scipy, scikit-learn, xgboost, lightgbm, joblib, shap, pyyaml, geopandas |
| Remote-sensing extraction (M3 only) | `earthengine-api`, `geemap`, plus an authenticated Google Earth Engine account |
| Notebooks / auxiliary | torch, torchvision, segmentation-models-pytorch, opencv, labelme (CV notebooks); openmeteo-requests, requests-cache (weather notebooks); landlab (planned physics work) |
| Database and Docker (m16_4) | PostgreSQL 16 (`psycopg[binary]` 3.3.8, SQLAlchemy 2.1.8 Core; extra `db`), Docker Compose (`postgres:16.15`, `python:3.12.16-slim`). Optional: without `LEWS_DB_URL` the dashboard reads the parquet pack. |
| Not used | No Node.js, web framework or REST API. FastAPI is mentioned in `dashboard/` READMEs but is not installed or used. |

---

## Quickstart

There is **no single end-to-end command**. The shortest path to seeing the project work is to verify the frozen artifacts, load the frozen model, and run the `src` smoke test.

**1. Clone and create the environment (PowerShell)**

```powershell
git clone https://github.com/TQanh23/landslide_ai.git
cd landslide_ai
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

On Linux/macOS, activate with `source .venv/bin/activate` instead.

**2. (Optional) Configure environment variables.** You only need these for data crawling or extraction:

```powershell
Copy-Item .env.example .env   # then fill in values
```

**3. Get the data.** `data/`, `results/`, `reports/`, `*.joblib` and `image_data/` are **gitignored**, so a fresh clone does not contain the datasets, the milestone results or the frozen model files. Obtain them from the project maintainers. The commands below assume a populated working copy.

**4. Verify the installation and frozen artifacts** (run from the repo root):

```powershell
python scratch/verify_frozen_integrity.py   # SHA256 check against scratch/baseline_hashes.json
python scratch/test_src_imports.py          # smoke test: models/lsa/v1 manifest integrity (legacy daily model, not LSA), IoT simulator, fusion logic
```

Expected final lines: `ALL FROZEN ARTIFACT CHECKS PASSED PERFECTLY!` and `ALL SRC MODULE IMPORT & FUNCTIONAL TESTS PASSED!`.

**5. Minimal example: load the frozen `models/lsa/v1` model and the frozen dataset**

The loaded model is the daily single-location model in `models/lsa/v1/` (50 features, threshold 0.0555), not an LSA susceptibility model; it cannot score M5 rows ([errata E4](artifacts/errata/lsa_v1_errata.md)).

```powershell
python -c "from src.lsa.model.frozen_loader import load_lsa_manifest, load_frozen_lsa; m = load_lsa_manifest(); print(m['primary_model'], m['primary_threshold']); print(type(load_frozen_lsa('extra_trees')))"
python -c "import pandas as pd; print(pd.read_parquet('results/m5/temporally_valid_dataset.parquet').shape)"
```

**6. Find outputs.** Browse `results/m9/` (the final LSA gate and report), `results/m10_6/` (temporal claim scope) and `results/m11_6/` (the IoT contracts handed off to M12).

---

## Configuration

| File | Contents | Safe to change? |
|---|---|---|
| [config/project.yaml](config/project.yaml) | Project metadata, layer status, provenance categories | Update the status fields when milestones close |
| [config/temporal_validity_contract.yaml](config/temporal_validity_contract.yaml) | M5–M9 contract **read by the milestone scripts** (cutoff rule, negative policy, seeds) | **No: frozen** |
| [config/temporal_contract.yaml](config/temporal_contract.yaml) | The same rules plus lag windows and leakage controls for forward work | Lag/leakage sections only; the core rules are inherited from the frozen contract |
| [config/sensor_schema.yaml](config/sensor_schema.yaml) | M11 sensor contract: 10-min sampling, ISO-8601 UTC, fields, valid ranges | Extend only in a new milestone |
| [config/data_sources.yaml](config/data_sources.yaml) | Data source catalog, directories, provenance labels | Yes, when adding sources |
| [config/model_config.yaml](config/model_config.yaml) | LSA v1 (frozen) and temporal/fusion model settings | `lsa_v1` section: no |
| [config/warning_config.yaml](config/warning_config.yaml) | Display levels, fusion matrix, W3 override, WSR parameters (the matrix in `fuse()` must equal it, checked by `tests/fusion/`; WSR parameters read by the m15/m16 scripts and the dashboard) | Only in a milestone |
| `.env` (from [.env.example](.env.example)) | `OPENWEATHER_API_KEY`, `EARTH_ENGINE_SERVICE_ACCOUNT`, `EARTH_ENGINE_PRIVATE_KEY_PATH`, `LORAWAN_SERVER_*`, `ALERT_WEBHOOK_URL` | Local only; never commit |

- **Seeds.** The LSA/temporal evaluation uses the fixed seeds `[17, 29, 41, 53, 67]`. The M11 simulator scenarios use seed `2026`.
- **Command-line arguments.** Milestone scripts take none; paths and parameters are hard-coded constants at the top of each script.

---

## Main Workflows

All scripts must be run **from the repository root**, because they use relative paths like `results/m5/...`.

> ⚠️ Re-running a milestone script **overwrites** its `results/<milestone>/` folder. For closed milestones (M2–M11.6), those folders are the recorded evidence. Only re-run into a copy, or deliberately as a reproduction.

| Workflow | Command | Output |
|---|---|---|
| Verify frozen artifacts | `python scratch/verify_frozen_integrity.py` | Console PASS/FAIL |
| `src` smoke test | `python scratch/test_src_imports.py` | Console PASS/FAIL |
| Generate a synthetic node stream (in memory) | `python -c "from src.iot.simulator.node_simulator import generate_simulated_node_stream as g; print(g('Node1','2026-09-24T00:00:00Z',periods=6))"` | DataFrame tagged `SIMULATED_SENSOR` |
| Fusion decision table (m15_1) | `python -c "from src.fusion.spatial_temporal.matrix_fusion import fuse; print(fuse('High','Medium',False,True))"` | `WARNING` |
| M11 IoT simulation (5 scenarios, QC, health, features) | `python experiments/iot/m11/run_m11_simulation.py` | `results/m11/` |
| M11 closure / contracts | `python experiments/iot/m11/run_m11_6_closure.py` | `results/m11_6/` |
| M10 temporal validation | `python experiments/temporal/m10/run_m10_temporal_validation.py` | `results/m10/` |
| M6 LSA spatial CV (locked) | `python experiments/lsa/m6/run_m6_model_evaluation.py` | `results/m6/` |
| M9 attribution experiment | `python experiments/lsa/m9/run_m9_attribution_experiment.py` | `results/m9/` |

The fusion example returns `WARNING`. `fuse(spatial, temporal, w3_active, health_ok)` is the only rule that turns classes into a level; a node whose health is not OK gives `NODE_DEGRADED`, never `NORMAL`.

M3 extraction scripts (`run_m3_6_batch_extraction.py`, `run_m3_6_s2_*.py`, `run_m3_6_recovery_ee.py`, `run_m3_6_smoke_test.py`, `generate_m3_5_audit.py`, `debug_s2.py`) call `ee.Initialize()` and need an authenticated Google Earth Engine account.

---

## Project / Milestone Map

Scripts are listed in execution order within each milestone. Paths are relative to `experiments/`.

| Milestone | Purpose | Scripts | Main input | Main output | Status |
|---|---|---|---|---|---|
| M1 | — | none in repo (`lsa/m1/` empty) | — | — | — |
| M2 / M2.5 | Temporal admissibility, event↔sample crosswalk, methodology decision | `lsa/m2/run_m2.py` | `satelite_data/data/{master_dataset,era5_land_csv,sentinel2_csv,landslide_inventory}` | `results/m2/event_sample_crosswalk.csv`, `results/m2_5/` | Closed |
| M3 | Source recovery, GEE extraction, merging, feature reconstruction and audits | `lsa/m3/run_m3.py`, `generate_m3_5_audit.py`, `run_m3_6_*`, `create_era5_audit.py`, `run_m3_7_preflight_audit*.py`, `run_m3_7_aggregation.py`, `run_m3_7_1_*` | `results/m2/`, GEE | `data/m3_6*/raw/`, `results/m3*/` (`results/m3_7/dynamic_features.parquet`) | Closed |
| M4 | Reconstruction QA | none in repo (`lsa/m4/` empty) | — | `results/m4_reconstruction_qa/` | Closed (outputs only) |
| M5 | Temporally valid dataset construction | `lsa/m5/run_m5_dataset_construction.py` | `results/m2`, `results/m3_7`, contract | `results/m5/temporally_valid_dataset.parquet` | **FROZEN** |
| M6 | Locked ExtraTrees, 5-fold spatial CV × 5 seeds | `lsa/m6/run_m6_model_evaluation.py` | M5 dataset | `results/m6/` (OOF predictions, fold results) | Closed |
| M7 | Performance plausibility and leakage audit | `lsa/m7/run_m7_performance_audit.py` | `results/m5`, `results/m6` | `results/m7/` | Closed |
| M8 | Controlled robustness experiment | `lsa/m8/run_m8_robustness_experiment.py` | M5, M6 | `results/m8/`, `artifacts/gates/m8_gate_result.json` | Closed |
| M9 | Dynamic-predictor attribution; LSA freeze | `lsa/m9/run_m9_attribution_experiment.py`, then `generate_m9_report_and_manifest.py` | M5, M8 | `results/m9/`, `artifacts/gates/m9_gate_result.json` | **FROZEN**, **SUPERSEDED** by lsa2_1 ([errata](artifacts/errata/lsa_v1_errata.md)) |
| M10 | Temporal validation (event-aligned, zero-lookahead) | `temporal/m10/run_m10_temporal_validation.py` | M5, M8 CV manifest, `data/m3_6_corrected/raw/` | `results/m10/` | Closed |
| M10.1 | Event-holdout dataset | none in repo | — | `results/m10_1/` (read by M10.2–M10.4) | Closed (outputs only) |
| M10.2–M10.6 | Audit, diagnosis, event horizons, data expansion, closure | `run_m10_2_audit.py`, `run_m10_3_diagnosis.py`, `run_m10_4.py`, `run_m10_5_data_expansion.py`, `run_m10_5_1_audit.py`, `run_m10_5_2_audit.py`, `run_m10_6_closure.py` | `results/m10*/` | `results/m10_2/` … `results/m10_6/` | Closed |
| M11 | IoT simulation, QC, health, temporal features | `iot/m11/run_m11_simulation.py` | none (synthetic) | `results/m11/` | Closed |
| M11.1–M11.6 | Audit/correction cycles, NaN-aware reproducibility, interface freeze | `run_m11_1_audit.py`, `run_m11_2_correction.py`, `run_m11_3_audit.py`, `run_m11_4_correction.py`, `run_m11_5_audit.py`, `run_m11_5_1_audit.py`, `run_m11_5_2_audit.py`, `run_m11_6_closure.py` | preceding `results/m11*/` | `results/m11_1/` … `results/m11_6/` | Closed |
| M12–M16 | Ingestion and QC calibration, simulator and detectors, trigger studies, fusion, data pack, dashboard, PostgreSQL | `iot/m12/`, `iot/m13/`, `temporal/m14/`, `fusion/m15/`, `dashboard/m16/` | M11 contracts, GPM, HYDRUS-1D, lsa2_8 map, Pukrongta | `results/m12_*` … `results/m16_*`, `artifacts/gates/` | In progress (see [Current Status](#current-status)) |

---

## Data

| Category | Location | Format | Provenance tag |
|---|---|---|---|
| LSA spatial dataset + remote sensing (used by scripts) | `satelite_data/data/` (`master_dataset/`, `era5_land_csv/`, `gpm_imerg_csv/`, `sentinel2_csv/`, `srtm_terrain_csv/`, `landslide_inventory/`) | CSV | `HISTORICAL_REMOTE_SENSING` / `HISTORICAL_EVENT` |
| External sources (reorganized copies) | `data/external/{dem,era5,gpm,sentinel,inventory}/` | CSV, GeoTIFF | `HISTORICAL_REMOTE_SENSING` / `HISTORICAL_EVENT` |
| GEE extraction chunks (M3.6) | `data/m3_6/raw/`, `data/m3_6_corrected/raw/` | CSV | `HISTORICAL_REMOTE_SENSING` |
| Frozen dataset | `results/m5/temporally_valid_dataset.parquet` (SHA256 `9051c8df…d711`) | Parquet | — |
| Frozen train/val/test partitions | `data/processed/lsa/` (`train.csv`, `val.csv`, `test.csv`, `feature_groups.json`); byte-identical to `prepared_data/`, i.e. the daily single-location model's year splits, not M5 ([errata E3](artifacts/errata/lsa_v1_errata.md)) | CSV/JSON | — |
| Historical survey (Sa Pa) | `data/raw/historical/` | CSV | `HISTORICAL_EVENT` |
| Physical IoT telemetry | `data/raw/iot_physical/`: the published LoRaWAN dataset by Pukrongta et al. (see `ReadMe_Dataset_Description.txt`), Node1/Node2 files | XLSX/CSV | `PHYSICAL_SENSOR` |
| Simulated IoT | Generated into `results/m11*/`; `data/raw/iot_simulated/` is empty | CSV | `SIMULATED_SENSOR` |
| Weather (Hanoi, exploratory) | `data/raw/weather/` | CSV | — |
| Auxiliary imagery / video | `data/raw/imagery/`, `data/raw/video/` | JPG/PNG/JSON, video | Auxiliary (CV notebooks only) |

`data/processed/{temporal,iot,fusion}/` are empty placeholders.

---

## Results and Artifacts

Each milestone folder follows the same pattern: `<mN_x>_gate_result.json` (PASS/FAIL gates), `_artifact_manifest.csv` (file hashes), `_environment.json` (package versions), CSV/Parquet evidence tables, and usually `_report.md`.

| Artifact | Purpose |
|---|---|
| `results/m5/temporally_valid_dataset.parquet` | Frozen modelling dataset |
| `results/m6/m6_oof_predictions.parquet`, `m6_fold_results.csv` | Locked-model out-of-fold performance |
| `results/m9/m9_gate_result.json`, `m9_report.md` | Final LSA gate (freeze decision) |
| `models/lsa/v1/lsa_v1_manifest.json` | Frozen model manifest (primary `ExtraTrees_alone`, threshold 0.0555, ensemble configs). Its threshold, configs and feature schema describe the daily single-location model, and its `training_dataset` (M5) is wrong ([errata E3–E4](artifacts/errata/lsa_v1_errata.md)) |
| `results/lsa/explainability/` | SHAP values (`.npz`), importance tables and plots |
| `results/m10/m10_report.md`, `results/m10_6/m10_6_claim_scope.csv` | Temporal findings and which claims are / are not established |
| `results/m11_6/*_contract.json`, `m11_6_sensor_interface_schema.json` | Frozen QC, sensor-health, temporal-feature and provenance contracts |
| `results/m11_6/m11_6_m12_handoff_contract.md` | Input/processing/prohibitions for M12 |
| `artifacts/gates/`, `artifacts/contracts/`, `artifacts/hashes/migration_manifest.json` | Tracked copies of gates, contracts and migration hashes |

---

## IoT Pipeline

Simulated in M11. Since m12_6 the chain runs under sensor contract v2 (`config/sensor_contract_v2.yaml`) via `src/iot/pipeline.py`, tested on a simulated LoRa replay of the Pukrongta data (`THIRD_PARTY_SENSOR`, `transmission = SIMULATED_REPLAY`). No lab node has sent data yet.

```text
Sensor stream (SIMULATED_SENSOR, THIRD_PARTY_SENSOR; PHYSICAL_SENSOR_LAB once a lab node exists)
  → schema validation (node_id, timestamp, sensor, value, unit; 10-min UTC)
  → per-sensor QC (range, stuck, missing → flagged MISSING, not imputed)
  → sensor health state
  → causal temporal aggregation (no future data)
  → temporal feature vector
```

- **Scenarios S0–S4** (normal, rainfall response, wet antecedent, progressive deformation, coupled stress; seed 2026) are **engineering test cases**. They are not historical landslide events and do not validate the retrospective model.
- **Physical hardware** (ESP32, SX1276 LoRa on AS923, MPU6050, capacitive moisture at 20/40/60 cm, 801S, DHT22) is described in [firmware/physical_node/README.md](firmware/physical_node/README.md). No firmware source is in the repo.
- **`src/iot/`** provides a simple stream generator, the payload v2 codec, envelope parser and ingestion (`src/iot/ingestion/`, m12_6), causal features (`src/iot/features/`) and `src/iot/pipeline.py`. `src/iot/quality/` and `src/iot/health/` are a port of the M11.4 QC/health logic (the reference version frozen by the M11.6 contracts), verified by golden equivalence with 0 mismatches at a 10-minute sampling period (m12_1). Their thresholds are `PLACEHOLDER_UNCALIBRATED`: taken from the simulator, not yet calibrated against lab measurements.

---

## Testing

Verification is done by:

| Check | Command |
|---|---|
| pytest suite (`tests/iot/`: QC, health, M11 golden equivalence, NaN-aware comparison, provenance) | `.venv/Scripts/python.exe -m pytest tests/` |
| `src` package smoke test | `python scratch/test_src_imports.py` |
| Frozen artifact hashes | `python scratch/verify_frozen_integrity.py` |
| Milestone gates | Inspect `results/<milestone>/*_gate_result.json` after a run |

`pyproject.toml` declares a `dev` extra (`pytest`, `pytest-cov`, `black`, `flake8`), but no lint configuration exists yet.

---

## Development Guide

- **New milestone code** goes in `experiments/<layer>/mN/run_mN_<step>.py`, following the existing standalone-script style, and is run from the repo root.
- **Reusable logic** goes in `src/<layer>/`. Imports are absolute (`from src.iot...`), so run from the repo root or `pip install -e .`.
- **Outputs** go in `results/mN_x/` with `mN_x_`-prefixed filenames. Include a `_gate_result.json`, an `_artifact_manifest.csv` with SHA256 hashes, an `_environment.json` and a `_report.md`. Mirror gates and contracts into `artifacts/` if they need to be tracked in git (`results/` is gitignored).
- **Workflow convention:** audit → correction → independent re-audit (for example M11.1 → M11.2 → M11.3 …), closed by a `*_closure.py` that records the evidence chain.
- **Configuration** goes in `config/`. New contracts belong to a new milestone; don't edit frozen ones.
- **Tests:** none exist yet. Put new ones in a top-level `tests/` directory.

---

## Frozen Components

Do not modify, overwrite or retrain the following. Changes require a new version or milestone.

- `models/lsa/v1/` (all checkpoints and `lsa_v1_manifest.json`). They are kept as-is although they are daily single-location models, not the M6–M9 LSA model; LSA v1.0 is SUPERSEDED ([errata E4](artifacts/errata/lsa_v1_errata.md)).
- `results/m5/temporally_valid_dataset.parquet` and `data/processed/lsa/` partitions
- `config/temporal_validity_contract.yaml` (seeds, cutoff rules, locked ExtraTrees / REDUCED-PHYSICAL feature set)
- M9 results and gates; M10 temporal claims (`results/m10_6/`)
- M11.6 interface contracts (`results/m11_6/`)

### Do not

- retrain or retune LSA v1.0, or change its feature definitions or threshold
- overwrite historical `results/<milestone>/` folders
- use observations on or after the event date (`observation_date < event_date`)
- impute missing temporal values using post-event data; keep missing values explicit
- mix `SIMULATED_SENSOR` and `PHYSICAL_SENSOR` streams, or treat simulated scenarios as historical events
- add historical events to the frozen spatial framework
- commit `.env` or credentials

---

## Limitations

These come from the project's own claim-scope and handoff artifacts:

- Temporal evidence covers only the **2017 and 2023 event horizons**. Broad temporal generalization is **not established** (`results/m10_6/m10_6_claim_scope.csv`).
- The system is **not** operationally validated or deployment-ready.
- There is one physical prototype node; multi-node behavior exists only in simulation.
- The IoT simulator provides engineering test data, not historical validation.
- There is currently no valid spatial susceptibility (WHERE) model: LSA v1.0 is SUPERSEDED and the layer is being rebuilt in lsa2_x ([decision record](artifacts/gates/lsa2_1_decision_record.md)).

---

## Troubleshooting

| Symptom | Cause / fix |
|---|---|
| `FileNotFoundError` for `results/...` or `satelite_data/...` | The script was run from outside the repo root, or the gitignored data/results were not supplied. `cd` to the repo root. |
| `ModuleNotFoundError: No module named 'src'` | Run from the repo root, or `pip install -e .`. |
| `.\.venv\Scripts\Activate.ps1` is blocked | PowerShell execution policy. Run `Set-ExecutionPolicy -Scope CurrentUser RemoteSigned`, or call `.venv\Scripts\python.exe` directly. |
| `ee.EEException` / not authenticated (M3 scripts) | Run `earthengine authenticate` or configure the service account from `.env.example`. |
| `FileNotFoundError: Frozen model not found` | `*.joblib` files are gitignored; obtain `models/lsa/v1/` from the maintainers. |

---

## Further Documentation

- [CLAUDE.md](CLAUDE.md): condensed conventions and invariants
- [config/](config/): contracts and schemas
- [reports/repository_reorganization_report.md](reports/repository_reorganization_report.md): 2026-09-24 reorganization and migration
- LSA milestone reports: [reports/m5_report.md](reports/m5_report.md) … [reports/m9_report.md](reports/m9_report.md)
- Temporal: [results/m10/m10_report.md](results/m10/m10_report.md), [results/m10_6/m10_6_claim_scope.csv](results/m10_6/m10_6_claim_scope.csv)
- IoT: [results/m11_6/m11_6_m12_handoff_contract.md](results/m11_6/m11_6_m12_handoff_contract.md)
- Hardware: [firmware/physical_node/README.md](firmware/physical_node/README.md)
- Earlier LSA audit: [LSA_ensemble/LANDSLIDE_AUDIT_REPORT.md](LSA_ensemble/LANDSLIDE_AUDIT_REPORT.md)

`reports/` and `results/` are gitignored, so links into them only resolve in a populated local working copy.

---

## License & Citation

The in-situ sensor data in `data/raw/iot_physical/` is licensed under **CC BY 4.0**. Source:

> Nisit Pukrongta, Boonyarit Kumkhet, Srikulnath Nilnoree, Taweephong Suksawat, Tanaporn Pechrkool, Virote Pirajnanchai.
> *Data for: An IoT-Based Multi-Sensor Monitoring System with LoRaWAN for Landslide Early Detection in Risk-Prone Areas.*

Project license (per `pyproject.toml`): `CC-BY-4.0 / MIT`.
