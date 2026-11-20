# pwp3_2: kiểm định, chạy một lần (chốt từ pwp3_1b)

Plan gốc `experiments/pwp/pwp3_0/pwp3_0_plan.md` (`1aa55ce`) và bổ sung `pwp3_0_amendment_A1.md` (`971b5c4`).
- Mục A chép nguyên mục 6–7 của plan.
- Mục B chép nguyên A1.1–A1.5.
- Mục C ghi các giá trị đã chốt ở pwp3_1b. Đó là khám phá trên D2/D3/D4; A1 được viết sau khi thấy G-sim không đạt trên mô phỏng; chưa thấy dữ liệu thật.

Đây là nguyên mẫu nghiên cứu, không có tuyên bố dự báo, cảnh báo hay triển khai.

## A. Mục 6–7 của `pwp3_0_plan.md` (chép nguyên)

## 6. Kiểm tra dữ liệu kiểm định (pwp3_2a)

Kiểm theo kiểu PA-0 (chỉ metadata và thống kê một biến), dùng cùng cổng G0 của pwp2_2a:
- VWC và sức hút cách nhau ≤ 30 cm theo chiều sâu, cùng hố;
- có mưa;
- ≥ 120 ngày đo đồng thời;
- ≥ 30 ngày mục tiêu nằm trong [−100; 0].

Đơn vị độc lập và cách bootstrap theo A2 của pwp2_2:
- các hố cách nhau ≥ 10 m là đơn vị riêng;
- bootstrap theo khối đơn vị;
- nếu < 3 đơn vị mà có ≥ 4 năm thủy văn thì bootstrap theo khối năm thủy văn;
- nếu < 6 chuỗi đạt G0 thì chỉ mô tả.

Thứ tự: Mukilteo trước, rồi BALT1. Bộ nào đạt G0 thì vào kiểm định chính. Nếu cả hai cùng đạt thì gộp, với khối = (bộ dữ liệu, đơn vị).

## 7. Giả thuyết, ngưỡng thắng và quy tắc diễn giải (pwp3_2, chạy một lần)

### 7.1 Chỉ số

- RMSE kPa trên tập ô chung; ngày 0 và ô đánh giá như pwp2_2 (A3 mục 1.3).
- CI 95%: bootstrap khối, 1 000 lần rút, seed 17, ghép cặp.
- Hiệu Δ = RMSE(AI) − RMSE(đối thủ).
- **Biên thắng m = 2 kPa.**
  - Lợi 0,31 kPa của W-split ở pwp2_2 được đánh giá là không đáng kể thực tế.
  - 2 kPa xấp xỉ 7% RMSE nền và gần một nửa khoảng cách tới oracle ở Portland (4,5 kPa).
  - Dưới mức này, độ phức tạp của mô hình học trên mô phỏng không đáng đổi lấy.

### 7.2 Giả thuyết

| mã | phát biểu | đạt khi |
|---|---|---|
| **H1a** | AI hiệu chỉnh 3 ngày tốt hơn B1 3 ngày | Δ ≤ −2 kPa và cận trên CI 97,5% < 0 |
| **H1b** | AI hiệu chỉnh 7 ngày tốt hơn B1 7 ngày | như H1a, với k = 7 |
| **H2** | phần thắng đến từ mô phỏng | Δ(AI − NoSim) ở k = 7 có cận trên CI < 0 |
| **H3** | tiết kiệm ngày đo | k_eq ≤ 5, với k_eq = k nhỏ nhất trong {2, 3, 5, 7, 14} mà RMSE(AI, k) ≤ RMSE(B1, 14) |

H1a và H1b là phép hội: phải đạt cả hai, nên không cần hiệu chỉnh đa so sánh. k = 2, 5 và 14 chỉ báo cáo.

### 7.3 Kết luận

| kết luận | điều kiện | cách viết |
|---|---|---|
| `SIM2REAL_CONFIRMED` | H1a, H1b và H2 đạt | "Mô hình học trên mô phỏng, hiệu chỉnh 3–7 ngày, tốt hơn B1 ít nhất 2 kPa trên dữ liệu chưa thấy, và lợi thế đến từ mô phỏng" |
| `SIM2REAL_PARTIAL` | H1a hoặc H1b đạt, hoặc H1 đạt mà H2 không đạt | ghi rõ đạt ở k nào. Nếu H2 không đạt: "AI có lợi nhưng không quy được cho mô phỏng" |
| `SIM2REAL_NOT_CONFIRMED` | H1a và H1b đều không đạt | "Học trên mô phỏng không thay được việc đo. Số ngày tensiometer tối thiểu để đạt sai số X kPa là k ngày (đường cong B1 và AI theo k)" |

