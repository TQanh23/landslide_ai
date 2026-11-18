# pwp3_0: AI học từ mô phỏng, hiệu chỉnh bằng vài ngày tensiometer, kiểm trên dữ liệu ngoài

Bản 18/11/2026, kế hoạch đăng ký trước. Chưa chạy gì. Kế thừa nhánh A (pwp1_0 → pwp1_3) và pwp2 (pwp2_0 → pwp2_2).

Nhãn nguồn:
- HYDRUS và mô phỏng hộp đất là `SIMULATED_SENSOR`;
- D2/D3/D4, Portland, Mukilteo, BALT1 và Quảng Đông là `THIRD_PARTY_SENSOR`.

Không trộn hai loại mà không gắn nhãn. Đây là nguyên mẫu nghiên cứu, không phải hệ thống vận hành. "Áp dụng ngoài" ở đây nghĩa là chạy trên dữ liệu chưa dùng để thiết kế, không phải triển khai cảnh báo.

## 1. Câu hỏi và vì sao đặt là kiểm định

**Câu hỏi.** Một mô hình học trên mô phỏng có thể hiệu chỉnh bằng k ngày tensiometer (k = 2, 3, 5, 7, 14) để dự đoán sức hút từ VWC trên hiện trường chưa thấy không? Nếu được, nó có tốt hơn B1 (hồi quy VWC hiệu chuẩn bằng cùng k ngày) và tốt hơn chính kiến trúc đó khi không có mô phỏng không?

Mục tiêu là **kiểm định**, không phải chứng minh. Bằng chứng hiện có nghiêng về phía không đạt:
- **PA-2:** P1 (đường VG, đúng loại vật lý mà HYDRUS mã hóa) thua B1 (39,1 so với 31,6 kPa). LSTM và GBR học trên dữ liệu thật cũng thua (42,5 và 40,1).
- **pwp2_2:** P1-shrink không xác nhận được trên Portland (−0,30 [−1,30; +1,20]). P1 tốt hơn ở MPS nhưng kém hơn ở tensiometer, và tham số n chạm cận trên ở 46/47 fold.
- **pwp2_1, pwp2_2:** khoảng cách tới oracle chủ yếu đến từ việc quan hệ VWC–sức hút trôi theo thời gian, không phải do cửa sổ ngắn. Hiệu chuẩn lúc lắp đặt không sửa được độ trôi xảy ra sau đó.

**Dự đoán trước của nhóm:** khả năng cao nhất là `SIM2REAL_NOT_CONFIRMED` hoặc `PARTIAL`. Kết quả nào cũng được viết như nhau. Nếu thua, đóng góp là đường cong "số ngày đo tối thiểu" (mục 7.3).

## 2. Vai trò dữ liệu (tách cứng)

| vai trò | dữ liệu | được làm gì |
|---|---|---|
| **Mô phỏng (huấn luyện trước)** | HYDRUS-1D, cột đất ngẫu nhiên hóa (mục 3) | huấn luyện trước. Kết quả trên mô phỏng chỉ dùng kiểm code, không phải bằng chứng |
| **Phát triển** | D2 Puerto Rico, D3 Oregon, D4 Sitka | chọn biến thể AI (mục 5) và cổng G-dev. Đã nhìn ở PA-2/pwp2_1, nên kết quả ở đây là khám phá |
| **Kiểm định chính** | USGS Mukilteo 2015–16 (10.5066/F7NZ85WX), rồi USGS BALT1 2010–16 (10.5066/F7M0449D) | chạy đúng một lần sau khi mô hình đã đóng băng. **Chưa ai trong nhóm mở hai bộ này** |
| **Kiểm định phụ** | Portland West Hills | AI chưa từng chạy ở đây, nhưng số B1 và các phép tách theo loại cảm biến đã được nhìn ở pwp2_2. Chỉ báo cáo, không tính vào kết luận, trừ trường hợp ở mục 7.4 |
| **Nhánh phòng thí nghiệm (tùy chọn)** | mô phỏng hộp đất (M1–M3) + Quảng Đông granite/sandstone | chỉ khám phá (mục 9). Quảng Đông đã nhìn ở M6 và M5-E |

