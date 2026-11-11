# pwp1_1 (PA-1): dựng bộ dữ liệu và chốt kế hoạch PA-2, nhánh A cảm biến ảo PWP

Commit trước khi chạy. Đầu vào: `results/pwp1_0/` (pwp1_0, nhánh `pwp1-0-data-audit`, plan `113f754`).
Mọi chỗ lệch ghi vào `results/pwp1_1/pwp1_1_deviations.md`.

**Luật mù.** Trong PA-1 không tính đại lượng nào giữa VWC (hoặc mưa) và áp lực đo thật: không tương quan, không độ
trễ, không fit, không biểu đồ VWC theo áp lực, không chạy mô hình trên dữ liệu thật. Được phép: áp lực với khí áp,
mưa với mưa, thống kê của từng biến riêng lẻ. Code mô hình chỉ chạy trên dữ liệu tổng hợp. Mọi bản ghi
`THIRD_PARTY_SENSOR`. Không tuyên bố vận hành.

Mục A–C dưới đây chép nguyên mục 2–4 của đề bài PA-1. Mục D chốt các chi tiết vận hành đề bài để ngỏ.

## A. Sửa dữ liệu (quy tắc chốt trước), nguyên văn mục 2

**2.1 QC áp lực D3.** Đổi khoảng hợp lệ của `porePressure_*` từ [−20; 50] thành **[−90; 50] kPa**, vì tensiometer bị
xâm thực khí ở khoảng −85 kPa. Giữ nguyên các cờ còn lại. Ghi số giờ được "cứu" theo từng cột.

**2.2 LOW_BATT D4.** Đặt ngưỡng riêng cho Sitka là **10,5 V**, vì điện áp bình thường của trạm khoảng 11,1 V. D2 và
D3 giữ 11,5 V. Ghi lý do: ngưỡng chung không hợp với một hệ 12 V có pin yếu thường xuyên. Đây là ngưỡng của PA-1,
không phải ngưỡng của `src/iot/quality`.

**2.3 Bù khí áp cho piezometer D2.** Chỉ làm với các đợt triển khai có `atmos_pressure_kPa` hợp lệ trong [80; 110] kPa.
- Bản bù: `Lvl_c = Lvl − (P_atm − median(P_atm của đợt)) / 9,81` (m).
- Với mỗi đợt, tính r giữa áp lực và khí áp trong giai đoạn khô (mưa 72 giờ trước bằng 0), cho cả bản thô lẫn bản bù.
- Chọn bản có |r| nhỏ hơn, gắn `baro_version` ∈ {raw, compensated}.
- Nếu |r| nhỏ nhất vẫn > 0,5 thì gắn `BARO_FAIL`.
- Đợt không có khí áp hợp lệ thì gắn `BARO_UNKNOWN`.
- Ghi vào `pwp1_1_baro.csv` các cột: đợt, r_raw, r_comp, version, cờ.

**2.4 Đổi độ phân giải gauge D2 (0,254 → 0,2 mm/tip).** Dùng 9 trạm đã liệt kê trong báo cáo pwp1_0, cộng với các lần
đổi ngược ở Lares, Maunabo và San Lorenzo.
- Trạm tham chiếu: Utuado và Toro Negro, vì giữ 0,254 mm suốt 2021–2024. Lấy trung bình của hai trạm sau QC.
- Với mỗi lần đổi, tính `R = tổng mưa trạm / tổng mưa tham chiếu` cho 12 tháng trước và 12 tháng sau tháng đổi. Bỏ chính
  tháng đổi. Nếu không đủ 12 tháng thì dùng 6 tháng và ghi lại.
- Tính `q = R_sau / R_trước`, rồi phân loại:
  - q ∈ [0,70; 0,88]: `COEF_ERROR`. Logger đổi hệ số nhưng gauge vẫn là TE525. Nhân mưa sau lần đổi với 0,254/0,2 = 1,27.
  - q ∈ [0,88; 1,15]: `GAUGE_SWAP`. Đã thay gauge, giữ nguyên.
  - Ngoài hai khoảng trên: `UNRESOLVED`. Giữ nguyên, và PA-2 chạy thêm độ nhạy với mưa ×1,27.
