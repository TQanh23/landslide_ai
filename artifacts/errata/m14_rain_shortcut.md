# Errata m14: mưa ngày chia đều 24 giờ và kết quả AI của m14_5, m14_6

Ghi ngày 2026-12-01. File này ghi một khiếm khuyết đã biết. Không kết quả, mô hình hay verdict nào của m14_5 và m14_6 bị sửa. Prototype thử nghiệm, không tuyên bố vận hành; sự thật ở đây là FS < 1 của mô hình, không phải sạt lở thật.

## Kết quả bị ảnh hưởng

- **m14_5 Q14_5a `AI_BETTER`** (HGB, EVAL: phát hiện 1,00 so với 0,74 của WSR, lead trung vị 21 h so với 11 h).
- **m14_6 Q14_6a `AI_EARLIER_CONFIRMED`** (CONFIRM: E_12 của HGB 0,517 so với 0,182 của WSR) và **Q14_6b `REPLICATED`** (D 0,565 so với 0,450).
- Các phần dùng lại HGB của m14_5 để mô tả lead, gồm m16_5 (chạy song song: lead 21 h của HGB, 8,8 h của WSR trên một nút, một mùa).

## Nguyên nhân

Mưa GPM ngày được chia đều cho 24 giờ khi làm đầu vào HYDRUS và đặc trưng mưa. Ở giờ đầu ngày UTC, `rain_1h` × 24 đã bằng tổng mưa của cả ngày. AI vì vậy biết trước tổng mưa trong ngày; với mưa thật, tổng này chưa biết được lúc 01:00 UTC. Code không nhìn trước (gate nhân quả PASS): lối tắt nằm ở cách tạo mưa. Mưa của một ngày luôn bắt đầu lúc 00:00 UTC cũng có thể góp phần; hai nguyên nhân không tách được từ dữ liệu m14_6.

## Số liệu (m14_6 D17, D19; CONFIRM, chuỗi đo)

"Giờ đầu" là sáu ô 10 phút kết thúc trong (00:00, 01:00] UTC. Phân bố đều cho 4,2 %.

| Bộ báo | Phát hiện bắt đầu ở giờ đầu | E_12 | E_12 bỏ giờ đầu | D | D bỏ giờ đầu |
| --- | --- | --- | --- | --- | --- |
| WSR | 5,3 % | 0,182 | 0,161 | 0,450 | 0,426 |
| HGB (A1, trùng A2) | 67,5 % | 0,517 | 0,152 | 0,565 | 0,183 |
| RF (A3) | 74,9 % | 0,532 | 0,115 | 0,579 | 0,145 |
| LR | 86,1 % | 0,549 | 0,073 | 0,576 | 0,080 |

Phép bỏ này thô và chỉ cho cận dưới: nếu không bật ở giờ đầu, mô hình có thể bật muộn hơn vài giờ mà vẫn bắt được đợt. Đủ mọi bộ báo và phân bố 24 giờ: `artifacts/results/m14_6/m14_6_posthoc_start_hour.csv` và `m14_6_posthoc_start_hour_24h.csv`.

## Cách đọc

- Không dùng m14_5 và m14_6 để viết "AI phát hiện nhiều hơn" hay "AI cảnh báo sớm hơn" cho mưa thật. WSR giữ vai trò luật chính.
- WSR dùng tổng mưa 72 h nên ít bị ảnh hưởng hơn, nhưng cũng được chấm với mưa chia đều.
- Kiểm lại ở m14_7 (`artifacts/decisions/m14_7_plan.md`): hình dạng mưa trong ngày lấy từ IMERG 30 phút, tổng mưa mỗi ngày giữ nguyên.
