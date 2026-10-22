# m12_15 deviations

Plan: `artifacts/decisions/m12_15_plan.md` (`9514b61`), `m12_15_plan_addendum.md` (`ef57b60`), `m12_15_plan_addendum2.md` (`54dc888`); addendum 2 được ưu tiên, rồi addendum 1, rồi plan. File này được ghi ngày 2026-10-22, sau khi viết code và chạy thử, nhưng **trước lần chạy chính thức đầu tiên** (`--stage full`).

Code: `experiments/iot/m12/run_m12_15_deep_baselines.py`. Code import `run_m12_11_local_training` (và qua nó m12_7, m12_8, m12_9, m12_10), không chép và không sửa các file đó.

Code đã được chạy thử bằng `--stage smoke` và `--stage dev`. Cả hai dùng seed dev `9000 + i`, chỉ mưa 2017–2018, không đọc tệp GPM 2010–2016, và ở TSTR chỉ dùng nửa TRAIN thật (`m7.prepare_real(..., pipeline_test=True)`). Không tham số hay quy tắc nào được chọn hoặc đổi sau khi xem kết quả dev; chỉ sửa lỗi code (D-list cuối file).

## Môi trường và nhánh

- **D1. Nhánh và base.** PR #18 đã merge, nên code viết trên `main` tại `22dab59`, nhánh `m12_15`. G5 dùng base của plan, `4fd6925`; mọi file đổi từ base phải chứa `m12_15` trong tên. Hai tệp `scratch/export_*.py` chưa track có từ trước được bỏ qua như m12_9–m12_11.
- **D2. Thư viện.** torch `2.11.0+cu126` đã có sẵn trong `.venv`, nên không cài thêm; chỉ chạy CPU (`device = cpu`, 4 luồng, `torch.use_deterministic_algorithms(True)`). xgboost `3.2.0`, lightgbm `4.7.0`, scikit-learn `1.8.0`, scipy `1.17.1`. Phiên bản ghi trong `environment.json`.
- **D3. Stage.**
  - `smoke` (thêm, không có trong plan): seed dev, mô hình chuỗi 1 epoch và 1 seed. Chỉ để gỡ lỗi code; ghi vào `results/m12_15_smoke/`, không báo cáo.
  - `dev`: seed dev `9000 + i`, năm 2017–2018 (như m12_11 D15), đúng cấu hình huấn luyện chính thức, và G7. Ghi vào `results/m12_15_dev/`, không chép sang `artifacts/`.
  - `full`: lần chạy chính thức, ghi `results/m12_15/`, rồi `mirror()`.
  - TRAIN-M và TRAIN-G ở dev giống hệt full (seed `3000 + i`, mưa 2017–2018), nên thời gian huấn luyện ở dev bằng ở full.

## Dùng lại hàm m12_11

- **D4. Danh sách bộ cảnh báo.** `m11.select_thresholds` và `m11.evaluate` lặp qua biến toàn cục `m11.DETECTORS`. Script gán lại `m11.DETECTORS` lúc chạy thành W1, W2b và 18 bộ W2 (6 mô hình có bộ cảnh báo × 2 nguồn: HGB, RF, Ridge, XGB, LGBM, MLP, LSTM, GRU, TCN). File m12_11 không đổi; cách làm giống m12_11 gán lại `m7.forecast_eval`. Ngưỡng của từng bộ không phụ thuộc bộ khác, nên W1, W2b và 6 bộ W2 của m12_11 phải ra đúng ngưỡng cũ (G2).
- **D5. Mô hình chuỗi không qua được `m11.scores` và `m11.forecast_mae`**, vì `predict` cần cả nút. Script có ba hàm riêng:
  - `seq_dhat`: Δ̂ của LSTM, GRU, TCN ở mọi t mà 60 cm hợp lệ sau che R0, trung bình các seed.
  - `scores15`: gọi `m11.scores` không sửa (W1, W2b, W3, W2 của mô hình bảng), rồi thêm W2 chuỗi = x̃₆₀ + Δ̂ − b, đúng công thức của m8.
  - `node_errors`: MAE theo nút cho mọi bộ dự báo, trên đúng cặp `m7.pair_t`. Code kiểm bảng này gộp lại bằng `m11.forecast_mae` cho mọi mô hình bảng (≤ 1e-9).
  - MLP 5 seed được gói trong lớp `SeedMean` có `predict` (trung bình 5 seed), nên đi qua `m11.scores`/`m8.delta_hat` như mô hình bảng.
