# m12_8 report: cảnh báo trạng thái nguy hiểm bằng độ ẩm dự báo, ngưỡng tương đối theo nền từng nút, trên nút ảo mới

Plan: `artifacts/decisions/m12_8_plan.md` (`013fcbb`). Deviations D1–D15 (`3462898`) được commit trước lần chạy chính thức. Lần chạy chính thức là lần đầu và duy nhất: 2026-10-21, máy local, 57 s; G1–G6 đều PASS. Code: `experiments/iot/m12/run_m12_8_relative_warning.py`. Code này import `run_m12_7_forecast_warning.py` mà không sửa.

Mọi nút, sự kiện và lần báo trong m12_8 mang tag `SIMULATED_SENSOR`. Nhiễu ước lượng từ nửa TRAIN của Pukrongta (`THIRD_PARTY_SENSOR`), y hệt m12_7; nửa TEST Pukrongta không được dùng. Đây là prototype thử nghiệm, chưa kiểm chứng ngoài thực địa và không phải hệ thống cảnh báo vận hành. Kết quả m12_7 (Q2 `NOT_EARLIER`, ngưỡng θ_alarm = 100) giữ nguyên và được coi là vòng thứ nhất.

## Kết luận

**Q2′, W2 so với W1: `EARLIER`.** Theo quy tắc chốt trước, cảnh báo theo độ ẩm dự báo 6 h (W2, H nguồn S1) báo trạng thái nguy hiểm sớm hơn cảnh báo theo độ ẩm đo (W1). Cả hai nhóm TEST đạt cả ba điều kiện:

| Nhóm | Số cặp | Trung vị hiệu cặp lead W2 − W1 (KTC 95% bootstrap) | Phát hiện W2 / W1 | Báo giả/30 ngày W2 / W1 | Thời gian báo giả W2 / W1 |
|---|---|---|---|---|---|
| TEST-in | 34 | 1,4 h (0,0–3,0) | 0,79 / 0,74 | 0,41 / 0,39 | 2,7% / 4,2% |
| TEST-out | 33 | 1,5 h (1,0–1,7) | 0,82 / 0,78 | 0,14 / 0,20 | 0,3% / 0,8% |

Lợi thế nhỏ: khoảng 1,5 h, trong khi cửa sổ phát hiện dài 30 h. Ở TEST-in, khoảng tin cậy chạm 0. Khoảng tin cậy chỉ để mô tả.

**Q2′, W2 so với W2b: `NOT_EARLIER`.** Vì vậy không gọi được phần lợi là "của AI" thay vì của việc ngoại suy. W2 đạt ở TEST-out, nhưng trượt ở TEST-in vì điều kiện báo giả: thời gian báo giả của W2 là 2,7%, của W2b dưới 0,1%; chênh lệch vượt dung sai 1 điểm %. Nguyên nhân: không ngưỡng nào của W2b thỏa ràng buộc trên VAL, nên W2b nhận ρ = 40 kèm cờ `no_feasible` và gần như không báo. Ở TEST-in, W2b chỉ phát hiện 5/47 sự kiện; quy tắc vẫn đánh giá được vì có đúng 5 cặp. Mô tả thêm: W2b không sớm hơn W1 ở nhóm nào.

**Q3 (mô tả, không verdict).** Trên nút TEST phá hủy, đợt báo độ ẩm chứa sự kiện cuối thường bắt đầu sớm hơn nhiều so với lúc góc nghiêng báo:

| Nhóm (số nút phá hủy) | Thời gian nguy hiểm trước sạt, trung vị | W1: từ đầu đợt báo tới sạt | W2: từ đầu đợt báo tới sạt | W3: báo trước (chỉ số m12_7) |
|---|---|---|---|---|
| TEST-in (11) | 42,5 h | 38,7 h (9/11) | 40,8 h (10/11) | 11,5 h (11/11) |
| TEST-out (10) | 106,8 h | 96,0 h (4/10) | 81,8 h (4/10) | 30,9 h (10/10) |

Ở TEST-out, W1 và W2 bỏ sót sự kiện cuối ở 5/10 nút, và 1/10 nút có sự kiện cuối bị loại vì t_c < 48 h. Trong bộ mô phỏng này, độ ẩm báo **trạng thái** nguy hiểm, còn góc nghiêng báo gần **thời điểm** sạt. Đây là hệ quả của cách bộ mô phỏng được dựng (phá hủy do θ₆₀ điều khiển, góc nghiêng = c·D), không phải bằng chứng thực địa.

## Ngưỡng chọn trên 16 nút VAL (26 sự kiện, 2 bị loại)

