# pwp3_1b: deviation và các điểm diễn giải

Plan: `experiments/pwp/pwp3_0/pwp3_0_plan.md` (`1aa55ce`) và bổ sung `pwp3_0_amendment_A1.md` (`971b5c4`). Mọi số trên dữ liệu thật là khám phá trên dữ liệu phát triển. A1 được viết sau khi thấy G-sim không đạt trên mô phỏng; chưa thấy dữ liệu thật.

## D0. Bổ sung và SHA256

`git fetch origin claude/project-thread-syjzk1` rồi `git merge --ff-only FETCH_HEAD` đưa nhánh `pwp3-sim2real` tới `971b5c4`.

SHA256 của A1 khớp `e97a4b5f…fa6ffad` trên nội dung LF, tức blob trong git. Bản trên đĩa khác hash chỉ vì `core.autocrlf=true` đổi xuống dòng thành CRLF; runner kiểm SHA256 trên nội dung đã chuẩn hóa LF. Cả hai hash được ghi trong `pwp3_1b_environment.json`.

## D1. Ghi đối chiếu Carsel & Parrish

Prompt yêu cầu thêm mục "Đối chiếu 19/11/2026" vào `pwp3_1_sim_params_source.md`, nhưng cũng cấm sửa `results/pwp3_1/`. Vì vậy mục này được thêm vào bản đã commit `artifacts/decisions/pwp3_1_sim_params_source.md`: chép nguyên A1.6, không đổi số nào. Bản trong `results/pwp3_1/` giữ nguyên.

## D2. Trọng số A-K và A-Z của pwp3_1

pwp3_1 dừng trước bước đóng băng, nên không có manifest trọng số. Các file `.json` trong `results/pwp3_1/work/` cũng không lưu SHA256. Vì vậy:
- SHA256 của 10 file `AK_s*.pt` và `AZ_s*.pt` được ghi ngày 19/11/2026 vào `run_pwp3_1b.py` (`P31_WEIGHTS`); runner kiểm lại chúng trước khi chạy.
- Danh tính của trọng số được xác nhận bằng cách tái lập: A-K, tắt nhiễu, phải ra đúng RMSE của pwp3_1 trong `artifacts/gates/pwp3_1_gsim_diagnosis.csv`, sai khác < 1e-6 kPa. Kết quả nằm ở `G_sim.pwp3_1_identity` trong `pwp3_1b_gate_result.json`.

Trọng số còn trên đĩa, nên không phải huấn luyện lại.

## D3. Cài đặt A-R (A1.1), các điểm plan không ghi

- **Kênh B1(k).** Kênh này là chuỗi B1(k) trên cả cửa sổ 168 h, tính từ VWC theo giờ của bank (đã điền nhân quả); giá trị ở bước cuối chính là B1(k) tại ô. Mục tiêu r = ψ − B1(k) và điểm số dùng VWC thô của từng bin.
- **B1 trên mô phỏng.** Hệ số góc A7 (hiệu ứng cố định, không có hệ số chặn) fit trên 512 cột huấn luyện, với VWC đủ nhiễu và mục tiêu từ cảm biến; được 59,67 kPa/(m³/m³), vmean 0,2461. Offset là trung bình phần dư trong k ngày đầu của chính chuỗi. Nếu cửa sổ không có mục tiêu thì lấy trung bình cả chuỗi.
- **Rút k.** k được rút cho từng mẫu bằng một hàm băm cố định của (chuỗi, bin). Mỗi epoch rút mẫu mới nên k thay đổi, còn tập kiểm tra cố định có k cố định. Như vậy dừng sớm không bị nhiễu do k thay đổi.
- **Siêu tham số** giống A-K: GRU(32), 168 h, Adam lr 1e-3, tối đa 30 epoch, patience 3, 1M mẫu mỗi epoch, 5 seed.
- **Dự đoán** = B1(k) + λ·r̂, không cộng thêm offset. Với λ = 0, A-R đúng bằng B1(k); smoke đã kiểm điều này và cho kết quả trùng đến từng chữ số.
- **NoSim-R** (A1.1) học phần dư của B1 trên dữ liệu thật:
  - trên D2, dùng đúng B1 của fold đó: hệ số góc và vmean được khôi phục chính xác từ cột B1 trong preds của pwp1_2 (runner kiểm rằng mỗi fold chỉ có một mô hình B1);
  - trên D3/D4 chỉ báo cáo: NoSim-R học trên toàn bộ D2, với B1 fit trên D2.
  - λ của NoSim-R được chọn theo đúng quy tắc của A-R.