- Ghi vào `pwp1_1_rain_switch.csv`. Không dùng IMERG ở bước này.

**2.5 Lưới thời gian.**
- D2 và D4: đưa về 10 phút. Mưa lấy tổng; VWC, sức hút và áp lực lấy trung bình các mẫu 5 phút hợp lệ. Một ô chỉ hợp lệ
  khi có đủ 2/2 mẫu, ngoài ra để NaN.
- D3: giữ bước 1 giờ.
- Mọi thời gian theo UTC. D2 áp quy ước AST + 4 giờ của pwp1_0.

## B. Bộ dữ liệu cho từng phép thử, nguyên văn mục 3

`results/pwp1_1/pwp1_1_pairs_final.csv`, mỗi cặp một dòng, cột `role` ghi phép thử. Nguồn là `pwp1_0_pairs.csv` sau khi
đã sửa ở mục 2. Tính lại `n_days_valid_overlap`, giữ ngưỡng ≥ 60 ngày.

| Phép thử | Dữ liệu | Mục tiêu | Đơn vị đánh giá |
|---|---|---|---|
| **E2** (chính) | D2, mọi cặp VWC ↔ sức hút Teros 21 đạt G0 | sức hút (kPa, ≤ 0) | để lại một **trạm**; gộp mọi cặp và mọi đợt của trạm đó |
| **E2b** | D3, mỗi hố một cặp: cảm biến áp lực nông nhất (59–70 cm) ↔ VWC 50 cm; riêng SP4 dùng 97 ↔ 75 cm | áp lực (kPa, cả âm lẫn dương) | để lại một **hố** |
| **E3** | D2 sức hút | như E2 | huấn luyện trên dữ liệu mọi trạm trước 2024-09-01 UTC, kiểm tra trên dữ liệu sau mốc đó |
| **E4** | D2 → D3 và D3 → D2 | chỉ phần sức hút (≤ 0) | huấn luyện trên toàn bộ một bộ, kiểm tra trên toàn bộ bộ kia |
| **E6** (khám phá) | piezometer D2 ở các đợt không có `BARO_FAIL` hay `BARO_UNKNOWN` và có ≥ 60 ngày, cộng D4 SP1 55 ↔ 50 cm và SP2 60 ↔ 40 cm | áp lực piezometer | để lại một trạm; chỉ báo cáo chỉ số theo đợt, không có kết luận |

E1 (Quảng Đông) đã làm ở M6 nên không chạy lại. D1 → D2 bị bỏ khỏi E4, vì thời gian thí nghiệm D1 tính bằng phút.

**Cửa sổ hiệu chuẩn** ở trạm hoặc hố kiểm tra: C ngày đầu tiên, tính từ ngày đầu mà mục tiêu có ≥ 80% ô hợp lệ.
Mặc định C = 14 ngày; độ nhạy với C ∈ {0, 3, 30}. Cửa sổ hiệu chuẩn **không** được tính vào điểm đánh giá.

**Đợt mưa**: tổng ≥ 10 mm, hai đợt cách nhau ≥ 6 giờ không mưa. Mỗi đợt kéo dài thêm 24 giờ sau lần mưa cuối.

**Đợt áp lực dương, định nghĩa v2**:
- E6 (D2 piezometer): một đợt mưa là "dương" khi `max(áp lực trong đợt) − áp lực ở đầu đợt > 0,5 kPa`.
- E2b và D4: một đợt mưa là "dương" khi `max(áp lực trong đợt) > 0,5 kPa`.

Ghi số đợt dương của mỗi cặp.

## C. Kế hoạch PA-2, nguyên văn mục 4

Ghi nguyên mục này vào `experiments/pwp/pwp1_2/pwp1_2_plan.md` rồi commit trước khi kết thúc PA-1.

**Đầu vào chung** tại thời điểm t, chỉ dùng dữ liệu đến t:
- VWC(t) tại độ sâu của cặp, và ΔVWC trong 1 giờ và 6 giờ;
- mưa trong 1, 6, 24 và 72 giờ;
- thời gian kể từ lần cuối VWC chạm `θ_s(t)`;
- độ sâu (cm).

