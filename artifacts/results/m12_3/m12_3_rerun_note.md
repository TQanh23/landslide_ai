# m12_3 rerun note (2026-10-20)

Chạy lại `experiments/iot/m12/run_m12_3_racd.py` để có đủ bộ `results/m12_3/` trên máy local (lần chạy gốc ở môi trường khác, chỉ bản sao nhỏ được commit). Các file khác trong thư mục này **giữ nguyên là lần chạy gốc** (commit `8e65a8b`); ghi chú này không thay thế chúng. Prototype thử nghiệm, không tuyên bố vận hành.

## Môi trường

| | Lần gốc | Lần chạy lại |
|---|---|---|
| Nền tảng | Linux 6.18, Python 3.13.16 | Windows 11, Python 3.12.7 |
| pandas / numpy | 3.0.5 / 2.5.3 | 3.0.2 / 2.4.4 |
| scikit-learn / pyarrow | 1.9.1 / 26.0.0 | 1.8.0 / 25.0.1 |
| git HEAD | `1a3896a` | `6615e7d` |
| Thời gian | 165 s | 243 s |

## Kết quả

- Gate G1–G5 PASS, `m12_3_gate_result.json` trùng byte với bản gốc (cùng SHA256 input, 140 bản sao, 5002 sự kiện).
- Trùng byte: `split`, `events_placed`, `experiment_config`.
- Lệch nhỏ ở ngưỡng τ và cảm biến ảo (HistGradientBoosting khác phiên bản), kéo theo các bảng chỉ số. Macro-F1 lệch tối đa 0,0005, trùng đến 3 chữ số thập phân ở mọi phương pháp và node. Lệch lớn nhất: báo sai/ngày của RACD lúc mưa trên Node2, 130,0 → 128,7.
- R² cảm biến ảo vẫn âm ở 5/6 độ sâu (Node1 Soil40cm −30,86; Node2 Soil20cm −13,06).
- Kết luận không đổi: RACD không tốt hơn B1 QC theo quy tắc chốt trước.

## SHA256 các file lớn (chỉ có ở local, `results/` bị gitignore)

- `m12_3_metrics_cell.csv`: `9e8a8bf13de349b0826957c629cb7a9cdc2da713188302f4d5c19f479cb51eec`
- `m12_3_injected_faults.parquet`: `1fe2763a5e2660911429756615d4d21d1d5e0e1fb5d4ae269bc104afbe3a585f`
- `m12_3_summary.csv`: `5eba8575d921afcf4eae76a5be079e18762a8220125d8ad76651b425c40c6169`
