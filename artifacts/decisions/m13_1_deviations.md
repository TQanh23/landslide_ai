# m13_1 deviations

Plan: `artifacts/decisions/m13_1_plan.md` (`d3313ed`, PR #26). Base: `main` sau merge m12_14 (PR #27, `00dd5bb`; file m12_14 khớp `e4780a5`). Prototype thử nghiệm, không tuyên bố vận hành; không có nội dung LSA.

D1 và D2 được Quynh duyệt ngày 2026-10-29 và được commit trước khi viết code.

## Nguồn số và ngưỡng

- **D1. Nguồn số m12_14.** Plan mục 2 ghi đọc tham số theo điểm từ `results/m12_14/`. Thay vào đó đọc từ `artifacts/results/m12_14/`, bản sao có trên GitHub, nên chạy được cả trên cloud. Khi có `results/m12_14/` trên máy thì kiểm SHA256 hai bản giống nhau; ngày 2026-10-29 cả 16 file trùng nhau. Nguồn cụ thể:
  - m_drain, m_deep: `m12_14_calibration.json` → `Q14a.per_site`. Yên Bái 0,7943 / 3,9811 `CALIBRATED`; Lai Châu 0,7943 / 7,9433 `PARTIAL`; Sơn La 10,0 / 3,9811 `FAILED`. `verdict` từng điểm được ghi vào `config/simulator_v1.yaml`. Kịch bản chỉ dùng điểm `CALIBRATED`.
  - ngưỡng: `m12_14_thresholds.json`.
- **D2. Ngưỡng nào.** Dùng ngưỡng riêng điểm của nhánh C, `per_site.C.YenBai_001`: W1 ρ = 10, W3 τ = 0,4. Không dùng ngưỡng gộp (`pooled.C`: W1 = 9). Lý do: kịch bản S1 và m15_1 đều ở Yên Bái. G3 (kiểm bộ báo) chạy lại với cả hai bộ ngưỡng, gộp và riêng điểm, và so với số tương ứng của m12_14.