**Vì sao không dùng mô phỏng hộp đất cho nhánh chính.** Hộp đất sinh PWP dương (0–8 kPa), bước 1 phút, kéo dài vài chục phút. Các bộ kiểm định là sức hút âm (−100…0 kPa) kéo dài nhiều tháng. Huấn luyện trước trên hộp đất cho bài toán sức hút hiện trường là lệch miền, nên nó chỉ dùng ở nhánh phòng thí nghiệm.

Quynh xác nhận trước khi commit plan: chưa tải hoặc chưa mở Mukilteo và BALT1. Nếu đã mở, ghi deviation và chuyển bộ đó xuống kiểm định phụ.

## 3. Bộ mô phỏng (pwp3_1)

**Công cụ:** HYDRUS-1D qua `phydrus`, dùng lại thiết lập đã chạy được ở m14_1.

**Cột đất:**
- 1 200 cột: 12 cấp hạt USDA × 100 lần rút.
- Tham số VG (θr, θs, α, n) và Ks lấy từ trung bình cấp hạt của Carsel & Parrish (1988). Mỗi cột nhân thêm nhiễu log-normal trong lớp: sd(log10 α) = 0,2, sd(log10 Ks) = 0,4, sd(n) = 0,05·n, cắt n ≥ 1,05. Kiểm lại bảng gốc và ghi nguồn.
- 70% cột một lớp, 30% cột hai lớp (lớp dưới là cấp hạt rút độc lập), ranh giới U(40; 120) cm.
- Cột sâu 2 m, đáy thoát tự do.
- Điểm quan trắc ở 20, 40, 60, 90, 120 và 150 cm.

**Khí tượng:**
- Mưa giờ lấy ngẫu nhiên từ đo mưa của D2, D3, D4 và GPM Yên Bái của m14_1, đoạn 3 năm, tỉ lệ ngẫu nhiên U(0,7; 1,3).
- PET = hình sin theo mùa, trung bình U(1; 4) mm/ngày, biên độ 50%.
- **Không dùng mưa hay bất kỳ biến nào của bộ kiểm định.**
- Chạy 4 năm, bỏ năm đầu làm spin-up.

**Trễ thủy lực:** bật ở 50% cột.
- Ưu tiên tùy chọn hysteresis của HYDRUS-1D.
- Nếu wrapper không hỗ trợ: chạy hai đường VG khô/ướt với α_ướt = 2·α_khô, rồi chọn θ theo dấu của dh/dt. Ghi rõ đây là xấp xỉ.

**Lớp cảm biến** (mỗi chuỗi rút một lần):
- VWC: offset U(−0,03; 0,03), gain U(0,9; 1,1), nhiễu theo Pukrongta TRAIN (simulator_v1).
- **Trôi theo thời gian:** offset VWC tăng tuyến tính, hệ số U(−0,02; 0,02) mỗi năm. Thêm vào vì đây là giới hạn chính đã thấy ở pwp2.
- Cảm biến sức hút: 50% kiểu tensiometer (dải [−85; 0], nhiễu 0,5 kPa) và 50% kiểu MPS (dải [−500; −9], nhiễu 5%), kèm cờ loại cảm biến làm đầu vào.
- Mục tiêu cắt về [−100; 0] như pwp2_2.

**Tách tập:** 80/20 theo cột đất, seed 17.

**Cổng G-sim** (kiểm code, không phải bằng chứng):
1. Trên 20% cột giữ lại, khi tắt mọi nhiễu, A-K với k = 14 phải có RMSE < 5 kPa.
2. Bật đủ nhiễu thì RMSE phải tăng.

Nếu không đạt thì sửa code, không đổi thiết kế.

## 4. Mô hình AI

