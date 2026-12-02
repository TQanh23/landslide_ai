# m16_6 amendment A1: chế độ HYDRUS, thông số đất có nguồn, xuất dữ liệu

Ngày 2026-12-02, viết trước khi viết bất kỳ dòng code nào của m16_6. Plan gốc `artifacts/decisions/m16_6_plan.md` (SHA256 LF `7189e950bd844ac24a183caffddc129798da5a7cf74fb8d23d5b582cbc968a8b`) không sửa. Amendment này thêm vào plan gốc và được commit trước khi viết code. Mục nào của plan gốc không được nhắc ở đây thì giữ nguyên. Prototype thử nghiệm, không tuyên bố vận hành. Không gọi trang là "digital twin".

## 0. Vì sao có A1

Ngày 2/12, Quynh dán phần đề bài trong ví dụ GVHD gửi. Đề bài yêu cầu:
- dữ liệu cảm biến được sinh ra từ trạng thái vật lý của mái dốc;
- thông số đất lấy từ nghiên cứu ở Việt Nam;
- tính FS mái dốc vô hạn theo áp lực nước lỗ rỗng;
- có cảm biến áp lực lỗ rỗng;
- có mô hình dự báo;
- xuất được dữ liệu cảm biến và trạng thái vật lý thành hai file riêng.

Plan gốc chỉ chạy simulator bể chứa m13, vốn không có áp lực lỗ rỗng và không có FS. Chuỗi HYDRUS-1D (Richards) + FS mái dốc vô hạn có lực hút (m14_2, m14_7) đã đáp ứng các yêu cầu này, và mô hình R7 nằm trong miền của chuỗi đó. A1 đưa chuỗi HYDRUS lên trang Mô phỏng mà không chạy HYDRUS trực tiếp.

Đã kiểm nguồn trước khi viết A1:
- Tran T. V., Hoang V. H., Pham H. D., Sato G., Vu H. H. (2021), J. Disaster Research 16(4): 512–520, doi 10.20965/jdr.2021.p0512. Bảng 2 (SLOPE/W): lực dính 11,1–13 kPa (chọn 11,1); góc ma sát 15,0–16,5° (chọn 15,0); độ rỗng 0,42–0,50 (chọn 0,45); dung trọng bão hòa 18,3–19,0 kN/m³ (chọn 19,0); giới hạn chảy 51–60 % (chọn 55). Bảng 1: θs 0,45; θr 0,15. Tầng phủ dày 4,0 m. Mô hình dùng TRIGRS v2.1 và SLOPE/W.
- Gian Q. A. và cộng sự (2017), Geomatics, Natural Hazards and Risk: hệ thống cảnh báo tại Nam Đàn.
- Abraham M. T. và cộng sự (2020), Sensors 20(9): 2611: quan trắc IoT tại Darjeeling.
- Bài thí nghiệm máng trượt quy mô lớn trên cát granite phong hóa, Geoenvironmental Disasters (2024), doi 10.1186/s40677-024-00280-x.

## 1. Chế độ thứ hai của trang: "HYDRUS (đã chạy sẵn)"

- **Chọn:** một lần chạy m14_7 (vị trí MCC/TT, năm, đất, cột), nút k (0–4) hoặc "không nhiễu", và bộ (c′, φ′, β).
- **Đọc từ `results/m14_7/`, không chạy HYDRUS:** đầu ra HYDRUS, mưa giờ, chuỗi nút. Chuỗi nút dựng bằng `node_series_hourly` của m14_7 với đúng seed.
- **Tính:** FS(t) bằng `fs_infinite_slope` của m14_2 (import, không chép lại); đợt FS < 1 bằng `danger_starts` của m14_3; WSR bằng `src/temporal/warning/detectors.py`.
- **Điểm R7:** lấy từ bảng theo giờ của m14_8 (`results/m14_8/score/CONFIRM/`) khi lần chạy thuộc CONFIRM. Với tập khác, tính bằng `Models7` của m14_7. Hiển thị cả τ sớm (0,0276) và τ cao (0,0377) của m14_8, ghi là "chạy song song", không đi vào mức hiển thị.
- **Hiển thị:**
  - mưa giờ;
  - θ và áp lực nước lỗ rỗng ψ (kPa) theo độ sâu, ghi "trạng thái HYDRUS, không nhiễu, xem như piezometer/tensiometer lý tưởng";
  - độ ẩm đo của nút (có nhiễu, mất gói);
  - FS(t) với dải 1,3 và 1,0, đánh dấu điểm bắt đầu đợt FS < 1;
  - alarm WSR, điểm R7, lead đến đợt gần nhất.
