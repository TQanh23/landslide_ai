# pwp1_2 (PA-2): kế hoạch mô hình, phép chia, chỉ số và tiêu chí, nhánh A cảm biến ảo PWP

Chốt ở PA-1 (pwp1_1, plan PA-1 `0319939`), commit trước khi kết thúc PA-1 và trước mọi lần chạy mô hình trên dữ liệu
thật. Dữ liệu: `results/pwp1_1/` (bảng lưới, `pwp1_1_pairs_final.csv`, `pwp1_1_splits.json`). Code:
`experiments/pwp/common/` (đã test trên dữ liệu tổng hợp: `tests/pwp/test_pwp_models_synthetic.py`). Mọi bản ghi
`THIRD_PARTY_SENSOR`. Đây là nguyên mẫu nghiên cứu, không phải hệ thống cảnh báo; kết quả không là tuyên bố vận hành.
Mục B chốt các chi tiết đề bài để ngỏ; mục nào cần người duyệt quyết định thì ghi **[CẦN DUYỆT]**.

## A. Kế hoạch (nguyên văn mục 4 của đề bài PA-1)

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

## B. Chi tiết chốt

1. **[CẦN DUYỆT] Miền giá trị mục tiêu và dự đoán.** E2, E3, E4: mục tiêu = max(sức hút, −100 kPa); dự đoán của mọi mô
   hình cắt vào [−100; 0]. Lý do (thống kê một biến ở PA-1): 33,7% giá trị sức hút sạch D2 < −100 kPa, 7,1% < −1 000 kPa,
   nhỏ nhất −100 000 kPa (đáy cảm biến); Teros 21 chỉ có độ chính xác công bố từ −100 đến −5 kPa; không cắt thì RMSE do
   vài phần trăm điểm rất khô quyết định. Độ nhạy: E2 với mục tiêu không cắt (dự đoán chỉ cắt ≤ 0). E2b: mục tiêu D3 sau
   QC [−90; 50], dự đoán cắt vào [−90; 50]. E6: mục tiêu trong [−20; 50] (QC piezometer), dự đoán cắt vào [−20; 50].
   P1 dùng cùng phép cắt bên trong hàm phần dư khi fit (`models.P1(lo, hi)`): nếu không, các ô có S ≈ 0 cho ψ cỡ
   −10⁶ kPa và `least_squares` không hội tụ (đã thấy trên dữ liệu tổng hợp).
2. **θ trong 14 ngày đầu**: min/max của VWC từ đầu chuỗi tới t (nhân quả), thay vì min/max của cả cửa sổ hiệu chuẩn.
   Sau 14 ngày: phân vị 1%/99% mở rộng từ đầu chuỗi. S = NaN khi θ_s − θ_r < 0,01 hoặc VWC NaN. Trong ψ, S cắt vào
   [0,001; 1].
3. **Bể nước treo của P1**: h_k = φ·h_{k−1} + a·τ·(1 − φ)·g_k, φ = exp(−Δt/τ), g = max(S − S*, 0)/(1 − S*) (g = 0 khi
   S NaN), h_0 = 0 ở đầu chuỗi. Thay Euler hiện vì Euler hiện mất ổn định khi Δt ≥ 2τ (D3: Δt = 1 h, τ ≥ 0,5 h). Hai dạng
   trùng nhau khi Δt/τ → 0.
4. **Đặc trưng.** ΔVWC 1 h, 6 h = VWC(t) − VWC(t − 1 h / 6 h) (NaN nếu một trong hai thiếu). Mưa 1/6/24/72 h = tổng
   trượt về quá khứ, NaN nếu < 90% số ô hợp lệ. "Thời gian kể từ lần cuối VWC chạm θ_s": số giờ từ ô j ≤ t gần nhất có
   VWC_j ≥ θ_s(j) (ngưỡng tại thời điểm chạm, để tính trong O(n)); NaN trước lần chạm đầu tiên. Danh sách đặc trưng theo
   thứ tự: vwc, dvwc_1h, dvwc_6h, rain_1h, rain_6h, rain_24h, rain_72h, t_since_sat_h, depth_cm.
