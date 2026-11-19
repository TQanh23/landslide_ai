# pwp3_0, bổ sung A1 (19/11/2026): đổi biến thể và cổng G-sim, thêm phần dư trên B1 và hiệu chuẩn định kỳ

Đăng ký trước, commit **trước** khi chạy bất kỳ phần nào dưới đây. Plan gốc `experiments/pwp/pwp3_0/pwp3_0_plan.md` (`1aa55ce`) giữ nguyên; bổ sung này thay các mục được nêu tên, còn mọi mục khác giữ như cũ.

## A1.0 Bối cảnh và ranh giới

**Kết quả pwp3_1** (`d9ede39`): `STOPPED_AT_G_SIM`.
- A-K với k = 14, tắt nhiễu: 7,03 kPa, trong khi ngưỡng là < 5.
- Bật đủ nhiễu thì RMSE giảm còn 6,42 kPa, trái với điều kiện phải tăng.
- D11 không tìm thấy lỗi code. A-Z với vector đất **thật** đạt 4,43 kPa.
- Sai số dồn vào đất mịn khi khô: clay loam 21,3 kPa, cát 1,6–2,1 kPa.
- Bộ mô phỏng có 635/1 200 cột chạy được. Đất sét nặng gần như vắng mặt, và chỉ 25% cột có trễ thủy lực.

**Vì sao được phép sửa thiết kế ở đây.** Các kết quả trên chỉ là kết quả trên mô phỏng, mà mô phỏng là kiểm code chứ không phải bằng chứng (plan mục 2). Trong pwp3 chưa có dữ liệu thật nào được dùng ngoài bước tái lập B1. Mukilteo và BALT1 chưa tải, chưa mở (D0).

**Ranh giới, không đổi:**
- **Không** hạ ngưỡng G-sim để cứu A-K. A-K bị loại khỏi danh sách ứng viên và chỉ còn là đối chứng.
- Giữ nguyên G-dev, đối thủ B1, biên thắng m = 2 kPa, H1a/H1b/H2/H3 và quy tắc diễn giải ở mục 7 của plan.
- Mukilteo và BALT1 chỉ được mở sau khi đóng băng.
- **Đây là lần sửa thiết kế duy nhất của nhánh AI.** Nếu G-sim mới (A1.2) không đạt, nhánh AI dừng hẳn với nhãn `SIM2REAL_STOPPED_SIM`. Khi đó chỉ nhánh hiệu chuẩn định kỳ (A1.4) đi tiếp.
- Báo cáo cuối phải ghi rõ: "A1 được viết sau khi thấy G-sim không đạt trên mô phỏng; chưa thấy dữ liệu thật".

## A1.1 Ứng viên (thay bảng ứng viên ở mục 4)

| mã | mô tả | hiệu chỉnh tại chỗ |
|---|---|---|
| **A-Z** | như pwp3_0; đã huấn luyện ở pwp3_1 | tìm vector đất trên k ngày (Nelder–Mead, D7), rồi cộng offset. **Không bao giờ dùng vector đất thật** ngoài kiểm code A1.2 (a) |
| **A-R** (mới) | GRU học **phần dư** r = ψ − B1(k) trên mô phỏng. Đầu vào: 8 đầu vào của A-K cộng giá trị B1(k) tại ô đó | dự đoán = B1(k) + λ·r̂, với λ ∈ {0; 0,25; 0,5; 1}. λ = 0 cho đúng B1, nên nếu mô hình không học được gì thì kết quả quay về B1 |

**B1 trên mô phỏng (để có mục tiêu cho A-R):**
- hệ số góc A7 fit trên các cột huấn luyện mô phỏng;
- offset từ k ngày đầu của chính chuỗi;
- k được rút ngẫu nhiên trong {2, 3, 5, 7, 14} cho mỗi mẫu huấn luyện, để một mô hình dùng được cho mọi k.

Kiến trúc, đầu vào và siêu tham số giống A-K (mục 4), 5 seed. A-K, A-RK, B0, B1, NoSim và oracle giữ vai trò như cũ.

**NoSim** có cùng dạng đầu ra với biến thể được chọn:
- nếu chọn A-R: NoSim học phần dư của B1 trên dữ liệu thật phát triển, với cùng lưới λ;
- nếu chọn A-Z: NoSim giữ như pwp3_0.

## A1.2 G-sim mới (thay G-sim ở mục 3)

Trên 123 cột hold-out, k = 14, với định nghĩa "tắt nhiễu" của D9:

