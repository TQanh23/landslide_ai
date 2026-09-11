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
├── 📡 wsn_data/                                   # Module IoT & Mạng Cảm Biến Hiện Trường
│   ├── Raw_Sensor_Data_Landslide_Monitoring.xlsx  # Dữ liệu đo thô từ trạm (Node1, Node2)
│   ├── ReadMe_Dataset_Description.txt              # Mô tả thông số và từ điển biến cảm biến
│   ├── Processed_Node1.csv / Processed_Node2.csv  # Chuỗi thời gian cảm biến đã tiền xử lý
│   ├── wsn_landslide_data.csv / *_cleaned.csv      # Log giám sát tổng hợp mạng WSN
│   ├── preprocess_raw_sensor_data.ipynb            # Pipeline tách và tiền xử lý dữ liệu thô
│   ├── isolation_forest_raw_sensor_data.ipynb      # Phát hiện bất thường cảm biến (Unsupervised)
│   ├── xgboost_raw_sensor_data.ipynb               # Hồi quy XGBoost dự đoán góc nghiêng & rung chấn
│   ├── wsn.ipynb / RF_wsn_data.ipynb               # Kỹ thuật đặc trưng Peak/RMS & cảnh báo mức rủi ro
│   ├── validate_wsn_data.ipynb                     # Kiểm định dữ liệu mạng WSN
│   ├── movement_detect_model.pkl / *_features.pkl  # Mô hình phát hiện chuyển động mặt đất
│   └── *.png (XGB_Predictions, Anomaly_Plot,...)   # Biểu đồ đánh giá phát hiện bất thường & dự báo
│
├── 🌦️ HN_data/                                    # Khí Tượng, Thủy Văn & Mô Phỏng Vật Lý
│   ├── openweather_data.csv / openweather_logger.* # Thu thập dữ liệu thời tiết trực tiếp từ API
│   ├── openmeteo_data.ipynb                        # Trích xuất dữ liệu lịch sử từ Open-Meteo
│   ├── hanoi_openmeteo_*.csv / hanoi_weather_*.csv # Tập dữ liệu khí tượng Hà Nội
│   ├── hanoi_weather_forecasting.ipynb             # Dự báo chuỗi thời gian khí tượng (nhiệt, ẩm, mưa)
│   ├── rain.ipynb                                  # Huấn luyện mô hình kích hoạt sạt lở do mưa lũ
│   ├── dataset_gen.ipynb                           # Mô phỏng cân bằng mái dốc Monte Carlo (Landlab)
│   ├── local_dem.tif / slope_evelation.ipynb       # Raster DEM & phân tích độ dốc cao trình
│   ├── LSTM_model.ipynb / XGBoost.ipynb            # Mô hình chuỗi thời gian khí tượng sâu
│   └── *_models.pkl / *_features.pkl               # Mô hình dự báo mưa & ước lượng thời tiết
│
├── 🏔️ sapa_data/                                  # Dữ Liệu & Đặc Trưng Sạt Lở Khu Vực Sa Pa
│   ├── Sapa_2023.csv                               # Dữ liệu đo đạc Sa Pa năm 2023
│   ├── sapa_ews_features.csv                       # Đặc trưng cảnh báo sớm khu vực Sa Pa
│   └── sapa_silver_standard_dataset.csv            # Tập dữ liệu chuẩn bạc Silver Standard
│
├── 🛰️ satelite_data/                              # Viễn Thám Vệ Tinh, GIS & Cào Dữ Liệu
│   ├── data/                                       # Kho dữ liệu Master GIS (Sentinel-2, ERA5, GPM, SRTM, COOLR)
│   ├── Sentinel-2_data_crawl.ipynb                 # Trích xuất băng phổ Sentinel-2 (B2, B3, B4, B8)
│   ├── era5_land_data_crawl.ipynb                  # Cào dữ liệu tái phân tích ERA5-Land
│   ├── GPM_IMERG_data_crawl.ipynb                  # Cào lượng mưa vệ tinh GPM IMERG
│   ├── srtm_data_crawl.ipynb / OpenLandMap_*.ipynb # Trích xuất độ cao số SRTM & thổ nhưỡng
│   ├── landslide_inventory_data_crawl.ipynb        # Dữ liệu vị trí sạt lở lịch sử NASA COOLR
│   ├── clean_sentinel_data.ipynb / merge_data.*    # Làm sạch & ghép nối dữ liệu viễn thám
│   ├── lsa_batch_export_optimized.ipynb            # Xuất batch dữ liệu lớn trên Earth Engine
│   └── verify_sentinel2_causal_filling.*           # Kiểm định tính bất biến nhân quả (Zero Lookahead Leakage)
│
├── 🔍 LSA_ensemble/                               # Ensemble Nhạy Cảm Sạt Lở & Kiểm Định Không Gian
│   ├── landslide_data_preparation.ipynb            # Pipeline chuẩn bị dữ liệu không gian LSA
│   ├── landslide_model_training.ipynb              # Huấn luyện ensemble mô hình (XGBoost, RF, ExtraTrees,...)
│   ├── landslide_shap_analysis.ipynb               # Phân tích giải thích mô hình SHAP (XAI)
│   ├── landslide_2017_vs_2023_analysis.ipynb       # Phân tích so sánh thời gian 2017 vs 2023
│   ├── 01_data_audit.ipynb                         # Kiểm định chất lượng dữ liệu không gian
│   ├── 02_spatial_feature_audit.ipynb              # Kiểm định rò rỉ đặc trưng không gian
│   ├── 03_feature_selection.ipynb                  # Lựa chọn đặc trưng dựa trên VIF & vật lý
│   ├── 04_spatial_susceptibility_models*.ipynb     # Mô hình nhạy cảm sạt lở không gian
│   ├── LANDSLIDE_AUDIT_REPORT.md                   # Báo cáo kiểm định toàn diện (Audit Report)
│   ├── run_advanced_audits.py / audit_*.py         # Pipeline tự động kiểm định AOA & Conformal
│   └── outputs/                                    # Kết quả kiểm định, metric và model checkpoints
│
├── 📂 prepared_data/                              # Tập dữ liệu chia tách (train.csv, val.csv, test.csv)
├── 🤖 trained_models/                             # Trọng số mô hình ML (.joblib) & kết quả dự đoán
├── 📊 shap_outputs/                               # Giá trị SHAP (.npz) & biểu đồ giải thích mô hình
│
├── 👁️ image_data/                                 # Thị Giác Máy Tính (Computer Vision)
│   ├── json_to_mask.ipynb                          # Chuyển đổi nhãn đa giác LabelMe sang PNG Mask
│   ├── densenet-121.ipynb                          # Phân đoạn sạt lở quang học U-Net DenseNet-121
│   ├── Dataset landslide/                          # Ảnh quang học RGB hiện trường sạt lở
│   ├── Label/                                      # File JSON tọa độ đa giác gán nhãn LabelMe
│   └── Masks/                                      # Ảnh mặt nạ nhị phân 1-kênh phục vụ huấn luyện
│
├── 🎥 video_data/                                 # Kho Video Hiện Trường Sạt Lở Thực Tế (27 clips)
│
├── ⚙️ Cấu hình dự án
│   ├── requirements.txt                            # Danh sách thư viện đồng bộ cho toàn bộ dự án
│   ├── .gitignore                                  # Danh sách loại trừ Git (đã dọn dẹp cache & pkl)
│   └── README.md                                   # Tài liệu dự án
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