5. **Mẫu huấn luyện** ở giờ tròn cho mọi mô hình (B0–B3, P1), bỏ mẫu có mục tiêu NaN. B1 cần VWC; B2 nhận NaN ở đặc
   trưng nhưng trả NaN khi VWC(t) NaN; B3 cần đủ 72 giờ (mỗi giờ có ít nhất một ô VWC và một ô mưa hợp lệ); P1 cần S hợp lệ.
6. **Offset.** Khi kiểm tra: b = trung bình (đo − dự đoán) trên các ô của cửa sổ hiệu chuẩn có cả hai giá trị; không có ô
   nào (hoặc C = 0) thì b = 0. Khi huấn luyện: P1 có b_i riêng cho từng chuỗi huấn luyện (trung bình phần dư, tính trong
   hàm phần dư); B1–B3 không có offset riêng. Cắt miền giá trị (B.1) làm sau khi cộng offset.
7. **Tập ô đánh giá chung**: sau cửa sổ hiệu chuẩn, mục tiêu hợp lệ, và cả năm mô hình (B3 tính theo seed 17) đều có dự
   đoán. RMSE, MAE vùng ướt và SS tính trên tập này, gộp mọi chuỗi kiểm tra của mọi fold (trọng số theo ô). Báo cáo thêm
   bảng theo từng trạm/hố. C = 14 là kết quả chính.
8. **B3.** Chuẩn hoá đầu vào và mục tiêu theo trung bình/độ lệch chuẩn của tập huấn luyện. Đầu ra = Linear(trạng thái
   ẩn cuối ⊕ VWC(t) ⊕ độ sâu). Loss MSE. Kiểm định: RMSE trên các mẫu giờ tròn của trạm kiểm định; giữ trọng số tốt nhất.
   Seed đặt cho torch và numpy, cuDNN deterministic. Dự đoán ở mọi ô 10 phút (chuỗi 72 giờ kết thúc tại ô đó). Chỉ số của
   B3 = trung bình chỉ số của ba seed; tiêu chí dùng RMSE trung bình đó. Trần 6 giờ cho tổng thời gian B3.
9. **P1.** `least_squares(loss="soft_l1", f_scale=1.0, x_scale="jac", max_nfev=500)`; cận trên S* = 1 − 10⁻⁹. Với
   E2/E3/E4 cố định a = 0 (S*, τ không dùng). Báo cáo rõ P1 khi đó là đường VG có offset.
10. **Chuỗi và fold** theo `pwp1_1_splits.json` (pwp1_1 plan D.12, D.15): để lại một trạm (E2, E6) hoặc một hố (E2b);
    trạm kiểm định B3 = trạm huấn luyện kế tiếp theo chữ cái; E3 kiểm định B3 = các ô trong [2024-06-01, 2024-09-01),
    loại khỏi huấn luyện của B3; E4 kiểm định = trạm/hố đầu tiên theo chữ cái của bộ huấn luyện. Các mô hình khác huấn
    luyện trên toàn bộ trạm huấn luyện (kể cả trạm kiểm định của B3).
11. **Bootstrap.** Gộp nhiều trạm (E2, E2b, E3, E4, E6): khối = trạm/hố kiểm tra, rút có hoàn lại 1 000 lần, seed 17,
    cùng một lần rút cho mọi mô hình (ghép cặp), SS và hiệu RMSE tính trên cùng lần rút. Trong một trạm: khối = đoạn từ
    đầu một đợt mưa tới đầu đợt mưa kế tiếp (khối đầu tính từ đầu đoạn đánh giá). CI 95% = phân vị 2,5 và 97,5.
    "CI của SS(P1) không chứa 0" nghĩa là phân vị 2,5 > 0.
