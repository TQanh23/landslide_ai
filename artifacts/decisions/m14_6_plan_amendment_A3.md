# m14_6 amendment A3: xử lý lần chạy `SATURATED` trên CONFIRM

Ngày 2026-12-01. Viết sau bước `extend` (G2 FAIL, deviation D12 trên nhánh `m14_6`) và **trước** `count`. Lúc viết, chưa ai tính hay xem FS, đợt nguy hiểm, chuỗi nút, đặc trưng hay báo động nào của CONFIRM; chỉ biết trạng thái của 198 lần chạy và giờ bắt đầu bão hòa của 3 lần chạy. Plan gốc (`f9024b5f…`), A1 (`77ce6d74…`), A2 (`e341a48d…`) không sửa. Chỗ nào A3 nói khác thì A3 thắng.

## 1. Chuyện gì xảy ra

195/198 lần chạy `OK`, 3 lần `SATURATED` theo quy tắc m14_2 D16 (h ≥ 0 ở mọi điểm quan trắc trong lớp đất ≥ 24 h liền; chuỗi cắt tại giờ đầu của đoạn đó). Cả ba ở TT, cột B2′(150): Rosetta Ks × 1 2024 (từ 8/9/2024 03:00), Rosetta Ks × 1 2025 (30/9/2025 02:00), Carsel–Parrish Ks × 10 2024 (8/9/2024 04:00), giờ địa phương. HYDRUS chạy hết mùa và trả mã 0; đây không phải lỗi hội tụ. G2 của plan gốc đòi mọi lần chạy `OK`, vì mình chép điều kiện của TRAIN m14_5 mà không nghĩ tới trường hợp này. Đó là lỗi của plan, không phải của lần chạy.

## 2. Quyết định: nhận `SATURATED`, dùng chuỗi đến giờ bão hòa (cách 1 của D12)

- **G2 sửa thành:** mọi lần chạy CONFIRM là `OK` hoặc `SATURATED`; `NOT_CONVERGED`, lỗi HYDRUS, hay sai cân bằng nước vẫn là FAIL. Số lần chạy `SATURATED` và giờ bắt đầu ghi trong gate và report. Với kết quả `extend` hiện có, G2 PASS.
- **Lý do chọn cách 1:**
  - Đây là đúng định nghĩa sự thật của m14_2–m14_5: `run_table` của m14_3 coi `SATURATED` là dùng được (`usable`) và `make_node` chỉ sinh chuỗi nút đến giờ HYDRUS dừng. Không có code mới cho phần sự thật.
  - Cách 2 (dùng cả chuỗi) đổi định nghĩa sự thật chỉ cho CONFIRM, nên WSR và AI được chấm trên một thứ khác các bước trước.
  - Cách 3 (bỏ 2024–2025) bỏ dữ liệu dựa trên một tình huống đã biết là cực đoan, đúng kiểu chọn bớt dữ liệu mà plan cấm. Cũng mất 4 lần chạy mỗi tầng.

## 3. Chấm sau giờ cắt (giống nhau cho mọi bộ báo)

Với một lần chạy `SATURATED` cắt ở giờ s (gồm giờ s):
- Mùa của lần chạy đó kết thúc ở giờ s. `season_axis(year, len(o))` và `mask` tính trên chuỗi đã cắt, như m14_3 `process_run`.
- Chuỗi nút của WSR và đặc trưng của mọi mô hình AI chỉ có đến ô cuối của giờ s (`make_node` với `theta_h` đã cắt). Không đệm NaN, không dùng giá trị HYDRUS sau giờ s cho bất kỳ bộ báo nào.
- Đợt nguy hiểm chỉ tính khi t_FS ≤ s. Đợt báo, báo sai, giờ bật và số ngày nút-mùa chỉ tính đến giờ s. Một đợt báo đang bật tại giờ s kết thúc ở giờ s.
- Cửa sổ [t_FS, t_FS + 24 h] dùng để xét báo sai bị cắt ở giờ s, như mọi lần chạy ở cuối mùa.
- Điều này áp cho WSR, A1, A2, A3 và mọi mô hình mô tả, bằng cùng một đường code. Thêm test `tests/temporal/test_m14_6_saturated.py`: với một chuỗi giả cắt ở giờ s, không bộ báo nào có ô báo động, đợt báo, giờ bật hay ngày mùa sau giờ s, và WSR với AI nhận cùng số ô.

## 4. Phân tích độ nhạy (chốt trước, mô tả, không đổi verdict)

Đợt nguy hiểm lớn nhất của một mùa có thể nằm ngay trong hoặc sau đoạn bão hòa, nên cách cắt có thể làm mất đúng những đợt quan trọng nhất. Để thấy điều đó có làm đổi kết luận không, report có thêm:
- **S1:** Q14_6a tính lại khi bỏ hẳn 3 lần chạy `SATURATED` (cùng τ, h và mô hình A3, cùng bootstrap; tầng (Rosetta Ks × 1, B2′(150)) còn 20 lần chạy, tầng (Carsel–Parrish Ks × 10, B2′(150)) còn 21). Nếu nhãn của một nhánh khác verdict chính thì report ghi rõ trong dòng đầu.
- **S2:** với 3 lần chạy đó, FS giải tích ở trạng thái bão hòa đến mặt đất (h(z) = z, như m14_2 D16 "mô tả thêm") cho mọi ô: số ô có FS bão hòa < 1. Con số này cho biết bao nhiêu đợt có thể đã bị mất sau giờ cắt. Không chấm bộ báo nào trên phần sau giờ cắt.
- Verdict chính vẫn là kết quả của mục 3.

## 5. Hình Yagi

Đường FS và chuỗi nút của TT B2′(150) Rosetta Ks × 1 dừng ở 8/9/2024 03:00, có đường dọc ghi "`SATURATED` từ đây (m14_2 D16)". Phần sau giờ cắt để trống. MCC vẽ trọn. Report giữ câu: điểm sạt lở trong nguồn ở D10 (Tân Phượng, Lục Yên) không gần MCC hay TT, nên đường dọc ngày sạt lở chỉ là minh họa cấp khu vực.

## 6. Thứ tự chạy

1. Commit A3 lên `main`, rồi merge `main` vào nhánh `m14_6`. Ghi SHA256 của A3 vào đầu file deviation.
2. **Không chạy lại `extend`.** Tính lại G2 theo mục 2 từ `m14_6_run_status.csv` hiện có (bước `extend --regate` hoặc tương đương, không gọi HYDRUS), ghi gate.
3. Tiếp tục từ `count` theo plan gốc mục 8 và A2 mục 5. `dev` kiểm thêm đường code của mục 3 trên lần chạy SELECT bằng một điểm cắt giả (không đọc CONFIRM).
4. Kiểm đường code `select`, `confirm`, `report` trên dữ liệu SELECT (D13) phải xong trước khi chạy `select` chính thức.
