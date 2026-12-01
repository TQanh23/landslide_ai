# m13_4 deviations

Plan `artifacts/decisions/m13_4_plan.md`, SHA256 `8217cf9a8d1e39da25b0c4f8db51df6bd3c388c767b9626a1be5a35e4ac1441e`.
Plan không bị sửa. D1–D7 được ghi **trước** khi chạy bất kỳ ca lỗi nào qua `run_pipeline`.

## D1. Chuỗi hộp đất ngắn hơn plan giả định; nhiều ca ở phút 150 không chạy được

- **Plan ghi:** mỗi lỗi bắt đầu ở phút 40 và phút 150, trên cả 6 kịch bản.
- **Vấn đề:** chuỗi 1 phút của `run_all` chạy từ phút 1 tới phút 10 + thời gian mưa + 120, tức 140 / 150 / 160 (mưa
  10 / 20 / 30 phút). Phút 150 nằm ngoài chuỗi ở hai kịch bản 10 phút, là mẫu cuối ở hai kịch bản 20 phút, và chỉ còn
  11 mẫu ở hai kịch bản 30 phút. Kéo dài chuỗi phải đổi `POST_MIN`, và plan cấm sửa hằng số.
- **Đã làm:** một ca (kịch bản, lỗi, phút bắt đầu) chỉ chạy khi trọn đoạn lỗi cùng ít nhất một mẫu sau đó nằm trong chuỗi.
  E5 chỉ cần trọn đoạn trôi (xem D3).
  - Ca không chạy được vẫn có một dòng trong `m13_4_cases.csv`, `status` = `NOT_RUN`.
  - Mỗi lỗi có ít nhất một ca không chạy được (trong một kịch bản) được thay bằng **một** lần chạy cùng lỗi ở `onset_alt` =
    phút muộn nhất mà trọn đoạn lỗi và 5 phút sau đó còn nằm trong chuỗi (`slot` = `ALT`). Với E5, `onset_alt` = phút
    cuối − 120. Không chạy lặp khi `onset_alt` trùng một phút đã chạy.
  - G2 tính trên **mọi** ca đã chạy, cả ca đúng chữ của plan lẫn ca `ALT`. Số của hai nhóm báo riêng.
  - Cửa sổ so ±5 phút được cắt ở hai đầu chuỗi.

## D2. E8: gói gửi lại

- "Gửi lại một gói trong cùng phút, giá trị khác" = cùng `node_code` và `seq`, `received_at` muộn hơn 30 giây, soil cộng 1
  điểm. Nếu hai gói trùng hẳn mốc quan sát thì `ingest` giữ gói đến **trước** và cách ly gói kia
  (`TIMESTAMP_COLLISION`); trường hợp đó không thuộc bảng mục 4.

## D3. E5: hình dạng trôi

- Cộng 5 × k / 120 điểm ở mẫu thứ k (k = 0 … 120), đoạn lỗi gồm 121 mẫu. Trôi không tự hết: sau k = 120 (nếu còn chuỗi)
  giá trị giữ +5 điểm.

## D4. Đọc bảng oracle theo nghĩa hẹp

- **E4:** giá trị kẹt là giá trị tại phút bắt đầu t0; "mẫu kẹt thứ 60" = t0 + 59 và đoạn kẹt hết ở t0 + H − 1. Oracle không
  biết mẫu lân cận có trùng giá trị mã hóa hay không, và không có luật nào cho mẫu đầu tiên sau đoạn kẹt.
- **E2:** mẫu gai vượt cả dải lẫn ROC. Trong luật hiện tại lý do ROC ghi đè RANGE, nên oracle ghi `ROC_OUTLIER` cho cả hai
  mẫu.
- **Kênh so:** E2–E5 so soil; E6 so `rotation_x`; E1, E7 và E8 tác động lên cả gói nên so cả ba kênh có dữ liệu.
- **E7/E8:** khớp còn đòi đúng một dòng quarantine với đúng lý do (E7), hoặc quarantine rỗng, `n_packets_in_bin` = 2 và giá
  trị ô lưới bằng gói đến sau (E8).
