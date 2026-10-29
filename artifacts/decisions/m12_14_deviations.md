# m12_14 deviations

Plan: `artifacts/decisions/m12_14_plan.md` (`4f6201a`). File này được ghi ngày 2026-10-22, sau khi viết code và chạy dev, trước lần chạy chính thức đầu tiên (`--stage official`).

Code: `experiments/iot/m12/run_m12_14_tstar_fix.py`. Script import `run_m12_13_era5_coolr` (và qua đó m12_7–m12_11) mà không chép, không sửa. Chỉ thêm hàm T\* theo nút, mục tiêu ERA5 trên cửa sổ, cờ và quy tắc diễn giải mới (plan mục 7).

Code đã được chạy thử bằng `--stage dev`, với seed dev `9500 + i` và mưa 2017–2018 (D16). Kết quả dev nằm ở scratch, ngoài `results/`. Sau các lần chạy thử, chỉ sửa lỗi code (liệt kê ở cuối). Không tham số, ngưỡng hay quy tắc nào được chọn hoặc đổi sau khi xem kết quả dev.

## Nhánh và base

- **D1. Base.** Plan ghi base `ad7b80d`. PR #16 (plan) đã merge vào `main` (`4fd6925`), và m12_14 được làm trên nhánh `m12_14` tách từ đó. Giữa `ad7b80d` và `4fd6925` chỉ có file plan. G1 so file với `ad7b80d`.

## T\* theo nút (plan mục 1)

- **D2. Dùng lại `calibrate` của m12_13.** `m13.calibrate` gọi `sim_tstar` qua tên trong namespace của module m12_13, không qua tham số. Thay vì viết lại vòng 3 bước, script thay tạm `m13.sim_tstar` bằng hàm mới `sim_tstar14` trong một context manager (`patched`) chỉ quanh lời gọi `calibrate`, rồi trả lại hàm gốc. Đây là cùng cách m12_13 thay `m7.sample_params` (m12_13 D3). Vì vậy thứ tự 3 bước, hàm mục tiêu, quy tắc hòa (m12_13 D6) và cờ `CAL_LIMIT` (m12_13 D7) là đúng code của m12_13. Logic check chạy `m13.calibrate` với một hàm giả để kiểm: hàm mới được gọi, bước 1 dùng m_deep = 1, m chọn đúng, và `m13.sim_tstar` được trả lại hàm gốc (G2a dùng hàm gốc).
- **D3. Chi tiết `sim_tstar14`.**
  - Ngày hợp lệ của một nút: các ngày trọn trước t_f (`m13.daily_mean`) và trong tháng 5–10. Lọc tháng là no-op vì mọi cửa sổ nằm trong 1/5–30/9; code assert điều này.
  - API: `sp["api"]` của `m13.cal_specs` (mưa GPM ngày, khởi động 30 ngày, API(−1) = 0), như m12_13 D5.
  - Quy tắc bỏ nút áp riêng cho mỗi độ sâu: < 20 ngày hợp lệ, hoặc ptp(θ ngày) ≤ 1e−6 ở độ sâu đó.
  - ρ của từng nút dùng `m13.rho_curve` (scipy `spearmanr`). Trung vị qua nút dùng `np.nanmedian`: nếu API của một nút không đổi (cả cửa sổ và 30 ngày khởi động không mưa) thì ρ là NaN và bị bỏ qua ở T đó. Số giá trị NaN được ghi (`n_nan_rho`). Nếu không còn nút nào, code dừng.
  - T\* là điểm lưới đầu tiên đạt trung vị lớn nhất (`np.nanargmax`); ρ\* là trung vị đó. Hàm trả về cùng các khóa như `m13.sim_tstar` (`T_star`, `rho_max`, `rho`, `n_days`); `n_days` là tổng ngày hợp lệ của các nút được dùng.