H3 là kết quả phụ, không tạo ra hay chặn kết luận nào.

**Trường hợp thua vẫn có kết quả.** Báo cáo luôn có bảng RMSE theo k cho B0, B1, AI và NoSim, kèm oracle. Đây là câu trả lời thực dụng cho câu hỏi: "phải cắm tensiometer bao lâu, và mô hình học trên mô phỏng có rút ngắn được thời gian đó không".

### 7.4 Nếu không bộ chính nào đạt G0

Chạy trên Portland với cùng giả thuyết. Gắn kết luận hậu tố `_SEEN_SITE` và viết rõ: "bằng chứng yếu hơn, vì vị trí đã được nhìn ở pwp2_2".

### 7.5 Chỉ báo cáo

- kết quả theo loại cảm biến;
- kết quả theo độ sâu;
- hiệu chỉnh offset kèm gain (K2), dùng khi biên độ VWC trong k ngày ≥ 0,05;
- kết quả của A-K, A-RK và A-Z (cả các biến thể không được chọn);
- trên mô phỏng giữ lại: sai số tách theo từng nguồn (bật/tắt trễ thủy lực, trôi, nhiễu), để giải thích cơ chế.

## B. A1.1–A1.5 của `pwp3_0_amendment_A1.md` (chép nguyên)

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

## C. Giá trị đã chốt (pwp3_1b, commit `b424816`)

- **Nhánh AI: dừng**, kết luận `SIM2REAL_STOPPED_SIM`.
  - G-sim mới: (a) đạt 4,43 kPa; (b) không đạt 6,24 kPa; (c) đạt 5,63 < 6,84 kPa; (d) A-R không đạt, RMSE chỉ tăng 23 %.
  - Không có biến thể, không có λ, không có trọng số đóng băng. `models/pwp3/` để trống.
  - H1a, H1b, H2, H3 và H5 **không được kiểm** ở pwp3_2.
- **Nhánh đi tiếp: hiệu chuẩn định kỳ (A1.4).**
  - G-dev-R trên D2: RMSE B1-R(7, 3, 60) = 26.36 kPa, nhỏ hơn RMSE B1 W-fix(14) = 32.47 kPa.
  - Δ = -6.11 kPa, CI 95 % bootstrap theo trạm [-12.47; 0.03].
- **Giao thức chính: R(7, 3, 60).**
  - Hiệu chuẩn 7 ngày lúc lắp; sau đó cứ mỗi 60 ngày (tính từ ngày 0) cắm tensiometer 3 ngày.
  - Offset được thay bằng ước lượng từ riêng cửa sổ gần nhất, từ lúc cửa sổ đó kết thúc.
  - Chi phí: 25 ngày ở năm đầu, 18 ngày ở mỗi năm sau.
  - Các giao thức chỉ báo cáo: R(7, 3, 30), R(7, 3, 90), R(14, 3, 60).
- **Đối thủ:** B1 W-fix(14), theo A7 của pwp2.
- **Giả thuyết được kiểm:** chỉ H4. Nhãn kết luận: `RECAL_CONFIRMED` hoặc `RECAL_NOT_CONFIRMED`.
- **Tập ô đánh giá:** tập ô chung của pwp3_0, trừ mọi ô trong các cửa sổ quay lại của R(7, 3, 60).
- **Code:**
  - `experiments/pwp/pwp3_1b/ar.py`: `revisit_mask`, `periodic`, `tensiometer_days`;
  - `experiments/pwp/pwp3_1b/run_pwp3_1b.py`.
- **SHA256:**
  - `ar.py` (LF): `15f9c1540bc98c8fd6d31c092447904049dda2a1936f6484d3988723bd855e8b`
  - gate pwp3_1b: `artifacts/gates/pwp3_1b_gate_result.json` (`ad7e5217d304a02564771df4311c246d31f76f3044554e75850f643d8db72752`).
