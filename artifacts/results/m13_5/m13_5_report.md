**Kết luận: `M13_5_PASS`** (G1–G4 đều đạt). **Khuyến nghị theo quy tắc mục 5: giữ payload v2 (A)**, không thêm khối đặc trưng (B) ở bước này.

Đây là kiểm thử phần mềm, không phải kiểm chứng khoa học.

Phương trình, hằng số và kịch bản gốc của hộp đất là của Hoàng Khắc Anh Nhật.

# m13_5: IMU 10 Hz, đặc trưng trên nút, gói LoRa

- Mọi bản ghi là `SIMULATED_SENSOR`. Không sửa `src/`, `config/` hay hợp đồng v2. Không có firmware.
- Plan: `artifacts/decisions/m13_5_plan.md` (SHA256 `cf6694824ac32923b2219118471f343794cbc2d29e96ed9b542794be70e2b9e5`). Deviation D1–D7: `artifacts/decisions/m13_5_deviations.md` (D1–D6 ghi trước khi chạy).
- IMU chạy theo lịch thời gian của M4, không theo vật lý: các con số "thấy được" chỉ cho biết tín hiệu còn lại sau khi nén, không nói gì về khả năng phát hiện sạt lở.

## Gate

| gate | nội dung | kết quả |
| --- | --- | --- |
| G1 | vòng mã hóa: sai lớn nhất / nửa bước = 0.985 (payload v2), 0.997 (khối B), đều ≤ 1; 24/24 gói qua `parse_lora_packet`, không có quarantine | đạt |
| G2 | thời gian phát: 3 giá trị tính tay, đơn điệu theo SF và theo byte | đạt |
| G3 | góc ước lượng trong STABLE lệch tối đa 0.0029° (ngưỡng 0,1°) | đạt |
| G4 | chạy lại trùng từng ô | đạt |

## Thời gian phát (SX127x, BW 125 kHz, CR 4/5, preamble 8, header tường minh, CRC)

| SF | A: 32 byte, ms (đạt ràng buộc) | B: 42 byte, ms (đạt ràng buộc) | C: 120 byte, ms (đạt ràng buộc) | provenance |
| --- | --- | --- | --- | --- |
| SF7 | 71.9 (cả hai) | 87.3 (cả hai) | 199.9 (chỉ dwell) | SIMULATED_SENSOR |
| SF8 | 133.6 (cả hai) | 154.1 (cả hai) | 358.9 (chỉ dwell) | SIMULATED_SENSOR |
| SF9 | 246.8 (cả hai) | 287.7 (cả hai) | 635.9 (không) | SIMULATED_SENSOR |
| SF10 | 452.6 (chỉ 1 %) | 534.5 (chỉ 1 %) | 1189.9 (không) | SIMULATED_SENSOR |
| SF11 | 987.1 (chỉ 1 %) | 1151.0 (chỉ 1 %) | 2543.6 (không) | SIMULATED_SENSOR |
| SF12 | 1810.4 (chỉ 1 %) | 2138.1 (chỉ 1 %) | 4595.7 (không) | SIMULATED_SENSOR |

- Trong ngoặc: ràng buộc đạt được. Hai ràng buộc chỉ là giả định tham chiếu (1 % chu kỳ phát, tức 36 s/giờ; 400 ms mỗi gói). Báo cáo **không** khẳng định đây là quy định pháp lý ở Việt Nam.
- SF lớn nhất còn đạt cả hai: A = SF9, B = SF9, C = không SF nào. C (120 byte mỗi giây) không đạt 1 % ở bất kỳ SF nào.
- A và B gửi 6 gói mỗi giờ nên ràng buộc 1 % luôn đạt; ràng buộc bó là 400 ms.
- Phương án C, 72 000 byte mỗi 10 phút, cần 1412 / 627 / 325 gói nếu mỗi gói tối đa 51 / 115 / 222 byte.

Thêm 13 byte overhead LoRaWAN (báo riêng, không dùng trong ràng buộc) và tổng thời gian phát mỗi giờ (phần ứng dụng):

