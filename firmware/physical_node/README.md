# Physical IoT Prototype Node (Node 1)

## Overview
This directory documents the hardware architecture, firmware pinout, and communication protocol for the single physical prototype transmission node deployed for in-situ slope sensing.

> [!NOTE]
> The LandslideAI system currently operates **one physical prototype node** for communication and data ingestion validation. Larger multi-node spatial network experiments are driven by the synthetic geotechnical stream simulator (`src/iot/simulator/node_simulator.py`).

## Hardware Specifications
- **MCU**: ESP32 dual-core microcontroller (240 MHz)
- **RF Module**: SX1276 LoRa transceiver operating on AS923 (923–925 MHz)
- **Sensors**:
  - **IMU**: MPU6050 (3-axis accelerometer and gyroscope for tilt detection)
  - **Soil Moisture**: Capacitive soil moisture sensors installed at 3 depths: 20 cm, 40 cm, 60 cm
  - **Vibration**: 801S high-sensitivity vibration sensor
  - **Environment**: DHT22 digital temperature and relative humidity sensor
  - **Rain Presence**: Digital rain sensor board

## M11 Sensor Contract
All transmitted telemetry is converted by the ingestion gateway to standard JSON adhering to the M11 sensor contract:
- `node_id`: string (e.g. `"Node1"`)
- `timestamp`: UTC ISO-8601 string
- `sampling_interval`: 10 minutes
- `provenance`: `"PHYSICAL_SENSOR"`
- `sensors`:
  - `temperature` ($^\circ\text{C}$)
  - `humidity` (%)
  - `soil_moisture_20cm` (%)
  - `soil_moisture_40cm` (%)
  - `soil_moisture_60cm` (%)
  - `pressure` ($\text{hPa}$)
  - `tilt` ($^\circ$)
  - `displacement` ($\text{mm}$)
  - `vibration` (analog score $0-1023$)
