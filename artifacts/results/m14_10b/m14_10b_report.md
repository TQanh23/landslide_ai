# m14_10b report: chỉ số theo mẫu cho m14_10 (mô tả)

**m14_10b là phụ lục mô tả của m14_10, không có verdict mới. Kết quả chính vẫn là m14_7 trên chuỗi đo.**

Verdict m14_10 giữ nguyên (Q14_10a `S1_AI_EARLIER_NOT_CONFIRMED`, Q14_10b `S0_AI_EARLIER_CONFIRMED`, Q14_10c `MOISTURE_ADDS_NOTHING`). Không học lại, không chọn lại τ hay WSR*, không thêm đặc trưng. Phụ lục `artifacts/decisions/m14_10b_addendum.md` (SHA256 LF `12ad2fff…`, commit `e17ca9f`, viết trước code), deviation D1–D11 (`artifacts/decisions/m14_10b_deviations.md`). Sự thật là FS < 1 của mô hình HYDRUS, không phải sạt lở thật; prototype thử nghiệm, không tuyên bố vận hành. Dữ liệu cảm biến là `SIMULATED_SENSOR`.

**Gate (PASS cả).** G1: mọi file chấm m14_10 (192 lần chạy CONFIRM × 3 mức, mọi chuỗi, ô, bộ báo) chấm lại trùng từng giá trị. G2: SHA256 và tên đặc trưng của 7 mô hình khớp manifest (invariant 7). G3: `pytest tests/temporal` 51 passed. Kiểm thêm: ở mức M, mọi chỉ số theo mẫu của WSR, H7, R7 (H = 6, 12, 24) và đếm nút-mùa ổn định trùng m14_8 từng giá trị. `confirm` chạy chính thức 3 lần: lần 1 dừng vì lỗi cột nhãn (D9), lần 2 hết bộ nhớ ở phần tổng hợp (D10), lần 3 tạm dừng một lần theo yêu cầu và chạy tiếp từ checkpoint (D11). Hai lần dừng đều sau khi chấm, trước khi ghi hay in chỉ số tổng hợp nào.

## Bảng 1: CONFIRM, khuôn của GVHD (H = 12 h)

Event Recall (D), E_12, lead trung vị, FA chép từ `m14_10_main_table.csv`; nút-mùa ổn định bị báo nhầm = tỷ lệ (lần chạy, ô, chuỗi) không có đợt FS < 1 mà có ít nhất một báo nhầm. Precision, Recall, F1, AUROC, PR-AUC theo mẫu (lần chạy, ô, chuỗi, giờ), H = 12 h. WSR không có điểm liên tục (n/a). Ở M, WSR* chính là WSR (κ 1, r 80) nên một dòng; ở S1, S0 WSR* là κ 0, r 80.

M (đo): 229 783 850 mẫu, tỷ lệ dương (H = 12 h) 0,032 %

| Bộ báo | Event Recall (D) | E_12 | Lead trung vị, h | FA / 30 ngày | Nút-mùa ổn định bị báo nhầm | Precision | Recall | F1 | AUROC | PR-AUC |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| WSR WSR* | 0,499 | 0,160 | 6,5 | 0,45 | 92,2 % | 0,0059 | 0,162 | 0,0115 | n/a | n/a |
| H7 | 0,528 | 0,181 | 5,0 | 0,50 | 93,0 % | 0,0164 | 0,093 | 0,0278 | 0,857 | 0,0057 |
| R7 | 0,614 | 0,210 | 6,0 | 0,45 | 98,8 % | 0,0160 | 0,171 | 0,0293 | 0,862 | 0,0086 |
| H_S1 | 0,437 | 0,136 | 5,0 | 0,40 | 89,1 % | 0,0176 | 0,067 | 0,0279 | 0,852 | 0,0056 |
| R_S1 | 0,575 | 0,159 | 4,0 | 0,36 | 95,4 % | 0,0164 | 0,134 | 0,0293 | 0,847 | 0,0083 |
| H_S0 | 0,101 | 0,046 | 8,0 | 0,27 | 34,1 % | 0,0056 | 0,008 | 0,0068 | 0,815 | 0,0019 |
| R_S0 | 0,574 | 0,295 | 12,0 | 4,15 | 88,8 % | 0,0017 | 0,173 | 0,0034 | 0,691 | 0,0013 |
| RR | 0,586 | 0,170 | 4,0 | 0,43 | 95,1 % | 0,0180 | 0,140 | 0,0319 | 0,850 | 0,0076 |

S1 (không lỗi): 229 783 850 mẫu, tỷ lệ dương (H = 12 h) 0,032 %

