# CLAUDE.md

This file guides Claude Code when working in this repository.

## What this is

LandslideAI is a research codebase for an IoT-enabled spatio-temporal Landslide Early Warning System (LEWS) in northern Vietnam. The LSA dataset is `YenBai_LSA_spatial_dataset.csv`; Sa Pa survey data and Hanoi weather data are used in exploratory work. It has two separate questions:

- **WHERE** is the terrain susceptible? This was addressed by **LSA v1.0** (Landslide Susceptibility Assessment; M2–M9 evaluated ExtraTrees on static GIS, soil, Sentinel-2, ERA5 and GPM features). **LSA v1.0 is SUPERSEDED** by the lsa2_1 shortcut probe (`artifacts/gates/lsa2_1_decision_record.md`); it stays frozen and must not be modified or retrained. The files in `models/lsa/v1/` are not an LSA model (errata E4). New LSA work goes to the lsa2_x branch (`experiments/lsa/v2/`).
- **WHEN** is risk rising? This is the temporal EWS plus IoT telemetry work: M10 is validated, M11 is closed, and M12–M16 are planned (fusion, warning engine, dashboard).

`README.md` holds the full architecture, roadmap table and provenance categories. `config/project.yaml` holds the status of each layer in machine-readable form.

## Environment

- Windows, Python 3.12 in `.venv/`. Run scripts with `.venv/Scripts/python.exe <script>` or activate `.venv\Scripts\Activate.ps1`.
- The dependency lists do not match: `requirements.txt` is the full research set (GEE, rasterio, torch, landlab and more), while `pyproject.toml` is a minimal core with `dev`/`cv`/`physics` extras.
- Run the pytest suite with `.venv/Scripts/python.exe -m pytest tests/` (currently `tests/iot/`: QC, health, M11 golden equivalence, NaN-aware comparison, provenance). There is no linter config in use. The smoke test for `src/` is `python scratch/test_src_imports.py`, which checks the `models/lsa/v1` manifest fields (not LSA validity), the IoT simulator and the fusion/warning logic.
- The frozen-artifact integrity check is `python scratch/verify_frozen_integrity.py`.
- API keys (OpenWeather, Earth Engine, LoRaWAN) go in `.env`; see `.env.example`.

## Code layout: where the logic lives