- **D6. HGB, RF, Ridge** lấy từ `m11.fit_all` (fit lại). XGB, LGBM, HGB-L1 fit trên đúng `m7.pairs` của cùng nguồn. HGB-L1 được fit trên cả M và G (addendum 2 cần nguồn M cho TSTR); Q15c chỉ dùng nguồn G.

## Đầu vào và huấn luyện mô hình chuỗi

- **D7. Kênh.**
  - "Hợp lệ" của một độ sâu là qua lớp R0 (`~racd.layer0`: không NaN, không ≤ 0, không > 100), tức là cái bộ cảnh báo thấy được; nhãn sự thật không được dùng. Cờ hợp lệ của ô = 1 khi cả ba độ sâu hợp lệ.
  - Δ1 = x(t) − x(t−1) trên chuỗi đã che; thiếu một đầu thì Δ1 thiếu → 0. Ô đầu tiên của chuỗi có Δ1 thiếu.
  - Chuẩn hóa 6 kênh liên tục (Δ1 × 3, `since/144`, sin, cos giờ). `rbin` và cờ hợp lệ giữ 0/1. Trung bình và độ lệch chuẩn tính trên mọi ô có giá trị trong các cửa sổ 72 ô của cặp TRAIN (24 nút, có trọng số theo số cửa sổ chứa ô), không tính ô đệm và ô thiếu. Đích Δ chuẩn hóa bằng trung bình và độ lệch chuẩn trên các cặp TRAIN.
  - Cùng một biểu diễn (chuỗi đã che) dùng khi huấn luyện, khi chấm MAE và khi tính Δ̂ cho W2. Với cặp `m7.pair_t`, mọi ô t−18 … t+6 h là CLEAN nên không bị R0 che; code assert mọi t của cặp nằm trong tập t mà 60 cm hợp lệ.
- **D8. Early stopping.** Mô hình chuỗi fit trên cặp của nút TRAIN i = 0–18; loss early stopping là MSE trên đích chuẩn hóa ở cặp của nút i = 19–23; giữ trọng số epoch tốt nhất. Thứ tự batch xáo bằng `torch.Generator().manual_seed(seed)`; trọng số đầu và dropout theo `torch.manual_seed(seed)`. MLP dùng early stopping nội bộ của scikit-learn đúng như bảng plan (`validation_fraction=0.2` trên cặp TRAIN); quy tắc "nút i = 19–23" là của LSTM/TCN/GRU.
- **D9. TCN.** Tích chập nhân quả bằng đệm 0 bên trái; nhánh tắt của khối đầu dùng Conv1d 1×1 (8 → 32 kênh), các khối sau giữ nguyên; ReLU sau phép cộng dư (Bai và cộng sự, 2018); không dùng weight norm. Trường nhìn 61 ô được assert.
- **D10. Suy luận** theo lô 4096 chuỗi.

## Bảng so sánh và quy tắc

- **D11. Q15a** lấy trên MLP, LSTM, TCN như plan mục 5; GRU (addendum 1) được báo `BEATS_P0` để mô tả, không tính vào Q15a.
- **D12. Cột `seed`.** `mean` cho dự báo trung bình (MLP, LSTM, GRU, TCN); số seed cho từng thành viên; `17` cho mô hình một lần fit với `random_state=17` (HGB, RF, XGB, LGBM, HGB-L1); `-` cho P0, P1, Ridge, W1, W2b, W3, mưa và sự kiện.
- **D13. Chỉ số cảnh báo của P0 và P1.** W1 = x̃ + 0 − b chính là W2 với Δ̂ = 0 (P0), và W2b = x̃ + 6(x̃ − x̃₋₆) − b dùng đúng ngoại suy của P1. Bảng so sánh ghi chỉ số W1 ở dòng P0 và W2b ở dòng P1. HGB-L1 không có bộ cảnh báo (plan mục 4).
- **D14. Kiểm định.**
  - Wilcoxon: `scipy.stats.wilcoxon(..., alternative="two-sided")`, mặc định `zero_method="wilcox"`, `method="auto"`; 11 phép (P1 và 10 mô hình học được, nguồn G, MAE theo nút trên 48 nút, tập "all"); Holm tự viết.
  - Nemenyi tự tính: q₀.₀₅ = `studentized_range.ppf(0.95, 12, inf)/√2` = 3,268; CD = q·√(k(k+1)/(6N)). Không dùng thư viện ngoài. Trong sơ đồ CD, thanh đen nối các bộ có hạng trung bình cách nhau ≤ CD.
  - Hạng: `rankdata` (hạng trung bình khi bằng nhau) trong từng nút.
  - Bootstrap: lấy lại nút có hoàn lại trong từng nhóm (TEST-in, TEST-out, cả hai), 2000 lần, `default_rng(17)` mới cho mỗi mô hình × nhóm như `m9.cluster_boot`; thống kê là hiệu MAE gộp theo cặp.
