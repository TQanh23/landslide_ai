# m12_18 addendum 3: mô tả cơ chế TEST-in / TEST-out (G6)

Ngày 2026-10-27. Addendum này **đặt ra sau khi xem kết quả**, theo phản biện vòng 2 của bài AI4CONS (`c331ee8`, ý G6). Nó chỉ đọc lại các file sự kiện có sẵn của m12_8 và m12_10, chỉ để mô tả, và không có quy tắc quyết định.

**Sai lệch (D5).** Các số được xem trước khi commit addendum này: chúng đến từ một lần đọc lại thăm dò (27/10, khoảng 05:15 UTC) và được dùng trong bản đề xuất gửi Quynh. Addendum này ghi lại đúng phép tính đã chạy và không thêm phép tính nào. Vì vậy, phép tính không được chốt trước.

## Phép tính

Với mỗi kịch bản (Markov m12_8; GPM QV1, QV2 m12_10, tách mưa tam giác) và mỗi nhóm TEST:

- Chỉ xét các sự kiện có `excluded = False`. Ghép cặp W2 với W1 theo (seed, t_c), chỉ giữ các cặp mà cả hai cùng phát hiện.
- Đếm số cặp có hiệu W2 − W1 dương, bằng 0 và âm, và số cặp **chạm trần**: cả hai bộ có lead ≥ 24 h.
- Ở TEST_OUT, tách cặp theo chỉ số nút i = seed mod 1000. Nút i = 40–43 thoát nước chậm, i = 44–47 thoát nước nhanh, theo `m12_8_plan.md`. Báo cáo số cặp và trung vị hiệu cặp của từng phần.
- Báo cáo thêm, chỉ để mô tả:
  - số lần phát hiện có lead > 0 của W1 và W2;
  - giá trị trung bình và ước lượng Hodges–Lehmann của hiệu cặp.
- Định nghĩa TEST-out cho bài lấy từ `m12_8_sim_params.csv`: khoảng min–max của k₂₀, k₄₀, k₆₀ và rain_mean_mm theo nhóm.

## Đầu ra

- `experiments/iot/m12/run_m12_18_mechanism.py`
- `results/m12_18/m12_18_mechanism.csv`
- `results/m12_18/m12_18_param_ranges.csv`
- Mục "Addendum 3" trong `m12_18_report.md`
- Bản sao trong `artifacts/`

Gate: mỗi trung vị hiệu cặp bằng giá trị L trong `m12_18_interaction.csv` (sai số ≤ 1e-9), và mọi file CSV có cột `provenance` và `rain_source`.
