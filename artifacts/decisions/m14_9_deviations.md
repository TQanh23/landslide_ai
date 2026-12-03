# m14_9 deviations

SHA256 (LF) của văn bản đăng ký trước:

| File | SHA256 |
| --- | --- |
| `artifacts/decisions/m14_9_plan.md` | `2503945a27364b7888353933acc7cc407cff874033941876a6876307c1c47345` |

Nhánh `m14_9` tạo từ `origin/main` tại `36804ed` (đã có plan). Prototype thử nghiệm, không tuyên bố vận hành. Sự thật ở đây là FS < 1 của mô hình HYDRUS, không phải sạt lở thật.

D1–D9 do agent ghi ngày 2026-12-03, trước khi chạy bước nào của m14_9 và trước khi xem bất kỳ giá trị SHAP nào của mô hình thật. Chưa qua duyệt. Các điểm này là chỗ plan chưa nói hoặc cách viết code; không đổi mô hình, τ, WSR, đặc trưng, chỉ số hay bảng verdict.

## Trước khi chạy

- **D1. Phiên bản `shap`.** `.venv` đã có `shap` 0.52.0 (scikit-learn 1.8.0), không phải 0.54.1 đã thử trên cloud. Thử trước trên 40 hàng của `m14_5_train_table.parquet`: `TreeExplainer` mặc định chạy với HGB m14_5 (sai số cộng 1e−14) và RF m14_6 (3e−16), `check_additivity=True` không báo lỗi. Giữ 0.52.0, ghi phiên bản vào `m14_9_environment.json`; không đổi cách.
- **D2. Thời gian chạy RF.** RF thật (300 cây, trung bình 8 134 nút, sâu 36,5) cần khoảng 1,06 s cho một hàng, không phải 26 s cho 2 000 hàng như trên dữ liệu đồ chơi. Với cỡ mẫu của plan (RF6 khoảng 6 800 hàng, R7 7 000 hàng) một luồng mất khoảng 4 h. Chạy thread không nhanh hơn (shap giữ GIL). Cách làm: chia hàng của RF cho 2 tiến trình, mỗi tiến trình tự nạp mô hình sau khi SHA256 đã khớp manifest. Giới hạn ở 2 vì máy chỉ còn khoảng 2 GB RAM trống và mỗi tiến trình chiếm khoảng 1,25 GB. Mỗi hàng được giải thích độc lập nên kết quả không phụ thuộc số tiến trình. Không giảm cỡ mẫu.
- **D3. Một onset = một lần bật của một nút.** `episodes.csv` có một dòng cho mỗi (ô lưới, nút, đợt nguy hiểm); nhiều ô lưới cùng lần chạy và nút chung một lần bật. m14_9 gộp theo (lần chạy, nút, t_on) rồi mới lấy mẫu, vì giải thích của một lần bật không phụ thuộc ô lưới. Số onset sau khi gộp: A1 871 (giờ 0: 397), RF6 883 (giờ 0: 445), H7 822, R7 1 007. Vì vậy tỷ lệ giờ 0 theo onset (A1 45,6 %, RF6 50,4 %) khác tỷ lệ theo dòng của m14_6 (67,5 %, 74,9 %); report ghi cả hai. Chỉ có R7 vượt 1 000 nên chỉ R7 bị lấy mẫu.
- **D4. Lấy mẫu.** Mỗi tập (O_A1,0, O_A1,khác, O_RF6,0, O_RF6,khác, O_R7,all, O_H7,all) và mỗi mẫu toàn cục dùng một `default_rng(17)` mới, nên kết quả không phụ thuộc thứ tự chạy. Các onset được sắp theo (lần chạy, nút, t_on) trước khi lấy mẫu. 5 000 ô quyết định toàn cục lấy đều, không lặp, trong các (lần chạy, nút đo, giờ) nằm trong giai đoạn phân tích (mask `season_axis`: 1/5–31/10 giờ địa phương), vì chỉ các giờ này được chấm điểm. A1 và RF6 dùng chung một mẫu trên CONFIRM của m14_6; R7 và H7 dùng chung một mẫu trên CONFIRM của m14_7.
- **D5. Onset không đủ để giải thích.** Onset ở giờ đầu chuỗi (không có b⁻) và onset trượt G2 không được giải thích và được đếm riêng trong `onset_summary.csv`. flip_rain1h tính trên mọi onset đã giải thích; s_rain1h trên các onset có Δ > 0 (plan mục 2).
- **D6. Cách tính phụ.** f trong không gian SHAP: HGB lấy `decision_function` (log-odds) trung bình 5 seed, RF lấy `predict_proba[:, 1]`. top-3 đặc trưng của một tập lấy theo trung vị s_j. Bảng nhóm đặc trưng: độ quan trọng của nhóm là tổng trung bình |φ_j| của các đặc trưng trong nhóm, kèm tỷ lệ trên tổng (HGB đo bằng log-odds, RF bằng xác suất, nên chỉ so sánh tỷ lệ giữa các mô hình).
- **D7. Câu theo mẫu.** Giữ nguyên câu mẫu ở mục 4. {HH:MM dd/mm} là giờ Việt Nam (UTC+7) của điểm quyết định b (cuối giờ). {k} ghi `k{số nút} · {lần chạy}` để tìm lại được nút. Giá trị viết số thập phân dấu phẩy. Nếu ít hơn 3 đặc trưng có φ > 0 thì câu chỉ liệt kê các đặc trưng có φ > 0. Thời gian sinh một câu đo riêng phần ghép câu (từ φ đã có) và ghi thêm thời gian SHAP của một hàng RF.
- **D8. File trung gian.** Bước `onsets` ghi `results/m14_9/m14_9_rows.parquet` (hàng đặc trưng dựng lại ở b, b⁻ và 5 000 ô toàn cục, cùng điểm của mô hình và điểm sau khi đổi `rain_1h`) để bước `explain` không phải dựng lại. File này không có trong danh sách đầu ra của plan, chỉ ghi hash khi mirror.
- **D10. Chạy thử trước khi chạy chính thức.** Code được chạy thử với đầu ra ghi vào thư mục tạm, không phải `results/m14_9`, trên 2 lần chạy CONFIRM của mỗi nguồn (110 và 120 hàng), để bắt lỗi. Lần thử chỉ ghi nhận: G2 = 1,0 trên các onset đó, số onset của mỗi tập (như D3), và RF/HGB qua đường SHAP của script trên 4 hàng với sai số cộng ≤ 1e−14. Không in giá trị SHAP nào, cũng không tính s_j. Lần thử có thấy tỷ lệ flip trên 30 và 34 onset của 2 lần chạy đó (0,73 cho m14_6, 0,41 cho m14_7), nhưng không dùng con số này để đổi gì.
- **D9. Gate G4.** Bước `mirror` chạy `pytest tests/temporal/test_m14_9_shap.py` và ghi G4 vào `m14_9_gate_result.json` trước khi chép sang `artifacts/`.

## Trong khi chạy

- **D11. Chạy lại bước `explain`.** Lần chạy `explain` đầu tiên bị dừng lúc 05:17 UTC (RF6 ở phần 30/68) khi phiên của agent kết thúc, không có lỗi trong log. Phần A1 đã ghi xong (`parts/m14_9_shap_A1.parquet`) được giữ; RF6 chạy lại từ đầu với cùng code, dữ liệu và cách chia. Mỗi hàng được giải thích độc lập nên kết quả không phụ thuộc lần chạy. Không có giá trị SHAP nào được xem trước khi chạy lại. Lần chạy lại dùng tiến trình tách khỏi phiên agent.
- **D12. Sửa phần chữ của report sau khi chạy.** Sau `explain` và lần `report` đầu, chỉ sửa cách viết report, không đổi số nào: (a) dòng gate lấy trạng thái từ `m14_9_gate_result.json` thay vì ghi cứng "G1–G4 PASS", và bước `mirror` viết lại report sau khi có G4; (b) số deviation lấy từ file này (D1–D12) thay vì ghi cứng D1–D9; (c) cột top-3 dùng dấu phẩy thập phân như các cột khác; (d) thời gian SHAP của một hàng R7 ghi cả số đo (s/hàng với 2 tiến trình).