| check | phát biểu | đạt khi |
|---|---|---|
| (a) kiểm code | A-Z với vector đất thật, tắt nhiễu | RMSE < 5 kPa (đã thấy 4,43 ở pwp3_1; chạy lại để xác nhận) |
| (b) A-Z dùng được | A-Z với vector đất **tìm từ k = 14 ngày**, tắt nhiễu | RMSE < 5 kPa, cùng ngưỡng cũ |
| (c) A-R dùng được | A-R với λ = 1, tắt nhiễu | RMSE(A-R) < RMSE(B1 mô phỏng), trên cùng tập ô |
| (d) mô hình dùng VWC | với mỗi biến thể qua (b) hoặc (c): hoán vị VWC theo thời gian trong từng chuỗi | RMSE tăng ≥ 50% |

**Check 2 cũ được bỏ.** D11 cho thấy nó không xác định đúng với mô hình học từ dữ liệu nhiễu: kịch bản tắt nhiễu là dữ liệu lạ với mô hình, và MPS chặn giá trị ướt nên mục tiêu dễ đoán hơn. Check (d) thay nó và kiểm thứ cần kiểm: mô hình thật sự dùng VWC. Bảng tách sai số theo nguồn (`pwp3_1_sim_decomposition.csv`) chỉ báo cáo.

**Quy tắc:**
- Biến thể nào qua (b) + (d), hoặc (c) + (d), thì vào phát triển.
- Nếu (a) không đạt: có lỗi code, sửa rồi chạy lại.
- Nếu không biến thể nào qua: nhánh AI kết luận `SIM2REAL_STOPPED_SIM`, chỉ A1.4 đi tiếp.

**Báo cáo thêm ở bước này:** RMSE theo cấp hạt cho từng check, và tỉ lệ chuỗi mà vector đất tìm được chạm biên của miền mô phỏng.

## A1.3 Chọn biến thể và G-dev (thay quy tắc chọn ở mục 5)

Trên D2 (bỏ một trạm), cùng tập ô chung như pwp3_0:
1. **A-R:** chọn λ có RMSE thấp nhất ở k = 7. Nếu hai giá trị λ chênh nhau < 0,5 kPa thì chọn λ nhỏ hơn.
2. **Giữa A-Z và A-R** (với λ đã chọn): chọn biến thể có RMSE thấp hơn ở k = 7. Nếu chênh nhau < 1 kPa thì chọn A-R, vì A-R gần B1 hơn.
3. **G-dev giữ nguyên:** biến thể được chọn phải có RMSE(k = 7) < RMSE(B1, k = 7) trên D2.
   - Nếu A-R được chọn với λ = 0 thì G-dev tự động không đạt, vì A-R khi đó chính là B1.
   - Nếu G-dev không đạt: nhánh AI kết luận `SIM2REAL_NOT_SUPPORTED_DEV`.

## A1.4 Nhánh mới: hiệu chuẩn định kỳ (không cần AI)

**Lý do.** pwp2_1 và pwp2_2 cho thấy giới hạn chính là trôi theo thời gian, và hiệu chuẩn một lần lúc lắp đặt không bù được trôi. Đây là ý tưởng chưa kiểm ở pwp2. Nó cũng nối được với cờ "cần hiệu chuẩn lại" trên dashboard ĐATN, nhưng cờ đó chỉ mang ý nghĩa hiển thị, không phải ngưỡng vận hành.

**Giao thức R(k, r, T):**
- hiệu chuẩn k ngày lúc lắp;
- sau đó cứ mỗi T ngày, cắm tensiometer r ngày;
- offset được thay bằng ước lượng từ cửa sổ gần nhất (không gộp các cửa sổ), và áp dụng cho tới cửa sổ kế tiếp.
- Với A-Z, vector đất chỉ tìm một lần lúc lắp; ở các lần quay lại chỉ cập nhật offset.

**Giao thức chính** (chốt): R(7, 3, 60). Các giao thức chỉ báo cáo: R(7, 3, 30), R(7, 3, 90), R(14, 3, 60).

**Tập ô đánh giá cho mọi phương pháp** = tập ô chung của pwp3_0, trừ mọi ô nằm trong bất kỳ cửa sổ quay lại nào của **giao thức chính**. Như vậy mọi phép so sánh có cặp đều đứng trên cùng một tập ô.

**Chi phí:** báo cáo tổng số ngày cắm tensiometer mỗi năm của từng giao thức. Với R(7, 3, 60), khoảng 25 ngày ở năm đầu và 18 ngày ở mỗi năm sau.