- **D15. Bảng so sánh** có một dòng cho mỗi bộ dự báo × nhóm (TEST-in, TEST-out, ALL) × nguồn. Kiểm định chỉ ở nguồn G, nhóm ALL. Dòng nguồn M để mô tả (bảng phụ của addendum 1 mục 2). P0, P1 chỉ có một dòng mỗi nhóm (`train_source = -`).

## TSTR, thứ hạng

- **D16. TSTR.**
  - Sim: dùng đúng mô hình TRAIN-M đã huấn luyện (gồm thống kê chuẩn hóa của TRAIN-M), không huấn luyện lại.
  - Real: mọi mô hình fit lại trên cặp `m7.pairs` của nửa TRAIN chính nút đó. Mô hình chuỗi chuẩn hóa bằng cặp TRAIN của nút; mốc early stopping ở 80% số ô của nửa TRAIN: cặp fit nằm trọn trong 80% đầu, cặp early stopping nằm trọn trong 20% cuối (cặp vắt qua mốc bị bỏ). Nếu cặp early stopping < 200: không early stopping, fit trên mọi cặp TRAIN, đúng 30 epoch.
  - Đầu vào lúc chấm (cửa sổ 12 h, đặc trưng trễ 3 h) có thể lấy ô quá khứ thuộc nửa TRAIN; đó chỉ là đầu vào, không phải huấn luyện. G9 kiểm rằng mọi ô dùng khi huấn luyện, chuẩn hóa và early stopping đứng trước ô đầu của nửa TEST.
  - Hàng chấm trên dữ liệu thật có `provenance = THIRD_PARTY_SENSOR`, `rain_source = THIRD_PARTY_SENSOR:Pukrongta_raindrop`, `train_source` ∈ {`Sim`, `Real`, `-`}.
- **D17. Thứ hạng.** Thứ hạng thật: MAE gộp cặp của hai nút, nguồn Sim, P0 và P1 kèm vào. Thứ hạng mô phỏng: nguồn M, 24 nút TEST-in, chỉ cặp khô (`since ≥ 144`); nút không có cặp khô bị bỏ. Kendall τ là tau-b của `scipy.stats.kendalltau`.
- **D18. E1** được tóm lại từ `artifacts/results/m12_7/m12_7_realism.csv` (số chỉ số của nút mô phỏng TRAIN đạt quy tắc m12_7), không chạy lại.

## Bộ dữ liệu LEWS-Sim v0

- **D19. Cột.**
  - `rain_bin_mm` là lượng mưa đầu vào của ô (mm), không bị che khi mất gói; dùng `packet_lost` để che.
  - `packet_lost` = gói của ô bị mất (mọi kênh NaN).
  - `rain_source` = `MARKOV` hoặc `HISTORICAL_REMOTE_SENSING:GPM_IMERG_daily` đúng addendum 2 (các bảng CSV vẫn ghi `SIMULATED:markov_m12_7` như m12_10/m12_11).
  - `timestamp_utc` là đồng hồ mô phỏng bắt đầu 2025-01-01 00:00 UTC như m12_7; ngày thật của cửa sổ mưa nằm ở `rain_year` và `start_date` (bảng nút).
  - TRAIN-M có `rain_site` và `rain_year` rỗng.
- **D20. Nút TRAIN-M của bộ dữ liệu** sinh bằng `m10.make_node_vn(i, 3000, nr)` (giữ chuỗi mưa Markov), và được kiểm bằng `m7.same_sim` với nút `m8.make_node` dùng để huấn luyện. Cột chuỗi của bảng tham số nút được lưu dạng chuỗi ký tự.
- **D21. Datasheet** viết tiếng Việt, do script sinh (số dòng, seed, commit lấy từ lần chạy).

## Gate