12. **Chỉ số theo đợt (E2b, E6)** theo `metrics.event_metrics`: đợt mưa từ chuỗi mưa đã sửa của chuỗi kiểm tra, chỉ các
    đợt nằm sau cửa sổ hiệu chuẩn; một đợt quan sát dương (v2) được tính "bắt được" khi dự đoán (sau offset) cũng dương
    theo cùng quy tắc; sai số thời điểm đỉnh = t(đỉnh dự đoán) − t(đỉnh đo) (giờ); sai số đỉnh = đỉnh dự đoán − đỉnh đo
    (kPa; E6 tính so với giá trị đầu đợt).
13. **Độ nhạy mưa ×1,27**: nhân 0,254/0,2 các giá trị mưa dương là bội số 0,2 (không phải 0,254) trong các giai đoạn
    `UNRESOLVED` và `NO_SWITCH_02`, trước khi tính đặc trưng.
14. **Độ nhạy E2 trên 7 trạm** qua kiểm tra khí áp ở pwp1_0: Adjuntas, Anasco, Ciales, Mayaguez, Orocovis, San Lorenzo,
    Yabucoa (danh sách cố định từ PA-0, không đổi theo kết quả bù khí áp của PA-1).
15. **Model artifact (bất biến 7).** Mỗi mô hình đã fit lưu kèm manifest: đường dẫn và SHA256 của parquet huấn luyện,
    danh sách chuỗi huấn luyện, danh sách đặc trưng theo thứ tự, cách chọn (không có ngưỡng), và kiểm tra số lượng/tên
    đặc trưng của mô hình (`feature_names_` của B1/B2, kích thước đầu vào của B3, tên tham số của P1) khớp với danh sách.
16. **Đầu ra PA-2** ở `results/pwp1_2/`, tiền tố `pwp1_2_`. Không có ngưỡng vận hành, không có tuyên bố dự báo sạt lở.

## Bổ sung trước khi chạy (A1–A6)

**Luật mù vẫn giữ nguyên.** Mọi bổ sung ở đây chỉ dựa trên:
- thống kê của một biến;
- mưa so với mưa;
- các mâu thuẫn đã thấy ở PA-1.

Không có bổ sung nào dựa trên quan hệ VWC–áp lực. Chưa chạy mô hình nào trên dữ liệu thật.

### A1. Mục tiêu sức hút cắt ở −100 kPa (duyệt D3 của PA-1)

Chấp nhận cắt ở −100 kPa cho kết quả chính của E2, E3 và E4.

Bỏ phép thử độ nhạy "không cắt, RMSE theo kPa". RMSE theo kPa trên một chuỗi xuống tới −100 000 kPa chỉ đo các ngày khô
nhất, nên không có ý nghĩa cho bài toán.

Thay bằng độ nhạy trên thang pF:
- `pF = log10(10,2 · max(−ψ, 0,1))`, với ψ tính bằng kPa và 10,2 là số cm nước trong 1 kPa;
- dùng mục tiêu không cắt;
- dự đoán của mô hình cũng đổi sang pF theo cùng công thức.

### A2. Mặt nạ đánh giá chung

Mọi mô hình được đánh giá trên **cùng một tập ô**. Một ô được đánh giá khi thoả cả bốn điều kiện:
1. mục tiêu hợp lệ;
2. VWC hợp lệ;
3. mọi đặc trưng mưa (1, 6, 24, 72 giờ) hợp lệ;
4. ô nằm sau cửa sổ hiệu chuẩn.

Nếu một mô hình không dự đoán được ở một ô thuộc mặt nạ thì ghi lỗi; không được bỏ ô đó cho riêng mô hình ấy.

### A3. Gauge "chết" (`RAIN_DEAD`)

Gắn cờ `RAIN_DEAD` cho tháng của một trạm D2 khi thoả cả hai điều kiện:
- tổng mưa của trạm trong tháng bằng 0;
- trung bình mưa tháng đó của các trạm D2 khác có độ phủ ≥ 80% là ≥ 30 mm.

Toàn bộ mưa của tháng bị gắn cờ đặt NaN.

Ví dụ đã thấy: Utuado 01–03/2025 có 0 mm với độ phủ 100%, trong khi Toro Negro có 57, 76 và 251 mm. Tháng này ảnh hưởng tới
E2 ở Utuado dep03.

