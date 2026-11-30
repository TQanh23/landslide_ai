# pwp3_2: deviation và các điểm plan không ghi

Plan: `experiments/pwp/pwp3_2/pwp3_2_plan.md`, gồm mục D (bổ sung trước khi tải dữ liệu, commit `34bb21b`). Các mục D0–D4 dưới đây được viết **trước khi tính bất kỳ RMSE hay thống kê giá trị nào** trên Mukilteo; lúc đó mới chỉ đọc tiêu đề cột, readme và OFR.

## D0. Nguồn và cách tải

ScienceBase chặn tải tự động, nên Quynh tải tay. SHA256 của từng file nằm ở `artifacts/decisions/pwp3_2_data_manifest.md`.

## D1. "Cùng hố" và cặp ứng viên

OFR 2017-1095 ghi rằng `a` và `b` là cảm biến nông và sâu trong cùng một cụm đo. Vì vậy "cùng hố" được hiểu là cùng cụm (ví dụ LS3a và LS3b).

Quy tắc ghép như pwp2_2a: mọi VWC trong cùng cụm, cách cảm biến lực hút ≤ 30 cm theo chiều sâu. Độ sâu lấy theo tiêu đề CSV. Chỉ tensiometer được dùng làm mục tiêu, vì G0 nói về "sức hút". Mọi piezometer đều cách VWC gần nhất > 30 cm theo tiêu đề CSV.

Có 5 cặp ứng viên:
- VH2: VWC 110 ↔ tensiometer 122 cm;
- VH3: VWC 100 ↔ 122 cm;
- VH4: VWC 130 ↔ 122 cm;
- LS3: VWC LS3b 115 ↔ tensiometer LS3a 134 cm;
- LS4: VWC LS4b 115 ↔ tensiometer LS4a 139 cm.

**Chỗ không khớp giữa tiêu đề CSV và OFR**, ghi lại để biết, nhưng không dùng:
- Bảng 5 của OFR ghi piezometer LS5a ở 150 cm và LS5b ở 300 cm, còn CSV ghi `pwp_LS5a_300cm` và `pwp_LS5b_175cm`.
- Hình trong OFR ghi `swp_LS2b_110cm`, còn CSV ghi 191 cm.

## D2. Đơn vị độc lập

Theo A2 (mục D.1), các hố cách nhau ≥ 10 m là đơn vị riêng. OFR không ghi khoảng cách giữa các cụm. Ước lượng từ toạ độ nhãn trong Hình 2 cho khoảng 8–13 m giữa hai cụm cạnh nhau, nhưng không đủ tin cậy: nhãn được đặt lệch khỏi điểm đo, và trục dùng để quy ra mét cũng không chắc chắn.

Theo tiền lệ D1 của pwp2_2a (tài liệu không ghi khoảng cách thì không tách đơn vị), ở đây có **2 đơn vị**: VH và LS.

Dù vậy, kết luận không phụ thuộc vào điểm này. Chỉ có tối đa 5 chuỗi ứng viên, ít hơn 6, nên theo mục D.1 kết luận là `DESCRIPTIVE_ONLY` bất kể có bao nhiêu đơn vị.

## D3. QC

Các quy tắc này được chốt trước khi xem giá trị, và giữ ở mức tối thiểu:
- VWC ngoài [0; 0,7] → NaN, theo quy tắc dải đo của PA-0.
- Tensiometer ngoài dải đo −85…+100 kPa của UMS T8 (OFR) → NaN.
- Mục tiêu cắt về [−100; 0] như mọi bước pwp3.
- Mưa NaN giữ NaN; mặt nạ A2 yêu cầu mọi đặc trưng mưa hợp lệ.

Không có QC bằng tay cho các giai đoạn tensiometer bị cavitation. OFR nói dữ liệu "chưa qua chỉnh sửa đáng kể" và có thể có giai đoạn đo sai sau cavitation. Đây là một giới hạn.

