# m12_2 deviations

Plan: `artifacts/decisions/m12_2_plan.md` (`8d6fe1e`). Ghi trước khi chạy code m12_2 lần đầu (2026-10-19). Không deviation nào dưới đây được quyết định sau khi xem kết quả.

## D1. Thêm M4 Random Forest có giám sát

Lý do: hội thảo đích là AI4CONS 2026 (AI cho Xây dựng). Plan chỉ có một phương pháp học máy không giám sát (M2). Thêm một bộ phân loại có giám sát, huấn luyện trên lỗi gây nhân tạo của node chọn và chấm trên node kia, để so quy tắc với học máy trên cùng giao thức chéo node.

Định nghĩa (chốt trước): theo ô × sensor, một mô hình chung cho 5 sensor. Đặc trưng nhân quả (chỉ dùng t và quá khứ), chuẩn hóa theo `s` của sensor (R3): giá trị chia cho thang của sensor, hiệu một bước / s, |x − median 6 h trước| / s, độ lệch chuẩn 1 h trước / s, độ dài chuỗi giá trị bằng nhau liên tiếp (số ô), cờ NaN, cờ x = 0, cờ x = cận trên vật lý, one-hot sensor. NaN trong đặc trưng thay bằng −999. `RandomForestClassifier(n_estimators=200, min_samples_leaf=5, class_weight="balanced_subsample", random_state=17, n_jobs=-1)`, ngưỡng 0,5, không tinh chỉnh. Huấn luyện: mọi bản sao gây lỗi (D2) của node chọn với seeds 17 và 29, nhãn dương = ô lỗi (gây nhân tạo hoặc L1, L2, L4), nhãn âm = ô CLEAN, bỏ ô AMBIGUOUS_100. Chấm như M1/M3.

## D2. Mỗi (node, seed, loại, mức) là một bản sao riêng

Plan R3 đặt 20 sự kiện cho mỗi node × seed × loại × mức, cách nhau ≥ 6 h, trên một bản sao mỗi (node, seed). 14 tổ hợp loại × mức × 20 sự kiện × ≥ 6 h là hơn 70 ngày cho mỗi sensor, trong khi Node1 chỉ có 24 ngày. Đặt tất cả vào một bản sao thì thứ tự đặt sẽ quyết định loại nào được nhiều sự kiện. Thay bằng: mỗi (node, seed, loại, mức) là một bản sao riêng của lưới gốc (cách của de Bruijn et al. 2016: một loại lỗi mỗi chuỗi). Trong một bản sao, 5 sensor được gây lỗi độc lập; khoảng cách 6 h áp giữa các sự kiện của cùng sensor. Vẫn báo số sự kiện đặt được.

## D3. Cách tính F1 theo loại

F1 của một loại lỗi tính trên bản sao của loại đó, chỉ gồm ô bị gây lỗi loại đó (dương) và ô CLEAN (âm); ô lỗi thật và ô AMBIGUOUS_100 bị bỏ. F1 của lỗi thật tính trên lưới gốc không gây lỗi ("REAL"): dương = L1 + L2 (một thành phần) và L4 (một thành phần), âm = CLEAN. Macro-F1 = trung bình 7 thành phần (5 loại gây nhân tạo, L1+L2, L4), tính theo từng sensor khi chọn ngưỡng. Theo dòng: dòng dương nếu có ít nhất một ô dương theo định nghĩa trên, âm nếu cả 5 ô đều CLEAN (và không có `ROW_STARTUP_TRANSIENT`), còn lại bỏ; `ROW_STARTUP_TRANSIENT` tính là dương ở bản REAL.

## D4. Provenance của bản sao gây lỗi

`apply_qc` từ chối luồng trộn tag. Lưới gốc mang `THIRD_PARTY_SENSOR`. Mỗi bản sao gây lỗi mang `SIMULATED_SENSOR` cho cả luồng (luồng bán tổng hợp), kèm cột `injected` (bool) và `fault_type` cho từng ô.

## D5. Cách fit M2 Isolation Forest

Plan ghi "fit trên node chọn (seed chọn)". Isolation Forest không có tham số cần chọn, nên với mỗi seed đánh giá, fit một lần trên lưới gốc của node chọn (các dòng không có NaN), `random_state` = seed đánh giá, rồi chấm mọi bản sao của node kia với seed đó.

## D6. Nơi chạy

Chạy trong môi trường cloud của Claude, với bản sao các file Quynh tải lên ngày 2026-10-19 đặt vào `data/raw/iot_physical/` (SHA256 kiểm theo plan mục 1). Python 3, pandas 3.0.5, numpy 2.5.3, scikit-learn 1.9.1; ghi đầy đủ trong `m12_2_environment.json`. Quynh có thể chạy lại trên máy mình; kết quả phải trùng khi cùng phiên bản thư viện.

## D7. Dừng m12_2 trước khi có kết quả

2026-10-19, theo quyết định của Quynh: bài AI4CONS chuyển từ bài đánh giá sang đề xuất phương pháp (m12_3). Lần chạy thứ nhất dừng vì lỗi code ở bước chọn ngưỡng M1 (danh sách cấu hình khác độ dài giữa các sensor), trước khi ghi bất kỳ chỉ số nào. Lần chạy thứ hai bị dừng tay ở bước chọn ngưỡng. Không có kết quả m12_2 nào được xem hay ghi lại. Code m12_2 (đã sửa lỗi trên) được giữ làm bộ kiểm thử cho m12_3.