Ghi danh sách các tháng bị gắn cờ vào `results/pwp1_2/pwp1_2_rain_dead.csv`.

### A4. Hệ số gauge của Lares

Bỏ phân loại `COEF_ERROR` của Lares 2022-09. Lý do có hai:
- Nếu thật sự là lỗi hệ số thì lần đổi ngược ở cùng trạm (2024-05, 0,2 → 0,254) phải cho q ≈ 1,27. Kết quả lại là q = 0,66.
- Cửa sổ "sau" của lần đổi tháng 08–09/2022 chứa bão Fiona (18/9/2022). Mưa của Fiona phân bố rất không đều giữa các trạm,
  nên tỉ số giữa trạm và tham chiếu không dùng được.

Thay bằng:
- **Kết quả chính**: dùng mưa gốc ở mọi trạm, kể cả Lares.
- **Độ nhạy**: nhân 1,27 cho mọi giai đoạn 0,2 mm, gồm `UNRESOLVED`, `NO_SWITCH_02` và Lares 2022-09 → 2024-04.

Ghi deviation D1 của pwp1_2: "quy tắc phân loại gauge của PA-1 cho kết quả tự mâu thuẫn ở Lares nên bị thay; không liên
quan tới kết quả mô hình".

### A5. Chỉ số theo đợt

- **E2b**: chỉ số theo đợt dương được báo cáo như một **nghiên cứu trường hợp SP7**, vì SP7 chiếm 19 trên 21 đợt dương.
  Không gộp các hố, không tính khoảng tin cậy gộp.
- **E6**: ở đơn vị nào có ≥ 80% số đợt mưa đánh giá được là "dương" thì không báo cáo tỉ lệ bắt được, vì quy tắc không
  phân biệt được gì. Hiện có Anasco, San Lorenzo và Sitka (SP2 154/154). Thay vào đó, với mọi đơn vị E6, báo cáo theo từng
  đợt mưa:
  - sai số độ tăng đỉnh: `(max − đầu đợt)` dự đoán trừ `(max − đầu đợt)` đo, tính bằng kPa;
  - sai số thời điểm đạt đỉnh, tính bằng giờ.

  Tỉ lệ bắt được chỉ báo cáo cho các đơn vị dưới 80%.

### A6. Bù khí áp ở E6

Giữ nguyên kết quả bù khí áp của PA-1. Không ước lượng hệ số bù riêng trong nghiên cứu này. Thêm chú thích vào báo cáo
PA-2: "bù 1:1 không hợp với các chuỗi đã được bù một phần trước khi phát hành (r_comp ≈ −0,9 ở đa số đợt); E6 dùng 12 cột
piezometer có cờ OK và chỉ mang tính khám phá".

### Ghi chú triển khai A1–A6 (không đổi nội dung các mục trên)

- **Thay thế mục B.** A1 thay độ nhạy "mục tiêu không cắt" ở B.1. A4 thay B.13: mưa chính là mưa gốc; độ nhạy ×1,27
  áp cho mọi giai đoạn `tip_mm = 0,2` trong `results/pwp1_1/pwp1_1_rain_periods.csv`. A2 thay B.7: tập ô đánh giá là
  mặt nạ A2, không phải giao các ô có dự đoán.
- **A1, cách chạy độ nhạy pF:** fit lại mọi mô hình trên mục tiêu kPa không cắt (dự đoán chỉ cắt ≤ 0; P1 `lo = None`),
  rồi đổi cả mục tiêu và dự đoán sang pF bằng `metrics.pf` trước khi tính chỉ số.
- **A2:** mặt nạ = `features.eval_mask`; số ô thiếu dự đoán của mỗi mô hình = `metrics.missing_in_mask`, ghi vào bảng lỗi
  của PA-2. Để B3 dự đoán được trên mặt nạ, chuỗi 72 giờ của B3 lấp khoảng trống một cách nhân quả: giờ không có VWC lấy
  VWC giờ gần nhất trước đó; các giờ trước VWC đầu tiên của chuỗi lấy giá trị đầu tiên đó (≤ t khi VWC(t) hợp lệ); giờ
  không có mưa, hoặc trước đầu chuỗi, tính 0 mm. Mặt nạ A2 đã yêu cầu mưa 72 h hợp lệ ≥ 90%. Test:
  `tests/pwp/test_pwp1_2_amendments.py`.
