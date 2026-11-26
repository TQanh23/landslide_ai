# m13_3a1: cờ psi_sign_flag, chẩn đoán trễ thủy lực, giới hạn mới

A1-G1, A1-G2, A1-G3 và A1-G4 đều PASS, và chẩn đoán A1.1 kết luận `UNEXPLAINED`: chỉ 119/259 ô (46 %) thuộc
`DRYING_SCANNING`, dưới mức 90 %. G4 và G5 của m13_3 vẫn là FAIL; A1 gắn cờ, không sửa kết quả.

| Gate | Kết quả |
|---|---|
| A1-G1 | PASS: 259 ô có cờ, ở đúng 26 cột của D18 |
| A1-G2 | PASS: 12 cột (6 có cờ, 6 không, chọn bằng `rng(17)`) khớp từng ô, có xử lý NaN, với `load` ở `d2441d0`; chỉ thêm 6 cột cờ |
| A1-G3 | PASS: pytest 444 passed, 65 skipped (`pg`); `git diff main -- src/ config/` rỗng |
| A1-G4 | PASS: gate m13_3 và mọi file kết quả m13_3, trừ datasheet và từ điển kênh, giữ SHA256 như ở `d2441d0` |

**Chẩn đoán (chỉ để báo cáo).**
- `DRYING_SCANNING`: 119 ô ở 4 cột. `OTHER`: 140 ô ở 26 cột.
- Với định nghĩa đảo chiều kiểu bình nguyên (A1-D1, chỉ tham khảo): 137 ô `DRYING_SCANNING`.
- 173/259 ô rơi vào giờ đang mưa. Như vậy phần lớn ô nằm ở pha làm ướt, không phải trên đường làm khô quét như giả thuyết
  Kool–Parker giả định.
- ψ từ 0 đến 9,22 kPa (A1-D4).
- 20 ô hold-out có bản chạy đôi không trễ. Ở đó ψ của bản không trễ từ −4,35 đến +0,05 kPa, và chỉ 2 ô có ψ ≥ 0.

**Deviation.**
- Trước khi chạy:
  - A1-D1: đảo chiều hiểu theo nghĩa chặt;
  - A1-D2: một cột cờ cho mỗi độ sâu, `psi_sign_flag_{d}cm`, để cờ theo ô;
  - A1-D3: SHA256 của từ điển kênh trong manifest m13_3 là của bản trước A1.
- Sau khi chạy:
  - A1-D4: đính chính khoảng ψ ghi ở D18;
  - A1-D5: script m13_3 không được cập nhật.