| SF | A + 13 byte, ms | B + 13 byte, ms | C + 13 byte, ms | A, s/giờ | B, s/giờ | C, s/giờ | provenance |
| --- | --- | --- | --- | --- | --- | --- | --- |
| SF7 | 92.4 | 107.8 | 220.4 | 0.43 | 0.52 | 719.77 | SIMULATED_SENSOR |
| SF8 | 164.4 | 195.1 | 389.6 | 0.80 | 0.93 | 1292.08 | SIMULATED_SENSOR |
| SF9 | 308.2 | 349.2 | 697.3 | 1.48 | 1.73 | 2289.25 | SIMULATED_SENSOR |
| SF10 | 575.5 | 657.4 | 1271.8 | 2.72 | 3.21 | 4283.60 | SIMULATED_SENSOR |
| SF11 | 1151.0 | 1396.7 | 2789.4 | 5.92 | 6.91 | 9157.02 | SIMULATED_SENSOR |
| SF12 | 2138.1 | 2465.8 | 5087.2 | 10.86 | 12.83 | 16544.56 | SIMULATED_SENSOR |

## Lượng thông tin còn lại (24 lần gửi)

| phương án | trạng thái | số lần gửi | RMSE góc (°) | đại diện động, trung vị (g) | tỉ số so STABLE | đại diện động sau giải mã (g) | tỉ số sau giải mã | provenance |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| A | STABLE | 1 | 0.003 | 0.00024 | 1.00 | 0.00000 | không xác định | SIMULATED_SENSOR |
| A | WATER_ACCUMULATION | 17 | 0.023 | 0.00024 | 1.01 | 0.00000 | không xác định | SIMULATED_SENSOR |
| A | DEFORMATION | 5 | 0.091 | 0.00121 | 5.05 | 0.00245 | không xác định | SIMULATED_SENSOR |
| A | SLIDING | 1 | 0.660 | 0.01032 | 43.24 | 0.00955 | không xác định | SIMULATED_SENSOR |
| A | ALL | 24 | 0.142 | 0.00030 | 1.26 | 0.00000 | không xác định | SIMULATED_SENSOR |
| B | STABLE | 1 | 0.043 | 0.00050 | 1.00 | 0.00050 | 1.00 | SIMULATED_SENSOR |
| B | WATER_ACCUMULATION | 17 | 0.035 | 0.00060 | 1.20 | 0.00060 | 1.20 | SIMULATED_SENSOR |
| B | DEFORMATION | 5 | 0.736 | 0.00250 | 5.00 | 0.00250 | 5.00 | SIMULATED_SENSOR |
| B | SLIDING | 1 | 0.600 | 0.01880 | 37.60 | 0.01880 | 37.60 | SIMULATED_SENSOR |
| B | ALL | 24 | 0.359 | 0.00060 | 1.20 | 0.00060 | 1.20 | SIMULATED_SENSOR |
| C | STABLE | 1 | 0.005 | - | - | - | - | SIMULATED_SENSOR |
| C | WATER_ACCUMULATION | 17 | 0.022 | - | - | - | - | SIMULATED_SENSOR |
| C | DEFORMATION | 5 | 0.090 | - | - | - | - | SIMULATED_SENSOR |
| C | SLIDING | 1 | 0.656 | - | - | - | - | SIMULATED_SENSOR |
| C | ALL | 24 | 0.141 | - | - | - | - | SIMULATED_SENSOR |

| phương án | lần gửi đầu tiên sau phút 180 vượt 3 × trung vị STABLE | sau giải mã | provenance |
| --- | --- | --- | --- |
| A | trễ 10 phút | không xác định | SIMULATED_SENSOR |
| B | trễ 10 phút | trễ 10 phút | SIMULATED_SENSOR |

- STABLE và SLIDING chỉ có **một** lần gửi mỗi loại (phút 10 và phút 240), nên trung vị STABLE là trung vị của một số. Các tỉ số rất nhiễu.
- **A sau giải mã:** bước 0,01 g của payload v2 lớn hơn biên độ rung của STABLE (cỡ 0,0003 g), nên |‖a‖ − 1 g| sau giải mã bằng đúng 0 trong STABLE và trung vị WATER_ACCUMULATION; tỉ số không xác định. Trong DEFORMATION giá trị sau giải mã là **cùng một số** 0,002447 g ở cả 5 lần gửi: đó là làm tròn của góc nghiêng (0,07; 0; 1,00), không phải rung. Quy tắc dùng mẫu chưa mã hóa (D2).
- **B:** `tilt_mean_deg` là trung bình 10 phút nên trễ khi góc đang đổi (RMSE DEFORMATION 0.74° so với 0.09° của A). B vẫn mang cả payload v2 nên không mất `rotation_x`.

