# Dataset Description

Title: Data for: An IoT-Based Multi-Sensor Monitoring System with LoRaWAN for Landslide Early Detection in Risk-Prone Areas

Authors: Nisit Pukrongta, Boonyarit Kumkhet, Srikulnath Nilnoree, Taweephong Suksawat, Tanaporn Pechrkool, Virote Pirajnanchai

Corresponding Author: Boonyarit Kumkhet, Srikulnath Nilnoree

---

## 1. Overview
This dataset contains raw sensor readings collected from the developed IoT-based landslide monitoring system. The system utilizes LoRaWAN for communication between the Transmission Nodes (Tx) deployed in the field and the Receiver Gateway (Rx). The data captures environmental and geological parameters critical for analyzing landslide risks, including soil moisture at various depths, inclination (gyroscope), vibration, and weather conditions.

## 2. File Description
The dataset is provided in Microsoft Excel format (.xlsx) and/or Comma-Separated Values (.csv). The main data file contains the following sheets:

 RawData: The complete, aggregated time-series data from all sensor nodes.
 Node1: A subset of data filtered specifically for Sensor Node 1.
 Node2: A subset of data filtered specifically for Sensor Node 2.
 Dataplot / RealTime-Dashboard: Processed data sheets used for generating real-time graphs and visualization during the study.

## 3. Variable Dictionary (Column Description)
The following list describes the variables (columns) found in the dataset:

 Date / Date/Time: Timestamp of the data packet reception (Format: YYYY-MM-DD HH:MM:SS).
 Name / Station: Identifier of the Transmission Node (e.g., "Node1", "Node2").
 Rotation X: Gyroscope reading for the X-axis (Inclination/Tilt). Unit: Degrees (°).
 Rotation Y: Gyroscope reading for the Y-axis (Inclination/Tilt). Unit: Degrees (°).
 Rotation Z: Gyroscope reading for the Z-axis (Inclination/Tilt). Unit: Degrees (°).
 Acceleration X: Accelerometer reading for the X-axis.
 Acceleration Y: Accelerometer reading for the Y-axis.
 Acceleration Z: Accelerometer reading for the Z-axis.
 Raindrop: Rain sensor output indicating the presence of precipitation (Digital/Analog value).
 Vibration: Vibration sensor (801S) output indicating ground movement or shock.
 Soil20cm: Soil moisture content measured at a depth of 20 cm. Unit: Percentage (%).
 Soil40cm: Soil moisture content measured at a depth of 40 cm. Unit: Percentage (%).
 Soil60cm: Soil moisture content measured at a depth of 60 cm. Unit: Percentage (%).
 Temperature: Ambient air temperature measured by DHT22. Unit: Celsius (°C).
 Humidity: Relative humidity measured by DHT22. Unit: Percentage (%).

## 4. Methodology Notes
 Data Collection: Data was transmitted via LoRa (925 MHz) from the sensor nodes to the ESP32 Gateway and logged to Google Sheets.
 Missing Data: Some time intervals may have missing values due to LoRa transmission packet loss or power saving cycles.
 Sensors Used: - Soil Moisture: Capacitive Soil Moisture Sensors
    - IMU: MPU6050 (Gyroscope/Accelerometer)
    - Vibration: 801S Vibration Sensor
    - Environment: DHT22 (Temp/Hum)
    - Rain: Raindrops Detection Sensor Module

## 5. License
This dataset is licensed under a Creative Commons Attribution 4.0 International (CC BY 4.0) license.