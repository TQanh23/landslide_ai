# m14_11 deviations

Plan: `artifacts/decisions/m14_11_plan.md` (SHA256 LF `5cad937e…8cde`, commit `93db775`). Các deviation dưới đây ghi sau khi viết code, trước khi chạy bất kỳ bước nào trên máy Quynh. Không deviation nào đổi nhãn, ngưỡng hay đơn vị của plan mục 4.

**D1 (3.5, đơn vị thời gian suy luận).** Plan viết "(a) một bin 10 phút của một nút (1 dòng)" và "(b) một nút-mùa (mọi bin 10 phút)". Khi viết code mới thấy: mô hình m14_5–m14_10 chấm theo giờ (`run_rows` trả một dòng đặc trưng mỗi giờ; xác suất đặt ở bin cuối giờ, `ai_alarm`). Vì vậy (a) = một dòng đặc trưng (một giờ của một nút), (b) = mọi dòng giờ của một nút-mùa (khoảng 5 100 dòng, không phải 30 816). Ngưỡng 1,0 s và 60 s của Q14_11b giữ nguyên; ngân sách thật còn rộng hơn (3 600 s giữa hai lần chấm).

**D2 (G1, dung sai).** Số nguyên (số đợt × chuỗi, số bắt được, số bắt sớm 12 h, số nút-mùa ổn định) so đúng. Số thực (E_L, D, lead trung vị, p10, p90) so với dung sai 1e−9: lead trung vị của bảng chính m14_10 tính từ histogram 10 phút (`hist_median`), m14_11 tính bằng `quantile` trên giá trị lead; hai cách khác nhau ở mức sai số làm tròn.

**D3 (import).** Plan mục 6 ghi import m14_8. Script không import m14_8: tỷ lệ nút-mùa ổn định bị báo nhầm tính trực tiếp (n_ep = 0, n_false ≥ 1) và G1 kiểm nó trùng `m14_10b_stable_false.csv` (file m14_10b tính bằng `stable_false` của m14_8).

**D4 (gate thêm).** Thêm `G0_INPUTS` ở bước `dev`: đủ 192 lần chạy CONFIRM và đủ file chấm (`<run>_<lv>[_ep].parquet` của m14_10, `<run>[_ep].parquet` của m14_7). Không có trong plan; chỉ dừng sớm khi thiếu file.

**D5 (G1 ở `dev`).** `dev` chỉ so phân bố lead của WSR, H7, R7, H5 (mức M) trên 2 lần chạy CONFIRM đầu với `m14_7_episodes.csv`; G1 đầy đủ (bảng chính m14_10, H5 của m14_7, nút-mùa ổn định m14_10b) chạy ở đầu `summarize`, trước khi ghi bất kỳ bảng tổng hợp nào.

**D6 (kiểm trên mirror trước khi chạy).** Trong lúc viết test, đã chạy `lead_stats` trên `m14_7_episodes.csv` (chế độ `measured`) cho WSR, H7, R7, H5 và chỉ kiểm nó trùng bảng chính m14_7, m14_10 (D, E_6/12/24, lead trung vị, p10, p90, số bắt được): trùng cả bốn. Không in hay xem tứ phân vị, tỷ lệ lead ≥ L hay bất kỳ chỉ số mới nào.

**D7 (`dev` dừng vì hết bộ nhớ, chạy lại).** Lần chạy `dev` đầu tiên (2026-12-14 03:50 UTC) qua `G0_INPUTS` PASS rồi dừng ở `MemoryError` khi đọc file mô hình của m14_7 để tính SHA256 (trước G2). Nguyên nhân là máy: ổ C còn 0 byte nên pagefile không nở được, bộ nhớ cấp phát còn khoảng 1,0 GB. G1, G2 chưa chạy, chưa thấy số nào. Máy đã khởi động lại (ổ C còn 4,0 GB, bộ nhớ cấp phát còn 2,2 GB trước khi chạy lại). Không sửa code, plan, ngưỡng hay đầu vào; chạy lại `dev` từ đầu.

**D8 (G1 ở `dev` không so được gì).** `dev` chạy lại xong: `G0_INPUTS`, `G2_MODELS`, `G1_REPRODUCE_DEV` PASS. Nhưng G1 của `dev` so 0 dòng với 0 dòng: hai lần chạy CONFIRM đầu (`MCC_ROSETTA3_Ks1_B1_ET0_2001`, `MCC_ROSETTA3_Ks1_B2p_150_ET0_2001`) không có đợt FS < 1 nào, nên PASS này không phải bằng chứng tái lập. Đã kiểm: 112/192 lần chạy có đợt, trùng số lần chạy có trong `m14_7_episodes.csv`. Không đổi code hay chọn lần chạy khác; G1 đầy đủ ở đầu `summarize` (D5) là phép kiểm tái lập duy nhất, chạy trước khi ghi bảng tổng hợp.

**D9 (sau khi có kết quả: thẻ, hình, điều kiện đo).** Ghi sau `report`, không đổi số, nhãn hay code. (1) Thẻ sẵn sàng không có hàng "giới hạn" như plan mục 6; giới hạn nằm ở câu dưới bảng và ở mục "Giới hạn" của report. (2) Trục ngang hình báo sai cắt ở 30, nên phần lớn phân bố của H5 (trung vị 32, max 75) nằm ngoài khung; số đầy đủ ở `m14_11_burden.csv`. (3) `latency` chạy một lần khi máy không rảnh hẳn (CPU trung bình khoảng 12 %, RAM trống khoảng 1,9 GB, VS Code, SQL Server, Discord đang mở), nên p99, nhất là của H7 (130 ms), có thể cao hơn khi máy rảnh; vẫn dưới ngưỡng 1,0 s.
