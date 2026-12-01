# m14_6 amendment A2: thêm mô hình mới (Random Forest, XGBoost, LightGBM)

Ngày 2026-12-01, viết trước khi chạy bất kỳ bước nào của m14_6. Plan gốc `artifacts/decisions/m14_6_plan.md` (SHA256 LF `f9024b5f52b2bdc91e68b827b06e65a5428e0a947aba61e06263e9ca1a913ed7`) và amendment A1 (`77ce6d7443823e5cda3fa00b863680c485129885f117ef535b24721511290028`) không sửa. A2 thêm vào hai văn bản đó và được commit trước khi viết code. Chỗ nào A2 nói khác plan gốc thì A2 thắng; các chỗ đó được liệt kê ở mục 5.

## 1. Mô hình mới (chốt trước)

Ba họ mô hình chưa có trong m14_5, huấn luyện **một lần** trên đúng bảng TRAIN của m14_5:

- **Dữ liệu huấn luyện:** `results/m14_5/m14_5_train_table.parquet`, kiểm SHA256 với `m14_5_model_manifest.json` (`e540994a…`). 21 đặc trưng của m14_5 mục 2, đúng thứ tự; nhãn mềm f24; chuyển nhãn mềm thành trọng số bằng `duplicate` của `run_m14_5_ai_fs.py` (import), như HGB. Không thêm, bớt hay đổi đặc trưng. Không dùng dòng nào của SELECT, EVAL hay CONFIRM để huấn luyện.
- **Siêu tham số cố định, không tinh chỉnh:**

| Mã | Mô hình | Siêu tham số | Seed |
| --- | --- | --- | --- |
| RF | `sklearn.ensemble.RandomForestClassifier` | `n_estimators=300, min_samples_leaf=100, max_features="sqrt", max_samples=0.5, n_jobs=-1` | 17 (một mô hình, 300 cây) |
| XGB | `xgboost.XGBClassifier` | `n_estimators=200, learning_rate=0.05, max_depth=6, min_child_weight=10, subsample=0.8, colsample_bytree=0.8, reg_lambda=1.0, tree_method="hist"` | 17, 29, 41, 53, 67; trung bình xác suất |
| LGBM | `lightgbm.LGBMClassifier` | `n_estimators=200, learning_rate=0.05, num_leaves=31, min_child_samples=100, subsample=0.8, subsample_freq=1, colsample_bytree=0.8, reg_lambda=1.0, verbose=-1` | 17, 29, 41, 53, 67; trung bình xác suất |

- NaN đưa thẳng vào mô hình (RF của scikit-learn ≥ 1.4, XGBoost và LightGBM đều nhận NaN). Phiên bản scikit-learn thấp hơn 1.4 hoặc thiếu `xgboost`/`lightgbm` thì ghi `<mã>_NOT_RUN` và chạy tiếp với các mô hình còn lại. Không thay thư viện.
- **Manifest (invariant 7):** mỗi mô hình ghi đường dẫn và SHA256 bảng huấn luyện, danh sách đặc trưng theo thứ tự, siêu tham số, seed, phiên bản thư viện, cách chọn τ và τ đã chọn vào `m14_6_model_manifest.json`. Kiểm `feature_names_in_` (RF, XGB) hoặc `feature_name_` (LGBM) bằng 21 tên; khác thì dừng.
- File mô hình lưu ở `results/m14_6/models/`, không commit.

## 2. Chọn τ và chọn một mô hình trên SELECT (chốt trước)