**Giả thuyết** (cùng chỉ số, CI và m = 2 kPa như mục 7.1):

| mã | phát biểu | đạt khi |
|---|---|---|
| **H4** | B1-R(7, 3, 60) tốt hơn B1 W-fix(14), tức giao thức hiện tại của pwp2 | Δ ≤ −2 kPa và cận trên CI 97,5% < 0 |
| **H5** | AI-R(7, 3, 60) tốt hơn B1-R(7, 3, 60). Chỉ xét khi nhánh AI qua G-dev | như H4 |

**Kết luận nhánh định kỳ:**
- `RECAL_CONFIRMED` nếu H4 đạt;
- `RECAL_NOT_CONFIRMED` nếu không.

**Kết luận nhánh AI** dùng nhãn của mục 7.3, cộng thêm một điều: H1 không đạt nhưng H5 đạt thì vẫn là `SIM2REAL_PARTIAL`, ghi rõ "AI chỉ có lợi khi kèm hiệu chuẩn định kỳ".

**Cổng cho nhánh định kỳ (G-dev-R):** trên D2, RMSE của B1-R(7, 3, 60) phải nhỏ hơn RMSE của B1 W-fix(14), dù chênh bao nhiêu.
- Nhánh định kỳ đi tới kiểm định khi qua G-dev-R, dù nhánh AI có dừng hay không.
- Nếu cả G-dev lẫn G-dev-R đều không đạt: dừng, giữ Mukilteo và BALT1 chưa mở.

## A1.5 Đất mịn trong bộ mô phỏng (hoãn, tùy chọn)

Không chạy lại bộ mô phỏng trong A1. Hệ quả cần ghi trong báo cáo:
- Miền của A-Z bị cắt về đất thấm tốt.
- Mọi kết quả trên đất mịn là ngoại suy.

Ở pwp3_2 phải báo cáo:
- tỉ lệ chuỗi kiểm định mà vector đất tìm được chạm biên;
- nếu tỉ lệ đó > 50%, gắn cờ "ngoài miền mô phỏng" vào kết luận AI.

Sửa hội tụ cho đất mịn (pwp3_1c) chỉ làm nếu Quynh yêu cầu, bằng một bổ sung đăng ký trước riêng.

## A1.6 Việc phải xong trước khi đóng băng

- **Bảng Carsel & Parrish: đã xong (19/11/2026).** Cả 12 hàng đã được đối chiếu với các bảng 2–5 của bài gốc (bản PDF Quynh tải lên) và đều khớp:
  - θs lấy từ Bảng 2, θr từ Bảng 3;
  - Ks (cm/h, nhân 24) và α lấy từ Bảng 4;
  - n lấy từ Bảng 5.

  Việc "đối chiếu trước khi đóng băng" coi như đóng. Ghi kết quả này vào `pwp3_1_sim_params_source.md`.
- `pwp3_2_plan.md` chép nguyên mục 6–7 của plan, cộng A1.1–A1.5 và các giá trị đã chốt.

## A1.7 Rủi ro mới

- **A-Z có thể không tìm được vector đất** từ k ngày khi biên độ VWC nhỏ. pwp2_1 cho thấy 31/53 chuỗi D2 có biên độ < 0,05 trong 14 ngày đầu. Khi đó (b) không đạt, và A-R là đường còn lại.
- **Phần dư của A-R có thể lệch miền mạnh hơn ψ:** phần dư trên mô phỏng có thể không giống phần dư trên đất thật. λ được chọn trên D2 chính là để chặn rủi ro này.
- **Nhiễu trong lớp của bộ mô phỏng hẹp hơn độ phân tán trong bài gốc.** Trong bộ mô phỏng, sd(log10 Ks) = 0,4, còn trong bài gốc hệ số biến thiên của Ks là 52–450%. Vì vậy kết luận chỉ đứng cho đất gần trung bình cấp hạt. Không nới rộng nhiễu, vì làm vậy phải chạy lại bộ mô phỏng và làm đất sét càng khó hội tụ hơn.
- **Kết quả thực dụng nhất có thể không đến từ AI.** Nếu H4 đạt mà H1 không đạt, đóng góp của pwp3 cho ĐATN là quy trình đo, ví dụ "cắm 7 ngày lúc lắp, cứ 60 ngày quay lại 3 ngày". Đó vẫn là một kết quả, và được viết đúng như vậy.
