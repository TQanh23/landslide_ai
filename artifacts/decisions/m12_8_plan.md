# m12_8 plan: cảnh báo trạng thái nguy hiểm bằng độ ẩm dự báo, ngưỡng tương đối theo nền của từng nút, trên nút ảo mới

Ngày: 2026-10-20. Plan này được commit và mở PR trước khi viết code m12_8 và không sửa sau khi commit. Deviation ghi vào `artifacts/decisions/m12_8_deviations.md`, commit trước khi chạy tiếp. Base: `main` tại `20cfcaa`. Prototype thử nghiệm; không tuyên bố vận hành (invariant 5). Không sửa `src/iot/quality/thresholds.py`, M11, m12_1–m12_7 (kể cả `run_m12_7_forecast_warning.py`) và kết quả của chúng.

Provenance: mọi dữ liệu và sự kiện trong m12_8 là `SIMULATED_SENSOR`. Tham số nhiễu của bộ mô phỏng vẫn ước lượng từ nửa TRAIN Pukrongta (`THIRD_PARTY_SENSOR`) như m12_7. m12_8 không đọc nửa TEST Pukrongta.

## 0. Vì sao có m12_8

m12_7 (`20cfcaa`) ra Q2 `NOT_EARLIER`, nhưng phép thử không phân biệt được W1 và W2. Lý do: luật chọn ngưỡng (m12_7 D11) cho θ_alarm = 100 ở W1, W2, W2b, nên W1 và W2 không phát hiện lần phá hủy nào. Chẩn đoán sau khi có kết quả m12_7, chỉ mô tả:
1. **Sai đích.** Với v ∝ exp(D/D₀) (m12_7 D2), khi θ₆₀ thật đã vượt θ_crit thì D tự tăng tới phá hủy. Ước lượng từ `m12_7_sim_params.csv`: ngay cả khi đất bão hòa, ở 13/22 nút phá hủy, thời gian từ lúc vượt θ_crit đến lúc sạt dài hơn 72 h. Vì vậy bộ báo theo độ ẩm thường bật trước cửa sổ [t_f − 72 h, t_f) và bị tính là báo giả. Dự báo 6 h không thể đổi điều đó. Thời điểm sạt là việc của góc nghiêng; độ ẩm báo **trạng thái nguy hiểm**.
2. **Ngưỡng tuyệt đối.** Offset ±10, lắp lại cảm biến ±40 và θ_crit tương đối theo bão hòa (m12_7 D1) làm mức đo lúc nguy hiểm khác nhau rất nhiều giữa các nút. Ví dụ SIM32: θ₆₀ thật ≈ 71, cảm biến đọc ≈ 95. Một ngưỡng chung không dùng được, và điều này mâu thuẫn với lý do bộ dự báo bỏ mức tuyệt đối.
3. **Luật chọn ngưỡng.** Khi nút bỏ sót tính 0 h, trung vị thường bằng 0; luật hòa "chọn ngưỡng cao hơn" khi đó đẩy ngưỡng lên 100.

m12_8 sửa ba điểm này. Vì các lựa chọn dưới đây được đưa ra **sau khi xem kết quả m12_7**, m12_8 đánh giá trên **nút ảo VAL và TEST mới** (seed chưa dùng). Kết quả m12_7 giữ nguyên và được báo cùng m12_8 như vòng thứ nhất.

**Không đổi so với m12_7:** bộ mô phỏng (`SIM_ROUND = 1`, mọi khoảng tham số ở m12_7 D3, D19), 24 nút ảo TRAIN (`3000 + i`, i = 0–23), bộ dự báo H nguồn S1 (6 h, 60 cm), P1, mất gói (m12_7 D12). Bộ mô phỏng không đổi, nên H không cần fit trên dữ liệu khác và Q1 không cần chấm lại trên TEST Pukrongta (đã xem ở m12_7). Vì vậy m12_8 **không** chỉnh mức độ ẩm của bộ mô phỏng cho gần Pukrongta: việc đó đổi dữ liệu huấn luyện S1 và buộc phải nhìn lại TEST thật. Chênh lệch mức được ghi là giới hạn.

