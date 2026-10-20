# m12_7 deviations

Plan: `artifacts/decisions/m12_7_plan.md` (`bde4d2f`, merge PR #6). File này được ghi ngày 2026-10-20, sau khi viết code nhưng trước lần chạy chính thức đầu tiên (`--stage sim` với seed `3000 + i`). Không mục nào được quyết định sau khi xem kết quả m12_7 trên TEST thật hay trên nút ảo VAL/TEST với seed chính thức. Code: `experiments/iot/m12/run_m12_7_forecast_warning.py`.

## D1. θ_crit tương đối theo bão hòa (Quynh quyết định 2026-10-20)

θ_crit = θ_s,60 − δ, với δ ~ U(1,5; 7). Phá hủy xảy ra khi lớp 60 cm gần bão hòa. Vì mỗi nút có loại đất khác nhau, một ngưỡng θ_alarm chung cho W1/W2 khó áp cho mọi nút. Báo cáo phải ghi điều này cạnh giới hạn ở plan mục 6.

## D2. Biến dạng dùng exp(D/D₀) thay cho (1 + D/D₀) (Quynh quyết định 2026-10-20)

v = A·max(0, θ₆₀ − θ_crit)ⁿ·exp(D/D₀). Với (1 + D/D₀) và lực kích thích không đổi a, D tăng theo hàm mũ và 1/v = e^(−a·t/D₀)/a giảm theo hàm mũ (Voight α = 1), không tuyến tính như plan mục 1 viết. Với exp(D/D₀) thì 1/v = (1 − a·t/D₀)/a: tuyến tính và về 0 tại t = D₀/a (α = 2, Fukuzono 1985), đúng như ý định ở plan. Tích phân Euler theo ô 10 phút (v tính bằng mm/ô). Script kiểm tra nội bộ: với a = 0,01, D₀ = 10, D_fail = 100, R² của 1/v theo t > 0,999.

## D3. Khoảng tham số bộ mô phỏng (`SIM_ROUND = 0`) và cách chọn

Các khoảng được chọn khi viết code. Lúc đó chỉ dùng thống kê của nửa TRAIN Pukrongta và các nút ảo với **seed dev `9000 + i`** (cờ `--stage dev`), không dùng seed `3000 + i`. Không xem dữ liệu TEST Pukrongta, ngoài số cặp hợp lệ đã ghi trong plan triển khai. Những gì quan sát trên seed dev và dẫn tới các lựa chọn dưới đây:
- Lớp 60 cm gần như không tới gần bão hòa khi hệ số thoát nước sâu bằng hệ số giữa các lớp (tỷ lệ phá hủy 6%). Vì vậy dùng hệ số thoát sâu k_60 riêng và nhỏ hơn.
- Độ dài đợt mưa TB 6–72 ô cho độ dài đợt TB gộp 17 ô, trong khi TRAIN thật là 35 và 101 ô. Vì vậy đổi thành 24–96 ô.
- Hai nút ảo đo 0 ở 20 cm trong hơn 50% thời gian, do lắp lại cảm biến −37 trên đất khô. Thử nâng fc lên 30–75 thì 40/60 cm lại kẹt ở 100 (`AMBIGUOUS_100`), điều TRAIN thật không có, nên giữ fc 20–65.
- δ: tỷ lệ phá hủy trên 80 nút dev trong khoảng tham số TRAIN là 0,59 (2–8), 0,525 (1,5–7), 0,475 (1–6). Chọn 1,5–7.
- Trên seed dev, gate R vẫn còn 2 mục FAIL: ACF trễ 1 của hiệu ở 40 cm (−0,39, xem D6) và `AMBIGUOUS_100` ở 40 cm (0,017). Ghi ra đây trước lần chạy chính thức.

| Nhóm | Tham số | Khoảng |
|---|---|---|
| Mưa | tỷ lệ ô mưa f; độ dài đợt TB L (ô); p_dw = 1/L, p_wd = f·p_dw/(1 − f) | U(0,01; 0,15); U(24, 96) |
| | lượng mưa ô ướt: Gamma(k, TB/k) | k ~ U(0,5; 1,5); TB ~ U(0,3; 1,5) mm/ô; TEST-out ×1,5 |
| | `Raindrop` | 0 khi khô; clip(rint(5 + 20·mm), 1, 100) khi mưa (dữ liệu thật là số analog 0–84, chỉ dùng `> 0`) |
| Đất (3 bể) | độ dày hiệu dụng mỗi bể | 100 mm |
| | θ_r; fc; θ_s = min(fc + U(10, 30), 98); θ₀ = max(fc − U(0, 10), θ_r + 1) | U(2, 10); U(20, 65) |
| | thoát nước 20→40, 40→60: k·max(0, θ − fc), chặn bởi chỗ trống bể dưới | k ~ U(0,005; 0,05)/ô |
| | thoát sâu 60→ra ngoài | k ~ U(0,0005; 0,005)/ô |
| | TEST-out (nút 40–43 chậm, 44–47 nhanh) | giữa lớp U(0,001; 0,004) / U(0,06; 0,1); sâu U(0,0001; 0,0004) / U(0,006; 0,012) |
| | bốc thoát hơi từ bể 1: E_max·max(0, sin(2π(h_local − 6)/24))·clip((θ − θ_r)/(fc − θ_r), 0, 1) | E_max ~ U(0,02; 0,08) mm/ô; h_local = giờ UTC + 7 |
| | mưa vượt chỗ trống bể 1 | chảy tràn (mất) |
| Cảm biến | số đo = clip(rint(θ + offset + nhiễu), 0, 100); offset ban đầu | U(−10, 10) |
| | lắp lại 0–3 lần, thời điểm U(10%, 90%) chuỗi, mỗi độ sâu bị đổi với xác suất 0,5 (ít nhất 1) | bước nhảy U(−40, 40) |
| | kẹt 100 chỉ ở 20 cm (TRAIN thật chỉ có `AMBIGUOUS_100` ở 20 cm) | 0–3 đoạn, dài U(36, 432) ô |
| | số 0 rải rác; số 0 khi khởi động (sau ≥ 6 ô mất và ở ô đầu) | p = 0,0005/ô; xác suất 0,5, dài 1–3 ô, cả 3 độ sâu |
| Mất gói | Gilbert–Elliott (mất ở trạng thái Bad) + mất nhiều ngày | π_B ~ U(0,02; 0,12), cụm TB U(2, 8) ô; 0–1 lần, dài U(144, 432) ô |
| Khí tượng | T = μ + a·sin(2π(h_local − 9)/24) − 1,5·mưa + AR(1)(0,95; 0,3), làm tròn | μ ~ U(24, 30), a ~ U(4, 8) |
| | RH = μ − a·sin(…) + b·mưa + AR(1)(0,95; 1,0), clip [0, 100], làm tròn | μ ~ U(65, 80), a ~ U(8, 15), b ~ U(5, 15) |
| Biến dạng | A (log10); n; D₀; D_fail/D₀; c (độ/mm); δ; góc ban đầu | U(−4, −2); U(1, 2); U(5, 20) mm; U(5, 10); U(0,01; 0,05); U(1,5; 7); U(−2, 2)° |

Mọi lần rút ngẫu nhiên của một nút dùng `numpy.random.default_rng(3000 + i)` theo thứ tự cố định. Phần cảm biến được rút cho đủ 60 ngày, nên các lần rút không phụ thuộc t_f.

## D4. Nút ảo, cắt chuỗi

i = 0–23 TRAIN, 24–31 VAL, 32–39 TEST-in, 40–47 TEST-out. Lưới bắt đầu 2025-01-01 00:00 UTC, 8640 ô. Phá hủy tại ô t_f là ô đầu tiên có D ≥ D_fail. Chuỗi giữ các ô [0, t_f), nên độ dài nút bằng t_f và thời gian báo trước = (t_f − ô bắt đầu đợt báo)/6 giờ.

## D5. Nhãn nút ảo

Áp đúng quy tắc m12_2 lên chuỗi đo: NaN → `FAULT_GAP`; 100 → `AMBIGUOUS_100`; 0 trong 6 ô (60 phút) đầu phiên → `FAULT_STARTUP`; 0 ở chỗ khác → `FAULT_ZERO`. Phiên bắt đầu ở ô đo đầu tiên và sau mỗi khoảng mất ≥ 6 ô (tương đương dt > 1 h giữa hai dòng). Bước nhảy do lắp lại và glitch (D6) giữ nhãn CLEAN, giống dữ liệu thật. θ thật và D lưu riêng, bộ dự báo và bộ cảnh báo không dùng chúng.

## D6. Ước lượng nhiễu (chỉ nửa TRAIN)

Đoạn ổn định cho một độ sâu là các ô CLEAN, không NaN, `rain` (m12_2) = False, liên tục ≥ 36 ô, cắt thành cửa sổ 36 ô không chồng nhau.

Trên seed dev, AR(1) ước lượng trực tiếp trên phần dư bỏ xu hướng cho σ 0,23–2,25 và tỷ lệ hiệu bằng 0 của mô phỏng chỉ 0,28–0,33, so với thật 0,50–0,93. Nguyên nhân: dữ liệu làm tròn 1% phần lớn đứng yên, xen các bước nhảy lớn kiểu nhọn rồi về (Node2 20 cm có 239 hiệu ≥ 3 điểm, chỉ 10 trong 6 h sau khi mưa bắt đầu). AR(1) với nhiễu đổi mới Student-t (ν ≤ 2) tái tạo được đuôi, nhưng tạo các lệch kéo dài hàng chục giờ và 3% số 0 do bị cắt, nên không dùng. Mô hình nhiễu cuối cùng gồm hai phần:
- **Nền:** AR(1) Gaussian (φ, σ), ước lượng bằng mô-men mô phỏng. Chọn trên lưới φ ∈ {0; 0,05; …; 0,9; 0,95; 0,98}, σ ∈ 40 giá trị log từ 0,01 đến 3. Với mỗi điểm lưới, chuỗi AR(1) dài 20 000 ô (rng(0)) cộng 8 mức nền lệch phân số rồi làm tròn. Chọn điểm khớp tỷ lệ hiệu bằng 0 và ACF trễ 1 của hiệu trên các hiệu nhỏ (|Δ| < 3), với trọng số 1 và 0,1.
- **Glitch:** nhọn trắng (một ô). Tỷ lệ p = (tỷ lệ hiệu |Δ| ≥ 3)/2; độ lớn 3 + Exp(TB − 3), với TB là trung bình |Δ| của các hiệu ≥ 3 (tối thiểu 0,5); dấu ngẫu nhiên.

Góc nghiêng: AR(1) trên phần dư bỏ xu hướng của cửa sổ 36 ô, ở các đoạn `Rotation X` không NaN và không có |Δ| > 1°. Làm tròn 0,01° không đáng kể so với σ ≈ 0,07°.

Mỗi nút ảo rút tham số đều trong [min, max] của hai node thật, **theo từng độ sâu**. Ước lượng ghi ở `m12_7_noise_estimates.csv`. Hệ quả đã thấy trên seed dev: glitch nhọn-rồi-về làm ACF trễ 1 ở 40 cm âm hơn thật (D3).

## D7. Bộ dự báo trên Pukrongta

TRAIN = 50% ô lưới đầu, TEST = phần sau (m12_4). Ô hợp lệ khi cả 3 độ sâu CLEAN và không NaN (m12_4 D1). Đoạn liên tục là chuỗi ô hợp lệ dài nhất. Cặp (t, t + h) dùng được khi t − 18 và t + h cùng một đoạn, tức mọi ô từ t − 18 tới t + h đều hợp lệ, và cùng nửa TRAIN hoặc TEST.

15 đặc trưng: hiệu x(t) − x(t − k) với k = 1, 6, 18 ô cho 3 độ sâu; số ô mưa trong 6/36/144 ô gần nhất, đếm từ max `Raindrop` > 0 theo ô (`racd.rain_bins`, ô trống = 0); số ô kể từ lần chuyển khô → mưa gần nhất của chuỗi `rain` m12_2, cắt 144; sin, cos giờ UTC tại t.

P1 = x(t) + h·(x(t) − x(t − 6))/6. Mọi x̂ được kẹp vào [0, 100]. Tách "khô" (since = 144) và "trong 24 h sau đầu mưa" (since < 144); phần mưa của Node1 TEST có thể có 0 cặp.

## D8. Ba nguồn huấn luyện

S0: cặp TRAIN của node đang chấm. S1: cặp trên toàn bộ 24 nút ảo TRAIN, cùng quy tắc D7 (nhãn D5). S2: nối S0 và S1, không trọng số. Mỗi nguồn và mỗi h có 3 HGB, một cho mỗi độ sâu. S1 dùng chung cho hai node. Mọi so sánh MAE là nghiêm ngặt (`<`).

## D9. Đầu vào hợp lệ của bộ cảnh báo

Theo plan mục 5, ô bị R0 (`racd.layer0`: NaN, 0, ngoài [0, 100]) gắn cờ thì không dùng. Ô đó được đặt NaN:
- W1 cần x_60(t).
- W2 cần x_60(t). Đặc trưng lấy từ chuỗi đã đặt NaN, nên ô bị gắn cờ ở độ sâu khác hoặc ở các bước trễ trở thành giá trị thiếu, và HGB xử lý giá trị thiếu theo cơ chế sẵn có. Plan triển khai ban đầu yêu cầu mọi ô đặc trưng hợp lệ. Mục này đổi sau khi thấy trên seed dev: số 0 kéo dài ở 20 cm sau lắp lại sẽ khóa W2 ở 60 cm suốt phần còn lại của chuỗi.
- W2b cần x_60 tại t và t − 6.
- W3 cần tilt(t) và tilt(t − 144) không NaN.

Khi ô không hợp lệ, bộ cảnh báo giữ trạng thái của ô hợp lệ gần nhất. Trước ô hợp lệ đầu tiên thì không báo. W2 dùng H nguồn S1, h = 6 h, độ sâu 60 cm.

## D10. Đợt báo, phát hiện, báo giả

Đợt báo bắt đầu ở ô báo mà 36 ô trước đó không có ô báo nào. Phát hiện là khi có đợt bắt đầu trong [t_f − 432, t_f). Báo giả là mọi đợt trên nút không phá hủy, và các đợt bắt đầu trước t_f − 432 trên nút phá hủy. Áp nguyên văn: một đợt bắt đầu trước cửa sổ rồi kéo dài tới t_f là báo giả và không tính là phát hiện. Báo giả/30 ngày = tổng số đợt báo giả / tổng số ngày lưới của các nút trong nhóm × 30.

## D11. Chọn ngưỡng trên VAL

Lưới: θ_alarm ∈ {0, 1, …, 100}; τ_tilt ∈ {0,05; 0,10; …; 5,00}°. Mục tiêu là thời gian báo trước trung vị lớn nhất trên các nút VAL phá hủy, với nút bỏ sót tính 0 h, và ràng buộc báo giả ≤ 0,5/30 ngày. Hòa thì chọn báo giả thấp hơn, rồi ngưỡng cao hơn. Nếu không ngưỡng nào thỏa ràng buộc: chọn báo giả nhỏ nhất, rồi thời gian báo trước lớn nhất, rồi ngưỡng cao hơn. Ngưỡng được ghi ra `m12_7_warning_thresholds.json` trước dòng log "TEST warning evaluation starts". Toàn bộ quét ngưỡng ghi ở `m12_7_threshold_sweep_val.csv`.

## D12. Mất gói chồng thêm

Gilbert–Elliott với p_BG = 1/3 (cụm TB 3 gói) và p_GB = 1/12 (π_B = 0,2); mất chắc chắn ở trạng thái Bad, bắt đầu ở phân phối dừng; rng([seed, i]) với seed ∈ [17, 29, 41, 53, 67]. Mức 0% là không chồng thêm, chạy một lần. Gói mất thì mọi kênh là NaN và mưa tính 0. Dùng lại ngưỡng VAL. Báo trung bình ± độ lệch chuẩn qua 5 seed.

## D13. Tỷ lệ phá hủy

Kiểm trên 32 nút TRAIN + VAL, mục tiêu [0,40; 0,60] tính cả hai đầu. Số phá hủy theo nhóm TEST chỉ ghi log. Nếu lệch thì chỉnh khoảng δ một lần (D-mục mới, commit, rồi chạy lại `--stage sim`).

## D14. Gate R

Mô phỏng: gộp 24 nút TRAIN theo độ sâu. Thật: nửa TRAIN của từng node. Một mục đạt khi khớp ít nhất một node. Các mục:
- Hiệu một bước trên cặp CLEAN–CLEAN: p50, p90, p99 của |Δ| trong [0,5×; 2×]; nếu giá trị thật = 0 thì mô phỏng phải = 0.
- ACF trễ 1 của hiệu: chênh ≤ 0,2.
- Tỷ lệ hiệu bằng 0: chênh ≤ 0,15.
- Tỷ lệ `FAULT_GAP` và `AMBIGUOUS_100`: trong [0,5×; 2×]; nếu giá trị thật = 0 thì mô phỏng ≤ 0,005. Ngưỡng 0,005 được chọn sau khi xem thống kê TRAIN (40/60 cm không có ô 100) và trước khi chạy mô phỏng.
- Mưa (tỷ lệ ô mưa, độ dài đợt TB): trong [0,5×; 2×].
- Góc nghiêng (p50, p90, p99 của |Δ|) trong [0,5×; 2×]. Mô phỏng tính trên ô có D không đổi; thật tính trên ô không NaN và không có |Δ| > 1°.

Một vòng chỉnh gồm D-mục mới, `SIM_ROUND` + 1 và commit trước khi chạy lại. Tối đa 3 vòng, mỗi vòng chỉ dựa trên nửa TRAIN.

## D15. Gate

- G2: sinh 48 nút hai lần; mọi mảng (số đo, nhãn, tilt, θ, D, mưa, T, RH, t_f) bằng nhau theo kiểu NaN-aware.
- G4: S0 chỉ dùng ô < n/2 (assert); S1 chỉ dùng nút TRAIN; nhiễu và gate R chỉ dùng nửa TRAIN (assert); thứ tự log là fit → đánh giá A, và ghi ngưỡng → đánh giá B.
- G5: mọi đường dẫn trong `git diff --name-only 739a161` và file chưa track phải chứa `m12_7`, hoặc là `artifacts/decisions/m12_5_deviations.md` (commit plan) hoặc `README.md`; `src/iot/quality/thresholds.py` không đổi so với `739a161`.
- G6: mọi CSV có cột `provenance` và `train_source`. Bảng mô phỏng chỉ có `SIMULATED_SENSOR`; `forecast_real` và `noise_estimates` chỉ có `THIRD_PARTY_SENSOR`; parquet nút ảo chỉ có `SIMULATED_SENSOR`.
- R và tỷ lệ phá hủy không phải gate PASS/FAIL của `overall_status`; báo riêng.

## D16. Quy tắc diễn giải, cách tính

- Q1: dùng MAE trung bình 3 độ sâu trên tập "all". "H nguồn S tốt hơn" khi MAE < P0 và < P1 ở cả 4 ô (2 node × 2 h). "Mô phỏng có ích" khi S1 hoặc S2 có MAE < H(S0) ở cả 4 ô.
- Q2: so W2 với W1 ở mất gói 0%, cho TEST-in và TEST-out. Thời gian báo trước là trung vị trên các nút phát hiện được; W2 cần lớn hơn W1 ít nhất 1 h. Nếu W2 không phát hiện nút nào thì không đạt. Nếu W1 không phát hiện nút nào mà W2 có thì đạt điều kiện này. Thêm hai điều kiện: tỷ lệ phát hiện ≥ W1, báo giả/30 ngày ≤ W1. Nhóm không có nút phá hủy → `NOT_EVALUABLE`. So sánh thêm W2b với W1 và W2 với W2b theo cùng cách, chỉ để mô tả.
- Verdict tính tự động, ghi trong `m12_7_summary.csv` và `m12_7_gate_result.json`. Verdict không phải gate.

## D17. Giai đoạn chạy và tệp thêm

- `--stage dev` chỉ in ra (seed dev). `--stage devfull` chạy thử toàn bộ đường ống trên seed dev, ghi vào thư mục tạm ngoài `results/`. Ở `devfull`, nửa TEST thật không được dùng: nửa TRAIN được chia 70/30 thành TRAIN/TEST giả.
- `--stage sim` ghi `m12_7_sim_params.csv`, `m12_7_realism.csv`, `m12_7_noise_estimates.csv`, `m12_7_sim_nodes.parquet`, `m12_7_sim_check.json`, `m12_7_sim_run_log.txt`, và không fit mô hình nào.
- `--stage full` chạy lại phần sim, rồi ghi thêm `m12_7_threshold_sweep_val.csv`, `m12_7_run_log.txt` và các tệp ở plan mục 8. Sau đó sao mọi tệp trừ parquet sang `artifacts/results/m12_7/` và gate sang `artifacts/gates/`.
- Hình ví dụ phá hủy dùng nút TEST-in phá hủy có chỉ số nhỏ nhất.

## D18. Nơi chạy

Máy local của Quynh: Windows 11, `.venv`, Python 3.12, scikit-learn 1.8.0, pandas 3.0.2, numpy 2.4.4, pyarrow 25.0.1, matplotlib 3.10.8. Chi tiết ghi trong `m12_7_environment.json`.

## D19. Gate R vòng 1: glitch là đợt lệch có độ dài, không phải nhọn một ô (`SIM_ROUND = 1`)

Ghi sau lần chạy `--stage sim` chính thức đầu tiên (vòng 0, commit `aeacdc9`), trước lần chạy lại. Vòng 0: G1, G2 PASS; tỷ lệ phá hủy TRAIN + VAL 0,500 (PASS; TRAIN 12, VAL 4, TEST-in 4, TEST-out 2); gate R FAIL ở đúng hai mục: ACF trễ 1 của hiệu ở 20 cm (−0,471, cần ≥ −0,468 theo Node2) và 40 cm (−0,398, cần ≥ −0,314). Chưa fit mô hình nào, chưa có chỉ số TEST nào.

Chẩn đoán chỉ trên nửa TRAIN: trong các đoạn ổn định, sau một bước nhảy ≥ 3 điểm, khoảng một nửa số lần mức đo không về lại trong 2 h; những lần về lại kéo dài 1–11 ô. Glitch một ô (D6) tạo cặp hiệu (+J, −J) liền nhau nên kéo ACF xuống quá thấp.

Thay đổi: mỗi glitch là một đợt lệch ±(3 + Exp(TB − 3)) kéo dài L ô, L ~ Geometric (≥ 1). Trung bình L ước lượng một lần, gộp mọi node và độ sâu, trên nửa TRAIN: sau bước nhảy, đếm số ô tới khi mức đo về trong ±1 điểm của mức trước bước nhảy. Chưa về sau 11 ô là kiểm duyệt phải (chỉ xét bước nhảy còn đủ 12 ô trong cửa sổ). MLE hình học có kiểm duyệt: TB = (tổng L quan sát + 11 × số bị kiểm duyệt) / số quan sát. Tỷ lệ bắt đầu glitch p, phân phối độ lớn, nền AR(1) và mọi tham số khác giữ nguyên. Hydrology và biến dạng được rút trước phần cảm biến, nên t_f và tỷ lệ phá hủy không đổi.

Kiểm trên seed dev trước khi commit: ACF 20 cm −0,047, 40 cm −0,114 (đạt). Mục `AMBIGUOUS_100` ở 40 cm vẫn FAIL trên seed dev (0,016) như ở vòng 0 dev; ở vòng 0 chính thức mục này đạt.
