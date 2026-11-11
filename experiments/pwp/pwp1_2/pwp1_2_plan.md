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