- **A3:** `splits.rain_dead_months` trên tổng và độ phủ tháng (UTC) của mưa gốc 10 phút; độ phủ = số ô 10 phút hợp lệ /
  (số ngày × 144). "Tổng bằng 0" chỉ xét tháng mà trạm có ít nhất một ô hợp lệ; trạm không có yêu cầu độ phủ riêng (đúng chữ
  của A3). Mưa sau A3 và A4 nằm ở `results/pwp1_2/pwp1_2_d2_rain_10min.parquet` (cột `rain_mm`, `rain_mm_x127`,
  `rain_dead`), dựng lại từ mưa 5 phút sạch của pwp1_0 bằng `experiments/pwp/pwp1_2/prep_pwp1_2_rain.py`, vì tổng 10 phút
  của pwp1_1 không gỡ được hiệu chỉnh theo từng giá trị của Lares. PA-2 dùng file này thay cho các dòng mưa D2 của
  `pwp1_1_d2_10min.parquet`.
- **A5:** ngưỡng 80% xét theo từng chuỗi E6 (cặp × đợt), để khớp danh sách của A5: Anasco 92/100, San Lorenzo 105/109,
  Sitka SP2 154/154. Sitka SP1 (70/154 = 45%) vẫn báo cáo tỉ lệ bắt được. Hàm: `metrics.frac_positive`,
  `metrics.event_rise_errors`; E2b SP7 dùng `metrics.event_metrics`.

## Bổ sung A7–A8 (trước khi chạy)

### A7. Offset khi huấn luyện phải như nhau cho mọi mô hình

Mục B.6 cho P1 một offset b_i riêng cho mỗi chuỗi huấn luyện, nhưng B1–B3 không có. Như vậy P1 được lợi khi so với các
đường cơ sở, vì chênh lệch mức nền giữa các chuỗi bị P1 hấp thụ, còn B1–B3 phải coi nó là nhiễu. Cách sửa:
- **B1**: hồi quy hiệu ứng cố định. Trừ trung bình theo chuỗi khỏi cả VWC lẫn mục tiêu, rồi fit hệ số góc chung.
- **B2 và B3**: huấn luyện trên mục tiêu đã trừ trung bình của chính chuỗi đó (trung bình trên các mẫu huấn luyện của
  chuỗi). Đặc trưng đầu vào giữ nguyên.
- **P1**: giữ b_i như B.6.

Khi kiểm tra, mọi mô hình vẫn cộng offset b của cửa sổ hiệu chuẩn như B.6. Riêng với C = 0, b = 0 không còn hợp lệ cho
B1–B3 (đầu ra quanh 0). Thay bằng b = trung bình mục tiêu của toàn tập huấn luyện, giống B0.

### A8. Hàm mất mát của P1

Đổi `loss="soft_l1"` thành `loss="linear"` (bình phương tối thiểu thường). Lý do:
- B1–B3 đều tối ưu bình phương sai số, và tiêu chí đánh giá là RMSE. Nếu P1 tối ưu một loss khác thì P1 bị thiệt trên
  chính tiêu chí đó.
- Sau A1, mục tiêu đã bị chặn trong [−100; 0], nên không còn ngoại lai cực đoan cần một loss bền vững.

Giữ nguyên `x_scale="jac"` và `max_nfev=500`. Nếu `least_squares` dừng ở `max_nfev` ở fold nào thì ghi vào bảng lỗi;
không tăng `max_nfev` sau khi đã xem kết quả.

### Ghi chú triển khai A7–A8 và các chi tiết chạy (chốt trước khi chạy, không đổi nội dung các mục trên)

