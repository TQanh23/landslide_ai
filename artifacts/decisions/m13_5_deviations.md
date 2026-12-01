# m13_5 deviations

Plan `artifacts/decisions/m13_5_plan.md`, SHA256 `cf6694824ac32923b2219118471f343794cbc2d29e96ed9b542794be70e2b9e5`.
Plan không bị sửa. D1–D6 được ghi **trước** khi chạy `run_m13_5_edge_payload.py`.

## D1. Điều kiện 1 của quy tắc khuyến nghị có hai cách đọc

- **Plan ghi:** "(B) vừa một gói và đạt cả hai ràng buộc ở SF ≤ 10".
- **Hai cách đọc:** (a) đạt ở **mọi** SF từ 7 tới 10; (b) đạt ở **ít nhất một** SF ≤ 10.
- **Chọn (a) làm quy tắc chính.** Thời gian phát tăng theo SF, nên với cách (b) điều kiện luôn rút về SF7 và con số 10
  không còn ý nghĩa. Khi một câu có hai cách đọc, lấy cách chặt hơn.
- **Biết trước khi chạy:** bài tính tay của test G2 (SF10, 42 byte) cho 534,528 ms, vượt 400 ms. Vì vậy với cách (a) điều
  kiện 1 không đạt, và kết quả này đã biết lúc viết quy tắc. Payload v2 (32 byte) ở SF10 cũng vượt (452,608 ms).
- Báo cáo ghi **cả hai** cách đọc và kết luận khuyến nghị theo từng cách.

## D2. Đại diện "động" của A: mẫu tức thời, trước khi mã hóa

- **Plan ghi:** "A dùng |‖a‖ − 1 g| của mẫu tức thời".
- `acceleration_*` mã hóa bước 0,01 g. Biên độ STABLE của M4 cỡ 0,0003 g, nên sau mã hóa mẫu STABLE là đúng (0; 0; 1,00) và
  |‖a‖ − 1 g| = 0. Tỉ số khi đó có mẫu số 0 và không xác định.
- **Quy tắc dùng mẫu tức thời từ đếm thô, chưa mã hóa** (đúng chữ của plan; A không chịu thêm mất mát của bước mã hóa). B
  dùng giá trị `dyn_rms_max_g` **sau** khi giải mã, tức là bất lợi hơn cho B.
- Báo cáo ghi thêm bản A sau giải mã, chỉ để tham khảo; tỉ số có mẫu số 0 ghi "không xác định".

## D3. Thời điểm và trạng thái của một lần gửi

- Lần gửi ở phút T dùng 6000 mẫu cuối cùng trước T, tức chỉ số [6000(T/10 − 1), 6000·T/10). "Mẫu cuối trước lúc gửi" = mẫu
  cuối của đoạn đó.
- Trạng thái và `tilt_deg` thật của lần gửi lấy ở mẫu này. Vì các mốc 10, 180, 230 phút là bội của 10, lần gửi ở đúng phút
  180 còn là WATER_ACCUMULATION. STABLE chỉ có **một** lần gửi (phút 10), SLIDING cũng chỉ có một (phút 240); trung vị
  STABLE là trung vị của một số. Các tỉ số vì thế rất nhiễu.

## D4. Góc nghiêng trong RMSE và dòng (C)

- A chấm `rotation_x` sau giải mã. B chấm `tilt_mean_deg` sau giải mã. B vẫn chứa cả payload v2, nên bên nhận cũng có
  `rotation_x`; sai số đó là của A và không báo lại.
- Phương án C (thô) chỉ để đối chiếu. `m13_5_uplinks.csv` ghi số mẫu, số byte và số gói. Góc C là atan2 của mẫu cuối chưa
  mã hóa. C không có đại diện động trong quy tắc.

## D5. Phương án C trong bảng thời gian phát

- C tính theo gói 120 byte mỗi giây (mục 4 của plan), tức 3600 gói mỗi giờ cho ràng buộc 1 %. A và B là 6 gói mỗi giờ.
  Gói 120 byte lớn hơn giới hạn 51 và 115 byte; số gói cần khi chia nhỏ 72 000 byte báo ở `m13_5_gate_result.json`.
- Ràng buộc 1 % chấm trên tổng thời gian phát phần ứng dụng (không cộng overhead LoRaWAN). Bảng có cột riêng cho + 13 byte.

## D6. Khối đặc trưng B

- `n_windows` là số cửa sổ có dữ liệu hợp lệ (60). `tilt_delta_deg` tính trên `tilt_mean_deg` chưa mã hóa. Sentinel như
  payload v2 (0x7FFF cho int16, 0xFFFF cho uint16); ngoài dải thì ném `PayloadError("VALUE_OUT_OF_RANGE")`.
- "Sai lệch ≤ 0,5/hệ số" chấm với dung sai float 1e-9. `dyn_rms` của cửa sổ tính so với (sin φ̂, 0, cos φ̂) như M4-A2, với φ̂
  từ trung bình gia tốc của chính cửa sổ.

## D7. Sau khi chạy: báo cáo và hai chỗ lệch nhỏ

- `m13_5_uplinks.csv` ghi số byte của C nhưng không ghi số gói (D4 nói có). Số gói của C (1412 / 627 / 325) nằm trong
  `m13_5_gate_result.json` và báo cáo.
- `m13_5_report.md` dựng từ các CSV và gate JSON bằng script dùng một lần, không nằm trong repo. Hai số hậu kiểm ở mục "Nên
  đọc kết quả này thế nào" (B trước mã hóa; A tính trên mọi mẫu) được tính khi viết báo cáo, sau khi thấy kết quả, và
  **không** dùng trong quy tắc. Quy tắc khuyến nghị và kết quả không đổi.

## D8. Script dựng báo cáo đã commit

- **Script:** `experiments/iot/m13/build_m13_5_report.py`, SHA256 (LF) `e924657171a179f00c149d571c0a92f598536520cdb47195206f85473478c7d2`.
- **Nguồn:** tìm được script cũ trong thư mục tạm của phiên chạy, chép nguyên. Sửa:
  - thêm `import argparse` và tham số `--out`, mặc định là đường dẫn báo cáo hiện tại;
  - lệnh ghi báo cáo dùng `--out`. Đường dẫn vào vốn đã tính từ gốc repo nên không đổi.
  - thêm hai dòng `print` cuối script, in hai số hậu kiểm kèm nhãn "hậu kiểm, không dùng trong quy tắc". Dòng này chỉ ra
    màn hình, không vào báo cáo.
- **So byte:** bản dựng lại trùng từng byte với `artifacts/results/m13_5/m13_5_report.md` (SHA256 `a3c1daa900ab50743cf134363eed4a28762eb416f1d08e61e8bfb4d02658c715`).
  `tests/iot/test_m13_4_5_report_build.py` so lại mỗi lần chạy test.
- **Hai số hậu kiểm tính lại** (hậu kiểm, không dùng trong quy tắc): B trước khi mã hóa 5,04 (DEFORMATION) và 37,8
  (SLIDING); A tính trên mọi mẫu 4,69 (DEFORMATION) và 30,1 (SLIDING). Trùng với báo cáo.
- **Giới hạn của script:** bảng và phần lớn số lấy từ file kết quả, nhưng một phần lời văn có số viết cứng trong script. Test
  trùng byte không phát hiện được số viết cứng lệch với CSV. Khi stdout bị chuyển hướng trên Windows, cần `PYTHONUTF8=1`.
- Không đổi kết quả, nhãn phân loại hay báo cáo.