- **D4. Mục tiêu ERA5 trên cửa sổ.** Với mỗi nút CAL: 60 ngày `sp["dates"]`; mưa `precipitation_sum_mm` của ERA5 từ 30 ngày trước cửa sổ đến hết cửa sổ (90 ngày, không NaN, API(−1) = 0); độ ẩm `soil_moisture_7_28cm_mean` (20 cm) và `soil_moisture_28_100cm_mean` (60 cm) của đúng 60 ngày. Không có t_f, nên mỗi nút có đủ 60 ngày. Cùng quy tắc bỏ nút và trung vị như D3.
- **D5. Số nút bị bỏ.** Ghi trong `m12_14_calibration.json` cho: mục tiêu ERA5, mô phỏng tại m cuối, mô phỏng tại m = 1, và số lớn nhất qua mọi m được thử trong 3 bước (`sim_dropped_over_all_m`).

## Cờ và Q14a (plan mục 1, 4)

- **D6. Cờ theo độ sâu.** 20 cm đi với m_drain, 60 cm đi với m_deep.
  - `CAL_LIMIT`: lấy nguyên từ `m13.calibrate` (|ln T\*_sim − ln T\*_ERA| > ln 1,5 hoặc m ở mép lưới, tính tại m cuối).
  - `WEAK`: ρ\*_sim tại m cuối < 0,5 (so sánh chặt).
  - `EDGE_T`: T\*_sim tại m cuối là phần tử đầu (0,5 ngày) hoặc cuối (60 ngày) của lưới T.
  - Cờ chỉ áp cho mô phỏng; mục tiêu ERA5 không có cờ.
- **D7. `SITES_DIFFER`.** Lưới m có bước 10^0,1, nên tỷ lệ của hai m cách nhau 3 bước là 10^0,3 = 1,995 < 2. Quy tắc "≥ 2" được áp đúng như plan (dung sai làm tròn 1e−9, không làm tròn 1,995 lên 2): cần cách nhau ít nhất 4 bước lưới. Nếu ít hơn 2 điểm không FAILED thì không có tỷ lệ; ghi `SITES_SIMILAR` (nhánh "nếu không" của plan) và Q14c là `NOT_INFORMATIVE`.
- **D8. Thứ tự ghi.** Q14a (theo điểm, `SITES_DIFFER`/`SITES_SIMILAR`, Q14c có thông tin hay không) được ghi vào `m12_14_calibration.json`. File được đọc lại và kiểm trước khi đặt cờ `cal_done` của m12_13 và ghi dòng log "CAL done". `m13.make_node13` assert cờ này trước khi sinh bất kỳ nút VAL, TEST hay TRAIN-G nào.

## Q14c (plan mục 4)

- **D9. `UNINFORMATIVE`.** Một bộ báo ở một nhánh là `UNINFORMATIVE` khi mọi ô đường chéo có mức phát hiện hữu hạn và ≤ 0,1 (dung sai 1e−9). Nhãn này thay cho kết luận của quy tắc m12_13 (cả TRANSFERS lẫn NOT_TRANSFER); kết luận theo quy tắc m12_13 vẫn được ghi ở `verdict_m12_13_rule`. Ô đường chéo có mức phát hiện NaN không tính là ≤ 0,1.
- **D10. Nguyên nhân do đất và `NOT_INFORMATIVE`.** Với mỗi bộ báo, `soil_difference_is_cause` chỉ đúng khi P là `TRANSFERS`, C là `NOT_TRANSFER` (sau D9) và Q14a là `SITES_DIFFER`. Nếu ít hơn 2 điểm không FAILED, kết luận nhánh C được ghi là `NOT_INFORMATIVE` và kết luận đã tính nằm ở `verdict_computed`. Nhánh P luôn là mô tả.
- **D11. Kế thừa từ m12_13.** Không đổi: ràng buộc đất (m12_13 D3), quy tắc hòa (D6), cửa sổ TRAIN-G (D8), nhóm = điểm (D9), mưa nút CAL (D10), ngưỡng gộp cho Q14b và H của P cho C1 (D16), lead K1 (D17), bootstrap và cặp NaN của ma trận chuyển giao (D18).

## Nút (plan mục 3)

- **D12. Tên nút.** `make_node14` gọi `m13.make_node13` rồi đổi `node` và `params.node_id` thành `V14{nhánh}_{seed}`.

## Gate