## Đặc trưng trên nút so với M4 (G3 và phần báo cáo)

| trạng thái | số cửa sổ | lệch góc lớn nhất (°) | dyn_rms trên nút, trung vị (g) | dyn_rms của m4_features, trung vị (g) | lệch dyn_rms lớn nhất (g) | provenance |
| --- | --- | --- | --- | --- | --- | --- |
| STABLE | 60 | 0.0029 | 0.000467 | 0.000461 | 0.000016 | SIMULATED_SENSOR |
| WATER_ACCUMULATION | 1020 | 0.0041 | 0.000528 | 0.000525 | 0.000019 | SIMULATED_SENSOR |
| DEFORMATION | 300 | 0.0038 | 0.002449 | 0.002445 | 0.000109 | SIMULATED_SENSOR |
| SLIDING | 60 | 0.0037 | 0.017431 | 0.017428 | 0.001329 | SIMULATED_SENSOR |

Góc nghiêng ước lượng từ trung bình gia tốc của cửa sổ; M4 dùng góc thật. Năm cửa sổ lệch `dyn_rms` nhiều nhất đều nằm ở phút 230,4–231,1, tức đoạn dốc đầu SLIDING của M4.

## Quy tắc khuyến nghị (mục 5 của plan, chốt trước)

| điều kiện | kết quả |
| --- | --- |
| 1. B vừa một gói (42 byte) và đạt cả hai ràng buộc ở SF ≤ 10, đọc là **mọi** SF 7–10 (D1) | **không**: SF10 là 534,5 ms, vượt 400 ms |
| 1'. đọc là **ít nhất một** SF ≤ 10 | đạt (SF7–SF9) |
| 2. tỉ số nhìn thấy của B ≥ A ở cả DEFORMATION lẫn SLIDING | **không**: DEFORMATION 5.00 so với 5.05; SLIDING 37.6 so với 43.2 |

**Khuyến nghị: giữ payload v2.** Kết quả này không đổi theo cách đọc điều kiện 1, vì điều kiện 2 cũng không đạt. Lý do ghi theo plan: (1) ở SF10, B vượt 400 ms; (2) tỉ số nhìn thấy của B không lớn hơn A.

**Nên đọc kết quả này thế nào:**
- Điều kiện 1 theo cách chặt cũng loại chính A (SF10: 452,6 ms). Nó không phân biệt B với A: cả hai cùng có SF lớn nhất là 9.
- Điều kiện 2 chênh rất ít ở DEFORMATION và phụ thuộc vào **một** mẫu STABLE của A, cùng bước làm tròn 0,0001 g của B (STABLE của B là 0,0005 g). Khi đổi cách lấy số, so sánh hậu kiểm (không thuộc quy tắc): B trước khi mã hóa cho tỉ số 5.04 (DEFORMATION) và 37.8 (SLIDING); A tính trên mọi mẫu của chuỗi 10 Hz thay vì một mẫu thì tỉ số trung vị là 4.69 và 30.1.
- Cả hai phương án đều nhìn thấy lần gửi đầu sau phút 180 (trễ 10 phút) trên mẫu chưa mã hóa. Với A, sau giải mã thì không xác định được.
- Quy tắc và kết quả giữ nguyên như đã đăng ký. Muốn so A với B công bằng hơn cần nhiều lần gửi STABLE và một quy tắc mới, ở bước riêng.

## Giới hạn

- IMU là mô phỏng chạy theo lịch thời gian; chỉ có một chuỗi 240 phút, dùng chung cho cả 6 kịch bản (m13_3 D8).
- Thời gian phát tính theo công thức, chưa đo trên phần cứng; các ràng buộc chu kỳ phát và dwell time là giả định tham chiếu.
- Code tính trên nút là bản tham chiếu Python; chưa có firmware, chưa đo năng lượng hay bộ nhớ của vi điều khiển.
