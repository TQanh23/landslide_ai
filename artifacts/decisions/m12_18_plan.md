# m12_18 plan: kiểm định tương tác mưa × bộ cảnh báo (Markov so với GPM) trên kết quả có sẵn

Ngày: 2026-10-26. Base: `main` tại `4ec990e`. Plan này được commit trước khi viết code và không sửa sau khi commit; deviation ghi vào `artifacts/decisions/m12_18_deviations.md`. Phép kiểm tra **đặt ra sau khi xem kết quả** m12_8–m12_17, theo bản phản biện của bài AI4CONS (26/10, ý 2). Nó chỉ đọc lại kết quả có sẵn, không chạy mô phỏng, không thay verdict nào của m12_8 hay m12_10. Prototype thử nghiệm; không tuyên bố vận hành (invariant 5). Không sửa `src/iot/quality/thresholds.py`, m12_1–m12_17 hay kết quả của chúng. Không có nội dung LSA. Provenance: mọi số liệu là `SIMULATED_SENSOR`; mưa là `SIMULATED:markov_m12_7` (m12_8) hoặc `HISTORICAL_REMOTE_SENSING:GPM_IMERG_daily` (m12_10).

## 0. Câu hỏi

Bài báo nêu: W2 đạt quy tắc Q2′ dưới mưa Markov (m12_8) nhưng không đạt dưới mưa GPM (m12_10). Hai verdict nhị phân đến từ hai phép thử có nhiễu, nên cặp "đạt / không đạt" có thể xuất hiện ngay cả khi hiệu ứng không đổi.

**Q18:** trên cùng các nút TEST (ghép theo seed), sự thay đổi từ mưa Markov sang mưa GPM của (a) hiệu báo trước W2 − W1 và (b) hiệu số đợt báo giả W2 − W1 có phân biệt được với 0 khi bootstrap theo nút không?

## 1. Dữ liệu và thống kê

Đầu vào (chỉ đọc, ghi SHA256):
- `artifacts/results/m12_8/m12_8_warning_events.csv` và `artifacts/results/m12_8/m12_8_warning_nodes.csv` (Markov; ngưỡng W1 ρ = 11, W2 ρ = 14).
- `artifacts/results/m12_10/m12_10_warning_events.csv` và `artifacts/results/m12_10/m12_10_warning_nodes.csv` (GPM, `split = triangle`).
  - **QV1:** cùng ngưỡng với m12_8. Đây là phép so sánh chính.
  - **QV2:** ngưỡng chọn lại (W1 ρ = 12, W2 ρ = 15). Chỉ để mô tả.

Nút m12_8 `SIMxxxx` và nút m12_10 `VNxxxx` cùng seed là một cặp. Mỗi nhóm (TEST-in, TEST-out) có 24 cặp.

Với mỗi kịch bản s ∈ {M, G} và một tập nút S:
- **L_s(S):** trung vị của mọi hiệu cặp `lead_W2 − lead_W1`, tính trên các sự kiện không bị loại mà cả W1 và W2 cùng phát hiện, gộp trên các nút trong S. Cách ghép giống `run_m12_9_posthoc.paired_frame`.
- **F_s(S) = 30 × (Σ n_fa(W2) − Σ n_fa(W1)) / Σ days.** Hiệu số đợt báo giả trên 30 ngày.
- **T_s(S):** hiệu tỷ lệ thời gian báo giả W2 − W1, bằng Σ fa_bins / Σ outside_bins của mỗi bộ (như `aggregate_rel` của m12_8). Chỉ để mô tả.

Thống kê tương tác:
- ΔL = L_G − L_M;
- ΔF = F_G − F_M;
- ΔT = T_G − T_M.

Bootstrap theo nút: 2000 lần, `numpy.random.default_rng(17)`. Mỗi lần rút có hoàn lại 24 seed trong nhóm, và **cùng một lần rút được dùng cho cả hai kịch bản**. KTC 95% lấy theo phân vị. Lần rút nào không có cặp sự kiện ở một kịch bản thì bỏ qua cho L và ghi số lần bỏ.

