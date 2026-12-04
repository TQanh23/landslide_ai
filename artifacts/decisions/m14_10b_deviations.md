# m14_10b deviations

SHA256 (LF) của văn bản đăng ký trước:

| File | SHA256 |
| --- | --- |
| `artifacts/decisions/m14_10b_addendum.md` | `12ad2fff139dca0354158fc84e45cdd4709551921f5940dbbdf9f9379879260e` |

Nhánh `m14_10b` tạo từ `origin/main` tại `3595487` (đã có m14_10, PR #93). Phụ lục commit `e17ca9f` trước khi viết code. D1–D8 do agent ghi ngày 2026-12-03 sau bước `dev` (G1 trên 2 lần chạy CONFIRM, G2) và trước bước `confirm`. Chưa qua duyệt. Không đổi verdict, τ, WSR*, mô hình, đặc trưng hay định nghĩa chỉ số của phụ lục. Prototype thử nghiệm, không tuyên bố vận hành; sự thật là FS < 1 của mô hình.

- **D1. Bảng theo giờ.** `score_run8` của m14_8 không nhận mức S1, S0 (nó chạy trong đồ thị module riêng của m14_8, với chế độ `measured`/`noiseless` và cột `p_H7`, `p_R7` cố định). Script m14_10b có hàm mỏng `score_hourly`: gọi nguyên `score_run` của m14_10 (qua m14_7) cho từng mức, với hai bộ ghi bọc `M5.run_rows` và `M6.make_alarms` của đồ thị module m14_10 để giữ lại các ô, mask, xác suất và trạng thái báo động mà `score_run` đã tính. Không tính lại gì. Bảng theo giờ có dạng như `score_run8(hourly=True)`: `p_{mô hình}` và `a_{bộ báo}` ở ô cuối giờ, mỗi chuỗi một khối.
- **D2. Bảng theo mẫu.** `sample_table` của m14_8 cố định chế độ và cột, nên script có `sample_table` riêng: AUROC, PR-AUC bằng `auc_ap` của m14_8 (import); Precision, Recall, F1 đúng công thức của m14_8 (hàm `prf`, phần duy nhất viết lại). Nhãn theo giờ (`sample_labels` của m14_8, import) chỉ phụ thuộc sự thật nên giống nhau ở mọi mức; tính một lần mỗi lần chạy (từ lần gọi mức M) và áp cho mọi chuỗi của mức.
- **D3. `stable_false`.** Dùng nguyên hàm của m14_8: trỏ `M8.OUT` về `results/m14_10` và truyền tên `{lần chạy}_{mức}`, đúng tên file chấm của m14_10. Cột `mode` của kết quả là mức.
- **D4. Checkpoint.** Lớp `Checkpoint` của m14_7, file `results/m14_10b/m14_10b_checkpoint.jsonl`. Một đơn vị = một lần chạy (3 file bảng theo giờ + 1 file nhãn). Khóa cấu hình: SHA256 LF của script m14_10b, m14_10, m14_8 và các script m14_7 import, của phụ lục; SHA256 của `m14_10_selected.json`, file mô hình m14_10, đầu vào CONFIRM của m14_7. Không có bước `train`/`select`.
- **D5. G1.** So nguyên file chấm m14_10 `score/CONFIRM/{lần chạy}_{mức}.parquet` (mọi cột, `check_exact`). `score_run` chạy với `rows=False` (không giữ dòng đợt); số đếm không phụ thuộc cờ này (G1 cho thấy trùng). Bước `dev` chạy G1 trên 2 lần chạy CONFIRM đầu tiên (`G1_REPRODUCE_DEV`), không lưu gì; bước `confirm` kiểm mọi lần chạy (`G1_REPRODUCE`), lệch thì dừng.
- **D6. Điểm liên tục.** AUROC, PR-AUC cho mọi mô hình được chấm ở mức đó (M: H7, R7, H_S1, R_S1, H_S0, R_S0, RR; S1: H_S1, R_S1, RR; S0: H_S0, R_S0, RR). WSR và WSRℓ* chỉ có Precision, Recall, F1.
- **D7. Tên gate.** `G1_REPRODUCE` (và `G1_REPRODUCE_DEV`), `G2_MODELS`, `G3_PYTEST` (ở bước `report`).
- **D8. Bảng sự kiện.** Chép từ `m14_10_main_table.csv` (D, E_12, lead trung vị, FA, thêm H, vai trò, τ, số đợt × chuỗi) và ghép tỷ lệ nút-mùa ổn định bị báo nhầm.

## Bước `confirm`

- **D9. Chạy lại `confirm` từ đầu sau lỗi ở phần tổng hợp** (ghi 2026-12-03). Lần chạy chính thức đầu tiên chấm đủ 192 lần chạy, `G1_REPRODUCE` PASS (mọi file chấm m14_10 trùng từng giá trị), rồi dừng ở dòng đầu của phần tổng hợp: `level_hourly` bỏ cột `run` của bảng nhãn, nhưng bảng nhãn từ `sample_labels` không có cột đó (`score_run8` của m14_8 mới gắn thêm). Không bảng, chỉ số tổng hợp nào được ghi hay in ra trước lỗi. Lần chạy thử `report` ngay sau đó cũng dừng vì thiếu `m14_10b_event_table.csv`, chỉ kịp ghi `G3_PYTEST` và `environment.json` (sẽ ghi lại ở bước `report`). Sửa: không bỏ cột `run`. Vì khóa cấu hình đổi (SHA256 script), theo m14_7 mục 6a: xóa `m14_10b_checkpoint.jsonl` (chỉ có bước `confirm`) và thư mục `score/` của m14_10b, chạy lại `confirm` từ đầu. Các đơn vị tất định nên kết quả không phụ thuộc lần chạy. Report ghi số lần như vậy.
- **D10. Chạy lại `confirm` lần thứ ba sau lỗi hết bộ nhớ ở phần tổng hợp** (ghi 2026-12-03). Lần chạy lại sau D9 chấm đủ 192 lần chạy, `G1_REPRODUCE` PASS, rồi dừng ở `sample_table` (mức M, `auc_ap`) vì `numpy` không cấp được 32,5 MiB: tiến trình vẫn giữ các rừng ngẫu nhiên của 7 mô hình, máy chỉ còn khoảng 3 GB RAM trống. Không bảng, chỉ số tổng hợp nào được ghi hay in ra. Sửa, không đổi định nghĩa chỉ số nào:
  - `stage_confirm` xóa mô hình (`del models`) trước phần tổng hợp.
  - `level_hourly(rs, lv, H)` đọc lại theo từng (mức, H) và chỉ giữ các giờ có mẫu ở H (`npos_H + nneg_H > 0`). Dòng trọng số 0 không đổi đếm nào của `prf`, và `auc_ap` của m14_8 đã bỏ chúng (`w > 0`); giá trị thay NaN (`nanmin − 1`) có thể khác nhưng vẫn nhỏ hơn mọi điểm được giữ, nên thứ hạng không đổi. Test `test_zero_weight_rows_change_nothing` kiểm cả hai.
  - Chạy thử `sample_table` ngoài repo trên các file chấm của lần chạy dừng: đỉnh 1,5 GB, 150 s; chỉ in số dòng của bảng, không in chỉ số.
  Khóa cấu hình đổi (SHA256 script), nên theo m14_7 mục 6a: xóa `m14_10b_checkpoint.jsonl` và `score/`, bỏ `G1_REPRODUCE` khỏi file gate, chạy lại `confirm` từ đầu. Đây là lần chạy chính thức thứ ba của `confirm`.
- **D11. Tạm dừng lần chạy thứ ba theo yêu cầu, chạy tiếp từ checkpoint** (ghi 2026-12-04). Người dùng yêu cầu tạm dừng khi lần chạy thứ ba (D10) đã lưu 1/192 lần chạy; tiến trình bị dừng, không còn file `.part`. Chạy tiếp bằng cùng lệnh `confirm` với cùng khóa cấu hình (script không đổi kể từ `1933d00`), nên lần chạy đã lưu được bỏ qua, như m14_7 mục 6a. Vẫn tính là lần chạy chính thức thứ ba; stdout phần đầu giữ ở `m14_10b_confirm_stdout_launch3_part1.txt`.