| Bộ báo | Event Recall (D) | E_12 | Lead trung vị, h | FA / 30 ngày | Nút-mùa ổn định bị báo nhầm | Precision | Recall | F1 | AUROC | PR-AUC |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| WSR | 0,650 | 0,223 | 6,8 | 0,63 | 95,2 % | 0,0058 | 0,246 | 0,0114 | n/a | n/a |
| WSR* | 0,575 | 0,184 | 6,5 | 0,46 | 95,0 % | 0,0067 | 0,172 | 0,0130 | n/a | n/a |
| H_S1 | 0,471 | 0,145 | 5,0 | 0,47 | 89,9 % | 0,0181 | 0,074 | 0,0292 | 0,864 | 0,0059 |
| R_S1 | 0,587 | 0,163 | 5,0 | 0,40 | 96,8 % | 0,0182 | 0,142 | 0,0322 | 0,866 | 0,0097 |
| RR | 0,586 | 0,170 | 4,0 | 0,43 | 95,1 % | 0,0180 | 0,140 | 0,0319 | 0,850 | 0,0076 |

S0 (hoàn hảo): 45 956 770 mẫu, tỷ lệ dương (H = 12 h) 0,032 %

| Bộ báo | Event Recall (D) | E_12 | Lead trung vị, h | FA / 30 ngày | Nút-mùa ổn định bị báo nhầm | Precision | Recall | F1 | AUROC | PR-AUC |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| WSR | 0,636 | 0,203 | 6,8 | 0,55 | 95,1 % | 0,0061 | 0,241 | 0,0119 | n/a | n/a |
| WSR* | 0,569 | 0,169 | 5,8 | 0,38 | 95,1 % | 0,0069 | 0,163 | 0,0133 | n/a | n/a |
| H_S0 | 0,356 | 0,140 | 6,0 | 0,28 | 45,5 % | 0,0224 | 0,052 | 0,0312 | 0,899 | 0,0092 |
| R_S0 | 0,621 | 0,290 | 10,0 | 0,43 | 64,4 % | 0,0320 | 0,236 | 0,0564 | 0,901 | 0,0182 |
| RR | 0,586 | 0,170 | 4,0 | 0,43 | 95,1 % | 0,0180 | 0,140 | 0,0319 | 0,850 | 0,0076 |

Bảng 2 (H = 6, 12, 24 h, mọi mức và bộ báo) ở `m14_10b_report_tables.md`; số gốc ở `m14_10b_sample_table.csv`, `m14_10b_event_table.csv`, `m14_10b_stable_false.csv`.

## Vì sao Precision theo giờ thấp

Một mẫu dương là một giờ có đợt FS < 1 bắt đầu trong 12 giờ tới. Trên CONFIRM chỉ 73 595 trong 229 783 850 mẫu ở M, S1 (14 719 trong 45 956 770 ở S0, một chuỗi mỗi lần chạy) là dương: 0,032 %, như nhau ở ba mức vì nhãn chỉ phụ thuộc sự thật. Một bộ báo bật ngẫu nhiên có Precision và PR-AUC đúng bằng tỷ lệ này (0,0003). Precision trong Bảng 1 là 0,002–0,032, PR-AUC 0,001–0,018: nhỏ về số tuyệt đối vì gần như mọi giờ báo động là giờ âm, dù phần lớn bộ báo bắt được nhiều đợt (D 0,44–0,65, trừ H_S0). Ví dụ của GVHD có khoảng 10 % mẫu dương, nên cùng một bộ báo sẽ có Precision và PR-AUC cao hơn nhiều ở đó; hai bảng không so trực tiếp được. AUROC không phụ thuộc tỷ lệ dương nhưng các mẫu theo giờ phụ thuộc nhau mạnh, nên không có KTC (phụ lục). Recall theo giờ (tỷ lệ giờ dương có báo động) thấp hơn Event Recall (đợt × chuỗi có ít nhất một báo động trước đợt).

## Mô tả, không kết luận mới

- S0: R_S0 có số theo mẫu cao nhất trong ba khối (AUROC 0,901, PR-AUC 0,018, F1 0,056), cùng chiều với Q14_10b. Chạy trên chuỗi đo (M), cùng mô hình xuống AUROC 0,691, Precision 0,0017, FA 4,15 / 30 ngày, như bảng giá lỗi của m14_10.
- RR chỉ dùng mưa nên xác suất không đổi giữa các mức (m14_10 D11): số của RR giống nhau ở cả ba khối.
- Tỷ lệ nút-mùa ổn định bị báo nhầm cao (88,8–98,8 %) với mọi bộ báo trừ H_S0 (34,1 % ở M, 45,5 % ở S0) và R_S0 ở S0 (64,4 %); H_S0 đồng thời có D thấp (0,10 ở M, 0,36 ở S0), tức là ít báo động nói chung.
- WSR* (κ 0) báo ít hơn WSR (κ 1) ở S1, S0: Precision cao hơn, Recall thấp hơn, như chọn ngưỡng chặt hơn.

## Cách đọc

Chỉ số theo mẫu là phụ; kết luận vẫn theo sự kiện và verdict của m14_10. Mức M vẫn là kết quả chính; S1, S0 là cận trên (cảm biến không lỗi, hoàn hảo), không phải dữ liệu đo. Không viết "AI tốt hơn WSR" từ bảng này: các khác biệt theo mẫu ở trên không có KTC và không phải verdict.