`θ_r(t)` và `θ_s(t)` là phân vị 1% và 99% của VWC từ đầu đợt triển khai tới t. Trong 14 ngày đầu thì dùng min và max
của cửa sổ hiệu chuẩn. VWC luôn có sẵn trong bài toán cảm biến ảo, nên cách tính này vẫn nhân quả.

`S(t) = clip((VWC − θ_r)/(θ_s − θ_r), 0, 1)`.

**Hiệu chỉnh chung cho mọi mô hình:** cộng thêm một offset bằng trung bình (đo − dự đoán) trong cửa sổ hiệu chuẩn. Với
C = 0 thì offset = 0.

| Mã | Mô hình | Chi tiết chốt |
|---|---|---|
| B0 | Hằng số | trung bình mục tiêu trong cửa sổ hiệu chuẩn; với C = 0 thì dùng trung bình của tập huấn luyện |
| B1 | Hồi quy tuyến tính trên VWC | fit chung trên các trạm huấn luyện |
| B2 | GBR | `HistGradientBoostingRegressor(max_iter=300, learning_rate=0.05, max_leaf_nodes=31, min_samples_leaf=200, random_state=17)`, dùng mọi đầu vào chung |
| B3 | LSTM | Đầu vào là chuỗi 72 bước, mỗi bước là trung bình 1 giờ của (VWC, mưa) trong 72 giờ trước, cộng VWC(t) và độ sâu. Kiến trúc: 1 lớp, hidden 32. Huấn luyện: Adam 1e-3, batch 512, tối đa 15 epoch, dừng sớm (patience 3) trên một trạm huấn luyện để làm kiểm định, chọn theo thứ tự chữ cái sau trạm kiểm tra. Mẫu huấn luyện lấy ở mỗi giờ tròn. Seed 17, 29, 41, báo cáo trung bình. Nếu tổng thời gian chạy B3 vượt 6 giờ thì chỉ dùng seed 17 và ghi deviation. |
| P1 | **M6.1** | các phương trình ở dưới |

**M6.1** (bước Δt = 10 phút; với D3 là 1 giờ):

```
ψ(S)   = −(1/α) · (S^(−1/m) − 1)^(1/n),   m = 1 − 1/n     # nhánh sức hút, Van Genuchten
                                                          # (kPa; khi S = 1 thì ψ = 0)
dh/dt  = a · max(S − S*, 0) / (1 − S*)  −  h / τ,   h ≥ 0  # bể nước treo (m), Euler hiện
u(t)   = ψ(S(t)) + 9,81 · h(t) + b                         # áp lực (kPa); b là offset hiệu chuẩn
```

- Tham số chung, fit trên các trạm huấn luyện bằng `scipy.optimize.least_squares` (loss `soft_l1`, mẫu ở mỗi giờ tròn):
  α ∈ [0,001; 1] kPa⁻¹, n ∈ [1,05; 4], S* ∈ [0,5; 1,0], a ∈ [0; 0,5] m/h, τ ∈ [0,5; 240] h. Điểm khởi đầu: α = 0,05,
  n = 1,5, S* = 0,9, a = 0,01, τ = 12.
- **Với E2, E3 và E4** (mục tiêu là sức hút Teros 21, không bao giờ dương): cố định a = 0, nên chỉ fit α và n. M6.1 khi
  đó rút về một đường VG có offset. Báo cáo rõ điều này.
- **Với E2b và E6**: fit đủ 5 tham số.
- Không có tham số riêng cho từng trạm, ngoài b.

**Chỉ số.**
- RMSE trên các ô hợp lệ sau cửa sổ hiệu chuẩn.
- Chỉ số kỹ năng `SS = 1 − RMSE/RMSE_B0`.
- MAE riêng cho vùng ướt: các ô có mục tiêu > −10 kPa (E2) hoặc > −2 kPa (E2b).
- Với E2b và E6 thêm các chỉ số theo đợt dương v2: tỉ lệ bắt được (dự đoán cũng tăng hơn 0,5 kPa trong cùng đợt), sai
  số thời điểm đạt đỉnh, sai số đỉnh.
