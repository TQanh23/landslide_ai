# m12_4 report: dual prediction độ ẩm đất trên dữ liệu Pukrongta LoRaWAN

Plan: `artifacts/decisions/m12_4_plan.md` (`8e9b0fe`). Deviations D1–D13: `artifacts/decisions/m12_4_deviations.md` (`ce226dd`, commit trước khi viết code). Lần chạy ngày 2026-10-19 mất 1036 s trên máy local; gate G1–G5 đều PASS. Đây là prototype thử nghiệm, không có tuyên bố vận hành. Dữ liệu mang tag `THIRD_PARTY_SENSOR`. Việc truyền gói là mô phỏng (`transmission=SIMULATED`), và airtime không phải năng lượng đo.

## Kết luận

Theo quy tắc chốt trước (plan mục 5), **cả P2 (HGB) và P3 (MLP) đều không tốt hơn**: trên cả hai node, không có mức ε nào mà chúng gửi ít gói hơn P0 hoặc P1. Trong giao thức trong node, P2 và P3 gửi ở 70–100% số ô hợp lệ (19–31 gói/ngày, gần bằng gửi cố định 10 phút). Bộ dự báo gửi ít gói nhất ở mọi ε là P0 persistence (send-on-delta): so với gửi cố định 10 phút, P0 tiết kiệm 75–84% số gói ở Node1 và 78–93% ở Node2, trong khi sai số tái tạo vẫn ≤ ε. Send-on-delta là kỹ thuật đã có từ trước, không phải đóng góp mới.

**Luận điểm "có xét mưa" không kiểm được.** Ở TEST của cả hai node không có ô mưa hợp lệ nào (`n_rain_change` = 0 ở mọi lần chạy). Node1 TEST không có mưa. Node2 TEST có 236 ô mưa, nhưng trong đợt mưa 7/4, Soil40cm ở mức 100 và Soil60cm ở mức 99–100 (195 và 194 ô `AMBIGUOUS_100`). Theo D1, một ô có bất kỳ độ sâu nào là `AMBIGUOUS_100` thì cả ô bị coi là thiếu. Vì vậy hình chuỗi tái tạo quanh ngày 7/4 không có đường tái tạo nào. Plan đã đặt quy tắc coi `AMBIGUOUS_100` là thiếu, nhưng lúc viết plan chưa ước lượng quy tắc này loại bao nhiêu ô mưa.

## Số gói/ngày trên TEST (giao thức trong node; P3: trung bình 5 seed, độ lệch chuẩn ≤ 1,1)

| | ε | P0 | P1 | P2 | P3 |
|---|---|---|---|---|---|
| Node1 | 1 | **7,8** | 10,1 | 30,8 | 30,8 |
| | 2 | **6,2** | 7,7 | 30,4 | 30,8 |
| | 3 | **5,3** | 6,0 | 30,3 | 30,8 |
| | 5 | **4,8** | 5,2 | 24,8 | 30,8 |
| Node2 | 1 | **6,0** | 10,5 | 26,3 | 27,1 |
| | 2 | **4,1** | 6,2 | 23,7 | 25,1 |
| | 3 | **2,9** | 4,5 | 21,3 | 23,5 |
| | 5 | **1,9** | 2,5 | 19,3 | 20,1 |

Gửi cố định 10/30/60 phút: Node1 30,8 / 12,3 / 7,7 gói/ngày, Node2 27,6 / 9,5 / 5,0 gói/ngày. Các con số thấp vì chỉ khoảng 20% ô TEST hợp lệ (Node1 377/1763, Node2 455/2371). Gửi cố định không có giới hạn sai số: sai số lớn nhất là 24 điểm (Node1, 30 phút) và 13 điểm (Node2, 30 phút). P0 ở ε = 1 gửi ít gói hơn gửi cố định 30 phút mà sai số lớn nhất chỉ 1 điểm. Với payload 12 byte và SF7, airtime của P0 là 168 ms/ngày (Node2, ε = 2), so với 1139 ms/ngày khi gửi cố định 10 phút. Ở SF10, hai con số tương ứng là 1175 và 7980 ms/ngày.

Chéo node (phụ): P2 và P3 fit trên Node1 rồi chấm Node2 thì gửi ở mọi ô (27,6 gói/ngày). Fit trên Node2 rồi chấm Node1 cho 12–30 gói/ngày. Cả hai hướng đều kém P0.

## Nguyên nhân (chẩn đoán mô tả, sau khi có kết quả)

Kỹ năng dự báo thuần trên TEST, đo bằng MAE ở k = 6 (tương ứng 1 giờ):
- Node1: P0 1,04, P1 1,32, P2 3,70, P3 15,4 ± 8,2.
- Node2: P0 0,99, P1 1,18, P2 5,53, P3 7,57 ± 0,50.

Trên TRAIN, P2 tốt hơn P0 (Node1 0,15 so với 0,84; Node2 0,39 so với 0,96). Như vậy mô hình học được trên TRAIN nhưng không chuyển được sang TEST. Dự đoán Δ thay cho giá trị tuyệt đối không xử lý được vấn đề này, vì mức nền vẫn nằm trong đặc trưng đầu vào. Giữa TRAIN và TEST, mức nền dịch chuyển:
- Node1 Soil40cm: trung vị TRAIN 53, trung vị TEST 92 (do lần lắp lại cảm biến, giống m12_3).
- Node2 Soil20cm: TRAIN 83, TEST 35.

Ở Node1 TEST, đặc trưng "số ô từ đầu đợt mưa" luôn bằng mức trần 1008. Khi gặp giá trị ngoài miền huấn luyện, MLP ngoại suy và cho sai số rất lớn. Đây là lần thứ hai (sau m12_3) mô hình học trên nửa đầu chuỗi thất bại vì cảm biến bị lắp lại.

## Giới hạn

- Chỉ có 2 node và 12–16 ngày TEST, trong đó khoảng 20% ô hợp lệ. Không có ô mưa hợp lệ ở TEST.
- Không kiểm định thống kê.
- Giờ địa phương được giả định là Asia/Bangkok.
- Airtime chỉ tính payload PHY 12 byte, chưa cộng khoảng 13 byte header/MIC của LoRaWAN (D11). Airtime cũng không phải năng lượng đo.
- Không đánh giá cảnh báo sạt lở.
- Dual prediction đã có từ trước (Santini & Römer 2006). Kết quả ở đây chỉ mô tả hành vi của các bộ dự báo trên dữ liệu này.

## Tệp

Kết quả đầy đủ ở `results/m12_4/`; bản sao nhỏ ở `artifacts/results/m12_4/`, gate ở `artifacts/gates/m12_4_gate_result.json`. Code: `experiments/iot/m12/run_m12_4_dual_prediction.py`.