- **Milestone scripts hold the real logic.** Each `experiments/<layer>/mN/run_mN_*.py` is a standalone, self-contained script (large monolithic files, some over 80 KB) for one milestone step. The layers are: `lsa/m2`–`m9`, `temporal/m10`, `iot/m11` and `auxiliary/computer_vision`.
- **The root-level `run_m*.py`, `generate_m*.py`, `create_era5_audit.py` and `debug_s2.py` files are byte-identical copies** of the files under `experiments/`, left over from the 2026-09-24 reorganization. If you edit one, keep the other in sync, or ask the user whether the root copies can be removed.
- **Scripts use CWD-relative paths.** Run them from the repo root. They read and write the *flat* layout: `results/m5/...`, `results/m11_6/...`, `data/m3_6_corrected/...`, `config/temporal_validity_contract.yaml`. They do **not** use the layered `results/lsa/`, `results/temporal/` or `results/iot/` dirs. Those layered dirs are copies made during the reorganization, and both layouts currently exist.
- **`src/`** is an installable package with about 300 lines in total. Most modules are thin stubs or interfaces laid out for M12–M16 (`common`, `lsa`, `temporal`, `iot`, `fusion`, `dashboard`). The pieces that work are:
  - `src/lsa/model/frozen_loader.py`: loads `models/lsa/v1/*.joblib` and the manifest. These are the daily single-location models, not an LSA model (errata E4); the smoke test and `verify_frozen_integrity.py` only confirm the files exist and are unchanged.
  - `src/lsa/evaluation/spatial_cv.py`: the shared 5 km spatial CV protocol used by the lsa2_x branch.
  - `src/iot/simulator/` (m13_1): the m12_14 node simulator, value-for-value equal to the script for the same seed (G1, fixtures in `tests/fixtures/m13_1_golden/`). `params.py` (ranges, draws, C-SOIL/C-ERA `constrain`), `rain.py` (Markov; GPM daily → 10-min bins, SHA256-checked), `hydrology.py`, `sensor.py`, `node.py` (`simulate_node(NodeConfig) -> SimNode`, `scenario_configs`), `export.py` (`to_long_v2`, `to_envelopes`, `sim_registry`), `scenarios.yaml`. Per-site m, thresholds and noise ranges are read from `config/simulator_v1.yaml` (generated from the m12_14/m12_7 artifacts by `experiments/iot/m13/build_m13_1_simulator_config.py`; do not edit by hand). `node_simulator.generate_simulated_node_stream` now returns a contract v2 long table. Keep the rng draw order if you touch it: G1 compares every value.
  - `src/temporal/warning/detectors.py` (m13_1): W1 (`w1_relative`, m12_8) and W3 (`w3_tilt`, m12_7), alarm hold and `episodes` (6 h gap). m15_2 added `ws_score` (60 cm vs its 30-day max, m14_3), `rain_sum` (72 h rain, NaN unless all 432 bins are present) and `wsr` (min(ws + κ, R72 − r), κ = 1, r = 80 mm from `m14_4_selected.json` via `config/warning_config.yaml` `temporal_detectors.WSR`); the m14_3/m14_4 scripts keep their own copies, kept equal by m15_2 G1 and `tests/temporal/test_m15_2_wsr.py`. Scoring (danger events, detection, false alarms) stays in the m12_7/m12_8/m14_x scripts.
  - `src/fusion/spatial_temporal/matrix_fusion.py`: the spatial × temporal matrix mapping to NORMAL, ADVISORY, WATCH, WARNING or DANGER. `fuse(spatial, temporal, w3_active, health_ok)` (m15_1) is the decision table: health first (`NODE_DEGRADED`, never `NORMAL`), then `SPATIAL_UNKNOWN`, the 3 × 3 matrix, W3 → at least `WARNING`. `fuse_spatial_temporal` is the legacy placeholder kept for the smoke test.
  - `src/fusion/spatial_temporal/spatial_lookup.py` (m15_1): `SpatialLayer.from_tif` (lsa2_8 class and outside-domain rasters, SHA256 vs the lsa2_8 manifest), `class_at(lon, lat)`, `lookup_xy`, `nearest_valid`.
  - `src/fusion/warning/node_state.py` (m15_1, m15_2): `node_temporal_states(qc_health, node_id, index, w1_rho, w3_tau, rain_mm=None, wsr=None, moisture_rule="w1")` gives per-bin health_ok and temporal class (Low/Medium/High/UNKNOWN). With `moisture_rule="wsr"`, Medium = WSR and health_ok also needs `rain_ok`. The default call returns the m15_1 result.
  - `src/fusion/warning/trigger_logic.py`: composite-risk thresholds.
  - `src/iot/quality/`: per-sensor QC (`apply_qc`), ported from M11.4 in m12_1. m12_30 added `check_stuck_sensor(..., min_coverage=1.0, method="variance")`: `"variance"` (default, M11 `rolling var == 0`) misses about 43 % of exactly constant windows through float residue (m12_28 D2); `"exact"` is `rolling max == min`. `apply_qc` reads the optional dict keys `stuck_min_coverage` and `stuck_method`, and `run_pipeline(..., thresholds=None)` takes a base threshold dict (None = placeholder). `thresholds.py` adds the optional `CALIBRATED_THIRD_PARTY_M12_30` (STUCK 24 h, c 1.0, exact; m12_30 `PARTIAL`, direction B / Node2 only, Pukrongta 1 % capacitive sensors only). `PLACEHOLDER_UNCALIBRATED` stays the default everywhere.
  - `src/iot/health/`: per-sensor health state (`evaluate_node_health`), ported from M11.4 in m12_1.
  - `src/iot/ingestion/` (m12_6): payload v2 codec, gateway envelope parser (`parse_lora_packet`), contract v2 validation, ingest with quarantine, regularization to the sampling grid. Contract: `config/sensor_contract_v2.yaml`; node registry: `config/iot_node_registry.yaml`.
  - `src/iot/quality/qc_v2.py`, `src/iot/features/causal_features.py` and `src/iot/pipeline.py` (m12_6): QC adapter for contract v2, causal 3h change / trailing features, and `run_pipeline` (ingest → validate → grid → QC → health → features).

  Imports are absolute (`from src.lsa...`), which assumes the repo root is the working directory.
- **`notebooks/`** holds exploration and data-crawling notebooks (Sentinel-2, ERA5, GPM, SRTM, COOLR), LSA modeling and SHAP, and IoT/WSN analysis.
- **Legacy root directories** (`HN_data/`, `LSA_ensemble/`, `satelite_data/`, `sapa_data/`, `wsn_data/`, `image_data/`, `video_data/`, `trained_models/`, `shap_outputs/`, `prepared_data/`, `manifests/`) are pre-reorganization originals. Most of their contents are duplicated into `notebooks/`, `data/raw/` or `models/`. **Exception: `satelite_data/data/` is still a live input.** The M2, M3, M5 and M10.5 scripts read `satelite_data/data/master_dataset/YenBai_LSA_spatial_dataset.csv` and `satelite_data/data/landslide_inventory/...` directly, so do not delete or move it. `archive/legacy/` and `scratch/` hold one-off migration and audit helpers.
- **`firmware/`** and **`dashboard/`** contain only placeholder READMEs.

## Output conventions for milestone work

Each milestone step writes a consistent set of artifacts, and new work should follow the same pattern:

- It writes to `results/mN_x/` using `mN_x_`-prefixed filenames: CSV/parquet evidence tables, `*_gate_result.json` (PASS/FAIL gate), `*_environment.json` / `*_experiment_config.json`, and a markdown report.
- The markdown report is also written to `reports/` (for example `reports/m9_report.md`).
- Work proceeds in audit → correction → independent re-audit cycles, with numbered sub-milestones such as M11.1 audit, M11.2 correction, M11.3 audit and so on, ending in a `*_closure.py` that records the evidence chain.
- **LSA v2 conventions:** code goes in `experiments/lsa/v2/`, outputs in `results/lsa2_N/` with the `lsa2_N_` filename prefix (e.g. `run_lsa2_1_shortcut_probe.py`, `results/lsa2_1/lsa2_1_ablation.csv`). Each step gets at most one audit round, and decision records are at most 2 pages. Shared LSA evaluation code lives in `src/lsa/evaluation/spatial_cv.py`. Provenance tags follow invariant 4. The name **M12** stays reserved for the IoT branch, per `results/m11_6/m11_6_m12_handoff_contract.md`.
- Gate files and contracts are mirrored under `artifacts/` (`gates/`, `contracts/`, `schemas/`, `hashes/migration_manifest.json`).
- `data/`, `results/` and `reports/` are **gitignored**, along with `*.joblib`, `*.pkl` and `image_data/`. Most generated outputs therefore exist only on local disk and in `artifacts/`.
- New scripts write text outputs with LF line endings (newline="\n"); datasets are saved as parquet.

## Scientific invariants: do not violate

1. **LSA v1.0 is SUPERSEDED; its files stay immutable.** v1.0 was superseded by lsa2_1 (commit `3f2edc1`) and is kept only as a historical record. Do not retrain, modify or rename `models/lsa/v1/`, `trained_models/`, `results/m5/` (including `temporally_valid_dataset.parquet`, SHA256 `9051c8dff78f8ee182b3572c4b7032a2f11ed6dc314ceeaea94d4234e9cfd711`), `results/m6/`, `results/m3_7/`, `data/processed/lsa/` or the v1 feature definitions. Known defects are recorded in `artifacts/errata/lsa_v1_errata.md`, not fixed in place: `models/lsa/v1/` holds 6 point-daily models (`YenBai_001`, 50 features) copied byte-for-byte from `trained_models/` in the 2026-09-24 reorganization, and they are not LSA models; no LSA model was ever fit on M5 (M6–M9 ran CV only); the threshold 0.0555, test ROC-AUC 0.817 and recall 0 belong to the daily model; the `training_dataset` field in `lsa_v1_manifest.json` is wrong; `data/processed/lsa/` is byte-identical to `prepared_data/` (the daily model's split); `rainfall_mean_annual` is ×24 too large (rank-preserving, AUC unaffected); and the M6 AUC of 0.9998 reflects negative-sample geography, not susceptibility. Anything new is a new version or a new milestone; new LSA work goes in the lsa2_x branch.
2. **Zero lookahead** (historical contract for the v1/M5 reconstruction). Every temporal feature must satisfy `observation_date < event_date` (`config/temporal_validity_contract.yaml`, `config/temporal_contract.yaml`). Negatives use a fixed global cutoff at the end of the study period. Annual features use complete calendar years only. Imputation is allowed only from pre-event data.
3. **Locked evaluation protocol** (historical contract for the v1/M5 reconstruction). Use ExtraTrees with the REDUCED-PHYSICAL feature set, spatial CV, and the predetermined seeds `[17, 29, 41, 53, 67]` (5 seeds × 5 folds). Do not tune hyperparameters on frozen components. lsa2_1 identified the fixed global negative cutoff as an inflation mechanism, and LSA v2 defines its own features, models, block sizes and negative sampling in its own decision records. The seeds `[17, 29, 41, 53, 67]` remain the project default.
4. **Provenance tags.** Every record is labelled `PHYSICAL_SENSOR_LAB` (the project's own lab sensor nodes), `THIRD_PARTY_SENSOR` (the published Pukrongta et al. LoRaWAN dataset, currently `Node1`/`Node2`), `SIMULATED_SENSOR`, `HISTORICAL_REMOTE_SENSING` or `HISTORICAL_EVENT`. Never mix simulated, third-party and lab sensor data without labelling it.
5. **No operational claims.** This is an experimental prototype that has not been field-validated. Reports and docs must not describe it as a deployable life-safety system.
6. **IoT sensor contract** (M11.6, `config/sensor_schema.yaml`): absolute UTC timestamps, 10-minute sampling, and missing values are kept and flagged as MISSING by QC. Compare floats in a NaN-aware way; the M11.5 "determinism mismatches" came from `NaN != NaN`. The reference QC/health implementation is `src/iot/quality/` and `src/iot/health/node_health.py` (ported from M11.4 in m12_1); the old QC stubs are no longer used. The thresholds in `src/iot/quality/thresholds.py` are `PLACEHOLDER_UNCALIBRATED` and may only be changed in a pre-registered calibration milestone.
7. **Model artifacts must match their training data.** Every new model artifact must ship with a manifest (training dataset path and SHA256, ordered feature list, threshold selection method) and a check that the model's feature count and feature names match the training dataset (e.g. `feature_names_in_` vs the dataset's predictor columns). A hash check alone is not sufficient: it only proves a file is unchanged, not what it is.

## Other notes

- `.agent/` (symlinked as `.agents/`) holds a gitignored collection of third-party agent skills. It is not project code.
- The VS Code workspace excludes `data/`, `results/` and `models/` from search, so use explicit paths or Bash `find`/`grep` to look inside them.