- Khoảng tin cậy 95% bằng bootstrap theo khối: khối là trạm khi gộp nhiều trạm, khối là đợt mưa trong một trạm; 1 000 lần
  lặp, seed 17.

**Tiêu chí, xét trên E2.** P1 được coi là "có giá trị" khi thoả cả hai điều kiện:
- khoảng tin cậy của SS(P1) không chứa 0, và P1 có RMSE thấp hơn B1;
- RMSE(P1) không lớn hơn 1,10 × min(RMSE(B2), RMSE(B3)).

E2b, E3 và E4 chỉ báo cáo, không quyết định kết luận. Mọi kết quả đều được báo cáo, kể cả khi P1 thua.

**Độ nhạy** (báo cáo, không quyết định kết luận): C ∈ {0, 3, 30}; mưa ×1,27 cho các lần đổi `UNRESOLVED`; E2 chỉ trên
7 trạm có piezometer sạch khí áp.

## D. Chi tiết vận hành chốt trước khi chạy (mục 2–3)

1. **Nguồn.** Chỉ đọc `results/pwp1_0/pwp1_0_long.parquet` (giá trị thô, `qc_flags`, `value_clean`); không đọc lại
   file thô. SHA256 của file này ghi vào `pwp1_1_input_hashes.csv`.
2. **D3 RANGE mới.** Với `variable = pwp` của D3: bỏ cờ `RANGE` cũ, đặt lại `RANGE` khi giá trị < −90 hoặc > 50 kPa;
   cờ khác giữ nguyên; bản sạch tính lại. "Giờ được cứu" của một cột = số dòng có `RANGE` ở PA-0, không còn `RANGE`
   và không có cờ loại trừ nào khác.
3. **D4 LOW_BATT.** Bỏ cờ `LOW_BATT` cũ ở mọi biến D4, đặt lại tại các timestamp có `battery_V` < 10,5 V (cho mọi
   biến có giá trị tại timestamp đó). Cờ khác giữ nguyên.
4. **Khí áp.** Theo từng (đợt, cột piezometer) của D2. Khí áp hợp lệ = `value_clean` của biến `atmos_pressure`
   (PA-0 đã gắn `RANGE` ngoài [80; 110]). Bản bù chỉ có giá trị khi khí áp hợp lệ, còn lại NaN. Median khí áp lấy trên
   các mẫu hợp lệ của đợt. Giai đoạn khô như PA-0: tổng mưa 72 h trước = 0, có ≥ 90% số mẫu mưa trong cửa sổ, không
   mẫu mưa nào NaN. r Pearson tính trên cùng tập mẫu (khô, áp lực sạch, khí áp hợp lệ) cho cả hai bản; cần ≥ 288 mẫu,
   nếu không thì `BARO_UNKNOWN` (bản `raw`). Chọn bản có |r| nhỏ hơn; bằng nhau thì `raw`. Bù khí áp làm ở bước 5 phút,
   trước khi đưa về lưới.
5. **Phát hiện lần đổi gauge.** Phân loại từng giá trị mưa dương (bản sạch, 5 phút) là bội số 0,254 hay 0,2 mm (sai
   số 0,002 mm), như PA-0. Tháng có > 90% giá trị là bội số 0,254 (không phải 0,2) → `0.254`; > 90% bội số 0,2 →
   `0.2`; còn lại → `mixed`; không có mưa → không phân loại. Một lần đổi là chuyển giữa hai tháng `0.254`/`0.2` liền
   kề (bỏ qua tháng không phân loại); "tháng đổi" là các tháng `mixed` ở giữa, nếu không có thì là tháng đầu của loại
   mới. Danh sách tự phát hiện được so với danh sách trong báo cáo pwp1_0; chỗ khác ghi vào deviations.