Câu hỏi:
- **Q2′:** cảnh báo theo độ ẩm dự báo 6 h có báo trạng thái nguy hiểm (θ₆₀ thật vượt θ_crit) sớm hơn cảnh báo theo độ ẩm đo, khi cả hai dùng ngưỡng tương đối theo nền của từng nút, mà không tăng báo giả không? Phần lợi đến từ AI (W2) hay từ việc ngoại suy (W2b)?
- **Q3 (mô tả):** trên nút phá hủy, cảnh báo độ ẩm cho thêm bao nhiêu thời gian trước khi sạt so với cảnh báo góc nghiêng?

## 1. Nút ảo

Hàm `simulate_node(i, seed_base, nr)` của m12_7, gọi không sửa (nhóm theo chỉ số i như m12_7: 24–31 VAL, 32–39 TEST-in, 40–47 TEST-out, trong đó 40–43 thoát nước chậm và 44–47 nhanh).
- TRAIN: i = 0–23, `seed_base = 3000` (giống hệt m12_7; kiểm bằng G2).
- VAL (16 nút): i = 24–31 với `seed_base` ∈ {5000, 6000}.
- TEST-in (24 nút): i = 32–39 với `seed_base` ∈ {5000, 6000, 7000}.
- TEST-out (24 nút): i = 40–47 với `seed_base` ∈ {5000, 6000, 7000}.

Seed 5000–7047 chưa dùng ở m12_7 (3000–3047, dev 9000+). Tên nút: `SIM{seed_base + i}`. Số sự kiện và số phá hủy của TEST chỉ ghi log trước khi chấm.

## 2. Sự kiện đích: vào trạng thái nguy hiểm

Trên θ₆₀ thật (bộ cảnh báo không thấy):
- **Đợt nguy hiểm** là chuỗi ô liên tục có θ₆₀ ≥ θ_crit. Hai đợt cách nhau < 24 h được gộp.
- **Sự kiện** là ô bắt đầu t_c của một đợt. Khoảng nguy hiểm của sự kiện là [t_c, t_e), với t_e là ô kết thúc đợt (hoặc t_f, hoặc cuối chuỗi).
- Sự kiện có t_c < 48 h (chưa đủ nền, mục 3) bị loại và ghi số lượng.

## 3. Bộ cảnh báo (ngưỡng tương đối)

Đầu vào hợp lệ như m12_7 D9: ô bị R0 gắn cờ thành NaN; không hợp lệ thì giữ trạng thái gần nhất; trước ô hợp lệ đầu tiên thì không báo.

**Chuỗi đã bù bước nhảy x̃₆₀.** Giữa hai ô hợp lệ liên tiếp của x₆₀ (có thể cách nhau một khoảng mất), một bước |Δ| ≥ J = 10 điểm được coi là lắp lại cảm biến hoặc glitch, và bị trừ khỏi mọi ô sau đó: x̃₆₀ = x₆₀ − tổng các bước nhảy như vậy tính tới t. Chọn J = 10 vì p99 của |Δ| một bước ở 60 cm trên nửa TRAIN Pukrongta là 1–2 điểm. Một glitch có cả bước lên và bước về nên tự triệt tiêu.

**Nền b(t)** = trung vị x̃₆₀ trên các ô hợp lệ trong (t − 7 ngày, t − 24 h]. Cần ít nhất 144 ô hợp lệ; nếu không, b(t) = NaN (ô không hợp lệ).

**Bộ cảnh báo:**
- W1 đo: x̃₆₀(t) − b(t) ≥ ρ.
- W2 AI: x̃₆₀(t) + Δ̂₆₀(t, 6 h) − b(t) ≥ ρ. Δ̂ từ H nguồn S1 của m12_7, fit lại y hệt (cùng 24 nút TRAIN, cùng `random_state = 17`), với đặc trưng tính trên chuỗi đo đã đặt NaN như m12_7 D9 (không bù bước nhảy, để khớp lúc huấn luyện).
- W2b ngoại suy: như W2, Δ̂ = 6·(x̃₆₀(t) − x̃₆₀(t − 6)).
- W3 góc nghiêng: như m12_7, |tilt(t) − tilt(t − 24 h)| ≥ τ. Chỉ dùng cho Q3.

