# m12_8 deviations

Plan: `artifacts/decisions/m12_8_plan.md` (`013fcbb`, merge PR #7). File này được ghi ngày 2026-10-21, sau khi viết code nhưng trước lần chạy chính thức đầu tiên (`--stage full`, seed VAL/TEST 5000–7047). Code: `experiments/iot/m12/run_m12_8_relative_warning.py`.

Các mục dưới đây chỉ làm rõ những điểm plan chưa nói rõ; không mục nào đổi tham số đã chốt ở plan (J, cửa sổ nền, lưới ρ và τ, cửa sổ sự kiện, ràng buộc, dung sai).

Code đã được chạy thử bằng `--stage dev` và `--stage devfull`, với VAL/TEST trên seed dev `9000 + i` và TRAIN là `3000 + i` như m12_7. Hai lần chạy này chỉ để kiểm code chạy đúng. Không mục nào dưới đây được quyết định hay sửa sau khi xem kết quả trên seed dev. Ở `devfull`:
- G1, G2, G3, G6 PASS;
- G4 FAIL, như dự kiến: seed dev 9024–9047 trùng seed dev của m12_7;
- G5 FAIL vì hai file scratch nói ở D15.

## D1. Tên nút, seed, so với m12_7

`m7.simulate_node(i, seed_base, nr)` được gọi không sửa. Nhóm và khoảng tham số đi theo chỉ số i, như m12_7: TEST-out có mưa ×1,5; nút 40–43 thoát nước chậm, 44–47 nhanh. Sau lệnh gọi, tên nút (`node` và `params["node_id"]`) được đặt thành `SIM{seed_base + i}`, áp cho cả 24 nút TRAIN (SIM3000–SIM3023).

G2 có hai phần:
- Sinh mọi nút hai lần; hai lần bằng nhau NaN-aware (`m7.same_sim`).
- Hàng TRAIN của `m12_8_sim_params.csv` bằng `artifacts/results/m12_7/m12_7_sim_params.csv` ở mọi cột trừ `node_id`, kể cả cột chuỗi (lắp lại, kẹt 100, mất nhiều ngày). Hai CSV được đọc với `float_precision="round_trip"`, nên phép so là bằng nhau tuyệt đối.

## D2. Nhiễu và dữ liệu Pukrongta

Nhiễu được ước lượng lại bằng `m7.prepare_real` và `m7.estimate_noise`, đúng như m12_7 D6. File thô Pukrongta được đọc toàn bộ, vì cần cho SHA256 và cho lưới 10 phút (TRAIN là 50% ô lưới đầu). Chỉ các ô nửa TRAIN đi vào tính toán. Khoảng nhiễu ước lượng được phải bằng `noise_ranges` trong `artifacts/results/m12_7/m12_7_sim_check.json` (so tuyệt đối); điều này ghi ở G1.

Trước mọi bước, `m7.forecast_eval` được thay bằng một hàm raise ngay khi được gọi. Vì vậy, nếu có bất kỳ đánh giá nào trên nửa TEST Pukrongta, lần chạy sẽ dừng (G4).

## D3. H và Δ̂

- Chỉ fit h = 36 ô (6 h): `m7.fit_models` trên `m7.pairs` của 24 nút TRAIN, ba HGB, dùng model độ sâu 60 cm. Mỗi độ sâu là một HGB độc lập, nên model 60 cm giống m12_7. Kiểm thêm: số cặp phải bằng 40 294 như bản ghi G4 của m12_7.
- Δ̂ tính như phần W2 trong `m7.scores`: ô bị R0 gắn cờ thành NaN, đặc trưng `m7.features` lấy trên chuỗi đó, rồi predict ở các ô 60 cm hợp lệ.
- Δ̂ không bị kẹp. Điểm của W1, W2, W2b là đại lượng tương đối so với b(t), nên cũng không kẹp vào [0, 100].

## D4. Chuỗi x̃₆₀

- Ô hợp lệ là ô 60 cm không bị `racd.layer0` gắn cờ (NaN, 0, ngoài [0, 100]). Ô `AMBIGUOUS_100` vẫn hợp lệ, như W1 của m12_7.
- Với các ô hợp lệ v₀ < v₁ < …, đặt Δₖ = x(vₖ) − x(vₖ₋₁). C(vₖ) là tổng các Δⱼ có |Δⱼ| ≥ 10, với j ≤ k.
- x̃ = x − C trên ô hợp lệ, NaN ở ô khác.

## D5. Nền b(t)

b(t) là trung vị của x̃ trên các ô t − 1007 … t − 144, tức cửa sổ (t − 1008, t − 144] dài 864 ô, chỉ tính ô không NaN. Cần ít nhất 144 ô hợp lệ; nếu không, b(t) = NaN. Cài đặt: `rolling(864, min_periods=144).median()` rồi dịch 144 ô. Kết quả được kiểm với cách tính trực tiếp trong `logic_checks()`.

## D6. Điểm và trạng thái báo

- W1 = x̃(t) − b(t).
- W2 = x̃(t) + Δ̂(t) − b(t).
- W2b = x̃(t) + 6·(x̃(t) − x̃(t − 6)) − b(t). "t − 6" là đúng ô cách 6 ô, không phải ô hợp lệ thứ 6 về trước.
- Điểm là NaN khi thiếu bất kỳ thành phần nào.
- W3 = `m7.scores(...)["W3"]`, không đổi.
- Trạng thái báo dùng `m7.alarm`: báo khi điểm ≥ ngưỡng; ô NaN giữ trạng thái gần nhất; trước ô hợp lệ đầu tiên thì không báo.

## D7. Sự kiện

- Trên θ₆₀ thật (chuỗi đã cắt ở t_f), mỗi chuỗi ô liên tục có θ₆₀ ≥ θ_crit là một đợt [a, b), với b exclusive.
- Hai đợt liên tiếp được gộp khi a_sau − b_trước < 144. Đợt gộp cho t_c = a và t_e = b ≤ n.
- Sự kiện có t_c < 288 bị loại. Sự kiện bị loại là trung tính:
  - không tính vào phát hiện;
  - khoảng [t_c − 144, t_e + 144) của nó vẫn được trừ khỏi phần tính báo giả, vì đó vẫn là trạng thái nguy hiểm thật.

## D8. Đợt báo, phát hiện, báo giả

- Đợt báo bắt đầu như m12_7 D10 (`m7.episode_starts`): ô báo mà 36 ô trước đó không có ô báo nào. Đợt chiếm [s, ô báo cuối cùng trước đợt kế tiếp].
- Phát hiện: có đợt chồng lên cửa sổ đóng [t_c − 144, t_c + 36], cửa sổ cắt theo [0, n − 1].
- Thời gian báo trước = (t_c − max(s, t_c − 144))/6, với s là ô bắt đầu của đợt chồng sớm nhất.
- Báo giả là đợt không chồng lên khoảng [t_c − 144, t_e + 144) của bất kỳ sự kiện nào, kể cả sự kiện bị loại (D7).
- Thời gian báo giả = Σ ô đang báo nằm ngoài hợp các khoảng đó / Σ ô nằm ngoài hợp các khoảng đó, gộp mọi nút trong nhóm. Theo nghĩa đen của plan mục 4, các ô báo của một đợt bắt đầu trước t_c − 24 h cũng tính vào thời gian báo giả, dù đợt đó không phải báo giả.
- Báo giả/30 ngày = tổng số đợt báo giả / tổng số ngày lưới × 30.

## D9. Chọn ngưỡng

**W1, W2, W2b**
- Ràng buộc: báo giả/30 ngày ≤ 0,5 và thời gian báo giả ≤ 0,05.
- Chọn theo khóa (tỷ lệ phát hiện, trung vị thời gian báo trước trên sự kiện phát hiện được, −báo giả/30 ngày, ngưỡng), lấy lớn nhất. Trung vị NaN tính là −∞; tỷ lệ phát hiện NaN tính là −1.
- Không ngưỡng nào thỏa: trong các ngưỡng có báo giả/30 ngày nhỏ nhất, chọn theo cùng khóa, và ghi `no_feasible`.

**W3**
- Dùng chỉ số m12_7 (`m7.run_detector`, `m7.aggregate`; đích là phá hủy, cửa sổ [t_f − 72 h, t_f)).
- Chỉ có ràng buộc báo giả/30 ngày ≤ 0,5, vì chỉ số m12_7 không có thời gian báo giả.
- Thứ tự ưu tiên và luật dự phòng như trên, với trung vị thời gian báo trước trên các nút phát hiện được.

## D10. Q2′

- Hiệu cặp lead_a − lead_b chỉ tính trên các sự kiện không bị loại mà cả hai bộ cùng phát hiện.
- Verdict tính cho W2 so với W1 ("sớm hơn nhờ dự báo") và W2 so với W2b ("phần lợi là của AI"). W2b so với W1 chỉ để mô tả.
- Nhóm có < 5 cặp ghi `NOT_EVALUABLE`. Verdict chung:
  - `EARLIER` khi cả hai nhóm đạt cả ba điều kiện;
  - `NOT_EVALUABLE` khi có nhóm không đánh giá được;
  - `NOT_EARLIER` trong các trường hợp còn lại.
- Các phép so là nghiêm ngặt như ghi ở plan (≥, ≤ với dung sai), không thêm sai số làm tròn.
- Bootstrap dùng `default_rng(17)` tạo mới cho mỗi cặp (so sánh, nhóm), 2000 lần lấy lại theo sự kiện. Khoảng tin cậy theo phân vị 2,5–97,5% của trung vị.

## D11. Mất gói 20%

`m7.overlay_loss` (m12_7 D12) được gọi trên bản sao nông của nút có `"i"` = seed của nút (`seed_base + i`). Mặt nạ mất gói vì vậy là rng([seed mất gói, seed nút]). Nếu giữ i, các nút cùng i nhưng khác `seed_base` sẽ dùng chung một mặt nạ.

Sự kiện vẫn lấy từ θ thật của nút gốc. Ngưỡng dùng lại từ VAL. Báo trung bình ± độ lệch chuẩn qua 5 seed; phần này chỉ để mô tả.

## D12. Q3

Trên mỗi nút TEST phá hủy, sự kiện cuối là sự kiện có t_c lớn nhất. Với W1 và W2, lấy đợt báo phát hiện sự kiện đó (đợt chồng sớm nhất, D8), với ô bắt đầu s. Thời gian tới phá hủy = (t_f − s)/6 h, không chặn ở 24 h.

Cột lý do khi không tính được: `no_event`, `event_excluded` hoặc `missed`. Ghi kèm:
- thời gian nguy hiểm trước sạt (t_f − t_c)/6;
- W3: phát hiện hay không, và thời gian báo trước theo chỉ số m12_7 (`m7.score_node`).

## D13. Tệp thêm và hình

Tệp thêm ngoài plan mục 9:
- `m12_8_sim_params.csv`: 88 nút, dùng cho G2;
- `m12_8_warning_nodes.csv`: mỗi nút × bộ báo: số đợt, đợt báo giả, ô báo giả, ô ngoài khoảng, số bước nhảy đã bù;
- `m12_8_sim_nodes.parquet`: chuỗi các nút VAL/TEST gồm x̃, b, Δ̂, θ thật; không chép sang `artifacts/`.

Hình:
- `m12_8_fig_example`: nút TEST-in có tên nhỏ nhất và có ít nhất một sự kiện không bị loại; dùng sự kiện không bị loại đầu tiên; cửa sổ [t_c − 5 ngày, min(t_e + 2 ngày, n)).
- `m12_8_fig_paired_lead`: phân bố lead_W2 − lead_W1 theo nhóm TEST.

## D14. Giai đoạn chạy

- `--stage dev`: VAL/TEST với seed dev `9000 + i` (một nút cho mỗi i); chỉ in số sự kiện.
- `--stage devfull --out <thư mục ngoài results/>`: chạy toàn bộ đường ống trên seed dev, không chép sang `artifacts/`.
- `--stage full`: lần chạy chính thức; chép mọi tệp trừ parquet sang `artifacts/results/m12_8/`, và gate sang `artifacts/gates/`.

Mỗi giai đoạn chạy `logic_checks()` trước, giống `m7.physics_checks`: các assert trên mảng tổng hợp cho D4, D5, D7, D8, D9.

## D15. Nơi chạy, G5

Lần chạy chính thức chạy trên máy local của Quynh, cùng môi trường với m12_7 D18; chi tiết ở `m12_8_environment.json`.

Hai file chưa track, không thuộc m12_8 (`scratch/export_lsa2_merged_csv.py`, `scratch/export_yenbai_001_daily_csv.py`), được chuyển tạm ra ngoài repo trước lần chạy chính thức và trả lại sau đó (Quynh quyết định 2026-10-21). Cách này giữ G5 đúng như plan, không thêm ngoại lệ. Sửa `README.md` và `config/project.yaml`, nếu có, làm sau lần chạy.