## D4. Cách tính

- **Lưới:** 15 phút đều, đi từ ô đầu tới ô cuối của file.
- **Ngày:** ngày UTC có ≥ 80 % trong 96 ô đạt điều kiện (như pwp2_2a).
- **G0:** cùng cụm và Δz ≤ 30 cm; gauge của điểm đo có dữ liệu; ≥ 120 ngày VWC và mục tiêu cùng hợp lệ; ≥ 30 ngày mục tiêu trong [−100; 0].
- **B1:** A7 (`experiments/pwp/common/models.B1`), fit trên toàn bộ 53 chuỗi D2 (mục D.7).
- **B0:** đầu ra thô bằng 0; offset k ngày là trung bình mục tiêu trong cửa sổ. Nếu cửa sổ trống, cả B0 và B1 lấy trung bình mục tiêu của D2.
- **Tập ô, ngày 0, cửa sổ quay lại, cách thay offset, phép cắt và quy tắc dưới 30 ngày ô:** như pwp3_1b D5. Code: `experiments/pwp/pwp3_1b/ar.py`.

## D5. Hai lỗi code ở lần chạy đầu (sửa trước khi có số RMSE nào)

1. **Thời gian không được làm tròn.**
   - `Series.round("15min")` không có tác dụng trên Series kiểu datetime; cần `.dt.round`. Vì vậy reindex sang lưới 15 phút ra toàn NaN.
   - Lần chạy đầu in ra 0 ngày đo đồng thời ở cả 5 cặp và kết luận `DESCRIPTIVE_ONLY`, do 0 chuỗi đạt G0. Kết quả đó vô nghĩa và chưa có RMSE nào được tính.
   - Đã sửa thành `.dt.round("15min")`. Đã kiểm: 736156,2917 ra 2015-07-11 07:00 UTC, khớp readme.
2. **Thiếu cột `reason` khi không chuỗi nào bị loại.**
   - Lần chạy thứ hai in ra bảng G0 (số ngày theo cặp), rồi dừng vì lỗi `KeyError` trước khi tính RMSE.
   - Đã sửa bằng `reindex(columns=...)`.

Không đổi giao thức, đối thủ, bộ lọc hay đơn vị nào. Số được báo cáo là của lần chạy thứ ba. Cả ba lần đều nằm trong `pwp3_2_run.log`.

## D6. Đọc kết quả: cửa sổ hiệu chuẩn lúc lắp gần như trống ở VH

Mọi chuỗi bắt đầu giữa tháng 7/2015, mùa khô. Ở VH, tensiometer ra khỏi dải đo (< −85 kPa) chỉ vài ngày sau ngày 0, nên số giờ hợp lệ trong cửa sổ W-fix rất ít:

| chuỗi | k = 2 | k = 7 | k = 14 |
|---|---|---|---|
| VH2 | 47,75 h | 95,5 h | 95,5 h |
| VH3 | 29,75 h | 29,75 h | 29,75 h |
| VH4 | 2,5 h | 2,5 h | 2,5 h |
| LS3, LS4 | 48 h | 168 h | 336 h (đủ) |

Vì vậy ở VH, B1 W-fix(7) và W-fix(14) cho cùng RMSE. Đối thủ "W-fix(14)" ở đây thực chất là hiệu chuẩn trên 2,5–95,5 giờ ở giữa mùa khô.

Một phần lợi thế của B1-R ở Mukilteo đến từ việc này: các lần quay lại rơi vào mùa ẩm, khi tensiometer trong dải đo. Đây là đặc điểm của lịch lắp đặt và mùa, không phải của phương pháp. Nó được nêu trong báo cáo, và không làm đổi kết luận.

Bên cạnh đó, LS3 có 41 % số giá trị tensiometer ngoài dải −85…+100 kPa (các chuỗi khác 13–18 %). Không có QC bằng tay cho các giai đoạn cavitation (D3).