**Kiến trúc** (cố định, không dò siêu tham số trên dữ liệu thật):
- GRU 1 lớp, 32 đơn vị, nhìn lại 7 ngày theo giờ (168 bước).
- Đầu vào, chỉ nhân quả: VWC, ΔVWC 1 h, mưa giờ, mưa cộng dồn 24/72/168 h, độ sâu (cm), cờ loại cảm biến.
- Huấn luyện: Adam, lr 1e-3, tối đa 30 epoch, dừng sớm theo tập mô phỏng giữ lại, loss MSE trên ψ.
- 5 seed [17, 29, 41, 53, 67]; dự đoán là trung bình 5 seed.

**Ba biến thể ứng viên** (tối đa 3 để giới hạn số phép so sánh):

| mã | huấn luyện | hiệu chỉnh tại chỗ bằng k ngày |
|---|---|---|
| **A-K** | chỉ mô phỏng | offset kPa: b = trung bình phần dư trong k ngày. Cùng dạng với B1-K |
| **A-RK** | mô phỏng, rồi fine-tune toàn mạng trên dữ liệu thật phát triển (lr 1e-4, 10 epoch) | offset kPa như A-K |
| **A-Z** | mô phỏng, có thêm đầu vào là vector tham số đất (θr, θs, log α, n, log Ks, đã chuẩn hóa) | giữ mạng cố định, tìm vector đất trên k ngày bằng Nelder–Mead từ 12 điểm đầu (trung bình 12 cấp hạt), rồi cộng offset |

**So sánh bắt buộc:**
- **B1(k):** B1 hiệu ứng cố định (A7), hệ số góc học từ các chuỗi khác trong cùng bộ (phép chia chính của pwp2_2, với quy tắc loại rò rỉ), offset từ W-fix(k).
  - Đây là đối thủ mạnh nhất đã biết.
  - AI chỉ dùng k ngày của chính chuỗi đó, không dùng các chuỗi khác trong bộ kiểm định. Thiết kế này thiệt cho AI, và được giữ có chủ đích.
- **NoSim(k):** cùng GRU, cùng đầu vào, chỉ học trên dữ liệu thật phát triển (D2 + D3 + D4), cùng hiệu chỉnh offset. So sánh này tách phần đóng góp của mô phỏng.
- **B0(k):** trung bình mục tiêu trong k ngày.
- **Oracle:** offset của biến thể đã chọn, ước lượng trên chính tập ô đánh giá. Đây là cận dưới.

Mọi dự đoán cắt về [−100; 0].

## 5. Phát triển trên D2/D3/D4 (pwp3_1, khám phá) và cổng G-dev

**Phép chia:**
- D2: bỏ một trạm, như E2 của PA-2.
- D3, D4: chỉ báo cáo.
- A-RK và NoSim fine-tune hoặc học trên các trạm còn lại.

**Đánh giá:** cùng tập ô cho mọi mô hình và mọi k, gồm các ô sau ngày 0 + 90 trong mặt nạ A2 của pwp1_2. Chuỗi có dưới 30 ngày ô bị loại.

**Quy tắc chọn biến thể:**
1. Chọn biến thể có RMSE gộp thấp nhất trên D2 ở k = 7.
2. Nếu hai biến thể chênh nhau < 1 kPa, chọn biến thể đơn giản hơn, theo thứ tự A-K < A-RK < A-Z.

**Cổng G-dev:**
- Chỉ đi tiếp tới kiểm định nếu biến thể được chọn có RMSE(k = 7) < RMSE(B1, k = 7) trên D2, dù chênh bao nhiêu.
- Nếu không đạt: dừng, kết luận `SIM2REAL_NOT_SUPPORTED_DEV`, viết báo cáo. Giữ nguyên Mukilteo và BALT1 chưa mở để dùng cho việc khác.

**Đóng băng**, sau khi qua G-dev và trước khi tải bộ kiểm định:
- trọng số 5 seed, kèm SHA256;
- manifest theo bất biến 7: đường dẫn và SHA256 bộ mô phỏng, danh sách đầu vào có thứ tự, kiểm số đầu vào khớp;
- biến thể đã chọn;
- file `pwp3_2_plan.md` ghi đúng mục 6–7 dưới đây, có thêm các giá trị đã chốt.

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