## D4. G-sim mới (A1.2), các điểm plan không ghi

- Ô đánh giá và hiệu chỉnh như D9 của pwp3_1: 123 cột hold-out, k = 14 ngày tính từ giờ đầu, các giờ từ ngày 90, mỗi 24 h một ô.
- **(b)** Tìm vector đất trên 14 ngày đầu (336 giờ) của mục tiêu sạch bằng Nelder–Mead, như D7 (12 điểm đầu, tối đa 100 lần tính mỗi điểm). "Chạm biên" nghĩa là ít nhất một thành phần nằm đúng trên cận của miền huấn luyện mô phỏng.
- **(c)** So trên cùng tập ô. B1 mô phỏng dùng hệ số góc của D3 trên và offset từ 14 ngày.
- **(d)** Hiểu theo nghĩa đen: hoán vị VWC theo thời gian trong từng chuỗi (seed 17), rồi chạy lại cả quy trình trên VWC đã hoán vị.
  - Với A-R, B1(k) cũng dùng VWC đã hoán vị.
  - Với A-Z, giữ vector đất đã tìm ở (b), còn offset được hiệu chỉnh lại trên VWC đã hoán vị.
  - Ghi thêm, chỉ để tham khảo: A-R khi chỉ mạng nhìn thấy VWC đã hoán vị, còn số hạng B1 dùng VWC thật.

## D5. Phát triển và nhánh định kỳ (A1.3, A1.4)

- **Tập ô.** Tập ô chung của pwp3_1 (pwp3_0), bỏ các ô trong mọi cửa sổ quay lại của R(7, 3, 60): [ngày 0 + 60j, ngày 0 + 60j + 3 ngày), j ≥ 1. Số ô bị bỏ của từng chuỗi nằm ở `pwp3_1b_dev_series.csv` (`n_dropped_revisit_R(7,3,60)`). Quy tắc loại chuỗi dưới 30 ngày ô áp dụng trên tập ô mới.
- **Cửa sổ quay lại** bắt đầu ở ngày 0 + jT. Cách đếm này khớp với chi phí trong A1.4: 25 ngày năm đầu và 18 ngày mỗi năm sau cho R(7, 3, 60).
- **Thay offset.** Từ lúc kết thúc cửa sổ j, offset được thay bằng ước lượng trên riêng cửa sổ j, và dùng cho tới khi cửa sổ kế tiếp kết thúc. Cách làm là cộng δ_j = trung bình(y − dự đoán k ngày) trên cửa sổ j vào dự đoán đã hiệu chỉnh k ngày; với phương pháp chỉ hiệu chỉnh offset, điều này tương đương việc thay offset. Cửa sổ không có mục tiêu thì giữ offset trước đó.
- **Hệ quả của việc thay offset.** Với các phương pháp chỉ hiệu chỉnh offset (B1, NoSim, A-K, A-RK), R(14, 3, 60) và R(7, 3, 60) cho cùng RMSE: offset được thay ở ngày 60–63, trước ngày 90 là lúc bắt đầu đánh giá. Đây không phải lỗi. Với A-Z và A-R thì k lúc lắp vẫn quan trọng, vì vector đất và kênh B1(k) phụ thuộc vào k.
- **AI-R** = biến thể đã chọn chạy giao thức R (A-R theo λ đã chọn). Các mô hình khác chạy R chỉ để báo cáo.
- **Chọn λ (A1.3.1).** Lấy λ có RMSE thấp nhất ở k = 7, rồi chọn λ nhỏ nhất có RMSE cách mức đó dưới 0,5 kPa. Đây là cách hiểu câu "nếu hai giá trị λ chênh nhau < 0,5 kPa thì chọn λ nhỏ hơn" khi có nhiều hơn hai giá trị.
- **H4/H5** trên D2 chỉ là khám phá; kiểm định thật nằm ở pwp3_2. Δ và CI 95% bootstrap theo đơn vị (trạm), 1 000 lần rút, seed 17.

## D6. Bộ nhớ: dừng và chạy lại lần đầu

Lần chạy đầu (15:53) đẩy commit của Windows lên 11,5 GB, chỉ còn 0,2 GB trống, và bash không fork được nữa.
- **Nguyên nhân:** các tensor tạm lớn trên GPU khi tính B1 mô phỏng ở float64 trên cả ma trận. Trên máy này, bộ nhớ GPU tính vào commit.
- **Cách sửa:** tính theo khối 256 chuỗi, rồi giải phóng cache CUDA.
- **Chạy lại:** dùng lại seed A-R 17 đã lưu; kiểm rằng hệ số góc tính lại bằng đúng giá trị đã lưu (rtol 1e-9).

