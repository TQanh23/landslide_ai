# ⛰️ LandslideAI: IoT-enabled Spatio-Temporal Landslide Early Warning System (LEWS)

An end-to-end, multi-modal research architecture for landslide risk monitoring, physical slope-stability simulation, meteorological forecasting, and deep-learning visual segmentation.

---

## 1. 📌 Project Purpose

**LandslideAI** is a modular research platform designed for an **IoT-enabled Spatio-Temporal Landslide Early Warning System (LEWS)**. The system addresses two decoupled research questions essential for effective early hazard notification in data-scarce mountainous regions:

1. **WHERE is the landscape susceptible?** — Resolved via **Landslide Susceptibility Assessment (LSA v1.0)** using static GIS, topographic, soil, and historical remote-sensing features.
2. **WHEN is risk increasing?** — Investigated via dynamic meteorological time series, hydrological antecedent moisture retention, and in-situ IoT telemetry.

The overall goal is to combine spatial susceptibility with dynamic temporal triggers into a coherent, multi-level warning matrix for community safety.

---

## 2. 🔬 Current Scientific Status

> [!IMPORTANT]
> **Scientific Freeze Notice:**
> - **LSA v1.0 is officially FROZEN** following the Milestone M9 controlled robustness and dynamic-predictor sensitivity audit.
> - The spatial susceptibility model weights, dataset partitions (M5), and feature definitions are immutable research artifacts preserved under `models/lsa/v1/` and `results/lsa/`.
> - **Field Validation Status**: The full Spatio-Temporal LEWS is an **experimental research prototype**. It is **NOT** field-validated at operational scale.
> - **Hardware Prototype**: Currently, **one physical IoT transmission node** (`Node1`) is deployed for communication and telemetry verification. Multi-node network scaling is evaluated using physical geotechnical stream simulation (`src/iot/simulator/`).

### Provenance Framework
All data in this repository adhere to four strict provenance categories:
- `PHYSICAL_SENSOR`: Direct readings from field-deployed IoT hardware prototype (Node 1).
- `SIMULATED_SENSOR`: Geotechnically bounded synthetic telemetry from the stream simulator.
- `HISTORICAL_REMOTE_SENSING`: Multi-spectral satellite (Sentinel-2), digital elevation (SRTM DEM), and reanalysis climate data (ERA5-Land, GPM IMERG).
- `HISTORICAL_EVENT`: Catalogs of historical landslide incidents (NASA COOLR, Sa Pa survey).

---

## 3. 🏗️ System Architecture

```text
Historical / Remote Sensing Data               In-Situ IoT / Weather Crawlers
            ↓                                                ↓
      ┌───────────┐                                    ┌───────────┐
      │  LSA v1.0 │ (Frozen M9)                        │  Temporal │ (Active M10-M14)
      │  Ensemble │                                    │  Trigger  │
      └─────┬─────┘                                    └─────┬─────┘
            │                                                │
   Spatial Susceptibility                            Dynamic Trigger Risk
   (Low / Med / High / VeryHigh)                     (Low / Med / High)
            │                                                │
            └───────────────────────┬────────────────────────┘
                                    │
                                    ▼
                      ┌───────────────────────────┐
                      │   Spatio-Temporal Fusion  │ (M15)
                      │      Decision Matrix      │
                      └─────────────┬─────────────┘
                                    │
                                    ▼
                      ┌───────────────────────────┐
                      │       Warning Engine      │ (M15)
                      │ NORMAL / ADVISORY / WATCH │
                      │      WARNING / DANGER     │
                      └─────────────┬─────────────┘
                                    │
                                    ▼
                      ┌───────────────────────────┐
                      │    Dashboard / Alerts     │ (M16)
                      │ Web UI & Emergency API    │
                      └───────────────────────────┘
```

---

## 4. 📂 Repository Structure