- **Bộ (c′, φ′, β) cho chọn:**
  - 27 ô lưới của m14_2. Ô chính c′ 5 kPa, φ′ 30°, β p50 được đặt sẵn. Lưới ghi là "dải giả định (m14_2 plan mục 4)".
  - Bộ tham chiếu "Sa Pa, Tran et al. 2021": c′ 11,1 kPa, φ′ 15°. β vẫn lấy theo các phân vị đã có. Bộ này nằm ngoài lưới mà nhãn, τ và kết quả m14_x dùng, nên trang chỉ hiện FS và đợt FS < 1 của nó, không hiện chỉ số cảnh báo nào cho bộ này. Phải ghi rõ: đất của HYDRUS vẫn là đất của lần chạy (Rosetta/Carsel–Parrish), không phải đất Sa Pa; chỉ c′, φ′ lấy từ Tran 2021.
- **Không có:** nghiêng, gia tốc, GNSS. Chuỗi HYDRUS không có mô hình biến dạng. Trang ghi một dòng: nghiêng chỉ có ở chế độ bể chứa (m13, sinh từ biến dạng D). Không thêm kênh cảm biến nào không có trạng thái vật lý sinh ra nó.

## 2. Bảng thông số và nguồn (cả hai chế độ)

Mỗi chế độ có một bảng "Thông số và nguồn". Bảng liệt kê từng thông số đang dùng, giá trị và nguồn, gồm:
- tham số van Genuchten của đất (file cấu hình HYDRUS của m14_2);
- c′, φ′ (lưới giả định, hoặc Tran 2021 cho bộ Sa Pa);
- β (phân vị độ dốc SRTM tại vị trí sự kiện, m14_2);
- chiều sâu cột; dải nhiễu (`config/simulator_v1.yaml`, Pukrongta);
- tham số bể chứa của m13 (`config/simulator_v1.yaml`).

Số nào không có nguồn kiểm được thì ghi "giả định". Mục "Tài liệu" của trang liệt kê đúng các nguồn đã kiểm ở mục 0 cùng Baum, Savage và Godt (2008, USGS OFR 2008-1159, TRIGRS), mỗi nguồn kèm một dòng nói dùng vào việc gì. Nam Đàn và Darjeeling chỉ là tham chiếu bố trí cảm biến, không dùng số nào.

## 3. Xuất dữ liệu (cả hai chế độ)

Ba file tải về, ghép theo khóa (lần chạy hoặc seed, nút, thời điểm UTC):
- `sensor.csv`: chuỗi đo có nhiễu và mất gói, cột `provenance` = `SIMULATED_SENSOR`;
- `truth.csv`: trạng thái ẩn (θ, ψ, FS, đợt FS < 1, hoặc D và t_f ở chế độ bể chứa);
- `config.json`: mọi thông số, nguồn, seed, SHA256 của file đầu vào.

Nhãn ẩn không bao giờ nằm trong `sensor.csv`.

## 4. Gate thêm

- **A1-G1 FS:** với 3 lần chạy CONFIRM và ô chính, điểm bắt đầu đợt FS < 1 mà trang tính ra phải trùng `m14_7_confirm_episodes_truth.csv` từng giờ.
- **A1-G2 R7:** điểm R7 và alarm WSR mà trang hiển thị trên 1 lần chạy CONFIRM phải trùng bảng theo giờ của m14_8 từng giá trị, NaN-aware.
- **A1-G3 tách nhãn:** kiểm thử xác nhận `sensor.csv` không có cột nào của `truth.csv` ngoài khóa.
- **A1-G4 nguồn:** mọi số trong bảng "Thông số và nguồn" đều có nguồn hoặc nhãn "giả định". Thêm kiểm thử với bộ Sa Pa: c′ = 11,1, φ′ = 15.

## 5. Thứ tự và hạn

Làm theo thứ tự: phần A của plan gốc (bể chứa), rồi A1 mục 1–4, rồi phần B nếu còn thời gian. Nếu đến 16/12 chế độ HYDRUS chưa đạt A1-G1/G2 thì giữ phần A, bỏ chế độ HYDRUS và ghi deviation. Mục 2 và 3 vẫn làm cho chế độ bể chứa. Dòng cảnh báo cho H5 trên trang Nút vẫn bắt buộc như plan gốc.
