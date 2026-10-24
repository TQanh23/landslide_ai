# m12_16 deviations

Plan: `artifacts/decisions/m12_16_plan.md` (`2328983`). File này được ghi ngày 2026-10-24, sau khi viết code và chạy thử `--stage dev` một lần, nhưng **trước lần chạy chính thức** (`--stage full`).

Code: `experiments/iot/m12/run_m12_16_quick_checks.py`. Code import `run_m12_15_deep_baselines` (và qua nó m12_7, m12_8, m12_9, m12_10, m12_11), không chép và không sửa các file đó.

Lần chạy dev dùng seed `9000 + i`, chỉ mưa 2017–2018, không đọc tệp GPM 2010–2016. Không tham số hay quy tắc nào được chọn hoặc đổi sau khi xem kết quả dev; các mục dưới đây là cách đọc những chỗ plan chưa nói rõ.

## Nhánh, stage

- **D1. Nhánh và base.** PR #20 (plan) đã merge; code viết trên `main` tại `6fd9b9a`, nhánh `m12_16`. Hai tệp `scratch/export_*.py` chưa track có từ trước, không liên quan.
- **D2. Stage.**
  - `dev --out <dir>`: seed `9000 + i` cho cả B-MK (`m8.DEV_SETS`) và B-GPM (`m11.DEV_SETS`, năm 2017–2018). TRAIN-M, TRAIN-G và mọi mô hình giống hệt full. G1, G2 ghi `NOT_APPLICABLE` (nút dev không có bản tham chiếu).
  - `g4`: chạy `dev` hai lần trong hai tiến trình mới (`results/m12_16_dev/run1`, `run2`), so mọi CSV (NaN-aware, chuỗi bằng hệt, số bằng hệt), ghi `results/m12_16_dev/m12_16_g4.json` kèm SHA256 (LF) của script.
  - `full`: lần chạy chính thức; G4 đọc `m12_16_g4.json` và chỉ PASS khi `pass = true` và SHA256 script trùng script đang chạy.
  - `--mirror`: chép `results/m12_16/` sang `artifacts/results/m12_16/`, gate sang `artifacts/gates/`, báo cáo sang `reports/`.

## Q16a

- **D3. Ô hợp lệ cho μ.** μ là trung bình gộp theo ô (không phải trung bình của trung bình từng nút) của Δ̂ trên mọi ô VAL mà điểm W2 = x̃₆₀ + Δ̂ − b xác định (x̃₆₀, Δ̂ và b cùng hữu hạn), tức là đúng các ô mà W2 có thể báo. Trung bình Δ̂ trên mọi ô có Δ̂ (không cần b) được ghi kèm trong `gate_result.json` (`mean_dhat_where_dhat_defined`), không dùng.
- **D4. W1s** dùng đúng điểm W1 (x̃₆₀ − b, từ `m8.rel_scores`) với ngưỡng ρ_W2 − μ (số thực). Ba bộ: B-MK `W1s` (ρ_W2 = ngưỡng W2 của m12_8, chọn lại trên VAL và kiểm bằng 14 ở G2); B-GPM `W1s_G_HGB` (ρ = 17 − μ_G) và `W1s_M_HGB` (ρ = 18 − μ_M), ngưỡng chọn lại trên VAL và kiểm bằng `m12_11_thresholds.json` ở G1.
- **D5. Hai mô hình "nguồn M".** B-MK dùng H(S1) fit bằng `m7.fit_models` như m12_8; B-GPM dùng HGB nguồn M từ `m11.fit_all` như m12_11. Hai fit cùng siêu tham số và cùng dữ liệu, nhưng mỗi bối cảnh dùng đúng mô hình của milestone gốc để G1, G2 tái tạo được.
- **D6. KTC.** `m8.bootstrap_ci` (được `m11.compare` gọi) lấy lại **sự kiện**, không phải nút. Bảng ghi cả hai: `ci95_event_*` (`m8.bootstrap_ci`) và `ci95_node_*` (`m9.cluster_boot`, 2000 lần, `rng(17)`, lấy lại nút), như `summary_rows` của m12_11.
- **D7. Đọc "nhỏ hơn ít nhất một nửa".** `BIAS_PARTIAL` khi |trung vị W2 − W1s| ≤ ½ |trung vị W2 − W1| (và chưa đạt `BIAS_EXPLAINS`). Tập sự kiện ghép cặp của W2 − W1s và W2 − W1 có thể khác nhau; mỗi hiệu dùng tập của nó. Không có cặp nào thì `NOT_EVALUABLE`. Chênh tỷ lệ phát hiện và báo giả là W2 − W1s. Bảng ghi kèm verdict Q2′ của W2 so với W1s và W1 (`m11.compare`, chỉ mô tả).

## Q16b

- **D8. Hàm MAE.** `m11.forecast_mae` chỉ trả MAE gộp theo nhóm và không có tập con pha ướt, nên script có hàm `wet_errors` tính sai số theo nút trên đúng cặp `m7.pair_t` với đúng công thức dự báo của `forecast_mae` (P0, P1, `clip(x₀ + Δ̂, 0, 100)`). G1 kiểm hàm này bằng `m12_11_forecast_mae.csv` (P0, HGB M, HGB G) và `m12_15_model_comparison.csv` (XGB, LGBM, HGB-L1, MLP nguồn G). Mô hình bảng lấy từ `m15.fit_tabular` (không sửa); MLP là trung bình 5 seed (`SeedMean`), như m12_15.
- **D9. Nút trong phép Wilcoxon.** Gộp TEST-in và TEST-out (48 nút, như phép Wilcoxon của m12_15). Nút có ≥ 5 cặp pha ướt; số cặp pha ướt của một nút như nhau với mọi bộ dự báo, nên mọi phép dùng cùng tập nút. 9 phép: P1, Ridge, RF, HGB, XGB, LGBM, HGB-L1, MLP (nguồn G) và HGB nguồn M, so với P0. Holm bằng `m15.holm`.
- **D10. Bảng `wetting_mae.csv`** có ba nhóm (TEST_IN, TEST_OUT, ALL) × ba tập con (`all`, `wetting`, `rest`); `share_of_pairs` là tỷ lệ cặp của tập con trong nhóm.

