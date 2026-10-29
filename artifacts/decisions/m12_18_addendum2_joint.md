# m12_18 addendum 2: xác suất đạt đồng thời và KTC theo điểm-năm cho Bảng 4

Ngày 2026-10-27. Addendum này được commit trước khi viết code, không sửa plan gốc (`d9a2c66`) và không sửa addendum 1 (`22af902`). Nó **đặt ra sau khi xem kết quả**, theo phản biện B–D của bài AI4CONS (`aa0578a`). Mọi phép tính chỉ đọc lại kết quả có sẵn của m12_8, m12_10 và m12_11; không chạy mô phỏng nào. Các con số là mô tả và không đổi cách đọc Q18.

## Lý do

1. Quy tắc Q2′ đòi đạt ở **cả hai** nhóm TEST. Addendum 1 lại báo cáo tỷ lệ đạt riêng từng nhóm (73% và 85% dưới mưa Markov), và rút mẫu riêng cho từng nhóm. Trong khi đó, hai nhóm TEST dùng **chung 15 điểm-năm** (`m12_10_rain_windows.csv`), nên lần rút phải là chung.
2. KTC của hiệu cặp ở Bảng 4 của bài (m12_8 và m12_10) và ở thí nghiệm 2 (m12_11) vẫn là bootstrap theo nút.

## Phép tính

**J1. Xác suất đạt đồng thời.** Với mỗi kịch bản (Markov; GPM QV1; GPM QV2):
- Mỗi lần rút có hoàn lại 15 điểm-năm từ tập chung của hai nhóm.
- Lấy mọi seed của nhóm TEST_IN và mọi seed của nhóm TEST_OUT thuộc các điểm-năm được rút; điểm-năm được rút nhiều lần thì seed được lặp lại.
- Tính cờ đạt Q2′ của từng nhóm bằng hàm `stats` như plan gốc. `p_joint` là tỷ lệ số lần rút mà cả hai nhóm cùng đạt. Báo cáo kèm tỷ lệ đạt riêng của từng nhóm trong cùng lần rút.
- Ánh xạ seed sang điểm-năm và cách gán nút Markov giống addendum 1. Một lần rút được dùng chung cho Markov và GPM (cùng chỉ số).
- Dùng 2000 lần rút, `default_rng(17)`, khởi tạo lại cho mỗi bộ ngưỡng GPM (QV1, QV2). Phía Markov lấy từ lần chạy QV1.

**J2. KTC theo điểm-năm cho hiệu cặp L** (trung vị lead_W2 − lead_W1 trên các sự kiện cả hai cùng phát hiện):
- Bảng 4: Markov, GPM QV1 và GPM QV2, cho từng nhóm. Dùng đúng lần rút của J1 (phía Markov lấy từ lần chạy QV1).
- Thí nghiệm 2 (m12_11): W2 với HGB học trên GPM (`train_source = G`, `model = HGB`) so với W1, cho từng nhóm. Điểm-năm lấy từ `m12_11_rain_windows.csv`. Lần rút riêng dùng `default_rng(17)`, 2000 lần, rút theo nhóm.
- Lần rút nào không có cặp nào thì bỏ, và số lần bỏ được báo cáo.

## Diễn giải (chốt trước)

- Bài báo thay "73–85%" bằng `p_joint` của Markov (QV1), và thay "gần như không lần nào" bằng `p_joint` của GPM.
- KTC ở Bảng 4 và ở đoạn thí nghiệm 2 được thay bằng KTC theo điểm-năm. Nếu có KTC đổi từ loại 0 sang chứa 0, hoặc ngược lại, thì mọi câu trong bài dựa trên KTC đó phải được sửa theo.
- Không đổi kết luận Q2′. Q2′ là quy tắc trên ước lượng điểm, nên không phụ thuộc vào cách tính KTC.

## Gate

- **J-G1.** Ước lượng điểm L (toàn nhóm) bằng `m12_18_interaction.csv` (m12_8 và m12_10). Với m12_11, L bằng `median_diff_h` của dòng tương ứng trong `m12_11_warning_summary.csv`. Sai số tối đa 1e-9.
- **J-G2.** Mỗi nhóm TEST của m12_10 có đúng 15 điểm-năm, và hai nhóm có cùng tập điểm-năm. Mọi seed thuộc đúng một điểm-năm.
- **J-G3.** Hash SHA256 của các tệp đầu vào không đổi trong lần chạy.
- **J-G4.** Có cột `provenance` và `rain_source`.

## Đầu ra

- Code: `experiments/iot/m12/run_m12_18_joint.py` (tệp mới; `run_m12_18_interaction.py` không sửa).
- `results/m12_18/m12_18_joint_pass.csv`, `m12_18_lead_ci_siteyear.csv`, `m12_18_gate_result_joint.json` và `m12_18_run_log_joint.txt`.
- Một mục mới trong `m12_18_report.md`.
- Bản sao trong `artifacts/`.