- **Thứ tự** vẫn như mục 6: Mukilteo trước, rồi BALT1. Chỉ mở sau commit này.

## D. Bổ sung trước khi tải dữ liệu (20/11/2026)

Bổ sung này được viết và commit **trước** khi tải hay mở bất kỳ file nào của Mukilteo. Các mục A–C ở trên giữ nguyên; chỗ nào thay mục 6 hoặc 7.4 thì được ghi rõ ngay tại đó. Các lựa chọn dưới đây do Quynh quyết định ngày 20/11/2026, khi có ba chỗ mâu thuẫn giữa bản nháp bổ sung và mục 6.

1. **Chuỗi hợp lệ và đơn vị bootstrap.** Giữ nguyên mục 6.
   - Một chuỗi hợp lệ khi đạt G0: VWC và lực hút cách nhau ≤ 30 cm theo chiều sâu trong cùng hố, có mưa, ≥ 120 ngày đo đồng thời, và ≥ 30 ngày mục tiêu trong [−100; 0]. Ghép cặp theo quy tắc của D3/D4 trong pwp1_1.
   - Đơn vị độc lập theo A2 của pwp2_2: các hố cách nhau ≥ 10 m là đơn vị riêng. Bootstrap theo khối đơn vị, 1 000 lần, seed 17.
   - Nếu < 3 đơn vị mà có ≥ 4 năm thủy văn: bootstrap theo khối năm thủy văn.
   - Nếu < 6 chuỗi đạt G0, **hoặc** < 3 đơn vị và < 4 năm thủy văn (không có cách bootstrap hợp lệ): không tính CI, kết luận `DESCRIPTIVE_ONLY`. Khi đó chỉ báo Δ theo từng chuỗi, và không tuyên bố H4 đạt hay không đạt.
   - Không bootstrap theo chuỗi, vì các độ sâu trong cùng một hố không độc lập.
2. **Kết luận có thể có:** `H4_CONFIRMED`, `H4_NOT_CONFIRMED`, `DESCRIPTIVE_ONLY`.
   - `H4_CONFIRMED` khi Δ = RMSE(B1-R(7, 3, 60)) − RMSE(B1 W-fix(14)) ≤ −2 kPa **và** cận trên CI 95 % < 0.
   - `H4_NOT_CONFIRMED` khi có CI hợp lệ nhưng điều kiện trên không đạt.
3. **Độ dài chuỗi.** R(7, 3, 60) cần ít nhất 90 ngày trước khi bắt đầu đánh giá. Chuỗi ngắn hơn 90 + 30 ngày (tính từ ngày 0 tới ô cuối có mục tiêu) bị loại, và lý do được ghi lại. Quy tắc loại chuỗi dưới 30 ngày ô (D5 của pwp3_1b) vẫn áp dụng.
4. **Oracle.** Báo cáo RMSE oracle, chỉ để tham khảo. Oracle tối ưu offset trước khi cắt về [−100; 0], nên không phải cận dưới thật khi mục tiêu gần 0 (D10.1 của pwp3_1b).
5. **Không có vòng hai.** Không đổi giao thức, đối thủ, bộ lọc hay đơn vị bootstrap sau khi thấy số.
6. **Không dùng bộ khác.** Nếu Mukilteo không có mục tiêu áp lực hoặc lực hút, hoặc không ghép cặp được: dừng và báo lại. Điều này **thay** thứ tự "rồi BALT1" của mục 6 và phương án Portland `_SEEN_SITE` của mục 7.4. BALT1 vẫn để dành, chưa mở. Nếu kết luận là `DESCRIPTIVE_ONLY`, cũng không chuyển sang bộ khác.
7. **Cách tính** (đúng như pwp3_1b, D5):
   - B1: hệ số góc A7 fit trên toàn bộ D2; offset hiệu chuẩn tại chỗ.
   - Tập ô là các ô sau ngày 0 + 90 trong mặt nạ A2 của pwp1_2, trừ các cửa sổ quay lại của R(7, 3, 60).
   - Cửa sổ quay lại ở ngày 0 + jT. Offset được thay từ lúc cửa sổ gần nhất kết thúc.
   - Mọi dự đoán cắt về [−100; 0].
   - Code: `experiments/pwp/pwp3_1b/ar.py`.