- **A7, B1:** `models.B1` fit hệ số góc chung không có hệ số chặn trên (VWC − trung bình chuỗi, mục tiêu − trung bình
  chuỗi), dùng các mẫu giờ tròn có cả VWC và mục tiêu. Đầu ra thô = hệ số góc · (VWC − trung bình VWC gộp của tập huấn
  luyện), nên quanh 0. **B2, B3:** trung bình trừ đi tính trên chính các mẫu huấn luyện của mô hình đó trong chuỗi; mẫu
  kiểm định của B3 cũng trừ trung bình theo chuỗi. **Offset:** `models.calibrate(..., b_empty)`; b_empty = `B0.mean_`
  của fold cho B1–B3 khi C = 0 hoặc cửa sổ hiệu chuẩn không có ô nào; b_empty = 0 cho B0 và P1. Test:
  `tests/pwp/test_pwp1_2_a7_a8.py`.
- **A8:** `least_squares(loss="linear", x_scale="jac", max_nfev=500)`; `status == 0` (dừng ở `max_nfev`) ghi vào
  `pwp1_2_errors.csv`.
- **Độ sâu (đặc trưng `depth_cm`)** = độ sâu cảm biến VWC của cặp (`z_v`), vì độ sâu piezometer D2 không biết.
- **Tập ô đánh giá** = mặt nạ A2 ∩ các ô mà mọi mô hình (mọi seed B3) đều có dự đoán; số ô thiếu theo từng mô hình ghi
  vào bảng lỗi, ô thiếu bị bỏ cho mọi mô hình cùng lúc (A2: không bỏ riêng cho một mô hình).
- **E3:** "huấn luyện trên dữ liệu trước 2024-09-01" = đặt mục tiêu NaN từ mốc đó (đặc trưng nhân quả nên trùng với cắt
  chuỗi). B3: mẫu trong [2024-06-01, 2024-09-01) là kiểm định và bị loại khỏi huấn luyện của B3.
- **E4:** mục tiêu chỉ giữ ô ≤ 0 kPa ở cả huấn luyện và kiểm tra (D2 sau khi cắt −100); dự đoán cắt vào [−100; 0]; ngày
  0 của cửa sổ hiệu chuẩn lấy từ chuỗi tương ứng của E2/E2b trong `pwp1_1_splits.json`; MAE vùng ướt theo bộ kiểm tra
  (D2: > −10 kPa, D3: > −2 kPa).
- **Độ nhạy** chạy trên E2: C ∈ {0, 3, 30} dùng lại mô hình của E2 C = 14 (C không ảnh hưởng tới huấn luyện), chỉ hiệu
  chuẩn lại; mưa ×1,27, 6 trạm và pF fit lại mọi mô hình. pF: vùng ướt = mục tiêu kPa > −10.
- **B3, trần 6 giờ:** lượt 1 chạy mọi phép thử với seed 17 và đo tổng thời gian fit + dự đoán của B3 (T17). Nếu 3 · T17
  ≤ 6 giờ thì chạy thêm seed 29 và 41 cho mọi fold; nếu không thì chỉ dùng seed 17 và ghi deviation. Quyết định chỉ dựa
  trên thời gian chạy.
- **Chỉ số theo đợt:** mục tiêu và dự đoán chỉ lấy trên tập ô đánh giá. Ngưỡng 80% của A5 tính trên toàn chuỗi mục tiêu
  đo (như số đếm của PA-1). E6 chỉ có chỉ số theo đợt, không có dòng trong `pwp1_2_metrics.csv`.
- **Bootstrap:** dòng gộp: khối = đơn vị kiểm tra; dòng theo trạm/hố: khối = đoạn giữa hai lần bắt đầu đợt mưa (theo
  đợt triển khai). CI trong `pwp1_2_metrics.csv` là CI của SS; B3 = trung bình ba seed trong mỗi lần rút.
- **Model artifact:** không lưu file mô hình; mỗi fold ghi một manifest JSON (B.15) gồm tham số P1/B1, đặc trưng, chuỗi
  huấn luyện, SHA256 parquet, và kết quả kiểm tra tên/số đặc trưng.