## Q16c

- **D11. pAUC.** Với một đường (40 ngưỡng): ở mỗi mức báo giả lấy phát hiện lớn nhất, rồi lấy cực đại tích lũy theo thứ tự báo giả tăng (đường bậc thang trên); thêm điểm (0; 0) nếu không có ngưỡng nào đạt báo giả 0 (không báo gì thì đạt được (0; 0)); nội suy tuyến tính giữa các điểm; sau điểm cuối giữ phẳng; tích phân hình thang trên [0; 1] đợt/30 ngày, chia cho 1.
- **D12. Bootstrap pAUC.** Lấy lại nút trong từng nhóm TEST; mỗi cặp (bối cảnh, nhóm, W2 so với W1) dùng `rng(17)` mới, nên từng hiệu tái lập độc lập. Mỗi lần lấy lại tính lại cả hai đường từ tổng theo nút (số sự kiện, số phát hiện, số đợt báo giả, số ngày); code assert tổng này cho đúng đường gộp của `m8.aggregate_rel`. Lần lấy lại nào có 0 sự kiện thì bỏ, ghi `n_boot_nan`.
- **D13. W2b.** Đường và pAUC của W2b được ghi (`pauc.csv`, `row_type = detector`), nhưng không tính hiệu W2b − W1 và không gán nhãn, vì plan chỉ đặt quy tắc cho W2 so với W1.
- **D14. Mức báo giả cố định.** "Ngưỡng nhỏ nhất đạt mức đó" = ρ nhỏ nhất trên lưới có báo giả/30 ngày ≤ mức; không có ρ nào thì để trống.
- **D15. Hình.** Đường nối các điểm theo thứ tự ρ (đường thô, không phải đường bậc thang của pAUC); ô vuông rỗng là ngưỡng chọn trên VAL (W1 16, W2[G, HGB] 17, W2[M, HGB] 18); vạch chấm ở báo giả = 1 (cận pAUC). Kích thước 3,45 × 2,1 in, mọi cỡ chữ 7 pt.

## Gate và đa so sánh

- **D16. G1** so thêm ngưỡng của mọi bộ trong `m12_11_thresholds.json` (không chỉ bốn bộ), vì `m11.select_thresholds` chọn tất cả cùng lúc. Sự kiện cảnh báo so trên bốn bộ W1, W2b, W2_G_HGB, W2_M_HGB (cột từ `node_id` đến `threshold`). Dung sai MAE 1e-9 (MLP 1e-6). Lệch thì script ghi `gate_result.json` và dừng trước khi ghi bảng Q16 nào.
- **D17. G2** so thêm ngưỡng m12_8 (W1 11, W2 14, W2b 40, W3 0,4), số cặp ghép (34, 33) và số cặp huấn luyện H(S1) (40294).
- **D18. Mục 4.** Số phép so sánh cảnh báo đếm từ gate file: m12_10 (4 bộ × 3 cặp), m12_11, m12_12, m12_15 (`verdicts`), m12_13 và m12_14 (`q2p_*`). Gate của m12_14 chỉ có ở `results/m12_14/` (chưa mirror), nên đọc từ đó.
- **D19. Hạn chót.** Plan mục 8 đặt hạn có kết quả trước 24/10 12:00; code bắt đầu lúc 11:45 nên kết quả có sau hạn. Theo plan, bài giữ câu "chưa được kiểm tra" trừ khi tác giả quyết định khác; báo cáo ghi rõ điều này.

## Sau lần chạy chính thức thứ nhất (ghi trước lần thứ hai)

- **D20. G4 có dung sai 1e-12.** Lần `g4` thứ nhất (code `fc6aeca`) cho 5/6 CSV bằng hệt, nhưng `wetting_mae.csv` lệch 4,4·10⁻¹⁶ ở một ô (trung vị MAE theo nút, RF nguồn G, TEST_OUT, pha ướt). RF của m12_11 có `n_jobs=-1`, nên tổng các cây theo thứ tự luồng có thể lệch 1 ulp giữa hai tiến trình; file m12_11 không được sửa. G4 giờ so số với dung sai tuyệt đối 1e-12 (chuỗi vẫn bằng hệt) và ghi cờ `exact` cho từng file.
- **D21. Lần chạy chính thức thứ nhất dừng ở G1 vì lỗi đọc CSV.** G1 so `m12_11_warning_events.csv` đọc bằng bộ phân tích số mặc định của pandas, làm lệch 1 ulp 46/333 giá trị `lead_h`, nên cả bốn bộ (kể cả W1) báo lệch. Ngưỡng và MAE khớp (sai lệch ≤ 4,4·10⁻¹⁶); G2 PASS. Script dừng đúng như plan mục 5, **trước khi ghi hay log bảng Q16 nào**; không kết quả Q16 nào được xem. Sửa: mọi CSV tham chiếu đọc bằng `float_precision="round_trip"` (như m12_11). Đầu ra lần thứ nhất giữ ở `results/m12_16_run1_stopped/`. Không quy tắc hay tham số nào đổi.
