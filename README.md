# ⛰️ LandslideAI: IoT Multi-Sensor & Multi-Modal Early Warning System

An end-to-end, multi-modal Artificial Intelligence framework for landslide risk monitoring, physical slope-stability simulation, meteorological forecasting, and deep-learning visual segmentation.

---

## 📌 Executive Summary

**LandslideAI** integrates Internet of Things (IoT) field sensing, physics-based geotechnical modeling, time-series weather forecasting, and satellite/computer vision analysis into a unified early warning system (EWS).

By combining real-time in-situ sensors (soil moisture at multiple depths, 3-axis accelerometer, gyroscope, vibration, temperature, humidity, rainfall) via **LoRaWAN** with **Landlab** physical slope stability simulations and **Deep Learning (U-Net DenseNet-121)** optical segmentation, LandslideAI achieves high-accuracy risk detection even in data-scarce mountainous regions.

---

## 🏗️ System Architecture

```mermaid
flowchart TD
    subgraph Data Sources & Hardware
        A1[IoT Transmission Nodes Tx<br>ESP32 + MPU6050 + Soil Sensors + DHT22] -->|LoRaWAN 925 MHz| A2[Gateway Rx & Logger]
        A3[OpenWeather API & Open-Meteo] --> A4[Weather Logger / Crawlers]
        A5[Satellite Imagery Sentinel-2 / SRTM DEM] --> A6[GIS & Vegetation Processing NDVI]
        A7[Camera / UAV RGB Images & Field Videos] --> A8[Image Annotations & Masks]
    end

    subgraph Data Processing & Physics Simulation
        A2 --> B1[WSN Signal Processing<br>Peak/RMS Dynamic Acceleration & Rotation]
        A4 --> B2[Hydrological Infiltration & 14-Day Cumulative Rain]
        B2 --> B3[Landlab Slope Stability<br>Monte Carlo Factor of Safety Simulation]
        B3 --> B4[Silver Standard Labeled Datasets]
    end

    subgraph Machine Learning & Modeling Core
        B1 --> C1[Anomaly Detection<br>Isolation Forest]
        B1 --> C2[Ground Movement & Tilt Predictor<br>XGBoost Regressor & RF]
        B4 --> C3[Time-Series Disaster Forecasting<br>XGBoost & LSTM]
        A8 --> C4[Computer Vision Segmentation<br>U-Net + DenseNet-121 Backbone]
    end

    subgraph Early Warning System EWS Output
        C1 --> D1[Alert Status: BÌNH THƯỜNG / CÓ RUNG / NGUY HIỂM]
        C2 --> D2[Ground Inclinometer & Soil Moisture Trend Forecast]
        C3 --> D3[Hydrological Landslide Trigger Warnings]
        C4 --> D4[Spatial Landslide Segmentation Maps]
    end
```

---

## 🌟 Key System Components

### 1. 📡 IoT-Based Wireless Sensor Network (WSN)
- **Communication Protocol**: LoRaWAN (925 MHz) between field Transmission Nodes (Tx) and Receiver Gateway (Rx).
- **In-Situ Sensors**:
  - **Soil Moisture**: Capacitive sensors at 20 cm, 40 cm, and 60 cm depths.
  - **IMU**: MPU6050 (3-axis gyroscope & 3-axis accelerometer for ground inclination/rotation).
  - **Ground Vibration**: 801S vibration sensor for shock and seismic displacement.
  - **Environment**: DHT22 (temperature & humidity) + Raindrop digital/analog detection module.
- **Signal Processing & Feature Extraction**:
  - Resampling to 5-minute aggregation windows.
  - Dynamic acceleration dynamic magnitude ($\text{acc\_mag} = \sqrt{X^2+Y^2+Z^2}$) and rotation dynamic magnitude ($\text{rot\_mag}$).
  - Quantile-based Peak and Root-Mean-Square ($\text{RMS}$) threshold detection (`wsn.ipynb`).
  - Anomaly detection via Isolation Forest (`isolation_forest_raw_sensor_data.ipynb`).

### 2. 🧮 Physics-Based Geotechnical Simulation (Landlab)
- Integrates `landlab.components.LandslideProbability` (`dataset_gen.ipynb`) to simulate slope safety factors using Monte Carlo iterations.
- Incorporates physical properties: soil mode/min/max cohesion, internal friction angle ($31^\circ$), saturated hydraulic conductivity, soil transmissivity, topographic slope ($35^\circ$), and 14-day antecedent rainfall retention mechanics.
- Generates high-confidence **Silver Standard Datasets** (`labeled_weather_timeseries_v2.csv`, `HaNoi_silver_standard_dataset.csv`, `sapa_silver_standard_dataset.csv`) to resolve ground-truth labeling scarcity.

