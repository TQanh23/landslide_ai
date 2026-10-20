# m12_7 report: dự báo độ ẩm đất bằng học máy cho cảnh báo sớm, mô phỏng và dữ liệu LoRaWAN Pukrongta

Plan: `artifacts/decisions/m12_7_plan.md` (`bde4d2f`). Deviations D1–D18 (`aeacdc9`) được commit trước lần chạy chính thức đầu tiên; D19 (`f46a821`, vòng chỉnh gate R thứ nhất) được commit trước lần chạy lại.

Lần chạy đầy đủ (2026-10-20, máy local, 70 s): G1–G6 PASS. Gate R: vòng 0 FAIL, vòng 1 PASS. Tỷ lệ phá hủy trên TRAIN + VAL là 0,50.

Dữ liệu nút ảo và các lần phá hủy mang tag `SIMULATED_SENSOR`; dữ liệu Pukrongta mang `THIRD_PARTY_SENSOR`. Đây là prototype thử nghiệm, chưa kiểm chứng ngoài thực địa và không phải hệ thống cảnh báo vận hành.

## Kết luận

**Q1 (dữ liệu thật): không.** Theo quy tắc chốt trước, H không tốt hơn cả P0 (persistence) và P1 (ngoại suy tuyến tính) với nguồn huấn luyện nào, và dữ liệu mô phỏng không "có ích":
- P0 tốt nhất hoặc gần tốt nhất ở cả 4 ô (2 node × 2 h). H thắng P0 ở 2 ô, nhưng chỉ chênh 1–2%: H(S1) ở Node1 6 h, H(S0) ở Node2 6 h.
- Trên Node1, H học từ mô phỏng (S1) tránh được sai số lớn của H học từ dữ liệu thật (S0). Kỹ năng so với P0: S1 −0,07 và +0,02, S0 −1,25 và −1,13 (h = 3 h và 6 h). Trên Node2 thì ngược lại: S1 kém S0.
- Toàn bộ cặp TEST hợp lệ rơi vào lúc khô. Không có cặp nào trong 24 h sau khi bắt đầu mưa, nên Q1 chỉ đo dự báo lúc khô. Phần dự báo có xét mưa chưa kiểm được trên dữ liệu thật, giống m12_4.

**Q2 (kịch bản mô phỏng): W2 không cảnh báo sớm hơn W1 (`NOT_EARLIER`).** Kết quả này không cho thông tin để so W1 với W2: quy tắc chọn ngưỡng (D11) cho θ_alarm = 100 với cả W1, W2 và W2b, nên W1 và W2 không phát hiện lần phá hủy nào ở TEST. Chẩn đoán dưới đây là mô tả, làm sau khi có kết quả:
- Trên VAL, ở mọi ngưỡng thỏa ràng buộc báo giả ≤ 0,5/30 ngày, W1 và W2 phát hiện nhiều nhất 1/4 nút phá hủy. Khi nút bỏ sót tính 0 h, trung vị thời gian báo trước vì vậy luôn bằng 0, và luật hòa "chọn ngưỡng cao hơn" đẩy ngưỡng lên 100. Ví dụ, θ = 85 trên VAL phát hiện 1/4 với 0 báo giả: W1 báo trước 29,5 h, W2 32,5 h.
- Nguyên nhân sâu hơn: θ_crit tương đối theo bão hòa (D1), offset ban đầu ±10 và lắp lại cảm biến ±40 làm mức đo ở 60 cm lúc phá hủy khác nhau nhiều giữa các nút. Ví dụ SIM32: θ₆₀ thật ≈ 71, cảm biến đọc ≈ 95. Vì vậy một ngưỡng độ ẩm tuyệt đối chung không tách được nút sắp phá hủy.

**W3 (góc nghiêng)** phát hiện mọi lần phá hủy: 4/4 ở TEST-in và 2/2 ở TEST-out, với báo giả 0,09 và 0,22/30 ngày. Thời gian báo trước ngắn ở TEST-in (trung vị 2,6 h) và dài hơn ở TEST-out (17,3 h). Trong mô phỏng, góc nghiêng được sinh trực tiếp từ dịch chuyển D, nên đây là hệ quả của giả định mô phỏng hơn là bằng chứng về cảm biến.

## Q1: MAE trung bình 3 độ sâu trên TEST Pukrongta (điểm %, mọi cặp hợp lệ, đều lúc khô)

| Node | h | số cặp | P0 | P1 | H S0 | H S1 | H S2 |
|---|---|---|---|---|---|---|---|
| Node1 | 3 h | 152 | **0,72** | 1,50 | 1,62 | 0,78 | 0,77 |
| Node1 | 6 h | 134 | 1,02 | 2,48 | 2,16 | **1,00** | 1,01 |
| Node2 | 3 h | 268 | **1,83** | 2,92 | 2,25 | 2,30 | 2,26 |
| Node2 | 6 h | 190 | 3,09 | 5,50 | **3,05** | 3,62 | 3,53 |

S0 = nửa TRAIN của chính node đó (751–1916 cặp); S1 = 24 nút ảo TRAIN (40–52 nghìn cặp); S2 = S0 + S1. Kết quả theo từng độ sâu ở `m12_7_forecast_real.csv`.