```text
landslide_ai/
│
├── README.md                                  # Comprehensive architecture and user guide
├── requirements.txt                           # Frozen project dependencies
├── pyproject.toml                             # Standard Python build configuration
├── .gitignore                                 # Git exclusion rules
├── .env.example                               # Environment variable templates
│
├── config/                                    # System and layer configurations
│   ├── project.yaml                           # Overall project metadata and layer status
│   ├── data_sources.yaml                      # Provenance and crawler configurations
│   ├── temporal_contract.yaml                 # Temporal integrity and zero-lookahead rules
│   ├── sensor_schema.yaml                     # M11 IoT sensor contract definition
│   ├── warning_config.yaml                    # Fusion matrix and warning thresholds
│   └── model_config.yaml                      # Model checkpoint specifications
│
├── data/                                      # Tiered data storage
│   ├── raw/                                   # Immutable raw inputs
│   │   ├── historical/                        # Sa Pa historical survey data
│   │   ├── remote_sensing/                    # Sentinel-2 GeoTIFFs and spectral bands
│   │   ├── weather/                           # Raw OpenWeather and Open-Meteo logs
│   │   ├── landslide_inventory/               # NASA COOLR catalog points
│   │   ├── iot_physical/                      # Node 1 LoRaWAN telemetry logs
│   │   ├── iot_simulated/                     # Simulated sensor data streams
│   │   ├── imagery/                           # Auxiliary RGB photos and polygon labels
│   │   └── video/                             # Auxiliary landslide field clips (27 videos)
│   ├── interim/                               # Milestone intermediate outputs (m2, m3, m4)
│   ├── processed/                             # Model-ready datasets
│   │   ├── lsa/                               # Frozen M5 dataset partitions (train, val, test)
│   │   ├── temporal/                          # Event-aligned time windows
│   │   ├── iot/                               # Cleaned 10-minute sensor streams
│   │   └── fusion/                            # Spatio-temporal evaluation matrices
│   └── external/                              # External data providers (Sentinel, ERA5, GPM, DEM)
│
├── src/                                       # Reusable, modular Python packages
│   ├── common/                                # Shared utilities (io, validation, provenance, spatial, temporal)
│   ├── lsa/                                   # Frozen spatial susceptibility inference and features
│   ├── temporal/                              # Temporal audit, lag features, controls, and triggers
│   ├── iot/                                   # Ingestion, physical parser, 10-min simulator, and QC checks
│   ├── fusion/                                # 2D fusion matrix, composite risk scoring, and warning states
│   └── dashboard/                             # Real-time API service and dashboard stubs
│
├── experiments/                               # Milestone-by-milestone research execution scripts
│   ├── lsa/                                   # M1–M9 Spatial Susceptibility experiments
│   │   ├── m2/ ... m9/                        # Controlled milestone execution pipelines
│   ├── temporal/m10/                          # M10 Temporal validation and leakage audit
│   ├── iot/m11/                               # M11 IoT simulation, QC correction, and closure
│   ├── temporal_ews/                          # Planned M13–M14 dynamic trigger experiments
│   ├── fusion/m15/                            # Planned M15 spatio-temporal fusion experiments
│   ├── system/m16/                            # Planned M16 end-to-end integration testbed
│   └── auxiliary/computer_vision/             # U-Net DenseNet-121 segmentation experiments
│
├── models/                                    # Frozen and versioned model artifacts
│   ├── lsa/v1/                                # Frozen LSA v1.0 ensemble checkpoints (.joblib) & manifest
│   ├── temporal/v1/                           # Checkpoints for temporal trigger models
│   └── fusion/                                # Checkpoints for fusion weighting models
│
├── results/                                   # Generated research outputs and experimental metrics
│   ├── lsa/                                   # M5–M9 evaluation results, OOF predictions, and metrics
│   │   └── explainability/                    # Precomputed SHAP feature attributions (.npz)
│   ├── temporal/m10/                          # M10 temporal validation metrics
│   └── iot/m11/                               # M11 simulation and reproducibility logs
│
├── reports/                                   # Peer-reviewable scientific and technical markdown reports
│   ├── lsa/                                   # M2–M9 scientific audit and gate reports
│   ├── temporal/                              # M10 temporal audit reports
│   ├── iot/                                   # M11 sensor integrity and closure reports
│   └── repository_reorganization_report.md    # Formal reorganization verification report
│
├── artifacts/                                 # Provenance, contracts, gates, and integrity hashes
│   ├── manifests/                             # Feature and artifact manifests
│   ├── schemas/                               # Data schemas (sensor, feature groups)
│   ├── contracts/                             # Temporal contracts and sensor contracts
│   ├── gates/                                 # Milestone gate decision files (M8, M9, M11)
│   └── hashes/                                # Cryptographic verification (`migration_manifest.json`)
│
├── notebooks/                                 # Exploratory and analytical Jupyter notebooks
│   ├── exploration/                           # Data crawling and weather explorations
│   ├── lsa/                                   # Susceptibility modeling and SHAP audits
│   ├── iot/                                   # WSN signal processing and anomaly detection
│   └── visualization/                         # Risk mapping and result plotting
│
├── firmware/                                  # In-situ hardware specifications and firmware
│   └── physical_node/                         # ESP32 + LoRaWAN Node 1 pinouts and protocol
│
├── dashboard/                                 # Early Warning Web Application
│   ├── backend/                               # FastAPI monitoring service
│   └── frontend/                              # Interactive GIS map and alert interface
│
└── archive/                                   # Historical scripts and deprecated prototypes
    ├── legacy/                                # One-off scratch scripts and legacy crawlers
    └── deprecated/                            # Superseded scripts
```

---

## 5. ❄️ LSA v1.0 Freeze

