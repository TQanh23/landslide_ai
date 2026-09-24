# Dashboard Backend Service

## Overview
FastAPI backend service serving early warning status, sensor telemetry time series, and spatial susceptibility risk maps.

## Endpoints
- `GET /api/v1/health`: Service health check.
- `GET /api/v1/status`: Current system operational status and frozen LSA version.
- `GET /api/v1/telemetry/latest`: Latest readings from physical and simulated nodes.
- `GET /api/v1/warning/current`: Current active early warning alert level (NORMAL, ADVISORY, WATCH, WARNING, DANGER).
- `GET /api/v1/map/susceptibility`: GeoJSON spatial susceptibility overlay for GIS rendering.
