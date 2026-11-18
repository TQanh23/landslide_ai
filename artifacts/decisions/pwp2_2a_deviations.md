# pwp2_2a: deviations

Kiểm tra bộ USGS Portland West Hills (doi 10.5066/F7KK98XK). `THIRD_PARTY_SENSOR`. Kế hoạch: `pwp2_2_plan.md` (mục 7 của
pwp2_0, A1 và A2; commit `66211de`). Chỉ metadata và thống kê một biến.

## D1. "Cùng hố" khi tài liệu không ghi hố (chốt trước khi chạy)

Readme và metadata `.xml` chỉ ghi loại cảm biến và độ sâu. Riêng piezometer có số hố (b1, b3, b4, b5). Không có câu nào
về hố, cụm cảm biến hay khoảng cách cho VWC, tensiometer và MPS. Báo cáo dẫn chiếu (DS 1050, doi 10.3133/ds1050) không có
trong bộ tải về và chưa được đọc.

- **Áp dụng:** theo A2, khi tài liệu không nói gì thì cả sườn là 1 đơn vị. Điều kiện "cùng hố" của G0 được hiểu là cùng
  đơn vị đó, nên chỉ còn xét độ chênh độ sâu ≤ 30 cm. Mọi cặp mang cờ `same_pit_documented = False`.
- **Nếu hiểu chặt** (cần tài liệu ghi rõ cùng hố) thì không cặp nào đạt điều kiện 1, và G0 = FAIL.
- **Đề xuất:** Quỳnh quyết định có đọc phần mô tả lắp đặt (chỉ phần chữ) của DS 1050 hay không. Phần đó có thể đổi số đơn
  vị độc lập và kết luận "cùng hố".

## Định nghĩa dùng trong kiểm tra (chốt trước khi chạy)

1. **Cặp ứng viên:** mọi tổ hợp VWC × sức hút (tensiometer t1–t7 và MPS mps1–6) có độ sâu chênh ≤ 30 cm, như cách ghép
   D3 ở PA-0 (mục 12 của `pwp1_0_plan.md`). Số cặp dùng chung cảm biến được ghi lại để phục vụ quy tắc loại rò rỉ của A2.
2. **Ngày hợp lệ:** ngày UTC có ≥ 80% trong 96 ô 15 phút thỏa điều kiện (quy tắc PA-0). "Cùng có mặt" = VWC và sức hút
   đều không NaN, không xét giá trị.
3. **Ngày trong dải:** ngày có ≥ 80% số ô có sức hút hợp lệ trong [−100; 0] kPa. Cả hai loại cảm biến đã ở kPa, dấu âm là
   sức hút, nên không cần đổi đơn vị.
4. **Mưa tại chỗ:** có hai rain gauge `rg_1`, `rg_2` trong cùng file, nên điều kiện thỏa với mọi cặp. Độ phủ mưa trong các
   ngày cùng có mặt chỉ ghi để tham khảo.
5. **Năm thủy văn (A2):** ô đánh giá = cả VWC lẫn sức hút hợp lệ, sau ngày 0 + 90 ngày (ngày 0 = ô đầu tiên có cả hai), và
   ≥ 90% số ô mưa 72 h trước đó hợp lệ. Riêng bước kiểm tra này coi mưa hợp lệ khi một trong hai gauge hợp lệ.
   **pwp2_2 phải chốt gauge nào được dùng.**
6. **Thời gian:** datenum MATLAB → UTC như `datenum_to_utc` của PA-0, kiểm bằng ví dụ trong readme (732989.40625 =
   2006-11-08 09:45 UTC). Mốc thời gian được làm tròn về lưới 15 phút; số dòng trùng và các bước khác 15 phút được ghi lại.
7. **Chất lượng một biến:**
   - kẹt = chuỗi giá trị bằng nhau kéo dài ≥ 24 h (`flatline_mask` của PA-0);
   - nhảy bậc = |Δ| giữa hai ô liên tiếp > 0,15 m³/m³ (VWC, quy tắc spike của PA-0) hoặc > 20 kPa (cột kPa, định nghĩa
     riêng cho kiểm tra này);
   - ngoài dải = ngoài rdommin..rdommax của metadata;
   - file không có cột cờ QC.
8. **Tên file:** dùng `20061106_20170123.csv`. Metadata `.xml` ghi tên cũ `20061106_20151014.csv`, và ghi khoảng thời gian
   bắt đầu là "November 06, 2007". Cả hai được ghi vào data card. File sơ bộ `20060110_20070125.csv` chỉ được liệt kê.

## D2. Lỗi đọc file ở lần chạy đầu (sửa, chạy lại)

Lần chạy đầu ở commit `08ebe55` dừng khi đọc header vì `UnicodeDecodeError`: header dùng byte latin-1 0xb3 ("³"). Lỗi
xảy ra trước khi có đầu ra nào, nên không số nào bị ảnh hưởng. Commit `032b23c` đọc CSV bằng latin-1 và chạy lại toàn bộ.

## Ghi nhận sau khi chạy (không đổi định nghĩa)

- **G0 = `PASS_TEMPORAL`:** 47/47 cặp ứng viên đạt, 1 đơn vị (D1), 7 năm thủy văn (WY2011–2017) đạt điều kiện A2.
  WY2007–2010 không đạt, chủ yếu vì VWC chỉ có từ 12/2007 và MPS từ 12/2009, cộng thêm khoảng trống 236,9 ngày từ
  2010-03-22.
- **47 cặp chỉ có 11 cảm biến sức hút.** Mỗi MPS ghép với 3–7 VWC. Theo quy tắc rò rỉ của A2, khi bỏ một chuỗi thì phải
  loại khỏi tập huấn luyện mọi chuỗi có chung cảm biến VWC hoặc sức hút, nên tập huấn luyện của mỗi fold sẽ nhỏ hơn nhiều so
  với 46 chuỗi.
- **pwp2_2 cần chốt trước khi chạy:**
  - gauge mưa: rg_1 dừng 2014-01-29, rg_2 có tới 2017;
  - QC cho VWC kẹt (vwc8 khoảng 750 ngày ở trạng thái kẹt ≥ 24 h) và các giá trị VWC 0,001 hoặc 0,600;
  - đáy MPS thực tế là khoảng −9,2 đến −10 kPa, không phải đúng −9.
- t4 (207 cm) và t7 (213 cm) không có VWC trong phạm vi 30 cm, nên không có cặp.