- Với mỗi mô hình RF, XGB, LGBM: báo động là `hold_alarm(p − τ, 0)` mỗi giờ như m14_5 (không giữ báo động). Trên SELECT, chuỗi đo, lưới 60 τ của m14_5, chọn τ như A2 của plan gốc mục 3: trong các τ có (i) trung vị báo sai qua ô ≤ FA_WSR và (ii) trung vị giờ bật qua ô ≤ giờ bật trung vị của WSR trên SELECT + 2 h / 30 ngày, lấy τ có E_12 gộp cao nhất; hòa thì τ lớn hơn.
- **Nhánh A3** = mô hình có E_12 gộp trên SELECT cao nhất trong ba mô hình, ở τ đã chọn. Hòa (chênh dưới 0,005) thì theo thứ tự RF, XGB, LGBM. Không mô hình nào có τ hợp lệ thì A3 là `NO_CANDIDATE`.
- Việc chọn A3 chỉ dùng SELECT. τ của cả ba mô hình và tên A3 ghi vào `m14_6_selected.json` cùng lúc với (τ, h) của A2, trước khi tạo bất kỳ đặc trưng nào của CONFIRM (G5).

## 3. Verdict Q14_6a với ba nhánh

- Các nhánh dự thi: **A1** (HGB m14_5 đóng băng), **A2** (HGB + giữ báo động), **A3** (mô hình mới đã chọn trên SELECT).
- Ba nhánh nên KTC của mỗi nhánh là **98,33 %** (Bonferroni, phân vị 0,833–99,167), thay cho 97,5 % của plan gốc. Bốn điều kiện của `EARLY_BETTER` không đổi.
- `AI_EARLIER_CONFIRMED` nếu ít nhất một nhánh `EARLY_BETTER` (report ghi rõ nhánh nào); `AI_EARLIER_WORSE` nếu mọi nhánh có ứng viên đều `EARLY_WORSE`; còn lại `AI_EARLIER_NOT_CONFIRMED`.
- Q14_6b không đổi (chỉ A1, KTC 95 %).
- Hai mô hình mới không được chọn làm A3 được báo trong bảng so sánh mô tả của amendment A1, cùng LR, GRU, HGB-60R, cùng câu cảnh báo chọn hậu kiểm.

## 4. Dự đoán (viết trước)

- RF, XGB, LGBM dùng đúng 21 đặc trưng và cùng nhãn với HGB, nên mình dự đoán E_12 của chúng trên SELECT nằm trong ±0,03 của HGB ở cùng ràng buộc. Thêm mô hình cây không thêm thông tin; phần lợi về lead, nếu có, đến từ mưa 24–72 h.
- RF thường cho xác suất mượt và ít bật tắt hơn boosting, nên có thể có báo sai theo đợt thấp hơn A1. Đây là lý do duy nhất mình nghĩ A3 có thể qua điều kiện 3 khi A1 không qua.
- Xác suất `AI_EARLIER_CONFIRMED` gần như không đổi so với plan gốc (khoảng 65 %): thêm một nhánh tăng cơ hội, KTC rộng hơn làm giảm lại.

## 5. Chỗ khác plan gốc

- Plan gốc mục 0 "không huấn luyện lại HGB": giữ nguyên. A2 huấn luyện mô hình **mới**, không chạm HGB.
- Plan gốc mục 4: KTC 97,5 % thành 98,33 % cho cả A1 và A2.
- Plan gốc mục 8: thêm bước `train_new` sau `dev`, trước `select`. `train_new` không đọc SELECT hay CONFIRM. `dev` thêm một lần fit thử mỗi mô hình mới trên dòng dev để kiểm G4 (tên đặc trưng) và thời gian chạy.
- Plan gốc mục 9: thêm `m14_6_model_manifest.json`, `m14_6_select_grid_new.csv` (mỗi mô hình × τ: E_12, D, FA, H trên SELECT).

## 6. Cách đọc cho ĐATN (thêm vào mục 10 của plan gốc)

Bảng mô hình (HGB, RF, XGB, LGBM, LR, GRU, HGB-60R) là nội dung phương pháp cho chương AI: so sánh nhiều họ mô hình trên cùng đặc trưng, chọn mô hình trên tập riêng, xác nhận trên tập chưa thấy. Nếu các mô hình cây cho kết quả gần nhau, kết luận đúng là "thông tin đầu vào quyết định, không phải họ mô hình", và đó vẫn là một kết quả viết được.