Install the required dependencies using the unified requirements file:

```bash
pip install -r requirements.txt
```

---

### 2. Running Automated Weather Logging
To start collecting live weather metrics using OpenWeather API:

```bash
# Set your OpenWeather API key environment variable (or use default)
$env:OPENWEATHER_API_KEY="YOUR_API_KEY_HERE"

# Run logger
python HN_data/openweather_logger.py
```

---

### 3. Running Sensor Anomaly & Movement Warning Pipeline
Open and execute `wsn_data/wsn.ipynb` or `wsn_data/isolation_forest_raw_sensor_data.ipynb` in Jupyter Notebook or VS Code to process WSN data and generate 5-minute movement alert levels:

```python
# Alert Rules (wsn_data/wsn.ipynb)
# - NGUY HIỂM (DANGER): Peak acceleration or rotation > 1.5x of 95th percentile threshold
# - CÓ RUNG (WARNING): Peak or RMS metrics cross 95th percentile threshold
# - BÌNH THƯỜNG (NORMAL): Metrics within baseline range
```

---

### 4. Training Image Segmentation Model (DenseNet-121)
To train the U-Net DenseNet-121 segmentation model on landslide optical photos:

1. Ensure masks are generated via `image_data/json_to_mask.ipynb`.
2. Run `image_data/densenet-121.ipynb`.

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
