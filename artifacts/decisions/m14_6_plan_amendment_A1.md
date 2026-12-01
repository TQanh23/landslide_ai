# m14_6 amendment A1: thêm các mô hình khác của m14_5 (mô tả)

Ngày 2026-12-01, viết trước khi chạy bất kỳ bước nào của m14_6. Plan gốc `artifacts/decisions/m14_6_plan.md` (SHA256 LF `f9024b5f52b2bdc91e68b827b06e65a5428e0a947aba61e06263e9ca1a913ed7`) không sửa; amendment này thêm vào plan và được commit trước khi viết code.

## Thay đổi

Ngoài WSR, A1 và A2, chấm thêm trên CONFIRM các mô hình **đã huấn luyện và đóng băng ở m14_5**, không huấn luyện lại, không đổi đặc trưng:

| Mã | Mô hình m14_5 | τ |
| --- | --- | --- |
| LR | `LR_s0.joblib` (imputer, chuẩn hóa, hồi quy logistic) | τ chính của LR trong `m14_5_selected.json` |
| GRU | `GRU_s{17,29,41,53,67}.pt`, trung bình 5 seed, đầu vào 72 h như m14_5 | τ chính của GRU trong `m14_5_selected.json` |
| HGB-60R | `HGB60R_s17.joblib` (chỉ kênh 60 cm và mưa, cùng loại thông tin với WSR) | τ chính của HGB-60R trong `m14_5_selected.json` |

- Đọc đường dẫn và SHA256 từ `m14_5_model_manifest.json`; kiểm `feature_names_in_` (LR, HGB-60R) hoặc danh sách cột (GRU) với manifest (invariant 7). Thiếu `torch` thì ghi `GRU_NOT_RUN`.
- Dựng đặc trưng và cửa sổ GRU bằng hàm của `run_m14_5_ai_fs.py` (import).
- Với mỗi mô hình: cùng chỉ số với A1 (E_6, E_12, E_24, D, FA, H, lead trung vị) và cùng hai cách bootstrap.
- Không giữ báo động (h = 0) cho các mô hình này; không chọn lại τ.

## Vai trò: mô tả, không vào verdict

- Verdict Q14_6a và Q14_6b giữ nguyên, chỉ xét A1 và A2 với KTC 97,5 %.
- LR, GRU, HGB-60R được báo trong một bảng riêng "so sánh mô hình (mô tả)", KTC 95 % không hiệu chỉnh, kèm câu: "Bảng này không phải phép thử; chọn mô hình có số tốt nhất từ bảng này sau khi đã thấy CONFIRM là chọn hậu kiểm."
- Lý do không đưa vào verdict: mỗi nhánh thêm vào phải chia nhỏ mức ý nghĩa (4 nhánh thì KTC 98,75 %), làm phép thử chính yếu đi, và chọn mô hình tốt nhất sau khi nhìn là đúng lỗi mà m14_5a đã chỉ ra.

## Câu hỏi mô tả thêm (Q14_6d)

- Phần lợi về lead (nếu có) là của riêng HGB, hay của mọi mô hình dùng mưa? Nếu LR cũng báo sớm hơn WSR thì phần lợi đến từ thông tin mưa, không phải từ độ phức tạp của mô hình.
- HGB-60R so với WSR: cùng loại thông tin, khác cách kết hợp.

## Dự đoán (viết trước)

LR và GRU có E_12 gần A1 (m14_5 EVAL: lead trung vị LR 23 h, GRU 23 h, HGB 21 h) nhưng giờ bật cao hơn WSR rõ rệt (m14_5a EVAL: LR 11,7, GRU 14,0 so với WSR 7,8 giờ / 30 ngày), nên nhiều khả năng không đạt điều kiện 4 nếu xét theo quy tắc của Q14_6a.

## Đầu ra thêm

`m14_6_model_compare.csv` (mỗi dòng một bộ báo × chỉ số × cách bootstrap) và một hình lead theo mô hình.
