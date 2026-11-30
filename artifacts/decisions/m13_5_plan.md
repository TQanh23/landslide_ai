# m13_5: IMU 10 Hz → đặc trưng tính trên nút → gói LoRa (thiết kế và kiểm thử)

Ngày 30/11/2026. Kế hoạch đăng ký trước, viết trước khi chạy. Sau khi commit thì không sửa. Mọi khác biệt ghi vào `artifacts/decisions/m13_5_deviations.md`.

Đây là **bản ghi quyết định thiết kế kèm kiểm thử**, không phải kiểm chứng khoa học.
- Mọi bản ghi là `SIMULATED_SENSOR`.
- IMU của hộp đất chạy theo lịch thời gian định sẵn (M4-A1: DEFORMATION từ phút 180, SLIDING từ phút 230), không theo vật lý. Vì vậy các con số "thấy được chuyển trạng thái" chỉ mô tả việc tín hiệu có còn lại sau khi nén hay không, không nói gì về khả năng phát hiện sạt lở.
- Phương trình và hằng số của M4 là của Hoàng Khắc Anh Nhật.
- Không có firmware (`firmware/` chỉ có README). Code tính trên nút ở đây là bản tham chiếu bằng Python, giống vai trò của `encode_payload_v2`.

## 1. Câu hỏi

Nút đo có MPU6050 lấy mẫu 10 Hz, gửi lên mỗi 10 phút qua LoRa. Nên gửi gì?
- **(C) thô:** toàn bộ mẫu;
- **(A) payload v2 như hiện nay:** một mẫu tức thời trong các trường `rotation_*` và `acceleration_*`;
- **(B) khối đặc trưng:** đặc trưng tóm tắt 10 phút, tính trên nút.

Ba phương án được so theo kích thước gói, thời gian phát và lượng thông tin còn lại.

## 2. Dữ liệu

- `m4_raw(seed=42)` của `experiments/iot/m13/m13_3_box_reimpl.py`: 240 phút, 10 Hz, đếm thô int16 của 3 trục gia tốc và 3 trục gyro.
- Code tính trên nút **chỉ được dùng đếm thô**: gia tốc theo LSB 16384 trên g, gyro theo LSB 131 trên độ/giây. Không dùng cột `tilt_deg` thật. Cột đó chỉ dùng làm đáp án khi chấm.
- Gửi lên ở các phút 10, 20, …, 240, tổng cộng 24 gói.

## 3. Ba phương án

**(C) Thô.** 6 trục × 2 byte × 10 Hz = 120 byte mỗi giây, tức 72 000 byte mỗi 10 phút. Báo số gói cần nếu mỗi gói tối đa 51, 115 hoặc 222 byte.

**(A) Payload v2.** Lấy mẫu cuối cùng trước lúc gửi:
- `acceleration_x/y/z` = đếm / 16384, đơn vị g;
- `rotation_x` = góc nghiêng tính trên nút = atan2(ax, az), đơn vị độ;
- `rotation_y`, `rotation_z` = atan2(ay, az) và NaN;
- các trường khác là NaN.

Mã hóa bằng `encode_payload_v2`, không sửa codec.

**(B) Khối đặc trưng.** Payload v2 cộng thêm 10 byte, đặt trong một hàm thử nghiệm `encode_feature_block` ở `experiments/`. Không đổi hợp đồng v2 và không đổi `src/`. Đặc trưng tính theo cửa sổ 10 s như M4-A2, nhưng trên đếm thô, với góc nghiêng ước lượng từ trung bình gia tốc của chính cửa sổ đó. Sau đó tóm tắt 60 cửa sổ của mỗi lần gửi:

| trường | kiểu | hệ số | nội dung |
|---|---|---|---|
| `tilt_mean_deg` | int16 | 100 | trung bình góc nghiêng của 60 cửa sổ |
| `tilt_delta_deg` | int16 | 100 | hiệu so với lần gửi trước (0 ở lần đầu) |
| `dyn_rms_max_g` | uint16 | 10 000 | lớn nhất của `dyn_rms` qua 60 cửa sổ |
| `gyro_rms_max_degs` | uint16 | 100 | lớn nhất của `gyro_rms` |
| `n_windows` | uint16 | 1 | số cửa sổ hợp lệ |

Giá trị thiếu dùng sentinel như payload v2.

## 4. Thời gian phát (time-on-air)

- **Công thức:** Semtech AN1200.13 cho SX127x. BW 125 kHz, CR 4/5, preamble 8 symbol, header tường minh, có CRC. LDRO bật khi thời gian một symbol ≥ 16 ms, tức SF11 và SF12.
- **Payload tính:** 32 byte (A), 42 byte (B) và 120 byte (một giây thô của C), với SF7 đến SF12. Chỉ tính phần ứng dụng, không cộng overhead của LoRaWAN. Overhead LoRaWAN khoảng 13 byte, báo riêng một cột.
- **Hai ràng buộc tham chiếu, chỉ là giả định để so:**
  - chu kỳ phát 1 %, tức tổng thời gian phát mỗi giờ không quá 36 s;
  - thời gian phát mỗi gói không quá 400 ms, như dwell time của AS923.
  - Báo cáo **không** khẳng định đây là quy định pháp lý ở Việt Nam.
