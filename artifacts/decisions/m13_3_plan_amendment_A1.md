# m13_3 bổ sung A1: gắn cờ ô ψ dương ở cột HYDRUS có trễ thủy lực, và ghi giới hạn từ bảng chồng lấn

Ngày: 2026-11-26. Bổ sung này viết **sau khi** thấy kết quả m13_3:
- G4 FAIL, vì 259 trên 98 857 857 ô có ψ ≥ 0 khi θ < θ_s − 0,01. Các ô này nằm ở 26 cột, cột nào cũng có trễ thủy lực (D18).
- G5 FAIL, vì test có lỗi; lỗi đã sửa ở D17.

A1 được commit trước khi viết code. Sau khi commit thì không sửa. Mọi thay đổi khác đi so với A1 ghi vào `artifacts/decisions/m13_3a1_deviations.md`. Base là `main` tại `d2441d0`. Đây là prototype thử nghiệm, không có tuyên bố vận hành.

**Kết quả của m13_3 giữ nguyên.** `artifacts/gates/m13_3_gate_result.json` giữ G4 và G5 là FAIL. A1 không chạy lại m13_3 và không đổi quy tắc G4. A1 chỉ thêm một cột cờ, một chẩn đoán chỉ để báo cáo, và các giới hạn mới.

Không sửa:
- plan m13_3, D1–D18, kết quả m13_3;
- `results/pwp3_1/`;
- `src/`, `config/`.

## A1.1 Chẩn đoán (chỉ báo cáo, không phải gate)

Giả thuyết: HYDRUS dùng mô hình trễ Kool–Parker (iHyst = 1). Trong mô hình này, một đường làm khô quét đi qua điểm đảo chiều, và θ_s của nó được co lại thành θ_s* < θ_s. Trên đường đó, khi h ≥ 0 thì θ = θ_s*, chứ không phải θ_s. Ví dụ ở D18 khớp với cách này hơn là với một sai số số học nhỏ: θ = 0,298 trong khi θ_s = 0,46.

Với từng ô trong 259 ô, ghi:
- cột, cấp hạt, độ sâu, giờ, θ, ψ, θ_s;
- Δθ trong 6 h trước ô đó;
- θ tại lần đảo chiều gần nhất trước ô ở cùng độ sâu, `theta_rev`. Đảo chiều là giờ cuối cùng mà θ đổi từ tăng sang giảm (so θ của giờ đó với giờ trước và giờ sau);
- số giờ kể từ giờ cuối cùng có mưa.

Phân loại mỗi ô:
- `DRYING_SCANNING`: Δθ(6 h) ≤ 0 **và** |θ − `theta_rev`| ≤ 0,02;
- `OTHER`: mọi trường hợp còn lại.

Báo số ô và số cột theo từng loại. Với các cột hold-out có bản chạy đôi không trễ (`psi_nohyst_kPa`), báo thêm ψ của bản chạy đôi ở cùng ô.

Kết luận chỉ để mô tả:
- `CONSISTENT_WITH_KOOL_PARKER` nếu ít nhất 90 % số ô thuộc `DRYING_SCANNING`;
- `UNEXPLAINED` nếu không.

Ngưỡng 90 % chỉ dùng để chọn câu viết.

## A1.2 Cờ

- `load("HYDRUS_PWP3")` thêm cột `psi_sign_flag` (bool). Cột này True khi ψ ≥ 0 và θ < θ_s − 0,01, với θ_s là θ_s của lớp chứa độ sâu đó (đúng quy tắc G4).
- Không đổi giá trị nào khác.
- Thêm một dòng cho cột này vào `m13_3_channels.csv`, với `kind = META` và `origin` = A1.
- Ghi danh sách ô vào `results/m13_3a1/m13_3a1_psi_flags.csv`, gồm các cột của A1.1 và lớp phân loại.
- Không gắn cờ cả cột. Cờ theo ô giữ được phần còn lại của 26 cột, và người dùng lọc được đúng những ô có vấn đề.

## A1.3 Giới hạn thêm vào datasheet

Thêm mục mới "Bổ sung A1" vào cuối datasheet. Không sửa đoạn giới hạn đã chép nguyên của m13_3. Nội dung:
1. **ψ dương ở cột có trễ:** 259 ô có ψ ≥ 0 khi θ < θ_s − 0,01, đã gắn `psi_sign_flag`. Ghi kết luận của A1.1. Khi dùng cặp θ–ψ của HYDRUS làm sự thật, lọc bỏ các ô có cờ, hoặc ghi rõ là đã giữ chúng.
2. **Hộp đất không giao hai nguồn còn lại:**
   - Khoảng 5–95 % của hộp đất không giao NODE hay HYDRUS ở cường độ mưa, độ dài sự kiện mưa và áp lực nước.
   - Vì vậy, với hộp đất, chỉ dùng U1 (kiểm thử hệ thống ở thang phút).
   - U2 trong hộp đất không có nghĩa: chỉ có 6 kịch bản tất định, PWP là hàm của θ, và nhãn là quy tắc trên các kênh.
   - U3 có hộp đất ở một đầu là ngoại suy hoàn toàn ra ngoài miền huấn luyện. Không báo nó như "khoảng cách giữa hai mô phỏng".
3. **NODE và HYDRUS:** hai nguồn chồng nhau ở mưa, nhưng không có chung một kênh đo nào. Độ ẩm của NODE là % thô, còn HYDRUS dùng m³/m³ và ψ. U3 giữa hai nguồn chỉ có nghĩa cho bài toán mà đầu vào chung là mưa.
4. **IMU hộp đất:** cả 6 kịch bản dùng chung một chuỗi IMU 240 phút (D8), nên IMU không mang thông tin về kịch bản.
5. **Một site:** mọi nút `NODE_M13` cùng ở `YenBai_001`, site `CALIBRATED` duy nhất (D1).

## A1.4 Gate

- **A1-G1:** đúng 259 ô có cờ, ở đúng 26 cột của D18.
- **A1-G2:** trừ `psi_sign_flag`, kết quả của `load("HYDRUS_PWP3")` khớp từng ô với kết quả trước A1 trên 12 cột, gồm 6 cột có cờ và 6 cột không có cờ chọn bằng `rng(17)`. So khớp phải xử lý được NaN.
- **A1-G3:** `pytest tests/` PASS, kèm test mới cho cột cờ. `git diff main -- src/ config/` rỗng.
- **A1-G4:** `artifacts/gates/m13_3_gate_result.json` và mọi file kết quả của m13_3, trừ datasheet và từ điển kênh, giữ đúng SHA256 như ở `d2441d0`.

## A1.5 Đầu ra

**Trong `results/m13_3a1/`:**
- `m13_3a1_psi_flags.csv`, `m13_3a1_diagnosis.json`;
- `m13_3a1_gate_result.json`, `m13_3a1_environment.json`;
- `m13_3a1_report.md`, tiếng Việt, tối đa nửa trang.
  - Câu đầu: kết quả A1-G1 đến A1-G4 và kết luận của A1.1.
  - Câu thứ hai, chép nguyên: "G4 và G5 của m13_3 vẫn là FAIL; A1 gắn cờ, không sửa kết quả."

**Mirror:** chép sang `artifacts/results/m13_3a1/` và `artifacts/gates/`. Datasheet và từ điển kênh đã cập nhật thì mirror vào `artifacts/results/m13_3/`.