Log được ghi không qua bộ đệm (`python -u`, `grep --line-buffered`).

## D7. Checkpoint chịu được tắt máy (19/11/2026, khoảng 16:45, trong lúc đang chạy)

Theo yêu cầu của Quynh, checkpoint được ghi nguyên tử (ghi ra file `.tmp` rồi đổi tên). Áp dụng cho JSON của G-sim, vector đất của (b), trọng số A-R, pickle của từng fold D2 và của D3/D4. File `.pt` chỉ được coi là xong khi file `.json` đi kèm đã có, vì `.json` được ghi sau cùng.

Khi đọc lại, checkpoint không đọc được (file cụt) bị coi như chưa có, và phần đó chạy lại. Mọi bước đều có seed cố định, nên kết quả không đổi.

Lần chạy đang diễn ra vẫn dùng code đã nạp từ lúc 16:00. Thay đổi này có hiệu lực từ lần chạy tiếp theo. Riêng phần đọc chịu lỗi thì cũng che được trường hợp lần chạy hiện tại để lại một file cụt.

## D8. Kết quả, và các điểm cần biết khi đọc bảng

- **G-sim.**
  - (a) đạt: 4,43 kPa, nên không có lỗi code.
  - (b) không đạt: 6,24 kPa; 68 % chuỗi có vector đất chạm biên miền mô phỏng.
  - (c) đạt: A-R 5,63 kPa so với B1 mô phỏng 6,84 kPa.
  - (d) A-R không đạt: hoán vị VWC chỉ làm RMSE tăng 23 %, trong khi cần ≥ 50 %.
  - Không biến thể nào qua, nên nhánh AI kết luận `SIM2REAL_STOPPED_SIM` (A1.2).
- **Hệ quả cho phần phát triển.** Theo bước 3 của prompt, A-Z, A-R và NoSim phần dư không chạy trên dữ liệu thật; G-dev không áp dụng. B0, B1, NoSim, A-K và A-RK vẫn được chấm trên tập ô mới, chỉ để báo cáo.
- **Tên mô hình trong `pwp3_1b_dev_metrics.csv`.** `<mô hình>-R` nghĩa là mô hình đó chạy giao thức định kỳ ở cột `protocol`. Vì A-R không chạy, hàng `NoSim-R` ở đây là NoSim chạy giao thức định kỳ, **không phải** NoSim học phần dư của A1.1.
- **Tập ô.** D2 có 2 940 310 ô chung (pwp3_0). Bỏ 151 217 ô trong các cửa sổ quay lại của R(7, 3, 60), còn 2 789 093 ô. Với D3 và D4 là 156 439 → 148 986 và 209 398 → 198 670.
  - Một chuỗi D2 (Toro Negro dep04, 50 cm) bị loại vì không còn ô nào. Còn lại 52 chuỗi trên 17 trạm.
- **D4 (Sitka, chỉ báo cáo)** gần như hằng số: B0 = B1 = NoSim = 0,12 kPa. Nhánh định kỳ ở đây làm RMSE tăng nhẹ (0,21 kPa), vì offset được ước lượng từ 3 ngày.
- **D3/D4: NoSim trùng B0 trong lần chạy đầu.** Đây là lỗi chuẩn hóa, đã sửa ở D10.

## D9. Đóng băng khi chỉ nhánh định kỳ qua (bước 5)

Nhánh AI không qua G-dev, nên **không lưu trọng số nào** vào `models/pwp3/` và không viết manifest mô hình.

G-dev-R đạt, nên nhánh định kỳ đi tới kiểm định (A1.4). Vì vậy `experiments/pwp/pwp3_2/pwp3_2_plan.md` được viết:
- chép nguyên mục 6–7 của plan và A1.1–A1.5;
- cộng các giá trị đã chốt: nhánh đi tiếp là nhánh định kỳ, giao thức chính R(7, 3, 60), đối thủ B1 W-fix(14), không có biến thể và λ, không có SHA256 trọng số.

H5 không áp dụng, vì nhánh AI đã dừng.

## D10. Sửa lỗi chuẩn hóa NoSim trên D3/D4 (chỉ báo cáo; sửa sau khi đã thấy kết quả)