### 3. 🌤️ Weather Ingestion & Time-Series Disaster Forecasting
- **Automated Weather Logging**: `openweather_logger.py` continuously fetches local weather metrics (temperature, pressure, humidity, rain) and updates `openweather_data.csv`.
- **Historical Climate Crawling**: Downloads multi-year climate datasets from Open-Meteo, ERA5-Land, and GPM IMERG rainfall (`HN_data/`, `sapa_data/`, `ndvi_data/`).
- **Predictive ML Pipelines**:
  - **XGBoost Classifier & LSTM**: Evaluated on rolling memory features (3-day, 7-day, 14-day rainfall sums), moisture rate of change ($\Delta \text{moisture}_{1d}$), and 1-day target shifting.
  - Cost-sensitive learning (`scale_pos_weight`) to handle extreme class imbalance in disaster events.

### 4. 🛰️ Computer Vision & GIS Remote Sensing
- **Deep Learning Segmentation**: Implements U-Net with a **DenseNet-121** encoder pretrained on ImageNet (`densenet-121.ipynb`).
  - Optimizes with **Dice Loss** (binary mode) for sparse landslide mask prediction on $512 \times 512$ optical RGB images.
- **Labeling & Preprocessing**: `json_to_mask.ipynb` converts polygon annotations created in LabelMe into indexed binary PNG masks.
- **Remote Sensing & Satellite Pipeline**: Crawls Sentinel-2 bands for Normalized Difference Vegetation Index (NDVI) mapping and SRTM Digital Elevation Models (DEM) for topographic slope calculation (`local_dem.tif`).
- **Field Video Database**: `video_data/` stores 25+ real-world landslide incident video clips for visual inspection and multi-modal feature cross-validation.

---

## 📂 Repository Structure

```
landslide_ai/
│
├── 📊 Datasets & Raw Readings
│   ├── Raw_Sensor_Data_Landslide_Monitoring.xlsx  # Multi-sheet field sensor readings
│   ├── Processed_Node1.csv                         # Filtered time-series for Sensor Node 1
│   ├── Processed_Node2.csv                         # Filtered time-series for Sensor Node 2
│   ├── ReadMe_Dataset_Description.txt              # Dataset variable dictionary & metadata
│   ├── openweather_data.csv                        # Accumulated weather log from API
│   ├── wsn_landslide_data.csv                      # WSN monitoring log
│   ├── hanoi_openmeteo_2020_2025.csv               # Historical OpenMeteo Hanoi dataset
│   ├── hanoi_weather_2023_2026.csv                 # Hourly Hanoi weather series
│   └── local_dem.tif                               # Digital Elevation Model raster sample
│
├── 📓 Processing & Model Notebooks
│   ├── isolation_forest_raw_sensor_data.ipynb      # Unsupervised sensor anomaly detection
│   ├── xgboost_raw_sensor_data.ipynb               # XGBoost model predicting tilt/rotation
│   ├── wsn.ipynb                                   # Peak/RMS feature engineering & warning system
│   ├── dataset_gen.ipynb                           # Landlab Monte Carlo physical slope simulation
│   ├── densenet-121.ipynb                          # U-Net DenseNet-121 PyTorch segmentation
│   ├── json_to_mask.ipynb                          # Converts LabelMe JSON masks to PNG
│   ├── openmeteo_data.ipynb                        # Open-Meteo weather API data extraction
│   ├── openweather_logger.ipynb / .py              # Real-time weather fetcher script
│   ├── preprocess_raw_sensor_data.ipynb            # Sensor cleaning pipeline
│   └── rain.ipynb                                  # Rain model training notebook
│
├── 📂 Regional Data Subdirectories
│   ├── HN_data/                                    # Hanoi weather series, LSTM, XGBoost & physics labels
│   ├── sapa_data/                                  # Sapa regional EWS features & silver standard dataset
│   ├── wsn_data/                                   # WSN validation notebooks & clean datasets
│   ├── ndvi_data/                                  # Sentinel-2, ERA5-Land, GPM IMERG, SRTM crawlers
│   ├── image_data/                                 # RGB landslide photos, LabelMe JSONs & Mask PNGs
│   └── video_data/                                 # Real-world field landslide incident video archive
│
├── 🤖 Saved Models & Artifacts (.pkl)
│   ├── landslide_model.pkl                         # Saved Landslide risk prediction model
│   ├── movement_detect_model.pkl                   # Saved Ground Movement detector
│   ├── rain_models.pkl                             # Saved Rainfall trigger forecasting model
│   ├── weather_value_models.pkl                    # Saved Weather estimator model
│   └── *_features.pkl                              # Pickled feature column lists
│
├── 📈 Visualizations & Outputs
│   ├── Anomaly_Detection_Plot.png                  # Isolation Forest anomaly plot
│   ├── Node1_Detected_Anomalies.csv                # Flagged sensor anomaly rows
│   ├── XGB_Predictions.png                         # Ground movement prediction charts
│   └── XGB_Feature_Importance.png                  # Feature importance distribution
│
└── ⚙️ Configuration
    ├── .gitignore                                  # Git exclusion list
    └── README.md                                   # Main Project Documentation
```