The **Landslide Susceptibility Assessment (LSA v1.0)** model was trained and evaluated across Milestones M5–M9 and is **frozen**:
- **Frozen Models Directory**: [`models/lsa/v1/`](file:///d:/landslide_ai/models/lsa/v1)
- **Primary Model**: `ExtraTrees_alone` (Threshold: `0.0555`)
- **Supported Ensembles**: ExtraTrees, XGBoost, LightGBM, Random Forest, Logistic Regression.
- **Training Dataset**: `results/lsa/m5/temporally_valid_dataset.parquet`
- **Dataset SHA256**: `9051c8dff78f8ee182b3572c4b7032a2f11ed6dc314ceeaea94d4234e9cfd711`
- **Frozen Manifest**: [`models/lsa/v1/lsa_v1_manifest.json`](file:///d:/landslide_ai/models/lsa/v1/lsa_v1_manifest.json)
- **Evaluation Protocol**: Spatial & Temporal Stratified / LOGO Cross-Validation with Out-of-Fold (OOF) calibration, M8 robustness perturbation stress testing, and M9 feature attribution ablation. Controlled gate passed at M9.

---

## 6. 🗺️ Roadmap: Milestones M10–M16

The development of the dynamic Spatio-Temporal LEWS is structured across sequential milestones:

| Milestone | Layer | Primary Objective | Status |
|---|---|---|---|
| **M1–M9** | LSA v1.0 | Spatial susceptibility modeling, VIF selection, M8 robustness, M9 attribution audit | **FROZEN** |
| **M10** | Temporal EWS | Temporal validity contract, lag generation, zero-lookahead audit, negative controls | **VALIDATED** |
| **M11** | IoT Layer | 10-minute node simulation, sensor QC, NaN-aware determinism audit, interface closure | **CLOSED** |
| **M12** | IoT Layer | Multi-node synthetic cluster scaling and field prototype telemetry ingestion | **PLANNED** |
| **M13** | Temporal EWS | Dynamic hydrological modeling (14-day antecedent moisture & Landlab slope stability) | **PLANNED** |
| **M14** | Temporal EWS | Temporal trigger classification (XGBoost / LSTM sequence forecasting) | **PLANNED** |
| **M15** | Fusion | 2D Spatial Susceptibility × Temporal Trigger Fusion Matrix & Risk Scorer | **PLANNED** |
| **M16** | System | End-to-end system testbed, dashboard integration, and simulation stress testing | **PLANNED** |

---

## 7. ⚡ Reproducibility & Running Pipelines

### Prerequisites
Clone the repository and activate Python 3.10+ virtual environment:
```bash
git clone https://github.com/TQanh23/landslide_ai.git
cd landslide_ai

# Activate existing virtual environment (.venv)
# On Windows PowerShell:
.venv\Scripts\Activate.ps1
# On Linux/macOS:
source .venv/bin/activate

# Install requirements
pip install -r requirements.txt
```

### Reproducing Frozen LSA v1.0 Results
To verify the integrity and inspect predictions of the frozen LSA model:
```bash
# Verify frozen dataset and model checksums
python scratch/verify_frozen_integrity.py

# Run LSA inference stub using modular package
python -c "
from src.lsa.model.frozen_loader import load_lsa_manifest, load_frozen_lsa
manifest = load_lsa_manifest()
print('Loaded LSA manifest:', manifest['model_name'], 'Version:', manifest['model_version'])
model = load_frozen_lsa('extra_trees')
print('Model instance:', type(model))
"
```

### Running IoT Stream Simulation
```bash
python -c "
from src.iot.simulator.node_simulator import generate_simulated_node_stream
stream = generate_simulated_node_stream('Node1', '2026-09-24T00:00:00Z', periods=12)
print(stream[['timestamp', 'temperature', 'soil_moisture_20cm', 'tilt', 'displacement']])
"
```

### Running Spatio-Temporal Fusion Check
```bash
python -c "
from src.fusion.spatial_temporal.matrix_fusion import fuse_spatial_temporal
from src.fusion.risk.risk_scorer import calculate_composite_risk
from src.fusion.warning.trigger_logic import determine_warning_level

spatial_class = 'High'
temporal_trigger = 'High'
alert = fuse_spatial_temporal(spatial_class, temporal_trigger)
risk = calculate_composite_risk(0.85, 0.90)
warning = determine_warning_level(risk)
print(f'Fusion Alert: {alert}, Composite Risk: {risk:.2f}, Warning: {warning}')
"
```

---

## 8. ⚠️ Scientific Limitations

1. **Spatial vs Temporal Boundary**: LSA v1.0 indicates static terrain susceptibility (*WHERE* landslides can occur based on geology and topography). It **cannot** predict the exact hour or day an event will happen.
2. **Prototype Scale**: Only **one physical IoT hardware node** has been field-deployed. Multi-station correlation is evaluated via synthetic geotechnical simulation.
3. **No Field Operational Claim**: The system is designed for controlled research simulation, methodology development, and benchmark auditing. It must not be deployed as an autonomous life-safety evacuation system without formal civil protection certification.
4. **Zero-Lookahead Guarantee**: All temporal models must strictly enforce the Temporal Validity Contract (`config/temporal_contract.yaml`); test records must never include observations recorded on or after the event timestamp.

---

## 📜 License & Citation

### Dataset License
The in-situ sensor data and related field logs are licensed under the **Creative Commons Attribution 4.0 International (CC BY 4.0)** license.

### Original Reference
> Nisit Pukrongta, Boonyarit Kumkhet, Srikulnath Nilnoree, Taweephong Suksawat, Tanaporn Pechrkool, Virote Pirajnanchai.  
> *Data for: An IoT-Based Multi-Sensor Monitoring System with LoRaWAN for Landslide Early Detection in Risk-Prone Areas.*