- **Kết quả:** với mỗi phương án và mỗi SF, báo thời gian phát mỗi gói, có đạt hai ràng buộc không, và SF lớn nhất còn đạt.

## 5. Lượng thông tin còn lại (mô tả)

Chấm trên 24 lần gửi, so với chuỗi đầy đủ 10 Hz:

1. **Sai số góc nghiêng:** RMSE của góc nghiêng gửi lên so với `tilt_deg` thật tại lúc gửi, tách theo trạng thái.
2. **Tỉ số nhìn thấy:** chọn đại diện "động" của mỗi phương án. A dùng |‖a‖ − 1 g| của mẫu tức thời. B dùng `dyn_rms_max_g`. Báo tỉ số giữa trung vị trong DEFORMATION hoặc SLIDING và trung vị trong STABLE.
3. **Độ trễ thấy chuyển trạng thái:** lần gửi đầu tiên sau phút 180 mà đại diện động vượt 3 lần trung vị STABLE. Báo độ trễ theo phút, hoặc "không thấy". Ngưỡng 3 lần chỉ dùng để mô tả, không phải ngưỡng cảnh báo.

**Quy tắc khuyến nghị thiết kế, chốt trước:** khuyến nghị (B) cho firmware sau này nếu đạt cả hai điều kiện:
- (B) vừa một gói và đạt cả hai ràng buộc ở SF ≤ 10;
- tỉ số nhìn thấy của (B) ≥ của (A) ở cả DEFORMATION lẫn SLIDING.

Nếu không đạt, khuyến nghị giữ payload v2 và ghi lý do. (C) chỉ dùng để đối chiếu.

## 6. Gate (kiểm code)

- **G1, codec:**
  - Với (A), `decode_payload_v2(encode_payload_v2(x))` lệch so với x không quá 0,5/hệ số ở mọi trường. Codec trong `src/` không đổi.
  - Với (B), encode rồi decode khối đặc trưng cũng lệch không quá 0,5/hệ số.
  - Gói (A) đi qua `parse_lora_packet` với registry trong bộ nhớ (`SIMULATED_SENSOR`) mà không bị quarantine.
- **G2, thời gian phát:**
  - Test có ít nhất 3 giá trị tính tay theo từng bước của công thức, ghi trong docstring: SF7/32 byte, SF10/42 byte, SF12/32 byte.
  - Thời gian phát tăng đơn điệu theo SF và theo số byte.
- **G3, đặc trưng tính trên đếm thô:**
  - Trong STABLE, góc nghiêng ước lượng lệch so với `tilt_mean_deg` của `m4_features` không quá 0,1°.
  - `dyn_rms` từ đếm thô lệch so với `dyn_rms_g` của `m4_features` ở mức báo cáo, vì M4 dùng góc nghiêng thật còn trên nút phải ước lượng. Cả hai số đều được ghi.
- **G4:** chạy lại cho kết quả trùng từng ô.

**Kết luận:**
- `M13_5_PASS` nếu G1–G4 đạt; khi đó ghi kèm khuyến nghị theo mục 5.
- Nếu không: `M13_5_FINDINGS`, kèm danh sách lỗi.

## 7. Đầu ra

- **Code:**
  - `experiments/iot/m13/run_m13_5_edge_payload.py`;
  - `experiments/iot/m13/m13_5_edge.py`: đặc trưng trên nút, khối đặc trưng, thời gian phát;
  - test `tests/iot/test_m13_5_edge_payload.py`.
- **Kết quả:** `artifacts/results/m13_5/`:
  - `m13_5_airtime.csv`;
  - `m13_5_uplinks.csv`: 24 dòng × 3 phương án, có cột `provenance`;
  - `m13_5_retention.csv`;
  - `m13_5_gate_result.json`;
  - `m13_5_report.md`;
  - `m13_5_environment.json`.
- Không sửa `src/`, `config/` hay hợp đồng v2. Nếu khuyến nghị (B), việc đổi hợp đồng thành v3 là một bước riêng. Text dùng LF.

## 8. Giới hạn (chép nguyên vào báo cáo)

- IMU là mô phỏng chạy theo lịch thời gian; chỉ có một chuỗi 240 phút, dùng chung cho cả 6 kịch bản (m13_3 D8).
- Thời gian phát tính theo công thức, chưa đo trên phần cứng; các ràng buộc chu kỳ phát và dwell time là giả định tham chiếu.
- Code tính trên nút là bản tham chiếu Python; chưa có firmware, chưa đo năng lượng hay bộ nhớ của vi điều khiển.