## 8. Các bước

| bước | nội dung | đầu ra | ai chạy |
|---|---|---|---|
| pwp3_0 | commit plan này vào `experiments/pwp/pwp3_0/`, nhánh `pwp3-sim2real` | file này | agent local |
| pwp3_1 | bộ mô phỏng, huấn luyện trước, phát triển trên D2/D3/D4, G-sim, G-dev, đóng băng, viết `pwp3_2_plan.md` | `results/pwp3_1/` | agent local, ước tính 4–8 h (HYDRUS 1 200 cột + 15 lần huấn luyện GRU) |
| pwp3_2a | Quynh tải Mukilteo (rồi BALT1 nếu cần), kiểm G0 | `results/pwp3_2a/` | sau khi đóng băng |
| pwp3_2 | kiểm định, chạy một lần | `results/pwp3_2/` | prompt riêng, viết sau pwp3_2a |
| pwp3_L | nhánh phòng thí nghiệm (mục 9) | `results/pwp3_L/` | tùy chọn, ưu tiên thấp nhất |

Prompt cho mỗi bước nằm ở `/mnt/project-files/prompts/`. Lỗi nào xảy ra sau khi chạy đều ghi vào `*_deviations.md`, sửa và chạy lại toàn bộ, như D1 của pwp2_2.

## 9. Nhánh phòng thí nghiệm (pwp3_L, tùy chọn, khám phá)

- Huấn luyện trước trên mô phỏng hộp đất (M1–M3) theo các phương trình trong tài liệu của anh Nhật.
- Hiệu chỉnh bằng k phút đầu của mỗi thí nghiệm Quảng Đông, với k ∈ {5, 10, 20}; đánh giá trên phần còn lại; so với LR có cùng k.
- Repo của anh Nhật không có license. Vì vậy **không chép code**: viết lại từ phương trình, trích nguồn, và hỏi anh Nhật trước khi công bố.
- PWP trong M3 là θ trễ τ = 8 phút cộng trần 8 kPa, nên AI học trên đó chủ yếu học lại công thức. M6 đã cho thấy độ trễ chuyển được giữa hai loại đất, còn phần hình thành áp lực dương thì không.
- Kết quả chỉ mô tả, không có kết luận xác nhận.

## 10. Không làm

- Dò kiến trúc hay siêu tham số trên dữ liệu thật. Thêm biến thể thứ tư sau khi đã thấy kết quả phát triển.
- Mở Mukilteo hoặc BALT1 trước khi đóng băng.
- Sửa kết quả của pwp1_x hoặc pwp2_x.
- Dùng kết quả trên mô phỏng làm bằng chứng.
- Đưa bất kỳ tuyên bố nào về dự báo hay cảnh báo sạt lở, hay về việc "đã sẵn sàng triển khai".

## 11. Rủi ro

- **Lệch miền.** Đường VG của Carsel & Parrish có thể không bao được đất thật (pwp2_2: n chạm cận ở 46/47 fold). Khi đó A-Z rơi về biên, còn A-K chỉ giống P1-K.
- **Trôi.** Hiệu chỉnh lúc lắp đặt không bù được trôi xảy ra sau đó. Đưa trôi vào mô phỏng giúp mô hình không quá tự tin, nhưng không sửa được trôi.
- **Bộ kiểm định nhỏ.** Mukilteo chỉ có khoảng 1 năm ở 2 điểm. Có thể chỉ đạt mức mô tả, khi đó áp dụng mục 7.4.
- **Thời gian.** pwp3_1 tốn nhiều thời gian chạy hơn các bước pwp2. Nếu dashboard ĐATN bị trễ, pwp3 phải nhường. Nếu chỉ kịp tới G-dev thì báo cáo ở mức "khám phá trên dữ liệu phát triển".
- **Mô phỏng hộp đất không dùng được cho nhánh chính** (mục 2). Nếu ĐATN cần nhắc tới mô phỏng của anh Nhật, đặt nó ở nhánh L hoặc ở phần kiểm thử hệ thống.
