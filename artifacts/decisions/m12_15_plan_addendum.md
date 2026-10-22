# m12_15 plan addendum: bảng so sánh mô hình đầy đủ

Ngày: 2026-10-22. Addendum này bổ sung cho `artifacts/decisions/m12_15_plan.md` (`9514b61`, merge ở `bb8a765`). Nó được commit trước khi viết code m12_15. Plan gốc giữ nguyên; chỗ nào addendum khác plan thì addendum được ưu tiên. Base: `main` tại `bb8a765`.

Lý do: Quynh muốn m12_15 là một phép so sánh các mô hình (2026-10-22), không chỉ là câu hỏi "học sâu có thắng P0 không". Addendum thêm ba mô hình thường gặp và một bảng so sánh chung có kiểm định theo nút. Câu hỏi Q15a–Q15c và quy tắc diễn giải của plan gốc vẫn giữ nguyên.

## 1. Mô hình thêm (chốt trước, không tinh chỉnh)

| Mô hình | Loại | Cấu hình |
|---|---|---|
| XGBoost | bảng | `XGBRegressor(n_estimators=300, learning_rate=0.05, max_depth=6, subsample=0.8, colsample_bytree=0.8, tree_method="hist", random_state=17, n_jobs=4)`; NaN đưa trực tiếp vào mô hình |
| LightGBM | bảng | `LGBMRegressor(n_estimators=300, learning_rate=0.05, num_leaves=31, subsample=0.8, subsample_freq=1, colsample_bytree=0.8, random_state=17, n_jobs=4, deterministic=True, force_col_wise=True, verbose=-1)`; NaN đưa trực tiếp vào mô hình |
| GRU | chuỗi | giống hệt LSTM của plan mục 3 (2 lớp, 64 đơn vị, dropout 0,1, cùng đầu vào, cùng cách huấn luyện, 5 seed lấy trung bình), chỉ thay ô LSTM bằng ô GRU |

XGBoost và LightGBM dùng đúng 15 đặc trưng và cặp của m12_11. Cả ba mô hình được huấn luyện trên cả hai nguồn M và G. Mỗi W2 mới có ngưỡng chọn trên VAL như plan mục 4.

Phương án dự phòng thời gian ở plan mục 3 áp dụng cho LSTM, TCN và GRU.

## 2. Tập mô hình trong bảng so sánh

Bảng gồm 12 bộ dự báo:
- **Mốc:** P0 (giữ nguyên), P1 (ngoại suy 1 h).
- **Tuyến tính:** Ridge.
- **Cây:** RF, HGB, XGBoost, LightGBM, HGB-L1.
- **Mạng nơ-ron:** MLP, LSTM, GRU, TCN.

HGB, RF và Ridge được fit lại bằng hàm của m12_11; G2 kiểm chúng cho đúng MAE của m12_11.

Trong mục này, "mô hình" là nguồn G, trừ khi ghi rõ M. Nguồn M được báo trong một bảng phụ.

## 3. Chỉ số và kiểm định (chốt trước)

Đơn vị độc lập là **nút**: 24 nút TEST-in, 24 nút TEST-out, tổng 48. Các cặp trong một nút không độc lập.

**MAE.**
- Với mỗi nút, tính MAE dự báo 6 h ở 60 cm trên các cặp hợp lệ của nút đó.
- Báo trung bình theo cặp (như m12_11) và trung vị theo nút, tách TEST-in, TEST-out, khô, có mưa trong 24 h.

**So với P0.**
- Với mỗi mô hình, dùng kiểm định Wilcoxon dấu-hạng hai phía trên 48 hiệu MAE theo nút (mô hình − P0).
- Hiệu chỉnh Holm trên 11 phép so với P0, mức 0,05.
- Báo thêm khoảng tin cậy bootstrap theo nút (2000 lần, `rng(17)`).
- Một mô hình được gọi `BETTER_THAN_P0` khi p sau Holm < 0,05 **và** trung vị hiệu < 0. Gọi `WORSE_THAN_P0` khi p sau Holm < 0,05 và trung vị hiệu > 0. Còn lại là `NO_DIFFERENCE`.
- Q15a của plan gốc vẫn dùng định nghĩa `BEATS_P0` cũ (MAE thấp hơn ở cả hai nhóm). Kiểm định ở đây được báo cạnh Q15a, không thay thế nó.

**Xếp hạng.**
- Xếp hạng 12 bộ dự báo theo MAE trong từng nút, rồi lấy hạng trung bình qua 48 nút.
- Dùng kiểm định Friedman cho giả thuyết "mọi bộ dự báo như nhau". Nếu p < 0,05, báo thêm sơ đồ khác biệt tới hạn Nemenyi.
- Thứ hạng chỉ để mô tả. Bài **không** gọi mô hình nào là "tốt nhất" nếu nó không khác biệt có ý nghĩa với mô hình đứng thứ hai.

**Cảnh báo.**
- Với mỗi W2[G, mô hình], báo: tỷ lệ phát hiện, trung vị hiệu cặp với W1, số đợt báo giả/30 ngày, tỷ lệ thời gian báo giả, và verdict Q2′.
- Chỉ W2[G, LSTM] so với W1 là verdict (Q15b của plan gốc). Các dòng còn lại để mô tả.

## 4. Đầu ra thêm

- `m12_15_model_comparison.csv`: mỗi dòng là một bộ dự báo × nhóm. Cột gồm:
  - MAE (theo cặp, trung vị theo nút, khô, mưa);
  - hiệu với P0 và khoảng tin cậy;
  - Wilcoxon p, p sau Holm, nhãn;
  - hạng trung bình;
  - các chỉ số cảnh báo.
- `m12_15_node_mae.csv`: MAE theo nút × bộ dự báo, là đầu vào cho kiểm định.
- `m12_15_friedman.json`.
- Hình:
  - MAE theo nút của từng bộ dự báo (box plot, đường P0);
  - sơ đồ khác biệt tới hạn (nếu Friedman có ý nghĩa).
- Báo cáo được dài tối đa 3 trang thay vì 2, vì có thêm bảng so sánh.

## 5. Gate thêm

- **G2:** XGBoost và LightGBM fit hai lần cho cùng dự báo, sai lệch ≤ 1e-9.
- **G4:** siêu tham số của XGBoost, LightGBM và GRU bằng bảng ở mục 1 (assert trong code).
- **G6:** `model` nhận thêm các giá trị `XGB`, `LGBM`, `GRU`.
- `environment.json` ghi phiên bản xgboost, lightgbm và torch.

## 6. Giới hạn thêm

- 48 nút là mẫu nhỏ cho 12 bộ dự báo. Với 11 phép so và hiệu chỉnh Holm, các khác biệt nhỏ có thể không có ý nghĩa thống kê.
- Các nút dùng chung điểm-năm mưa, nên ngay cả các nút cũng không hoàn toàn độc lập. Do đó p-value có thể lạc quan.
- Mọi mô hình dùng cấu hình mặc định hoặc phổ biến, không tinh chỉnh. Bảng so sánh vì vậy so các cấu hình cụ thể này, không so khả năng tốt nhất của từng họ mô hình.

## 7. Đưa vào bài báo

Nếu báo cáo xong trước 24/10 12:00, Bảng IV được thay bằng bảng so sánh rút gọn. Mỗi bộ dự báo một dòng, gồm:
- MAE ở TEST-in và TEST-out;
- nhãn so với P0;
- hiệu cặp W2 − W1.

Mục Kết quả có một đoạn tóm tắt kiểm định. Nếu không kịp hạn đó, bài giữ Bảng IV hiện tại.