**Mô tả thêm (không vào diễn giải):**
- tỷ lệ lần rút mà Q2′ đạt ở từng kịch bản: lead ≥ 1 h, phát hiện W2 ≥ W1, báo giả W2 ≤ W1 + 0,1 đợt/30 ngày, và thời gian báo giả W2 ≤ W1 + 0,01;
- tỷ lệ lần rút có "M đạt và G không đạt".

## 2. Diễn giải (chốt trước)

Với mỗi nhóm, dùng QV1:
- KTC của ΔL nằm hẳn dưới 0: lợi thế báo trước của W2 giảm rõ dưới mưa GPM.
- KTC của ΔF nằm hẳn trên 0: dưới mưa GPM, W2 tăng báo giả so với W1 rõ hơn.
- KTC chứa 0: không phân biệt được với mưa Markov về chỉ số đó.

Bài báo ghi như sau:

| Kết quả | Bài báo ghi |
|---|---|
| Ở **cả hai nhóm**, ít nhất một trong ΔL, ΔF có KTC loại 0 theo đúng hướng trên | Sự suy giảm khi chuyển sang mưa GPM có ý nghĩa ở mức nút; nêu rõ ở nhóm nào là báo trước, ở nhóm nào là báo giả. |
| Chỉ một nhóm có | Sự suy giảm chỉ rõ ở nhóm đó; ở nhóm kia, khác biệt giữa "đạt" và "không đạt" chưa phân biệt được với nhiễu. |
| Không nhóm nào có | Khác biệt giữa hai verdict chưa có ý nghĩa thống kê ở mức nút. Tóm tắt và Kết luận phải viết "chưa đủ bằng chứng rằng lợi thế bị mất", không viết "không đứng vững". |

Một KTC loại 0 theo hướng ngược lại (W2 tốt lên dưới GPM) được báo cáo nguyên như vậy.

## 3. Gate

- **G1 (tái lập):** với S là toàn bộ nhóm, L_s, n_paired, fa_per_30d và fa_time_frac của W1, W2 phải bằng các giá trị trong `m12_8_warning_summary.csv` và `m12_10_warning_summary.csv` (QV1, QV2, triangle), sai số ≤ 1e−9.
- **G2 (ghép cặp):** mỗi nhóm có đúng 24 seed, và các seed xuất hiện ở cả hai kịch bản; `days` của W1 và W2 trong một nút bằng nhau.
- **G3:** SHA256 của các đầu vào được ghi và không đổi trước và sau khi chạy. Chỉ có file mới chứa `m12_18`.
- **G4:** mọi bảng có cột `provenance` và `rain_source`.

Chạy chính thức một lần. Gate nào FAIL thì ghi deviation, commit, sửa, chạy lại; báo cáo ghi số lần chạy.

## 4. Đầu ra

- Code: `experiments/iot/m12/run_m12_18_interaction.py`.
- Kết quả trong `results/m12_18/` (prefix `m12_18_`):
  - `interaction.csv`: theo nhóm × phương án ngưỡng; L, F, T của từng kịch bản, ΔL, ΔF, ΔT, KTC, số lần bỏ, tỷ lệ đạt Q2′;
  - `gate_result.json`, `environment.json`, `experiment_config.json`, `run_log.txt`;
  - `report.md`: tối đa 1 trang; câu đầu trả lời Q18 theo bảng ở mục 2.
- Bản sao: `artifacts/results/m12_18/`, `artifacts/gates/`, `reports/m12_18_report.md`.

## 5. Giới hạn (chốt trước)

- Sự kiện của hai kịch bản không trùng nhau (mưa khác thì thời điểm nguy hiểm khác), nên chỉ ghép được ở mức nút, không ghép được theo từng sự kiện.
- Mẫu nhỏ: 24 nút mỗi nhóm, 28–42 cặp sự kiện.
- Kết quả chỉ áp dụng cho thí nghiệm 1. Lớp thủy văn vẫn chưa được kiểm chứng.
