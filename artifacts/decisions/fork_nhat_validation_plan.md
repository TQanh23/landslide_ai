# Plan: chuyển phần kiểm chứng trên dữ liệu đo sang bản fork repo simulation của Anh Nhật

Ngày: 2026-11-30. Plan được viết trước khi sửa bản fork. Plan này được chép nguyên vào bản fork thành `validation/PLAN.md`, và đó là commit đầu tiên trên nhánh, trước khi đưa code sang. Sau khi commit thì không sửa plan. Mọi thay đổi khác đi so với plan ghi vào `validation/DEVIATIONS.md`.

Repo đích: `HoangKhacAnhNhat/simulation`, base `main` tại `a11fa63` (đã kiểm lại ngày 30/11, upstream chưa đổi). Anh Nhật đã đồng ý cho dùng repo (Quynh báo ngày 26/11).

## 1. Đưa gì sang, và vì sao

Chỉ đưa những gì kiểm các module của Anh Nhật trên số đo thật:

| Thư mục trong fork | Nội dung | Kết quả đã chốt |
|---|---|---|
| `validation/guangdong/m6_physics_pwp/` | M6: mô hình PWP có cấu trúc vật lý (bể nước treo, 3 tham số). Chuyển giao mù granite ↔ sandstone, so với B0 giữ nguyên, B1 hồi quy tuyến tính kiểu Anh Nhật, B2 GBR. | **PARTIAL**: M6 thắng ở chiều A (0,536 so với 0,541 của B1, trong mức nhiễu), thua ở chiều B (0,621 so với 0,353 của B0). |
| `validation/guangdong/m5e_rules_on_measured/` | M5-E: cho bộ quy tắc M5-B, giữ nguyên hằng số, chạy trên VWC và PWP đo được, rồi so với các lần phá hủy quan sát qua camera. | **PARTIAL**: bắt được 3/8 sự kiện, và chỉ có một lần báo sớm thật, 6 phút trước lần phá hủy ở phút 64. |

Mỗi thư mục chứa đủ 6 hoặc 5 file gốc, giữ nguyên từng byte, kiểm bằng SHA256 trong `SHA256SUMS`:
- plan đã đăng ký trước, với SHA256 `d05f83fc…` cho M6 và `fd432272…` cho M5-E;
- script;
- report;
- file gate;
- các bảng CSV.

**Không đưa sang:**
- Code của landslide_ai, gồm nút ảo, HYDRUS, pwp1–pwp3 và bộ dữ liệu LEWS-Sim (m13_3). Các phần này không thuộc dự án hộp đất.
- Bản cài đặt lại M1–M5 của m13_3. Nó chỉ lặp lại code của Anh Nhật; điều có ích là kết quả kiểm tương đương, và kết quả đó được ghi trong README (mục 2).
- Dữ liệu Zenodo, khoảng 600 MB. README chỉ ghi DOI và cách tải về.
- Mọi sửa đổi vào các module có sẵn của Anh Nhật.

## 2. File mới viết thêm

- **`validation/README.md`** (tiếng Việt, có tóm tắt tiếng Anh):
  - mục đích;
  - dữ liệu: DOI 10.5281/zenodo.19470865, CC BY 4.0, ghi công nhóm tác giả, `THIRD_PARTY_SENSOR`;
  - cách tải dữ liệu và cách chạy;
  - phiên bản thư viện;
  - bảng kết quả, chép nguyên verdict từ hai file gate;
  - giới hạn: chép nguyên mục "Not claimed" của hai plan, và thêm câu "Hai thí nghiệm máng trong phòng thí nghiệm; không phải kiểm chứng ngoài thực địa.";
  - ghi chú cho tác giả về những gì m13_3 đã thấy khi cài đặt lại M1–M5:
    - chạy lại code gốc với seed 42 cho kết quả lệch tối đa 2e-14;
    - nhãn M5 trùng 900/900;
    - cả 6 kịch bản dùng chung một chuỗi IMU 240 phút (D8 của m13_3);
  - ghi công: các module M1–M5 là của Hoàng Khắc Anh Nhật; phần `validation/` do Quynh viết.
- **`validation/requirements.txt`**: numpy, pandas, scipy, scikit-learn, ghi đúng phiên bản dùng khi chạy lại.
- **`validation/RERUN.md`**: kết quả chạy lại ở mục 3.

## 3. Kiểm khi chạy lại (gate)

- **F1:** SHA256 của mọi file trong bundle khớp `SHA256SUMS`. Hai plan khớp `d05f83fc…` và `fd432272…`.
- **F2:** chạy lại hai script trên dữ liệu Zenodo, đầu ra ghi vào thư mục tạm, rồi so với file gate đã lưu.
  - M6: RMSE của M6, B0 và B1 lệch ≤ 1e-6. B2 (GBR) có thể lệch theo phiên bản sklearn; ghi số lệch. Verdict phải giữ PARTIAL.
  - M5-E: thời điểm sự kiện, số sự kiện bắt được và verdict trùng hoàn toàn.
  - Nếu verdict đổi: dừng, không mở PR, báo Quynh.
- **F3:** `git diff upstream/main --stat` chỉ có file trong `validation/`.
- **F4:** README có đủ hai verdict PARTIAL, câu giới hạn và câu ghi công, chép nguyên. Không có câu nào nói mô hình đã được kiểm chứng, dự báo được sạt lở hay dùng được ngoài thực địa.

## 4. PR

- Nhánh trong fork là `validation-guangdong`, PR vào `HoangKhacAnhNhat/simulation:main`.
- Tiêu đề: `validation: kiểm M3/M5 trên dữ liệu máng Quảng Đông (M6, M5-E, kết quả PARTIAL)`.
- Mô tả PR: tóm tắt bảng ở mục 1, kết quả F1–F4, và ghi rằng PR không sửa file nào của tác giả.
- Không merge thay Anh Nhật.
