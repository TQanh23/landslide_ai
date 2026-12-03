# m14_9: thử khả thi SHAP cho cảnh báo AI chạy song song

m14_9 kiểm tra hồi cứu: lối tắt mưa 0h UTC đã được phát hiện ở m14_6 bằng phân tích giờ bắt đầu; m14_9 hỏi SHAP có thấy lại nó không.

Plan `artifacts/decisions/m14_9_plan.md` (SHA256 LF `2503945a2736…`), deviation D1–D12. Không huấn luyện, không đổi τ, WSR hay đặc trưng; chỉ đọc mô hình đã lưu (SHA256 và 21 tên khớp manifest, G1). SHAP `TreeExplainer` mặc định (path-dependent); A1, H7 trên log-odds trung bình 5 seed, RF6, R7 trên xác suất. Onset = một lần bật của một nút (D3): A1 871 (45,6 % giờ 0; theo dòng episodes 67,5 %), RF6 883 (50,4 %; 74,9 %), R7 1007 (lấy 1 000), H7 822. Gate: G1 PASS, G2 PASS, G3 PASS, G4 PASS (G2: mọi onset dựng lại có điểm ≥ τ ở b và < τ ở b⁻; G3: sai số cộng tối đa ≤ 1e−6).

## Kết quả theo tập onset

s_rain1h = trung vị phần của `rain_1h` trong mức tăng điểm từ b⁻ đến b; flip_rain1h = tỷ lệ onset tắt khi đặt `rain_1h`(b) = `rain_1h`(b⁻) (không phụ thuộc SHAP).

| Tập | n onset | n bỏ (Δ ≤ 0) | s_rain1h (IQR) | flip_rain1h | top-3 (trung vị s_j) |
| --- | --- | --- | --- | --- | --- |
| A1_0 | 397 | 0 | 0,88 (0,81 … 0,93) | 0,99 | rain_1h 0,88; rain_72h 0,09; rain_24h 0,01 |
| A1_other | 474 | 3 | 0,20 (-0,01 … 0,38) | 0,00 | rain_72h 0,43; rain_1h 0,20; rain_24h 0,03 |
| RF6_0 | 445 | 0 | 0,95 (0,88 … 1,00) | 0,99 | rain_1h 0,95; rain_24h 0,05; d7_60 0,01 |
| RF6_other | 438 | 0 | -0,12 (-0,33 … 0,13) | 0,00 | rain_72h 0,25; rain_24h 0,23; r24_40 0,06 |
| R7_all | 1000 | 0 | 0,35 (0,27 … 0,45) | 0,32 | rain_1h 0,35; rain_72h 0,23; rain_24h 0,15 |
| H7_all | 822 | 1 | 0,21 (0,05 … 0,42) | 0,34 | rain_72h 0,32; rain_24h 0,23; rain_1h 0,21 |

Nhóm đặc trưng, tỷ lệ của trung bình |φ| (D6):

| Mô hình | Chỗ đo | độ ẩm mức | độ ẩm thay đổi | độ hợp lệ | mưa |
| --- | --- | --- | --- | --- | --- |
| A1 | 5 000 ô ngẫu nhiên | 16 % | 22 % | 2 % | 60 % |
| A1 | tại onset (b) | 8 % | 8 % | 1 % | 83 % |
| RF6 | 5 000 ô ngẫu nhiên | 10 % | 24 % | 4 % | 63 % |
| RF6 | tại onset (b) | 5 % | 10 % | 3 % | 83 % |
| R7 | 5 000 ô ngẫu nhiên | 10 % | 25 % | 3 % | 62 % |
| R7 | tại onset (b) | 5 % | 22 % | 1 % | 72 % |
| H7 | 5 000 ô ngẫu nhiên | 16 % | 15 % | 2 % | 67 % |
| H7 | tại onset (b) | 7 % | 9 % | 1 % | 84 % |

![Trung vị s_j của A1 giờ 0 và R7](m14_9_fig_sj.png)

## Verdict

