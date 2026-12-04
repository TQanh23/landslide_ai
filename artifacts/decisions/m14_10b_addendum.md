# m14_10b phụ lục: chỉ số theo mẫu cho m14_10 (mô tả)

Ngày 2026-12-03. Base `main` tại `3595487` (đã có m14_10). Viết sau khi đã thấy mọi kết quả theo sự kiện của m14_10 trên CONFIRM. Chưa xem chỉ số theo mẫu nào của các mô hình m14_10. Không verdict mới; không đổi τ, WSR*, mô hình, đặc trưng; verdict Q14_10a–c giữ nguyên.

## Bộ báo và mức
Ở mỗi mức M, S1, S0 của m14_10: đúng các bộ báo đã chấm trên CONFIRM ở mức đó (m14_10 D4), với τ của `m14_10_selected.json` và τ Q14_7a của H7, R7: WSR (κ 1, r 80), WSRℓ*, mô hình HGB và RF của mức, RR; ở M thêm H_S1, R_S1, H_S0, R_S0 (Q14_10e).

## Chỉ số theo mẫu (như m14_8 mục 3)
- Mẫu = (lần chạy, ô, chuỗi, giờ) trên CONFIRM. y_H = 1 nếu ô có điểm bắt đầu đợt FS < 1 trong (t, t + H]. Bỏ mẫu từ lúc bắt đầu đến hết đợt của ô đó và H giờ cuối mùa. H ∈ {6, 12, 24}; chính là H = 12.
- AUROC, PR-AUC (average precision) của điểm liên tục mọi mô hình; Precision, Recall, F1 của trạng thái báo động ở ô cuối giờ cho mọi bộ báo (WSR chỉ nhị phân). Gộp đúng bằng trọng số (`auc_ap`, `sample_table` của m14_8).
- Tỷ lệ dương (prevalence) ghi cạnh mọi bảng. Không KTC cho chỉ số theo mẫu (các mẫu phụ thuộc nhau).

## Chỉ số theo sự kiện, khuôn của GVHD (chép lại, không tính mới)
Event Recall = D, E_12, FA / 30 ngày, lead trung vị lấy từ `m14_10_main_table.csv`; thêm tỷ lệ nút-mùa ổn định bị báo nhầm (`stable_false` của m14_8) từ file chấm m14_10.

## Gate
- G1: điểm đếm tái chấm (lần chạy, mức, chuỗi, ô, bộ báo) trùng `results/m14_10/score/CONFIRM/` từng giá trị. Không trùng thì dừng.
- G2: SHA256 mô hình và tên đặc trưng khớp `m14_10_model_manifest.json` (invariant 7).
- G3: `pytest tests/temporal` PASS.

## Cách đọc
Chỉ số theo mẫu là phụ; kết luận vẫn theo sự kiện và verdict của m14_10. Precision theo giờ thấp là do tỷ lệ dương rất nhỏ (m14_8: khoảng 0,03 %), không so trực tiếp với ví dụ của GVHD (khoảng 10 % dương). Mức M vẫn là kết quả chính; S1, S0 là cận trên. Không viết "AI tốt hơn WSR" từ bảng này.