**Nguyên nhân.** NoSim cho D3/D4 học trên toàn bộ D2. Đầu vào `sensor_mps` bằng 1 ở mọi chuỗi D2, nên sd = 0 trên tập huấn luyện. `set_norm` của pwp3_1 cộng 1e-6 rồi chia, nên trên D3/D4 (cờ = 0) giá trị chuẩn hóa là z = −1e6. GRU bão hòa, và đầu ra là hằng số −48,48 kPa trên mọi chuỗi (sd = 0, `pwp3_1b_nosim_d3_check.csv`). Sau khi hiệu chỉnh offset, một đầu ra hằng số thành đúng B0, nên RMSE của NoSim trùng B0 ở mọi k.

**Tính chất của lần sửa.** Lỗi được sửa sau khi đã thấy kết quả. Nó chỉ chạm phần chỉ báo cáo (bảng phụ D3/D4); không cổng nào dùng NoSim trên D3/D4.

**Cách sửa.**
- Wrapper riêng của pwp3_1b, `run_pwp3_1b.train_nosim_keep`. `models_sim2real.py` và `results/pwp3_1/` không bị sửa.
- Trước khi chuẩn hóa, bỏ mọi kênh đầu vào có sd < 1e-8 trên mẫu chuẩn hóa của tập huấn luyện. Mẫu này là mẫu `set_norm` dùng: 20 000 cửa sổ, seed 17.
- Cùng pool, cùng seed và cùng `fit` như `P31.train_real`. Kênh bị bỏ: `sensor_mps`.
- **Không đặt sd = 1**, vì khi đó cờ trên D3/D4 thành z = −1, một giá trị không có trong tập huấn luyện. Mạng vẫn phải ngoại suy, chỉ là nhẹ hơn. Bỏ kênh là đúng với thông tin thật sự có trong tập huấn luyện: một đầu vào hằng số không mang thông tin.

**Kiểm tra** (`experiments/pwp/pwp3_1b/fix_d10_nosim.py`, kết quả ở `results/pwp3_1b/d10/`):
- Áp quy tắc này cho 17 fold D2: không fold nào bỏ kênh nào (`pwp3_1b_d10_fold_check.csv`). Bảng 1 vì vậy không đổi.
- Chỉ NoSim được huấn luyện lại, và chỉ các khóa NoSim được chấm lại; mọi khóa khác lấy nguyên từ `d34.pkl` cũ. B0, B1 và B1-R chấm lại bằng đúng số cũ (rtol 1e-12).
- Đầu ra NoSim sau khi sửa có sd > 0 ở cả 10 chuỗi D3/D4: 17,4–26,6 kPa (`pwp3_1b_d10_nosim_sd.csv`).
- SHA256 trước và sau trùng nhau (`sha256_after.json`) cho:
  - `pwp3_1b_gate_result.json`;
  - các hàng D2 của `pwp3_1b_dev_metrics.csv` (Bảng 1 và Bảng 2);
  - `pwp3_1b_protocol_cost.csv`.

  Chỉ 20/135 hàng của metrics đổi, đều là NoSim và NoSim-R trên D3/D4.

**Phạm vi ảnh hưởng:**

| chỗ | bị ảnh hưởng |
|---|---|
| NoSim và NoSim-R (NoSim chạy giao thức định kỳ) trên D3/D4 | **có** |
| NoSim trên 17 fold D2 | không (tập huấn luyện có cả D3/D4, cờ thay đổi) |
| A-K, A-RK | không (chuẩn hóa lấy từ mô phỏng) |
| G-sim, G-dev-R, Bảng 1, Bảng 2 | không |

**Số cũ và số mới** (RMSE kPa):

| bộ | mô hình | k = 2 | k = 7 | k = 14 | oracle | R(7,3,60) | R(7,3,30) |
|---|---|---|---|---|---|---|---|
| D3 | NoSim cũ | 20,09 | 19,88 | 19,51 | 16,62 | 16,48 | 11,01 |
| D3 | **NoSim mới** | **22,12** | **24,10** | **23,64** | **16,77** | **18,53** | **16,38** |
| D4 | NoSim cũ | 0,12 | 0,12 | 0,12 | 0,12 | 0,21 | 0,23 |
| D4 | **NoSim mới** | **3,06** | **12,84** | **20,28** | **16,71** | **16,59** | **15,72** |

