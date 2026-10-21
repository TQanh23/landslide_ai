# m12_9 report: phân tích bổ sung post-hoc cho bài AI4CONS 2026

Plan: `artifacts/decisions/m12_9_plan.md`. Code: `experiments/iot/m12/run_m12_9_posthoc.py`; code này import m12_7 và m12_8 mà không sửa. Lần chạy 2026-10-21, máy local, 55 s; G1, G2, G3, G5, G6 đều PASS.

**Mọi kết quả ở đây là post-hoc và chỉ mô tả.** Chúng được đưa ra sau khi xem m12_7 và m12_8, để trả lời phản biện nội bộ. Verdict Q1, Q2 (m12_7) và Q2′ (m12_8) giữ nguyên. Nút ảo là `SIMULATED_SENSOR`; Pukrongta là `THIRD_PARTY_SENSOR`. Prototype thử nghiệm; không tuyên bố vận hành.

Tái lập: sinh lại đúng 88 nút m12_8, `sim_params` bằng nhau tuyệt đối với m12_8. H fit lại trên 40 294 cặp. Với PRE = 24 h, ngưỡng (11, 14) và trung vị hiệu cặp (1,42 h; 1,50 h) đúng như m12_8. θ thật và D bằng nhau từng phần tử giữa V0, V1, V2.

## A. Độ giống thật ngoài mẫu (`m12_9_realism_holdout.csv`)

- Trên nửa TRAIN (trong mẫu), mọi mục đạt theo quy tắc "khớp ít nhất một nút". Theo quy tắc "khớp cả hai nút", 11/26 mục không đạt.
- Trên nửa TEST (ngoài mẫu), 22/26 mục đạt theo "ít nhất một nút" và 13/26 theo "cả hai nút". Bốn mục không đạt:
  - **Mất dữ liệu (ba độ sâu, cùng một chỉ số):** nút ảo 0,074; TEST thật 0,48 (Node1) và 0,21 (Node2), do mất nhiều ngày.
  - **Ô bằng 100 ở 20 cm:** nút ảo 0,028; TEST thật 0,31 và 0.
  - Node2 TEST có 54% và 41% ô bằng 100 ở 40 và 60 cm. Nút ảo có 0, nhưng mục này vẫn đạt nhờ Node1 (0).
- Mục `amb100_frac` (ô bằng 100) có trong gate R nhưng chưa được đưa vào bài. Ở 20 cm, nút ảo có 0,028, so với 0,42 (Node1) và 0,05 (Node2) trên TRAIN.
- **Mức đo (trung vị ô CLEAN):** nút ảo 28/38/44 ở 20/40/60 cm; thật 52–99.
- **Đáp ứng với mưa:** dữ liệu thật có rất ít đợt mưa có dữ liệu sạch (Node1 TRAIN 1 đợt, Node2 TRAIN 3, Node2 TEST 5), nên không kiểm được.
  - 20 cm: mức tăng trong 6 h sau khi mưa có trung vị 16 điểm trên nút ảo (127 đợt), so với 6 (n = 1) và 3 (n = 5) trên dữ liệu thật.
  - 60 cm: trung vị 1 điểm ở cả hai.

## B. Ví dụ 1: vì sao không có cặp lúc mưa (`m12_9_q1_pair_accounting.csv`)

- Node1 TEST không có ô mưa nào.
- Node2 TEST có 195 ô mưa và 545 ô trong 24 h sau khi bắt đầu mưa. Không ô nào có cả ba độ sâu CLEAN:
  - 40 cm: 400 ô bằng 100, 110 ô mất.
  - 60 cm: 371 ô bằng 100, 110 ô mất.

## C. Hiệu cặp W2 − W1 (`m12_9_paired_stats.csv`)

| Nhóm | Số cặp (số nút) | Trung vị | KTC 95% bootstrap theo sự kiện | KTC 95% bootstrap theo nút | W2 sớm hơn / bằng / muộn hơn | Kiểm định dấu p |
|---|---|---|---|---|---|---|
| TEST-in | 34 (20) | 1,4 h | 0,0–3,0 | 0,0–2,8 | 22 / 6 / 6 | 0,004 |
| TEST-out | 33 (9) | 1,5 h | 1,0–1,7 | 1,1–1,7 | 30 / 2 / 1 | < 0,001 |

## D. Độ nhạy

- **Cửa sổ phát hiện:** với PRE = 12, 24 và 48 h, ngưỡng chọn trên VAL không đổi (ρ = 11 và 14). Trung vị hiệu cặp là 1,4–1,7 h, và các điều kiện của quy tắc Q2′ đều thỏa (`m12_9_window_sensitivity.csv`).
- **Quét ρ trên TEST** (`m12_9_rho_sweep_test.csv`, `m12_9_fig_tradeoff`): ở cùng thời gian báo giả, W2 có tỷ lệ phát hiện cao hơn hoặc bằng W1 trên gần như toàn bộ đường cong, ở VAL, TEST-in và TEST-out. So ở cùng ρ, nơi thời gian báo giả gần bằng nhau:
  - TEST-in, ρ = 11: W2 0,85 so với W1 0,74 (4,2% cả hai); ρ = 14: 0,79 so với 0,55 (2,7% và 2,8%).
  - TEST-out, ρ = 11: 0,89 so với 0,78.

## E. Ablation lớp cảm biến (`m12_9_ablation.csv`)

Đích trạng thái nguy hiểm, luật chọn ngưỡng m12_8. Mỗi ô ghi tỷ lệ phát hiện TEST-in / TEST-out.

| Biến thể | A1, ngưỡng tuyệt đối chung | W1, tương đối | W2, tương đối + dự báo |
|---|---|---|---|
| V0 đầy đủ | 0,32 / 0,27 (θ = 68; thời gian báo giả 7,1% / 6,6%) | 0,74 / 0,78 | 0,79 / 0,82 |
| V1 không offset, không lắp lại | 0,36 / 0,49 (θ = 62) | 0,68 / 0,73 | 0,79 / 0,82 |
| V2 cảm biến lý tưởng | 0,36 / 0,49 (θ = 62) | 0,81 / 0,89 | 0,81 / 0,87 |

Đọc kết quả:
- Ngưỡng tuyệt đối chung vẫn kém ngay cả với cảm biến lý tưởng, vì θ_crit trải từ 31 đến 82 giữa các nút TEST (IQR 48–64).
- Offset và lắp lại cảm biến làm ngưỡng tuyệt đối kém thêm: phát hiện giảm từ 0,36/0,49 xuống 0,32/0,27, và thời gian báo giả trên TEST vượt 5%.
- Kết quả 0/6 của vòng một còn do đích 72 h trước phá hủy và luật chọn ngưỡng của m12_7, không chỉ do lớp cảm biến.

## Hình

`m12_9_fig_data`, `m12_9_fig_round1` (SIM32 m12_7, có θ_cr), `m12_9_fig_round2` (SIM5032 m12_8), `m12_9_fig_paired`, `m12_9_fig_tradeoff`. Nhãn tiếng Việt, dùng cho bài báo.