---

## ⚡ Quickstart Guide

### 1. Prerequisites & Environment Setup
Clone the repository and create a Python 3.10+ virtual environment:

```bash
git clone https://github.com/TQanh23/landslide_ai.git
cd landslide_ai

# Create and activate virtual environment
python -m venv .venv
# On Windows PowerShell:
.venv\Scripts\Activate.ps1
# On Linux/macOS:
source .venv/bin/activate
```

Install the required dependencies:

```bash
pip install numpy pandas matplotlib scikit-learn xgboost torch segmentation-models-pytorch opencv-python requests landlab
```

---

### 2. Running Automated Weather Logging
To start collecting live weather metrics using OpenWeather API:

```bash
# Set your OpenWeather API key environment variable (or use default)
$env:OPENWEATHER_API_KEY="YOUR_API_KEY_HERE"

# Run logger
python openweather_logger.py
```

---

### 3. Running Sensor Anomaly & Movement Warning Pipeline
Open and execute `wsn.ipynb` or `isolation_forest_raw_sensor_data.ipynb` in Jupyter Notebook or VS Code to process WSN data and generate 5-minute movement alert levels:

```python
# Alert Rules (wsn.ipynb)
# - NGUY HIỂM (DANGER): Peak acceleration or rotation > 1.5x of 95th percentile threshold
# - CÓ RUNG (WARNING): Peak or RMS metrics cross 95th percentile threshold
# - BÌNH THƯỜNG (NORMAL): Metrics within baseline range
```

---

### 4. Training Image Segmentation Model (DenseNet-121)
To train the U-Net DenseNet-121 segmentation model on landslide optical photos:

1. Ensure masks are generated via `json_to_mask.ipynb`.
2. Run `densenet-121.ipynb`.

```python
import torch
import segmentation_models_pytorch as smp

device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
model = smp.Unet(
    encoder_name="densenet121",
    encoder_weights="imagenet",
    in_channels=3,
    classes=1
).to(device)
```

---

## 📊 Variable Dictionary (Field Sensors)

| Variable | Sensor Module | Unit | Description |
|---|---|---|---|
| `Date / Time` | Gateway Timestamp | YYYY-MM-DD HH:MM:SS | Data packet reception timestamp |
| `Name / Station` | Node ID | Text | Identification of node (`Node1`, `Node2`) |
| `Rotation X / Y / Z` | MPU6050 Gyroscope | Degrees ($^\circ$) | Ground inclination / tilt angle along 3 axes |
| `Acceleration X / Y / Z` | MPU6050 Accelerometer | g-force ($g$) | Ground acceleration along 3 axes |
| `Soil20cm` | Capacitive Sensor | Percentage (%) | Soil moisture content at 20 cm depth |
| `Soil40cm` | Capacitive Sensor | Percentage (%) | Soil moisture content at 40 cm depth |
| `Soil60cm` | Capacitive Sensor | Percentage (%) | Soil moisture content at 60 cm depth |
| `Vibration` | 801S Vibration Sensor | Digital/Analog | Shock / ground displacement signal |
| `Raindrop` | Rain Sensor Module | Digital/Analog | Precipitation presence flag |
| `Temperature` | DHT22 | Celsius ($^\circ\text{C}$) | Ambient air temperature |
| `Humidity` | DHT22 | Percentage (%) | Relative air humidity |

---

## 📜 Citation & License

### Dataset License
The dataset provided in `Raw_Sensor_Data_Landslide_Monitoring.xlsx` and related field logs are licensed under the **Creative Commons Attribution 4.0 International (CC BY 4.0)** license.

### Original Reference
> Nisit Pukrongta, Boonyarit Kumkhet, Srikulnath Nilnoree, Taweephong Suksawat, Tanaporn Pechrkool, Virote Pirajnanchai.  
> *Data for: An IoT-Based Multi-Sensor Monitoring System with LoRaWAN for Landslide Early Detection in Risk-Prone Areas.*