6. **Tỉ số mưa.** Tổng tháng tính trên mưa sạch; một tháng hợp lệ ở một trạm khi có ≥ 90% số mẫu 5 phút của tháng
   (bản sạch). Tham chiếu tháng = trung bình của Utuado và Toro Negro hợp lệ trong tháng đó (một trạm nếu chỉ một
   hợp lệ; không có thì bỏ tháng). Cửa sổ trước/sau: tối đa 12 tháng lịch, không vượt qua tháng đổi khác của trạm hay
   ra ngoài khoảng dữ liệu; nếu một bên có < 12 tháng lịch thì cả hai bên dùng 6 tháng (ghi lại); nếu một bên < 6 tháng
   lịch hoặc < 4 tháng hợp lệ (cả trạm lẫn tham chiếu) thì `UNRESOLVED` (thiếu dữ liệu). R = Σ trạm / Σ tham chiếu trên
   các tháng hợp lệ của mỗi bên.
7. **Hướng của q.** q luôn = R(phía 0,2 mm) / R(phía 0,254 mm), nên lần đổi ngược 0,2 → 0,254 dùng q = R_trước/R_sau.
   Biên: [0,70; 0,88) → `COEF_ERROR`, [0,88; 1,15] → `GAUGE_SWAP`, còn lại `UNRESOLVED`.
8. **Lớp mưa theo giai đoạn.** Mỗi giai đoạn 0,2 mm (từ tháng đổi tới trước lần đổi ngược kế tiếp, hoặc tới hết dữ
   liệu) lấy lớp của lần đổi mở đầu; nếu lần đó `UNRESOLVED` hoặc không có (trạm bắt đầu đã ở 0,2 mm) thì lấy lớp của lần
   đổi kết thúc; nếu vẫn không có thì `UNRESOLVED`; trạm chỉ có 0,2 mm suốt bản ghi → `NO_SWITCH_02` (giữ nguyên, đưa
   vào độ nhạy ×1,27 cùng `UNRESOLVED`). Giai đoạn 0,254 mm → `NATIVE_0254`. Trong giai đoạn `COEF_ERROR`, mỗi giá trị mưa
   dương là bội số 0,2 mà không phải bội số 0,254 được nhân 0,254/0,2. D3, D4: `NA`.
9. **Lưới 10 phút (D2, D4).** Ô (t − 10 phút, t], nhãn t (cuối ô). Ô hợp lệ khi có ≥ 2 mẫu sạch; giá trị = trung bình
   (mưa: tổng). `qc_flags` của ô = hợp các cờ của các mẫu trong ô. Chỉ giữ biến vwc, suction, pwp, rain. D3 giữ bước 1 h,
   giá trị = bản sạch sau D.2.
10. **G0 trên lưới mới.** Chuỗi = (cặp, đợt triển khai). Điều kiện như PA-0: Δz ≤ 30 cm (piezometer D2 `dz_unknown`
    → có điều kiện), có mưa, ≥ 60 ngày UTC có ≥ 80% ô (144 ô 10 phút, D3 24 ô) mà VWC, mục tiêu và mưa cùng hợp lệ; cặp
    sức hút thêm ≥ 20% ô hợp lệ đồng thời có sức hút trong [−100; −5] kPa.
11. **Vai trò.** E2 = mọi cặp D2 `kind = suction` đạt G0. E2b = 8 cặp D3 đã nêu (SP1 63↔50, SP2 70↔50, SP3 63↔50,
    SP4 97↔75, SP5 59↔50, SP6 61↔50, SP7 63↔50, SP8 64↔50) nếu đạt G0. E3 = chuỗi E2; một chuỗi vào tập kiểm tra khi có
    ≥ 30 ngày hợp lệ sau 2024-09-01 UTC. E4 = chuỗi E2 và E2b, chỉ ô có mục tiêu ≤ 0. E6 = cặp piezometer D2 (VWC sâu
    nhất như PA-0) mà (đợt, cột) không `BARO_FAIL`/`BARO_UNKNOWN` và có ≥ 60 ngày, cộng D4 SP1 `pwp_55`↔`vwc_50` và SP2
    `pwp_60`↔`vwc_40` nếu có ≥ 60 ngày; hai hố D4 tính là một trạm "Sitka" khi để lại một trạm.
12. **Cửa sổ hiệu chuẩn.** Theo từng chuỗi: ngày 0 = ngày UTC đầu tiên có ≥ 80% ô mục tiêu hợp lệ (E3: tính từ
    2024-09-01); cửa sổ = [ngày 0, ngày 0 + C); đánh giá từ ngày 0 + C tới hết chuỗi.