- **D13. G1.** Như m12_13 nhưng bỏ COOLR (SHA256 và bảng sự kiện). Danh sách "không đổi so với git" thêm `run_m12_13_era5_coolr.py` và `artifacts/results/m12_13/m12_13_calibration.json` (đầu vào của G2a). GPM 2010–2016 được đọc sau "CAL done" (dòng log "GPM 2010-2016 read").
- **D14. G2.**
  - (a) chạy trước CAL của m12_14, bằng `m13.sim_tstar` gốc trên 96 nút CAL của m12_13 (seed 7124–7239, `m13.windows13`, `m13.cal_specs`), với m cuối của m12_13. So sánh bằng `==` trên float (không dung sai). Lệch thì code dừng trước CAL. Đây là chạy thủy văn trên seed đã dùng, không sinh nút mới.
  - (b) và (c) như m12_13.
  - Giữ thêm: θ của đường "chỉ thủy văn" giống θ của nút đầy đủ (CAL dựa vào điều này), và số cặp TRAIN-M/TRAIN-G của P (40 294; 33 937) để xác nhận P dùng mô hình m12_11.
  - Không lặp phép tái tạo 936 dòng `m12_11_warning_events.csv` và kiểm "sinh hai lần" của m12_13, vì plan m12_14 mục 6 không liệt kê.
- **D15. G5.** Assert ngay đầu `main`, trước mọi tính toán. Tập seed đã dùng gồm cả dải thử nghiệm 9324–9439 (cả dải, kể cả các khe giữa các base) và dev 9000–9047, 9100–9147, 9200–9247. Code cũng assert mọi seed của m12_13 nằm trong tập này, và seed dev 9524–9539 không giao với seed chính thức hay đã dùng.

## Đầu ra và dev

- **D16. Dev.** Stage `dev` dùng base `9500` cho CAL, VAL và TEST (i = 24–39, cùng seed ở mọi tập), năm 2017–2018 cho mọi tập. Dev đọc GPM 2010–2016 chỉ cho kiểm tra dữ liệu G1; không chấm nút nào trên 2010–2016.
- **D17. `tstar.csv`.** Cột `source`: `ERA5` và `ERA5_sm_GPM_rain` (toàn chuỗi 2017–2023, báo cạnh, `m13.era_tstar`), `ERA5_WINDOW` (mục tiêu), `SIM`. Cột `curve`: `full_series`, `median`, `node`; `node_seed` cho đường theo nút. Đường trung vị được ghi cho mọi m được thử (dòng trùng bị bỏ). Đường theo nút chỉ ghi cho mục tiêu ERA5, m cuối và m = 1; ghi cho mọi m sẽ ra khoảng 0,7 triệu dòng.
- **D18. Đầu ra thêm.** Như m12_13 D25: `warning_nodes.csv`, `threshold_sweep_val.csv`, `sim_params.csv`, `experiment_config.json`, `run_log.txt`. Không có `event_ranks.csv` và `fig_events` vì Q13c không lặp lại. `fig_tstar` vẽ, theo điểm và độ sâu: trung vị ρ(T) của mục tiêu ERA5 trên cửa sổ, của mô phỏng tại m cuối và tại m = 1, và đường ERA5 toàn chuỗi (nét đứt, báo cạnh).
- **D19. G6 và mirror.** Như m12_13 D24: G6 được chấm ở bước riêng `--mirror` sau khi viết báo cáo.

## Thay đổi sau lần chạy dev

Lần dev đầu chạy hết pipeline: logic check đều qua, G1–G5 PASS ở dev, và G2a tái tạo đúng `T_star_sim_final` và `rho_sim_final` của cả ba điểm m12_13 (so bằng `==`). Sau đó chỉ sửa:

- `tstar.csv`: bỏ dòng trùng. `m13.calibrate` gọi `ts(M_ONE, M_ONE, "m1")` một lần cho mỗi độ sâu, nên các dòng của bước `m1` bị ghi hai lần (m12_13 cũng vậy);
- hình `fig_tstar`: chú giải chuyển xuống dưới hình, nhãn trục y ngắn lại;
- `--mirror`: đã thử trên bản sao của thư mục dev, với lệnh sao chép được thay bằng hàm ghi lại.

Lần dev thứ hai cho kết quả giống hệt lần đầu. Kết quả dev chỉ được xem để kiểm lỗi code; không có gì được chọn dựa trên đó.