## 4. Chỉ số

Đợt báo như m12_7 D10 (bắt đầu khi bật, kết thúc sau 6 h im).
- **Phát hiện một sự kiện:** có đợt báo chồng lên [t_c − 24 h, t_c + 6 h].
- **Thời gian báo trước** = t_c − max(lúc bắt đầu đợt báo, t_c − 24 h), tính bằng giờ, nằm trong [−6, 24]. Đợt bật từ trước t_c − 24 h và kéo dài vào cửa sổ được tính 24 h, không phải báo giả.
- **Báo giả:** đợt báo không chồng lên khoảng [t_c − 24 h, t_e + 24 h) nào. Báo hai số: số đợt báo giả/30 ngày, và tỷ lệ thời gian đang báo ngoài các khoảng đó (thời gian báo giả). Số thứ hai chặn bộ báo bật liên tục: bộ đó có ít đợt nhưng thời gian báo giả lớn.
- Mọi số liệu tính gộp theo nhóm (VAL, TEST-in, TEST-out).

## 5. Chọn ngưỡng trên 16 nút VAL

Lưới ρ ∈ {1, 2, …, 40} điểm; τ ∈ {0,05; 0,10; …; 5,00}°.
- **Ràng buộc:** báo giả ≤ 0,5 đợt/30 ngày **và** thời gian báo giả ≤ 5%.
- **Thứ tự ưu tiên:** tỷ lệ phát hiện lớn nhất; rồi trung vị thời gian báo trước lớn nhất (trên sự kiện phát hiện được); rồi báo giả/30 ngày thấp hơn; rồi ngưỡng cao hơn.
- **Không ngưỡng nào thỏa:** chọn báo giả/30 ngày nhỏ nhất, rồi theo thứ tự trên, và ghi cờ `no_feasible`.
- W3 chọn với sự kiện đích là phá hủy theo đúng chỉ số m12_7 (cho Q3).

Ngưỡng ghi ra `m12_8_warning_thresholds.json` trước dòng log "TEST warning evaluation starts". Không chỉnh tham số nào của bộ cảnh báo (J, cửa sổ nền, ρ, cửa sổ sự kiện) sau khi xem VAL, ngoài việc chọn ρ, τ theo luật trên. Seed dev `9000 + i` chỉ dùng để kiểm code chạy đúng, không dùng để chọn bất kỳ tham số nào ở plan này.

## 6. Quy tắc diễn giải (chốt trước)

**Q2′.** Chấm trên TEST-in và TEST-out riêng, mất gói 0%. W2 được gọi là "báo trạng thái nguy hiểm sớm hơn nhờ dự báo" khi **cả hai** nhóm đạt **cả ba** điều kiện:
1. Trung vị của hiệu cặp (lead_W2 − lead_W1), trên các sự kiện cả hai cùng phát hiện, ≥ 1 h.
2. Tỷ lệ phát hiện của W2 ≥ W1.
3. Báo giả/30 ngày của W2 ≤ W1 + 0,1, và thời gian báo giả của W2 ≤ W1 + 1 điểm %. Dung sai đặt trước, vì ở m12_7 một đợt báo giả đơn lẻ đã đổi số này 0,09.

Nhóm có < 5 sự kiện mà cả hai cùng phát hiện thì ghi `NOT_EVALUABLE`. So W2 với W2b theo cùng quy tắc: "phần lợi là của AI" khi W2 đạt so với W2b. Khoảng tin cậy bootstrap 95% của trung vị hiệu cặp (2000 lần lấy lại theo sự kiện, `rng(17)`) chỉ để mô tả. Mất gói 20% (5 seed, m12_7 D12) chỉ để mô tả, dùng lại ngưỡng VAL.

