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
- There is no test suite and no linter config in use. The smoke test for `src/` is `python scratch/test_src_imports.py`, which checks the `models/lsa/v1` manifest fields (not LSA validity), the IoT simulator and the fusion/warning logic.
- The frozen-artifact integrity check is `python scratch/verify_frozen_integrity.py`.
- API keys (OpenWeather, Earth Engine, LoRaWAN) go in `.env`; see `.env.example`.

## Code layout: where the logic lives

- **Milestone scripts hold the real logic.** Each `experiments/<layer>/mN/run_mN_*.py` is a standalone, self-contained script (large monolithic files, some over 80 KB) for one milestone step. The layers are: `lsa/m2`–`m9`, `temporal/m10`, `iot/m11` and `auxiliary/computer_vision`.
- **The root-level `run_m*.py`, `generate_m*.py`, `create_era5_audit.py` and `debug_s2.py` files are byte-identical copies** of the files under `experiments/`, left over from the 2026-09-24 reorganization. If you edit one, keep the other in sync, or ask the user whether the root copies can be removed.
- **Scripts use CWD-relative paths.** Run them from the repo root. They read and write the *flat* layout: `results/m5/...`, `results/m11_6/...`, `data/m3_6_corrected/...`, `config/temporal_validity_contract.yaml`. They do **not** use the layered `results/lsa/`, `results/temporal/` or `results/iot/` dirs. Those layered dirs are copies made during the reorganization, and both layouts currently exist.
- **`src/`** is an installable package with about 300 lines in total. Most modules are thin stubs or interfaces laid out for M12–M16 (`common`, `lsa`, `temporal`, `iot`, `fusion`, `dashboard`). The pieces that work are:
  - `src/lsa/model/frozen_loader.py`: loads `models/lsa/v1/*.joblib` and the manifest. These are the daily single-location models, not an LSA model (errata E4); the smoke test and `verify_frozen_integrity.py` only confirm the files exist and are unchanged.
  - `src/lsa/evaluation/spatial_cv.py`: the shared 5 km spatial CV protocol used by the lsa2_x branch.
  - `src/iot/simulator/node_simulator.py`: generates a synthetic 10-minute node stream.
  - `src/fusion/spatial_temporal/matrix_fusion.py`: the spatial × temporal matrix mapping to NORMAL, ADVISORY, WATCH, WARNING or DANGER.
  - `src/fusion/warning/trigger_logic.py`: composite-risk thresholds.

  Imports are absolute (`from src.lsa...`), which assumes the repo root is the working directory.
- **`notebooks/`** holds exploration and data-crawling notebooks (Sentinel-2, ERA5, GPM, SRTM, COOLR), LSA modeling and SHAP, and IoT/WSN analysis.
- **Legacy root directories** (`HN_data/`, `LSA_ensemble/`, `satelite_data/`, `sapa_data/`, `wsn_data/`, `image_data/`, `video_data/`, `trained_models/`, `shap_outputs/`, `prepared_data/`, `manifests/`) are pre-reorganization originals. Most of their contents are duplicated into `notebooks/`, `data/raw/` or `models/`. **Exception: `satelite_data/data/` is still a live input.** The M2, M3, M5 and M10.5 scripts read `satelite_data/data/master_dataset/YenBai_LSA_spatial_dataset.csv` and `satelite_data/data/landslide_inventory/...` directly, so do not delete or move it. `archive/legacy/` and `scratch/` hold one-off migration and audit helpers.
- **`firmware/`** and **`dashboard/`** contain only placeholder READMEs.

## Output conventions for milestone work

Each milestone step writes a consistent set of artifacts, and new work should follow the same pattern:

- It writes to `results/mN_x/` using `mN_x_`-prefixed filenames: CSV/parquet evidence tables, `*_gate_result.json` (PASS/FAIL gate), `*_environment.json` / `*_experiment_config.json`, and a markdown report.
- The markdown report is also written to `reports/` (for example `reports/m9_report.md`).
- Work proceeds in audit → correction → independent re-audit cycles, with numbered sub-milestones such as M11.1 audit, M11.2 correction, M11.3 audit and so on, ending in a `*_closure.py` that records the evidence chain.
- **LSA v2 naming:** the LSA v2 branch uses `experiments/lsa/v2/`, `results/lsa2_N/` and the `lsa2_N_` filename prefix (e.g. `run_lsa2_1_shortcut_probe.py`, `results/lsa2_1/lsa2_1_ablation.csv`). Shared LSA evaluation code lives in `src/lsa/evaluation/spatial_cv.py`. The name **M12** stays reserved for the IoT branch, per `results/m11_6/m11_6_m12_handoff_contract.md`.
- Gate files and contracts are mirrored under `artifacts/` (`gates/`, `contracts/`, `schemas/`, `hashes/migration_manifest.json`).
- `data/`, `results/` and `reports/` are **gitignored**, along with `*.joblib`, `*.pkl` and `image_data/`. Most generated outputs therefore exist only on local disk and in `artifacts/`.

## Scientific invariants: do not violate

1. **Do not change LSA v1.0.** Do not retrain, overwrite or modify `models/lsa/v1/`, `results/m5/temporally_valid_dataset.parquet` (SHA256 `9051c8dff78f8ee182b3572c4b7032a2f11ed6dc314ceeaea94d4234e9cfd711`), the M5 partitions (`data/processed/lsa/`, which are byte-identical to `prepared_data/`, i.e. the daily-model splits) or the feature definitions. `models/lsa/v1/` holds 6 **daily single-location models** (50 features, copied from `trained_models/` on 2026-09-24), **not** the M6–M9 LSA model; the threshold `0.0555` (`ExtraTrees_alone`) belongs to that daily model, and no fitted LSA model artifact trained on M5 exists (see `artifacts/errata/lsa_v1_errata.md`, E3–E4). Anything new is a new version or a new milestone. v1.0 is SUPERSEDED (lsa2_1) but stays frozen: record known defects in the errata instead of editing v1, and put new LSA work in the lsa2_x branch.
2. **Zero lookahead.** Every temporal feature must satisfy `observation_date < event_date` (`config/temporal_validity_contract.yaml`, `config/temporal_contract.yaml`). Negatives use a fixed global cutoff at the end of the study period. Annual features use complete calendar years only. Imputation is allowed only from pre-event data.
3. **Locked evaluation protocol.** Use ExtraTrees with the REDUCED-PHYSICAL feature set, spatial CV, and the predetermined seeds `[17, 29, 41, 53, 67]` (5 seeds × 5 folds). Do not tune hyperparameters on frozen components.
4. **Provenance tags.** Every record is labelled `PHYSICAL_SENSOR` (only one real node, `Node1`), `SIMULATED_SENSOR`, `HISTORICAL_REMOTE_SENSING` or `HISTORICAL_EVENT`. Never mix simulated and physical data without labelling it.
5. **No operational claims.** This is an experimental prototype that has not been field-validated. Reports and docs must not describe it as a deployable life-safety system.
6. **IoT sensor contract** (M11.6, `config/sensor_schema.yaml`): absolute UTC timestamps, 10-minute sampling, and missing values are kept and flagged as MISSING by QC. Compare floats in a NaN-aware way; the M11.5 "determinism mismatches" came from `NaN != NaN`.
7. **Model artifacts must match their training data.** Every new model artifact must come with a check that the number and names of its input features match the dataset it was trained on (e.g. `feature_names_in_` vs the dataset's predictor columns), not only a hash check. A hash only proves a file is unchanged, not what it is.

## Other notes

- `.agent/` (symlinked as `.agents/`) holds a gitignored collection of third-party agent skills. It is not project code.
- The VS Code workspace excludes `data/`, `results/` and `models/` from search, so use explicit paths or Bash `find`/`grep` to look inside them.