- **Q14_9a: `SHORTCUT_VISIBLE`.** A1 giờ 0: s_rain1h 0,88, flip 0,99; RF6 giờ 0: s_rain1h 0,95, flip 0,99 (ngưỡng 0,5 cho cả hai). Dự đoán ghi trước: `SHORTCUT_VISIBLE`.
- **Q14_9b: `CONTRAST_CONFIRMED`.** m = 0,88, m / 2 = 0,44; R7 s_rain1h 0,35, H7 0,21. Dự đoán ghi trước: `CONTRAST_CONFIRMED`.
- **Q14_9c (mô tả).** Yếu tố hay vào top-3 φ(b) của R7: mưa 1 h (mm) (100 %), mưa 24 h (mm) (98 %), mưa 72 h (mm) (76 %), điểm W1 ở 60 cm (12 %), độ ẩm tăng 24 h ở 60 cm (6 %). Ghép một câu khi đã có φ mất 441 µs; SHAP của một hàng R7 khoảng 1 s trên một tiến trình (đo 0,50 s/hàng với 2 tiến trình; RF 300 cây sâu), nên muốn đưa lên dashboard cần tính trước vào gói, không tính khi mở trang. Năm câu ví dụ (đủ 20 câu trong `m14_9_r7_sentences.md`):

> R7 (chạy song song) bật lúc 02:00 16/08 tại nút k4 · MCC_CARSEL_PARRISH_CL_Ks10_B2p_150_ET0_2003. Ba yếu tố đẩy điểm lên nhiều nhất: mưa 1 h (mm) = 33,7 (+3,19 điểm %), mưa 72 h (mm) = 85,4 (+1,37 điểm %), mưa 24 h (mm) = 81,6 (+1,27 điểm %). WSR lúc này: BẬT. Đây là giải thích của mô hình, không phải nguyên nhân vật lý.
>
> R7 (chạy song song) bật lúc 00:00 09/08 tại nút k2 · MCC_CARSEL_PARRISH_CL_Ks10_B2p_150_ET0_2008. Ba yếu tố đẩy điểm lên nhiều nhất: mưa 1 h (mm) = 10,7 (+2,36 điểm %), mưa 72 h (mm) = 97,1 (+1,09 điểm %), mưa 24 h (mm) = 79,2 (+1,02 điểm %). WSR lúc này: BẬT. Đây là giải thích của mô hình, không phải nguyên nhân vật lý.
>
> R7 (chạy song song) bật lúc 01:00 29/05 tại nút k1 · MCC_CARSEL_PARRISH_CL_Ks10_B2p_150_ET0_2009. Ba yếu tố đẩy điểm lên nhiều nhất: mưa 1 h (mm) = 39,6 (+2,43 điểm %), mưa 72 h (mm) = 80,9 (+1,22 điểm %), mưa 24 h (mm) = 68,2 (+0,92 điểm %). WSR lúc này: BẬT. Đây là giải thích của mô hình, không phải nguyên nhân vật lý.
>
> R7 (chạy song song) bật lúc 02:00 16/08 tại nút k4 · MCC_CARSEL_PARRISH_CL_Ks10_B2p_300_ET0_2003. Ba yếu tố đẩy điểm lên nhiều nhất: mưa 1 h (mm) = 33,7 (+2,56 điểm %), mưa 72 h (mm) = 85,4 (+0,98 điểm %), mưa 24 h (mm) = 81,6 (+0,94 điểm %). WSR lúc này: BẬT. Đây là giải thích của mô hình, không phải nguyên nhân vật lý.
>
> R7 (chạy song song) bật lúc 03:00 31/05 tại nút k4 · MCC_CARSEL_PARRISH_CL_Ks10_B2p_300_ET0_2004. Ba yếu tố đẩy điểm lên nhiều nhất: mưa 1 h (mm) = 12,2 (+1,71 điểm %), mưa 24 h (mm) = 68,4 (+0,73 điểm %), mưa 72 h (mm) = 75,4 (+0,52 điểm %). WSR lúc này: TẮT. Đây là giải thích của mô hình, không phải nguyên nhân vật lý.

## Được và không được viết

Được viết: "Giải thích SHAP thấy lại lối tắt mưa 0h UTC đã phát hiện bằng phân tích giờ bắt đầu (m14_6)." Không được viết: XAI phát hiện ra lối tắt (đã biết trước từ m14_6); giải thích làm AI đáng tin hơn; AI tốt hơn hoặc báo sớm hơn WSR; SHAP là nguyên nhân vật lý. WSR vẫn là luật chính; R7 chỉ chạy song song.

## Giới hạn

In-silico: sự thật là FS < 1 của HYDRUS, không phải sạt lở thật. Lối tắt đã biết trước nên Q14_9a là kiểm tra hồi cứu, không phải phát hiện mù. SHAP path-dependent chia phần giữa các đặc trưng tương quan (độ ẩm các độ sâu, mưa 1/24/72 h) không duy nhất; vì vậy có thêm flip_rain1h. Với A1, H7, SHAP giải thích log-odds trung bình, còn cảnh báo dùng xác suất trung bình. CONFIRM là các mùa đã dùng ở m14_6/m14_7. Prototype thử nghiệm, không tuyên bố vận hành.