- **D22. G2** kiểm thêm, và dừng trước TEST nếu lệch: số cặp TRAIN-M 40 294 và TRAIN-G 33 937 (m12_11); mọi ngưỡng trong `m12_11_thresholds.json` (cả 9 bộ, không chỉ W1, W2b, W2[G, HGB]); số sự kiện mọi tập; XGB/LGBM fit hai lần (so trên cặp VAL). MAE so với cả 24 dòng của `m12_11_forecast_mae.csv` (P0, P1 và 6 bộ H), vì addendum 1 mục 2 yêu cầu kiểm cả RF và Ridge.
- **D23. G5** kiểm thêm `satelite_data/data/` không đổi; file m12_7–m12_14 nhận diện bằng regex `m12_(7|…|14)` không có chữ số theo sau (để `m12_15` không bị nhầm).
- **D24. G7** chạy ở stage dev; lần chạy full đọc lại `results/m12_15_dev/m12_15_g7.json`.

## Hình

- **D25.** `fig_mae` (MAE gộp theo mô hình, TEST-in/TEST-out, đường P0), `fig_node_box` (MAE theo nút, đường trung vị P0), `fig_cd` (chỉ khi Friedman có ý nghĩa).

## Thời gian

- **D26. Phương án dự phòng thời gian không áp dụng; giữ 5 seed [17, 29, 41, 53, 67] cho LSTM, GRU, TCN.** Lần chạy dev (2026-10-22, máy local, CPU 4 luồng) mất 7 170 s:
  - mô hình bảng 199 s;
  - huấn luyện chuỗi 5 791 s (vòng seed đầu 1 257 s; trung bình dừng ở epoch 10–12, epoch tốt nhất 5–7);
  - suy luận và đánh giá trên 24 nút VAL/TEST dev khoảng 400 s;
  - TSTR 583 s.

  Lần chạy full huấn luyện trên đúng các nút TRAIN đó và suy luận trên 72 thay vì 24 nút (thêm khoảng 800–1 000 s). Ước tính full khoảng 8 200 s ≈ 2,3 h < 4 h.
- **D27. G7 ở dev: PASS.** LSTM nguồn G seed 17 huấn luyện hai lần cho dự báo giống hệt trên nút VAL dev `V11_9024` (1 768 ô, sai lệch lớn nhất 0,0 ≤ 1e-5).

- **D28. Lần chạy chính thức thứ nhất bị dừng tay.**
  - Lần chạy `--stage full` đầu tiên bắt đầu lúc 2026-10-22 11:17 UTC trên commit `293527b`.
  - Khoảng một phút sau, nó bị tạm dừng theo yêu cầu của Quynh, rồi tiến trình mất khi phiên làm việc kết thúc.
  - Lúc dừng, lần chạy mới qua G1 (PASS) và bước sinh 120 nút; số sự kiện khớp m12_11. Chưa fit xong mô hình nào, chưa chọn ngưỡng, chưa đánh giá TEST, và chưa ghi tệp nào vào `results/m12_15/`.
  - Lần chạy lại dùng đúng code đó, không sửa gì, và được tính là **lần chạy chính thức thứ hai**. Mọi bước đều tất định (G2, G7), nên lần chạy lại cho đúng kết quả mà lần thứ nhất lẽ ra cho.

## Lỗi code sửa sau khi chạy thử

Các lần chạy thử chỉ dùng nút dev và nửa TRAIN thật; không kết quả TEST chính thức nào được xem.
- **F1.** Ở dev (`pipeline_test`), nửa TEST giả của Node1 không có cặp hợp lệ nào, và `predict` của scikit-learn báo lỗi với mảng rỗng. TSTR giờ cho dự báo rỗng (MAE NaN) khi một nửa thật không có cặp. Ở lần chạy full, nửa TEST thật của cả hai nút đều có cặp (m12_7).
- **F2.** Đổi `float(loss)` thành `loss.item()` khi cộng loss theo epoch, để bỏ cảnh báo của torch. Giá trị không đổi.
- **F3.** Trước lần chạy thử đầu tiên (sửa khi đọc lại code): thành viên seed 17 của MLP từng có thể bị lấy nhầm làm "dự báo cuối", vì cây cũng mang nhãn seed `17`. Hàm `final()` giờ lấy `mean` cho MLP, LSTM, GRU, TCN và `-`/`17` cho mô hình còn lại.
- Nhánh so MAE với m12_11 (`m11_mae_match`, chỉ chạy ở full) được thử riêng trên nút dev bằng một script nháp. Code chạy được; trên nút dev nó báo lệch, đúng như phải thế. Bảng MAE theo nút gộp lại khớp `m11.forecast_mae` đến 4e-16.
