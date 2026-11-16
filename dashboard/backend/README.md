# Dashboard thử nghiệm (m16_2): dữ liệu

Không có server API hay cơ sở dữ liệu. Dashboard (`src/dashboard/`) chỉ đọc gói dữ liệu m16_1 và không tính lại bộ báo, mức hay ngưỡng nào.

## Đọc dữ liệu gì

- Mặc định: bản mirror đã commit `artifacts/results/m16_1/` (mọi file < 10 MB). Biến môi trường `M16_1_DATA_DIR` đổi sang bản khác, ví dụ `results/m16_1`.
- `src/dashboard/data.py` kiểm SHA256 của mọi file theo `m16_1_mirror_manifest.json` trước khi đọc (sai lệch thì dừng), rồi đọc từng lát kịch bản × dict QC × quy tắc × nút bằng bộ lọc parquet, có `st.cache_data`.
- File: `m16_1_timeline.parquet`, `m16_1_truth.parquet`, `m16_1_sites.geojson`, `m16_1_map.png` và `m16_1_map_bounds.json`, `m16_1_milestones.csv`, `m16_1_level_durations.csv`, `m16_1_experiment_config.json`; `config/warning_config.yaml` cho tên và màu mức.

## Provenance

| Chuỗi | Nhãn |
| --- | --- |
| Nút `TT_2017` (phát lại HYDRUS), `MCC_S1` (simulator S1) | `SIMULATED_SENSOR` |
| Node1, Node2 Pukrongta et al. (CC BY 4.0), truyền `SIMULATED_REPLAY` | `THIRD_PARTY_SENSOR` |
| Mưa GPM IMERG | `HISTORICAL_REMOTE_SENSING` |
| Bản đồ lsa2_8 và điểm sạt 2017 | `HISTORICAL_EVENT` |
| h, θ, FS của HYDRUS-1D (m14_2) | đầu ra mô hình |

Không đặt chuỗi `SIMULATED_SENSOR` và `THIRD_PARTY_SENSOR` trên cùng một biểu đồ.

## Giới hạn

Prototype thử nghiệm, chưa kiểm chứng ngoài thực địa. Mức hiển thị không phải cảnh báo; sự thật trong các kịch bản là FS < 1 của mô hình, không phải sạt lở thật. Không có nhập liệu ngoài bộ lọc, không kết nối dịch vụ ngoài, không triển khai công khai.