| Bộ | Ngưỡng | VAL: phát hiện, trung vị lead, báo giả/30 ngày, thời gian báo giả |
|---|---|---|
| W1 | ρ = 11 điểm | 0,77; 2,4 h; 0,33; 2,9% |
| W2 | ρ = 14 điểm | 0,81; 5,7 h; 0,43; 0,8% |
| W2b | ρ = 40 điểm, `no_feasible` | 0,19; 3,2 h; 0,61; 0,1% |
| W3 (đích phá hủy) | τ = 0,4° | 7/8 nút phá hủy; 21,2 h; 0,14 |

## TEST, mất gói thêm 0% (TEST-in: 24 nút, 47 sự kiện; TEST-out: 24 nút, 45 sự kiện)

| Nhóm | Bộ | Phát hiện | Lead trung vị (p25), h | Báo giả/30 ngày | Thời gian báo giả |
|---|---|---|---|---|---|
| TEST-in | W1 | 35/47 | 3,2 (−0,8) | 0,39 | 4,2% |
| | W2 (AI, S1) | 37/47 | 6,3 (2,2) | 0,41 | 2,7% |
| | W2b (ngoại suy) | 5/47 | −3,8 (−4,5) | 0,36 | < 0,1% |
| | W3 (đích phá hủy) | 11/11 nút | 11,5 (2,8) | 0,22 | – |
| TEST-out | W1 | 35/45 | 1,5 (0,8) | 0,20 | 0,8% |
| | W2 (AI, S1) | 37/45 | 2,7 (1,2) | 0,14 | 0,3% |
| | W2b (ngoại suy) | 30/45 | 1,5 (1,0) | 0,34 | < 0,1% |
| | W3 (đích phá hủy) | 10/10 nút | 30,9 (13,0) | 0,17 | – |

**Mất gói thêm 20%** (Gilbert–Elliott, 5 seed, dùng lại ngưỡng VAL; chỉ mô tả). Thứ tự giữa các bộ giữ nguyên:
- TEST-in: W2 phát hiện 0,76 ± 0,02, lead 5,6 h; W1 0,73 ± 0,01, lead 3,1 h.
- TEST-out: W2 0,78 ± 0,03, lead 2,3 h; W1 0,75 ± 0,02, lead 1,3 h.
- Báo giả/30 ngày của W2 thấp hơn W1 ở cả hai nhóm: 0,35 so với 0,41 ở TEST-in, 0,12 so với 0,22 ở TEST-out.
- W3 phát hiện 0,93 ± 0,04 ở TEST-in và 1,00 ở TEST-out.

## Kiểm tra

Tái lập và tách dữ liệu:
- 88 nút được sinh hai lần và cho kết quả giống nhau.
- 24 nút TRAIN khớp từng cột với `m12_7_sim_params.csv`, và khoảng nhiễu khớp m12_7.
- H được fit lại trên đúng 40 294 cặp như m12_7.
- Ngưỡng được ghi ra trước khi chấm TEST (G4). Seed VAL/TEST (5024–7047) không trùng seed nào của m12_7.

Bù bước nhảy (J = 10 điểm) bù 0–3 bước cho mỗi nút, trung bình 0,67.

## Giới hạn

- Mọi số đo của m12_8 là trên kịch bản mô phỏng; không phải số đo thực địa và không chứng minh năng lực cảnh báo.
- Sự kiện đích được định nghĩa bằng θ_crit của chính bộ mô phỏng, và W1, W2 đo cùng đại lượng đó (có nhiễu). Kết quả chỉ cho biết dự báo 6 h có giúp báo sớm hơn trong bộ mô phỏng này hay không.
- Các lựa chọn ở plan mục 2–6 được đưa ra sau khi xem m12_7. m12_8 dùng nút mới để kết quả không bị ảnh hưởng bởi những gì đã xem, nhưng m12_8 không độc lập hoàn toàn với m12_7.
- Mức độ ẩm của nút ảo thấp hơn Pukrongta (m12_7 report), và gate R chỉ so hiệu một bước. Không đặt chuỗi mô phỏng cạnh chuỗi thật như bằng chứng giống thật.
- Hiệu W2 − W1 nhỏ (khoảng 1,5 h) và ở TEST-in nhạy với vài sự kiện. Verdict `EARLIER` chỉ có nghĩa theo quy tắc chốt trước; không kiểm định thống kê.
- Không tuyên bố dự báo độ ẩm bằng AI cho cảnh báo là mới (trích dẫn như m12_7).

## Tệp

- Kết quả đầy đủ ở `results/m12_8/`, kể cả `m12_8_sim_nodes.parquet`.
- Bản sao không gồm parquet ở `artifacts/results/m12_8/`; gate ở `artifacts/gates/m12_8_gate_result.json`.
- Hình: `m12_8_fig_example` (SIM5032, nút TEST-in có tên nhỏ nhất có sự kiện) và `m12_8_fig_paired_lead`.