**Q3 (mô tả, không verdict).** Trên nút TEST phá hủy: thời gian từ lúc W1, W2 bắt đầu báo đợt chứa sự kiện cuối cùng trước t_f đến t_f, so với thời gian báo trước của W3 (chỉ số m12_7). Bài báo dùng phần này để tách vai trò: độ ẩm báo trạng thái nguy hiểm, góc nghiêng báo thời điểm.

## 7. Giới hạn (chốt trước)

- Mọi số đo của m12_8 là trên kịch bản mô phỏng; không phải số đo thực địa và không chứng minh năng lực cảnh báo.
- Sự kiện đích được định nghĩa bằng θ_crit của chính bộ mô phỏng; W1, W2 đo cùng đại lượng đó (có nhiễu). Kết quả cho biết dự báo 6 h có giúp báo sớm hơn trong bộ mô phỏng này hay không, không hơn.
- Các lựa chọn ở mục 2–6 được đưa ra sau khi xem m12_7; m12_8 dùng nút mới để kết quả không bị ảnh hưởng bởi những gì đã xem, nhưng không thể coi m12_8 là độc lập hoàn toàn với m12_7. Báo cáo ghi rõ.
- Mức độ ẩm của nút ảo thấp hơn Pukrongta (m12_7 report); gate R chỉ so hiệu một bước. Bài báo so phân bố hiệu, không đặt hai chuỗi mức cạnh nhau như bằng chứng giống thật.
- Báo đúng kết quả như ra, kể cả khi W2 không sớm hơn.

## 8. Gate

- G1 SHA256 đầu vào Pukrongta khớp m12_2 (chỉ nửa TRAIN được dùng, cho ước lượng nhiễu).
- G2 Tái lập: sinh mọi nút hai lần, bằng nhau NaN-aware; 24 nút TRAIN cho đúng các hàng của `artifacts/results/m12_7/m12_7_sim_params.csv` (so mọi cột số, NaN-aware).
- G3 `pytest tests/` và `scratch/test_src_imports.py` pass.
- G4 Không rò rỉ: H chỉ fit trên 24 nút TRAIN; ngưỡng chỉ chọn trên VAL và ghi trước TEST (thứ tự log); không gọi đánh giá trên TEST Pukrongta; seed VAL/TEST không trùng seed m12_7.
- G5 `src/iot/quality/thresholds.py` không đổi; mọi file mới hoặc đổi so với `20cfcaa` chứa `m12_8`; file m12_7 không đổi.
- G6 Provenance: mọi bảng có cột `provenance` (chỉ `SIMULATED_SENSOR`) và `train_source`.

## 9. Đầu ra

- Code: `experiments/iot/m12/run_m12_8_relative_warning.py`, import `run_m12_7_forecast_warning` (không chép, không sửa).
- `results/m12_8/`: `m12_8_events.csv` (sự kiện theo nút), `m12_8_threshold_sweep_val.csv`, `m12_8_warning_thresholds.json`, `m12_8_warning_events.csv` (mỗi sự kiện × bộ báo: phát hiện, thời gian báo trước), `m12_8_warning_summary.csv`, `m12_8_warning_loss.csv`, `m12_8_failure_descriptive.csv` (Q3), `m12_8_gate_result.json`, `m12_8_environment.json`, `m12_8_experiment_config.json`, `m12_8_run_log.txt`, `m12_8_report.md` (tối đa 2 trang), hình: một nút TEST-in có sự kiện (nút có tên nhỏ nhất, chọn theo quy tắc) với x̃₆₀, b(t), ngưỡng và lúc bật W1/W2/W3; phân bố hiệu cặp lead_W2 − lead_W1.
- Bản sao: `artifacts/gates/`, `artifacts/results/m12_8/`, `reports/m12_8_report.md`.

## 10. Lịch

20/10 commit plan; 21/10 viết code, chạy (máy local, như m12_7 D18), báo cáo; 22/10 viết lại phần kết quả bài AI4CONS (m12_7 Q1 + m12_8 Q2′, Q3).