13. **Đợt mưa.** Trên chuỗi mưa (đã sửa) của từng đợt triển khai: ô mưa > 0 gom thành đợt, tách khi khoảng giữa hai ô
    mưa liên tiếp ≥ 6 h; NaN tính là 0 khi gom; giữ đợt có tổng ≥ 10 mm và mưa hợp lệ ở ≥ 90% số ô từ ô mưa đầu tới ô
    mưa cuối; cửa sổ đợt = [ô mưa đầu, ô mưa cuối + 24 h].
14. **Đợt dương v2.** Một đợt đánh giá được khi mục tiêu hợp lệ ở ≥ 80% số ô của cửa sổ. E6 D2: áp lực đầu đợt = giá trị
    hợp lệ đầu tiên trong giờ đầu của cửa sổ (không có → không đánh giá được). Ghi `n_rain_events`,
    `n_events_evaluable`, `n_pos_events_v2`.
15. **Fold.** E2, E2b, E6: để lại một trạm/hố; trạm kiểm định của B3 = trạm huấn luyện kế tiếp theo thứ tự chữ cái sau
    trạm kiểm tra (vòng lại đầu danh sách). E3: kiểm định B3 = các ô trong [2024-06-01, 2024-09-01) của mọi chuỗi, chỉ
    loại khỏi tập huấn luyện của B3. E4: kiểm định B3 = trạm/hố đầu tiên theo chữ cái của bộ huấn luyện.
16. **Gate.** PASS: E2 ≥ 10 trạm và E2b ≥ 6 hố; PARTIAL: một trong hai; FAIL: không đạt cả hai.
17. **Bảng dài đầu ra.** Cột: dataset, station, deployment, timestamp_utc, variable, column, depth_cm, value, n_samples,
    qc_flags, provenance, baro_version (dòng pwp D2; còn lại rỗng), rain_corr_class (dòng mưa; còn lại rỗng).

## E. Chi tiết PA-2 chốt trước (đề xuất, chờ duyệt trong `pwp1_2_plan.md`)

1. **Mục tiêu E2/E3/E4 cắt ở −100 kPa** (max(ψ, −100)); dự đoán của mọi mô hình cũng cắt vào [−100; 0]. Lý do (thống
   kê một biến, được phép): 33,7% giá trị sức hút sạch của D2 < −100 kPa, 7,1% < −1 000 kPa, nhỏ nhất −100 000 kPa (đáy
   cảm biến); Teros 21 chỉ có độ chính xác công bố từ −100 đến −5 kPa. Không cắt thì RMSE do vài phần trăm điểm rất khô
   quyết định. Độ nhạy: mục tiêu không cắt.
2. **θ trong 14 ngày đầu** dùng min/max của VWC từ đầu chuỗi tới t (nhân quả), thay vì min/max của cả cửa sổ hiệu chuẩn,
   để test "đặc trưng tại t không phụ thuộc t+1" đúng ở mọi t.
3. **Bể nước treo của P1** dùng dạng rời rạc mũ, chính xác với nguồn hằng trong mỗi bước:
   h_k = φ·h_{k−1} + a·τ·(1 − φ)·g_k, φ = exp(−Δt/τ), g = max(S − S*, 0)/(1 − S*), thay cho Euler hiện. Lý do: với D3
   (Δt = 1 h) và τ gần cận dưới 0,5 h, Euler hiện mất ổn định (hệ số 1 − Δt/τ ≤ −1). Hai dạng trùng nhau khi Δt/τ → 0.
4. **Mẫu huấn luyện ở giờ tròn cho mọi mô hình** (B1, B2, B3, P1). Chỉ số tính trên tập ô chung: sau cửa sổ hiệu chuẩn,
   mục tiêu hợp lệ, và mọi mô hình đều có dự đoán.
5. **Offset trong huấn luyện.** P1 có b_i riêng cho mỗi chuỗi huấn luyện (trung bình phần dư của chuỗi, tính trong hàm
   phần dư); B1–B3 không có offset riêng khi huấn luyện. Khi kiểm tra, mọi mô hình cộng offset hiệu chuẩn.
