# m12_9 plan: phân tích bổ sung (post-hoc, mô tả) cho bài AI4CONS 2026, theo phản biện nội bộ

Ngày: 2026-10-21. Plan này được viết trước khi viết code m12_9. Base: nhánh `m12_8` tại `0e75be0`. Prototype thử nghiệm; không tuyên bố vận hành (invariant 5). Không sửa `src/iot/quality/thresholds.py`, M11, m12_1–m12_8 (kể cả `run_m12_7_forecast_warning.py`, `run_m12_8_relative_warning.py`) và kết quả của chúng.

**Mọi phân tích ở đây là post-hoc**: chúng được đưa ra sau khi đã xem kết quả m12_7 và m12_8, để trả lời phản biện. Chúng chỉ mô tả, **không đổi verdict** Q1 (m12_7), Q2 (m12_7) và Q2′ (m12_8). Bài báo phải ghi chúng là phân tích bổ sung sau khi có kết quả.

Provenance: nút ảo, sự kiện và lần báo là `SIMULATED_SENSOR`; số liệu Pukrongta là `THIRD_PARTY_SENSOR`. Nửa TEST Pukrongta đã được xem ở m12_7 (Q1); m12_9 dùng nó cho kiểm độ giống thật ngoài mẫu, không fit gì trên đó.

## A. Độ giống thật ngoài mẫu và các mục chưa báo

1. Tính lại các thống kê gate R của m12_7 (`channel_stats`, cùng quy tắc `RULES`) cho **nửa TEST** của Node1, Node2, so với cùng 24 nút ảo TRAIN. Báo cả hai cách đạt: "khớp ít nhất một nút" (quy tắc m12_7) và "khớp cả hai nút".
2. Báo mục `amb100_frac` (tỷ lệ ô bằng 100) đã có trong `m12_7_realism.csv` nhưng chưa đưa vào bài.
3. Mức đo: trung vị các ô CLEAN theo độ sâu (nút ảo TRAIN; Node1, Node2 TRAIN và TEST).
4. Đáp ứng với mưa: với mỗi lần bắt đầu mưa (`rain` của m12_2 chuyển từ 0 sang 1), mức tăng lớn nhất của số đo CLEAN trong 6 h sau so với ô CLEAN cuối cùng trước đó, ở 20 và 60 cm. Báo trung vị và số lần mưa. Chỉ mô tả; không có quy tắc đạt.

## B. Ví dụ 1: vì sao không có cặp lúc mưa

Với mỗi nút thật, trên nửa TEST: số ô; số ô trong 24 h sau khi bắt đầu mưa; trong số đó, số ô cả ba độ sâu CLEAN; số cặp hợp lệ cho h = 3 h, 6 h (hàm `pair_t` của m12_7) và số cặp có `since < CAP`.

## C. Thống kê của hiệu cặp W2 − W1 (m12_8)

Từ `m12_8_warning_events.csv`, không chạy lại:
1. Bootstrap theo cụm nút (lấy lại nút có hoàn lại, 2000 lần, seed 17): khoảng 95% của trung vị hiệu cặp, cho TEST-in và TEST-out.
2. Số sự kiện W2 sớm hơn / bằng / muộn hơn W1; kiểm định dấu (sign test, hai phía) chỉ để mô tả.

## D. Độ nhạy với ngưỡng và với cửa sổ phát hiện

Sinh lại đúng 88 nút m12_8 (hàm `generate(NODE_SETS, nr)` của m12_8; kiểm bằng nhau với `m12_8_sim_params.csv`) và fit lại H(S1, 6 h) như m12_8 (kiểm số cặp = 40 294).
1. **Quét ρ trên TEST** (ρ = 1–40) cho W1, W2: tỷ lệ phát hiện, trung vị lead, báo giả/30 ngày, thời gian báo giả. Đường cong được đặt cạnh đường cong VAL (`m12_8_threshold_sweep_val.csv`).
2. **Cửa sổ phát hiện** [t_c − PRE, t_c + 6 h] với PRE ∈ {12, 24, 48} h. Với mỗi PRE: chọn lại ρ của W1, W2 trên VAL đúng luật m12_8 (mục 5), chấm TEST, báo trung vị hiệu cặp và các điều kiện của quy tắc Q2′. PRE = 24 h phải tái tạo đúng kết quả m12_8 (kiểm).

## E. Ablation lớp lỗi cảm biến cho ngưỡng tuyệt đối

Câu hỏi: vòng một thất bại vì lỗi cảm biến, vì đích 72 h, hay vì θ_crit khác nhau giữa các nút?

Trên cùng 88 nút (cùng seed), ba biến thể lớp cảm biến. Lớp 1–3 (θ thật, D, sự kiện) giữ y hệt; kiểm bằng nhau từng phần tử của θ và D giữa các biến thể.
- **V0 đầy đủ**: như m12_8.
- **V1 không offset, không lắp lại**: `offset0 = (0, 0)`, `reinstall_jump = (0, 0)`.
- **V2 cảm biến lý tưởng**: V1, thêm nhiễu và glitch bằng 0, không kẹt 100, không số 0, không mất gói, không mất nhiều ngày.

Bộ cảnh báo, chấm theo đích trạng thái nguy hiểm và các chỉ số của m12_8:
- **A1** ngưỡng tuyệt đối chung θ_alarm trên x₆₀ đo (đã qua lớp quy tắc R0), lưới 0–100.
- **W1, W2** ngưỡng tương đối như m12_8 (H giữ nguyên, fit trên TRAIN V0).

Với mỗi biến thể: chọn ngưỡng trên VAL đúng luật m12_8 (mục 5), chấm TEST. Thêm mô tả: phân bố θ_crit trên các nút TEST, và phân bố x₆₀ đo (V0) tại t_c.

## F. Hình cho bài báo

Vẽ lại hình của bài với nhãn tiếng Việt, không dùng mã nội bộ: dữ liệu thật (Hình dữ liệu), ví dụ vòng một (thêm đường θ_crit), ví dụ vòng hai, hiệu cặp W2 − W1 (trục ±15 h), đường cong đánh đổi theo ρ (VAL và TEST), ablation.

## Kiểm tra

- G1: SHA256 dữ liệu vào; khoảng nhiễu bằng `m12_7_sim_check.json`.
- G2: 88 nút bằng `m12_8_sim_params.csv`; θ và D bằng nhau giữa V0, V1, V2; PRE = 24 h tái tạo đúng ngưỡng (11, 14) và trung vị hiệu cặp m12_8.
- G3: pytest và smoke test.
- G5: chỉ có tệp mới chứa `m12_9`.
- G6: mọi CSV có cột `provenance`, `train_source`.

Đầu ra: `results/m12_9/` (prefix `m12_9_`), bản sao không gồm parquet ở `artifacts/results/m12_9/`, báo cáo `reports/m12_9_report.md`.
