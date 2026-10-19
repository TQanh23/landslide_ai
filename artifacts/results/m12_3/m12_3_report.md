# m12_3 report: RACD trên dữ liệu Pukrongta LoRaWAN

Plan: `artifacts/decisions/m12_3_plan.md` (`1a3896a`). Chạy 2026-10-19, 165 s, gate G1–G5 PASS. Prototype thử nghiệm, không tuyên bố vận hành. Dữ liệu `THIRD_PARTY_SENSOR`; bản sao gây lỗi `SIMULATED_SENSOR`.

## Kết luận

Theo quy tắc chốt trước (mục 6), **RACD không tốt hơn baseline nào**: macro-F1 của RACD thấp hơn B1 QC ở cả hai node và chỉ cao hơn B2, B3. Luận điểm "xét mưa" cũng không đứng: lúc mưa trên Node2, RACD báo sai 130 lần/ngày, nhiều hơn B2 (116) và chỉ ít hơn RACD-noRain (146) một chút. Chỉ lớp quy tắc (RACD-rulesOnly) đạt macro-F1 cao, nhưng một phần là hiển nhiên vì quy tắc trùng định nghĩa lỗi MISSING, ZERO và lỗi thật.

## Macro-F1 (trung bình 5 seed, độ lệch chuẩn ≤ 0,009)

| Phương pháp | Node1 | Node2 |
|---|---|---|
| B1 QC placeholder | 0,370 | 0,337 |
| B2 Isolation Forest | 0,337 | 0,307 |
| B3 z-score bền | 0,327 | 0,315 |
| RACD | 0,360 | 0,323 |
| RACD-noRain | 0,359 | 0,326 |
| RACD-noCross | 0,378 | 0,309 |
| RACD-rulesOnly | 0,630 | 0,629 |

## Báo sai mỗi ngày trên ô CLEAN

| Phương pháp | Node1 khô | Node2 khô | Node2 mưa |
|---|---|---|---|
| B1 QC | 44 | 39 | 33 |
| B2 IF | 179 | 0,3 | 116 |
| RACD | 155 | 157 | 130 |
| RACD-noRain | 159 | 148 | 146 |

Node1 TEST (12,2 ngày) không có ô mưa nào, nên phép thử mưa chỉ có trên Node2 (236 ô mưa, 1,6 ngày ô CLEAN).

## Nguyên nhân

Cảm biến ảo không chuyển được sang TEST: R² âm ở 5/6 độ sâu (Node1 Soil40cm MAE 35,8, R² −30,9; Node2 Soil20cm MAE 32,5, R² −13,1). Mốc chia của Node1 (2025-03-25 09:30) nằm trước khoảng trống 6 ngày và lần lắp lại ngày 03-31, nên quan hệ giá trị tuyệt đối giữa các độ sâu ở TEST khác TRAIN. Ngưỡng τ là quantile 0,995 trên phần dư in-sample nên quá chặt khi gặp chế độ mới, gây báo sai rất nhiều. Recall theo sự kiện của RACD cao (SPIKE 0,84/0,93, STUCK 0,94/0,86, DRIFT ≈ 1,0) chủ yếu vì phương pháp gắn cờ quá nhiều ô.

## Giới hạn

2 node, 12–16 ngày TEST, lỗi gây nhân tạo không đại diện hết lỗi thật, giờ địa phương giả định Asia/Bangkok, không đánh giá cảnh báo sạt lở. Ô AMBIGUOUS_100 bị RACD gắn cờ khoảng 90%, chỉ mang tính mô tả.

## Tệp

`results/m12_3/` (bản sao nhỏ ở `artifacts/results/m12_3/`, gate ở `artifacts/gates/m12_3_gate_result.json`). Code `experiments/iot/m12/run_m12_3_racd.py`.