- **Các ca `match`** so theo mặc định `variance`. Riêng E4 H = 90 so theo `exact`, như mục 5 của plan; số dòng STUCK mà
  `variance` sót được báo riêng.

## D5. Phân loại ca lệch theo một quy tắc khách quan, chốt trước

- `rule_reference()` viết lại, độc lập với `src/`, các luật nêu ở mục 4 trên giá trị nguyên đã mã hóa: MISSING, dải,
  ROC 5 điểm mỗi phút, 60 mẫu liền bằng nhau, và health.
- Ca lệch oracle mà chuỗi xử lý (chạy `exact`) trùng `rule_reference` thì phân loại **"luật không bao phủ"**: code làm đúng
  luật, và bảng mục 4 không bao phủ tình huống đó. Ca lệch cả hai thì phân loại **"lỗi code"**.
- `rule_reference` chỉ dùng để phân loại. Nó không thay oracle và không đổi `match`. Nó chỉ có luật cho soil; ca lệch ở
  E6 hoặc ở phần quarantine/lưới của E7, E8 thì phân loại "lỗi code".

## D6. Gate G2 khi có ca `NOT_RUN`

- G2 xét các ca đã chạy; số ca `NOT_RUN` ghi trong `m13_4_gate_result.json` và trong dòng kết luận.

## D7. Đếm cờ trên lần chạy sạch và "bắt được"

- 10 trường còn lại của payload là NaN theo thiết kế nên mọi dòng của chúng là MISSING. Các bảng tách "kênh có dữ liệu" (3
  kênh) và "kênh trống" (10 kênh); "cờ báo nhầm" chỉ tính trên kênh có dữ liệu.
- "Bắt được" trong `m13_4_coverage.csv` = có ít nhất một dòng khác VALID trong [t0, mẫu ngay sau đoạn lỗi] mà lần chạy sạch
  không gắn ở dòng đó. Mỗi ô báo số ca bắt được trên số ca chạy.

## D8. Sau khi chạy: báo cáo

- `m13_4_report.md` dựng từ các CSV và `m13_4_gate_result.json` bằng một script dùng một lần, không nằm trong repo. Script
  chạy chính không đổi sau khi chạy (SHA256 ghi trong `m13_4_environment.json`). Oracle, ma trận lỗi và quy tắc phân loại
  không đổi sau khi thấy kết quả.

## D9. Script dựng báo cáo đã commit

- **Script:** `experiments/iot/m13/build_m13_4_report.py`, SHA256 (LF) `31fa351bce73d6c5dce8980d9badc0a1e3ff074866b120e790baa6d9d35084c7`.
- **Nguồn:** tìm được script cũ trong thư mục tạm của phiên chạy, chép nguyên. Sửa:
  - thêm `import argparse` và tham số `--out`, mặc định là đường dẫn báo cáo hiện tại;
  - lệnh ghi báo cáo dùng `--out`. Đường dẫn vào vốn đã tính từ gốc repo nên không đổi.
- **So byte:** bản dựng lại trùng từng byte với `artifacts/results/m13_4/m13_4_report.md` (SHA256 `dbaddda42050bafcafa9c47e655f28161909b8f4b1412e02b71f492cc3cde9b5`).
  `tests/iot/test_m13_4_5_report_build.py` so lại mỗi lần chạy test.
- **Giới hạn của script:** bảng và phần lớn số lấy từ file kết quả, nhưng một phần lời văn có số viết cứng trong script. Test
  trùng byte không phát hiện được số viết cứng lệch với CSV. Khi stdout bị chuyển hướng trên Windows, cần `PYTHONUTF8=1`.
- Không đổi kết quả, nhãn phân loại hay báo cáo.
