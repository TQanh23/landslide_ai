# m13_3a1 deviations

Bổ sung `artifacts/decisions/m13_3_plan_amendment_A1.md`, SHA256
`ba8e195e531bedc815804dbbc409fa165d8a70f1f7d1878c9219caeb456f0ace`, commit `34695ad`, merge vào `main` ở `11ab828`.
A1 không bị sửa. Hai mục dưới đây được ghi **trước** khi viết code và trước khi tính chẩn đoán.

## A1-D1. Định nghĩa "đảo chiều" (A1.1): giữ nguyên chữ, ghi chỗ mơ hồ

- **A1 ghi:** "Đảo chiều là giờ cuối cùng mà θ đổi từ tăng sang giảm (so θ của giờ đó với giờ trước và giờ sau)."
- **Cách hiểu dùng để phân loại:**
  - giờ r là đảo chiều khi θ[r] > θ[r − 1] và θ[r + 1] < θ[r], dùng bất đẳng thức chặt và θ thật ở cùng độ sâu;
  - với ô ở giờ h, `theta_rev` = θ[r] của r lớn nhất mà r < h, nên r + 1 ≤ h và giờ "sau" đã biết tại ô;
  - không có đảo chiều nào trước ô thì `theta_rev` = NaN, và ô thuộc `OTHER`.
- **Chỗ mơ hồ:** θ lưu ở float32 và có thể đi ngang nhiều giờ, nên một đỉnh có thể là một bình nguyên: tăng, giữ nguyên, rồi
  giảm. Định nghĩa chặt ở trên không bắt được đỉnh dạng này.
  - Không đổi định nghĩa.
  - `m13_3a1_diagnosis.json` báo thêm, **chỉ để tham khảo**, số ô `DRYING_SCANNING` theo cách hiểu bình nguyên: các giờ
    liên tiếp có cùng θ gộp làm một bậc, và giờ đảo chiều là giờ cuối của bậc. Kết luận A1.1 chỉ dùng cách hiểu chặt.
- **Các trường khác của A1.1:**
  - Δθ(6 h) = θ[h] − θ[h − 6], NaN khi h < 6, và khi đó ô thuộc `OTHER`;
  - "số giờ kể từ giờ cuối cùng có mưa" = h − j, với j là giờ lớn nhất ≤ h có `rain_mm` > 0. Bằng 0 nếu ô đang mưa,
    NaN nếu trước đó chưa có mưa.

## A1-D2. Cờ theo ô: một cột cờ cho mỗi độ sâu

- **A1.2 và prompt ghi:** thêm cột `psi_sign_flag` (bool), chỉ thêm cột này.
- **Vấn đề:** bảng HYDRUS của `load` ở dạng rộng: mỗi dòng là một giờ, mỗi độ sâu là một cột. Một cột cờ theo giờ sẽ gắn
  cờ cả 6 độ sâu của giờ đó. Điều này trái với ý của A1.2: "Cờ theo ô … người dùng lọc được đúng những ô có vấn đề". Nó
  cũng không cho đếm được 259 ô ở A1-G1.
- **Đã làm:**
  - thêm 6 cột `psi_sign_flag_{d}cm` (bool, d = 20, 40, 60, 90, 120, 150), theo quy ước đặt tên theo độ sâu của các kênh
    HYDRUS khác;
  - thêm 6 dòng tương ứng vào `m13_3_channels.csv` (`kind = META`, `origin` = A1);
  - không thêm cột nào khác và không đổi giá trị nào khác.
- Tổng số giá trị True trên 6 cột là số ô có cờ ở A1-G1.

## A1-D3. SHA256 của từ điển kênh trong manifest m13_3

- `m13_3_dataset_manifest.json` ghi SHA256 của `m13_3_channels.csv` lúc m13_3 chạy.
- A1-G4 không cho sửa manifest, nên sau A1 giá trị đó là của bản trước A1.
- SHA256 của bản sau A1 ghi ở `m13_3a1_gate_result.json`.
- `m13_3_dataset.load` không kiểm SHA256 của từ điển kênh, nên hàm đọc không bị ảnh hưởng.

## Sau lần chạy (code `da89aa4`)

### A1-D4. Đính chính khoảng ψ dương ghi ở D18

- **D18 ghi:** "Các giá trị ψ dương đều nhỏ, từ 0,01 đến 0,2 kPa." Khoảng này lấy từ một mẫu 4 cột, không phải từ đủ 259
  ô.
- **Trên đủ 259 ô** (`m13_3a1_diagnosis.json`): ψ từ 0 đến 9,22 kPa.
- D18 không được sửa (A1), nên đính chính được ghi ở đây.

### A1-D5. Script m13_3 không được cập nhật

- Không đổi `build_m13_3_sim_dataset.py`: A1 không chạy lại m13_3.
- `channels()` trong script đó không có 6 dòng `psi_sign_flag_{d}cm`.
- Nếu chạy lại m13_3 mà không cập nhật script, phép kiểm từ điển kênh của G4 sẽ báo 6 cột không có dòng nào trong từ
  điển.