## Q2: cảnh báo trên 16 nút ảo TEST (ngưỡng chọn trên 8 nút VAL)

Mất gói thêm 0%:

| Nhóm (số nút phá hủy) | Bộ | Ngưỡng | Phát hiện | Báo trước trung vị (p25), h | Báo giả/30 ngày |
|---|---|---|---|---|---|
| TEST-in (4) | W1 | 100 | 0/4 | – | 0,00 |
| | W2 (AI, S1) | 100 | 0/4 | – | 0,09 |
| | W2b (P1) | 100 | 1/4 | 65,3 | 1,77 |
| | W3 | 0,4° | 4/4 | 2,6 (1,1) | 0,09 |
| TEST-out (2) | W1 | 100 | 0/2 | – | 0,00 |
| | W2 (AI, S1) | 100 | 0/2 | – | 0,07 |
| | W2b (P1) | 100 | 0/2 | – | 2,26 |
| | W3 | 0,4° | 2/2 | 17,3 (10,4) | 0,22 |

Mất gói thêm 20% (Gilbert–Elliott, cụm TB 3 gói, 5 seed):
- W3: TEST-in phát hiện 0,95 ± 0,11, trung vị 2,0 h, báo giả 0,05 ± 0,05/30 ngày; TEST-out phát hiện 1,00, trung vị 15,7 h, báo giả 0,15 ± 0,05.
- W1 và W2 vẫn không phát hiện lần phá hủy nào.
- W2b: TEST-in phát hiện 1/4, trung vị 62,7 h, báo giả 1,45 ± 0,20.

## Bộ mô phỏng

Có 48 nút ảo, mỗi nút 60 ngày. Mô hình gồm: ba bể thấm với thoát nước sâu riêng; nhiễu cảm biến là AR(1) Gaussian cộng các đợt lệch ("glitch") ước lượng từ nửa TRAIN; lắp lại cảm biến ±40 điểm; kẹt ở 100 tại 20 cm; mất gói; biến dạng v ∝ max(0, θ₆₀ − θ_crit)ⁿ·exp(D/D₀). Với biến dạng này, nghịch đảo vận tốc tuyến tính dưới lực kích thích không đổi (D2).

Gate R so thống kê hiệu một bước, mất dữ liệu, mưa và góc nghiêng với nửa TRAIN:
- Vòng 0 FAIL vì ACF trễ 1 của hiệu ở 20/40 cm: glitch một ô quá "nhọn rồi về".
- Vòng 1 (D19) cho glitch có độ dài hình học (TB 11 ô, ước lượng trên TRAIN) và PASS mọi mục.

Gate R không so mức độ ẩm tuyệt đối: mức đo của nút ảo thấp hơn Pukrongta (trung vị ở 20/40/60 cm là 25/35/39 trên nút ảo TRAIN, so với 52–93 trên nửa TRAIN thật). Các khoảng tham số được chọn bằng seed dev, chỉ dùng nửa TRAIN (D3).

## Giới hạn

- Thời gian báo trước, tỷ lệ phát hiện và báo giả chỉ đo trên kịch bản mô phỏng; chúng không phải số đo thực địa và không chứng minh năng lực cảnh báo. Chỉ đánh giá A dùng dữ liệu đo thật.
- Quy luật biến dạng, θ_crit và quan hệ góc nghiêng = c·D là giả định của bộ mô phỏng. Phá hủy do θ₆₀ điều khiển, nên về nguyên tắc W1, W2 có lợi thế; W3 còn được lợi hơn, vì góc nghiêng chỉ phản ánh D cộng nhiễu.
- Mẫu nhỏ: chỉ 6/16 nút TEST bị phá hủy (4 TEST-in, 2 TEST-out), 4/8 nút VAL; không kiểm định thống kê. Q1: 2 node, 12–16 ngày TEST, chỉ lúc khô; dữ liệu đo ở Thái Lan.
- Điểm yếu của quy tắc chọn ngưỡng (D11) chỉ được nhận ra sau khi có kết quả. Verdict ở trên giữ nguyên theo quy tắc chốt trước. Mọi phân tích độ nhạy với quy tắc chọn ngưỡng khác phải ghi là post-hoc trong một deviation mới.
- Không tuyên bố rằng dự báo độ ẩm bằng AI cho cảnh báo, hay huấn luyện AI trên dữ liệu mô phỏng, là mới (Orland 2020, Hemalatha 2019, Thirugnanam 2020, Cheon 2025, Leonarduzzi 2022, Peres & Cancelliere 2014). Những điểm được phép nói là mới: nút LoRaWAN giá rẻ có lắp lại cảm biến; bộ mô phỏng hiệu chỉnh nhiễu từ dữ liệu LoRaWAN thật, với phần dự báo kiểm trên dữ liệu thật; lợi ích đo bằng thời gian báo trước trong một chuỗi nút IoT.

## Tệp

Kết quả đầy đủ ở `results/m12_7/`, bao gồm `m12_7_sim_nodes.parquet`. Bản sao không gồm parquet ở `artifacts/results/m12_7/`; gate ở `artifacts/gates/m12_7_gate_result.json`. Code: `experiments/iot/m12/run_m12_7_forecast_warning.py`.