**Đọc kết quả.** Sau khi sửa, NoSim trên D3/D4 kém B0 và B1: D3 k = 7 là 24,10 so với 19,88 (B0) và 14,84 (B1). Mạng giờ phản ứng với VWC và mưa của một miền nó chưa thấy (cảm biến khác, khí hậu khác). Số cũ chỉ "tốt" vì đầu ra là hằng số. Ở D4, mục tiêu gần như hằng số (B0 = 0,12 kPa), nên một đầu ra thay đổi theo thời gian chỉ làm sai số tăng.

### D10.1 Kiểm D4 NoSim: RMSE ở k = 2 thấp hơn oracle (không phải lỗi)

**Câu hỏi.** Sau D10, NoSim trên D4 có RMSE 3,06 kPa ở k = 2, trong khi oracle là 16,71, và RMSE tăng theo k. Nếu oracle là offset tối ưu trên chính các ô đánh giá, thì không k nào được tốt hơn nó.

**Kiểm tra** (`experiments/pwp/pwp3_1b/diag_d4_oracle.py`, kết quả ở `pwp3_1b_d10_1_oracle_check.csv`): NoSim được huấn luyện lại như `fix_d10_nosim.py`, cùng seed, cho kết quả trùng.
- **Tập ô.** Mọi k và oracle được chấm trên cùng một tập ô của từng chuỗi (cùng hash mặt nạ): D4 SP1 có 99 337 ô, SP2 có 99 333 ô.
- **Cửa sổ.** Cửa sổ k ngày bắt đầu ở ngày 0 (SP1: 2019-09-18 00:50; SP2: 00:30). Số giờ có mục tiêu là 48, 168 và 336 (SP2 với B1: 47,7, 167,7 và 320,3, vì B1 thiếu vài giờ VWC).
- **Oracle** được định nghĩa theo từng chuỗi, như mô tả trong code `score()`: offset = trung bình(y − dự đoán thô) trên các ô đánh giá của chuỗi đó, rồi cắt về [−100; 0] như mọi dự đoán (plan mục 4).

**Số theo từng chuỗi** (NoSim, RMSE kPa):

| chuỗi | k | offset | RMSE trước cắt | RMSE sau cắt | tỉ lệ dự đoán > 0 |
|---|---|---|---|---|---|
| D4 SP1 | 2 | +52,6 | 35,48 | **4,33** | 85 % |
| D4 SP1 | 7 | +27,3 | 20,96 | 14,93 | 65 % |
| D4 SP1 | 14 | +14,8 | 22,48 | 21,67 | 49 % |
| D4 SP1 | oracle | +23,7 | **20,65** | 16,76 | 62 % |
| D4 SP2 | 2 | +76,4 | 56,51 | **0,21** | 99,7 % |
| D4 SP2 | 7 | +37,3 | 24,43 | 10,34 | 76 % |
| D4 SP2 | 14 | +19,6 | 20,72 | 18,79 | 58 % |
| D4 SP2 | oracle | +23,7 | **20,31** | 16,66 | 63 % |

Mục tiêu D4 trên các ô đánh giá có trung bình −0,03 và −0,02 kPa, sd 0,02 và 0,17 kPa; ở SP2, 98 % ô bằng đúng 0. Đầu ra thô của NoSim có sd khoảng 20 kPa.

**Giải thích.** Trước khi cắt, oracle ≤ mọi k ở cả hai chuỗi, đúng như định nghĩa. Thứ tự đảo lại chỉ vì phép cắt:
- Ở k = 2, offset lớn (+53 và +76 kPa) đẩy gần hết dự đoán lên trên 0.
- Phép cắt kéo chúng về đúng 0, tức đúng giá trị mục tiêu.
- Oracle chọn offset tối ưu cho sai số **trước khi cắt**. Offset đó đặt khoảng 40 % dự đoán dưới 0, và những dự đoán này không được cắt cứu.

RMSE gộp 3,06 = √((4,33² · 99 337 + 0,21² · 99 333) / 198 670). Như vậy RMSE thấp của NoSim trên D4 ở k nhỏ là hiệu ứng của phép cắt với mục tiêu luôn bằng 0, không phải kỹ năng của mô hình.

**Phép thử cùng loại** cho D3 NoSim (8 chuỗi), D3 B1 (8 chuỗi) và D4 B1 (2 chuỗi): oracle ≤ mọi k cả trước lẫn sau khi cắt, trên mọi chuỗi. Riêng D4 B1, oracle là 0,017 và 0,172 kPa, so với 0,020–0,027 và 0,173 kPa ở các k.

**Kết luận.** Không có lỗi code, không chấm lại gì, và không file kết quả nào đổi. Hàng D4 NoSim được giữ trong bảng phụ, kèm chú thích về phép cắt.

