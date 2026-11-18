> **KHÁM PHÁ, thiết kế sau khi thấy kết quả PA-2 (`ea405b2`). Không thay đổi kết luận NOT_VALUABLE của PA-2. Kết quả chỉ dùng để quyết định có đăng ký trước M6.2 cho dữ liệu hộp đất (nhánh B) hay không.**

# pwp1_3 (PA-3): khám phá cách hiệu chuẩn P1, nhánh A cảm biến ảo PWP

Mục 0, 2, 3 và 4 dưới đây chép nguyên từ đề bài PA-3. Mục "Ghi chú triển khai" ở cuối chốt các chi tiết đề bài để ngỏ,
viết trước khi chạy, không đổi nội dung các mục trên. Mọi bản ghi `THIRD_PARTY_SENSOR`. Nguyên mẫu nghiên cứu, không phải
hệ thống cảnh báo.

## 0. Giả thuyết và lý do

Ở PA-2 (E2, D2, bỏ một trạm), P1 không có hiệu chuẩn (C = 0) đạt RMSE 33,0 kPa, tốt hơn chính P1 khi có 14 ngày hiệu chuẩn (39,1 kPa). Ở E2b, offset cộng đẩy P1 lên trần +50 kPa. Giả thuyết được rút ra **từ chính dữ liệu này**:

> **H.** Offset cộng theo kPa không hợp với đường VG phi tuyến: gần bão hòa đường cong rất dốc, nên một offset hằng số ước lượng trong cửa sổ ướt lại làm sai lệch lớn khi đất khô (và ngược lại). Hiệu chuẩn trong không gian độ bão hòa S, hoặc trên thang pF, sẽ khắc phục được điều này.

Có một cách giải thích khác cần tách riêng: offset có đúng dạng nhưng 14 ngày quá ngắn nên ước lượng nhiễu. Chẩn đoán "oracle" ở mục 2.4 dùng để phân biệt hai cách giải thích này.

## 2. Thiết kế (đã khóa, không mở rộng)

### 2.1 Dữ liệu và phép chia

Giống hệt PA-2. Dữ liệu gồm:
- `results/pwp1_1/*.parquet`;
- `results/pwp1_2/pwp1_2_d2_rain_10min.parquet`;
- `pwp1_1_splits.json`.

Kiểm SHA256 với `pwp1_1_input_hashes.csv` và `pwp1_2_input_hashes.csv`. Mặt nạ đánh giá A2, cắt miền A1, mọi tham số mô hình đều như PA-2.

Phạm vi gồm hai phép thử:
- **E2** với C ∈ {14, 3, 30}, trong đó C = 14 là kết quả chính của PA-3;
- **E2b** với C = 14, chỉ báo cáo.

Không chạy E3, E4, E6 và các độ nhạy khác.

### 2.2 Kiểm tra tái lập, bắt buộc trước mọi thứ khác

Chạy lại P1 và B1 trên E2 với C = 14 bằng code PA-2 (import từ `experiments/pwp/common/`, không chép sửa). Đối chiếu với `pwp1_2_metrics.csv`:
- RMSE gộp phải khớp trong khoảng 0,05 kPa: P1 39,1, B1 31,6;
- tham số P1 theo fold phải khớp `pwp1_2_p1_params.csv` (sai số tương đối 1e-4).

Nếu không khớp thì **dừng lại**, ghi `pwp1_3_deviations.md` và gửi lại mình. Không tiếp tục khi chưa tái lập được PA-2.

### 2.3 Các cách hiệu chuẩn (danh sách cố định)

Gọi `ŷ` là dự đoán thô của mô hình, chưa cộng offset. Trong cửa sổ hiệu chuẩn có các ô mà cả `ŷ` lẫn số đo `y` đều hợp lệ. Mỗi cách hiệu chuẩn có đúng **1 tham số cho mỗi chuỗi**, giống offset của PA-2. Khi C = 0 thì tham số bằng giá trị trung tính (0).

| mã | tên | áp cho | công thức |
|---|---|---|---|
| K | offset kPa (như PA-2) | P1, B1, B2 | `u = ŷ + b`, với `b = mean(y − ŷ)` |
| F | offset pF | P1, B1, B2 | `u = −10^(pf(ŷ) + b_F) / 10,2`, với `b_F = mean(pf(y) − pf(ŷ))`; `pf` lấy từ `metrics.pf` (A1) |
| S | dịch độ bão hòa | chỉ P1 | `u = P1(clip(S + δ, 0,001; 1))`, với `δ = argmin Σ (clip(P1(S + δ)) − y)²` trong cửa sổ; dùng `scipy.optimize.minimize_scalar(method="bounded", bounds=(−0,5; 0,5))` |

Sau khi hiệu chuẩn, cắt miền giá trị như A1 (E2: [−100; 0]; E2b: [−90; 50]).

**Huấn luyện P1-S.** P1 ở PA-2 học offset riêng `b_i` cho từng chuỗi huấn luyện. Với P1-S, thay `b_i` bằng `δ_i` riêng cho từng chuỗi huấn luyện, fit chung với các tham số vật lý trong cùng một lần `least_squares`. Các cài đặt giữ như A8: `loss="linear"`, `x_scale="jac"`, `max_nfev=500`, cùng điểm khởi đầu, `δ_i` khởi đầu bằng 0 và có cận [−0,5; 0,5]. P1-K và P1-F dùng đúng P1 đã fit ở PA-2.

Hiệu chuẩn chỉ thay bước hậu xử lý, nên B1 và B2 **không fit lại**: dùng dự đoán thô từ fit của PA-2, hoặc fit lại bằng cùng code và seed. B3 **không chạy lại**; bảng chỉ ghi số PA-2 của B3 để tham khảo.

### 2.4 Chẩn đoán oracle (không phải mô hình)

Với P1-K, P1-S và B1-K, ước lượng tham số hiệu chuẩn trên **toàn bộ đoạn kiểm tra** thay vì trên cửa sổ C. Kết quả cho biết cận dưới của RMSE mà mỗi dạng hiệu chuẩn có thể đạt nếu tham số được ước lượng hoàn hảo. Cách đọc:
- oracle P1-K vẫn tệ, còn oracle P1-S tốt: lỗi nằm ở **dạng** offset;
- cả hai oracle đều tốt, nhưng bản C = 14 tệ: lỗi nằm ở **cửa sổ quá ngắn hoặc không đại diện**.

Gắn nhãn `ORACLE`. Không đưa các số này vào bảng so sánh chính hay vào tiêu chí.

### 2.5 Chỉ số và khoảng tin cậy

Giống PA-2: RMSE, MAE vùng ướt và SS so với B0 (B0 như PA-2) trên mặt nạ A2. Hiệu RMSE ghép cặp có CI bootstrap theo khối trạm (E2) hoặc hố (E2b), 1 000 lần rút, seed 17, cùng một lần rút cho mọi biến thể. Mặt nạ phải giống nhau cho mọi biến thể; ô nào một biến thể không dự đoán được thì ghi lỗi, không bỏ riêng.

## 3. Tiêu chí, khóa trước khi chạy

Tiêu chí chỉ xét **E2, C = 14**. Gọi `B1*` là biến thể có RMSE thấp nhất trong hai biến thể B1-K và B1-F. Việc chọn biến thể tốt nhất cho B1 sau khi chạy bất lợi cho P1, nên được chấp nhận.

- **H1 (dạng hiệu chuẩn):** RMSE(P1-S) < RMSE(P1-K), và cận trên CI 97,5% của hiệu P1-S − P1-K nhỏ hơn 0.
- **H2 (cạnh tranh):** RMSE(P1-S) ≤ 1,05 · RMSE(B1*).

Kết luận PA-3, ghi trong `pwp1_3_gate_result.json`, trường `outcome`:
- `M6_2_CANDIDATE` nếu H1 và H2 cùng đạt. Khi đó M6.2 = P1 với hiệu chuẩn S, được đăng ký trước để kiểm tra mù trên dữ liệu hộp đất.
- `M6_2_DROP` nếu một trong hai không đạt.

Nếu P1-F tốt hơn P1-S thì chỉ ghi nhận, **không** đổi M6.2 sang F. Tiêu chí đã chốt cho S trước khi chạy.

Ngoài ra, `pwp1_3_gate_result.json` phải có:
- `pa2_verdict_unchanged: "NOT_VALUABLE"`;
- `analysis_type: "EXPLORATORY_POST_HOC"`;
- giá trị của H1 và H2;
- sha commit kế hoạch và sha commit chạy;
- `THIRD_PARTY_SENSOR`.

## 4. Luật chạy

1. **Chạy đúng một lần.** Không thử thêm cách hiệu chuẩn, cận δ, loss hay phép chia nào khác sau khi đã thấy số. Nếu nảy ra ý tưởng mới thì ghi vào mục "Ý tưởng chưa kiểm" của báo cáo, không chạy.
2. Nếu code lỗi thì sửa lỗi, chạy lại toàn bộ, và ghi deviation gồm: lỗi gì, ảnh hưởng tới số nào, số trước và sau.
3. Test tổng hợp `tests/pwp/test_pwp1_3_calibration.py` phải qua trước khi chạy trên dữ liệu thật, với ba kiểm tra:
   - dữ liệu sinh từ VG cộng một độ dịch S đã biết: hiệu chuẩn S phải tìm lại được δ trong khoảng ±0,02;
   - với C = 0, cả ba cách hiệu chuẩn phải trả lại đúng `ŷ`;
   - hiệu chuẩn F với `b_F = 0` phải trả lại `ŷ` (sai khác ≤ 1e-9 trên các giá trị trong (−100; −0,1)).
4. Không lưu `*.joblib` hay `*.pt` vào git. Mỗi fold của P1-S có manifest theo B.15.

## Ghi chú triển khai (chốt trước khi chạy, không đổi nội dung các mục trên)

Code: `experiments/pwp/pwp1_3/calibration.py` (ba cách hiệu chuẩn, P1-S), `experiments/pwp/pwp1_3/run_pwp1_3.py`. Code
PA-2 (`experiments/pwp/common/`, `experiments/pwp/pwp1_2/run_pwp1_2.py`) chỉ được import, không sửa.

1. **ŷ của từng mô hình.** P1: đầu ra `models.P1.predict` của PA-2 (đã cắt [lo; hi]), lấy từ
   `results/pwp1_2/preds/{E2,E2b}.parquet`. B1, B2: đầu ra thô của PA-2 cộng `b0_mean` của fold, tức là dự đoán C = 0 của
   A7 (đầu ra thô của B1/B2 quanh 0, nên pF của nó không có nghĩa). Với K, việc cộng hằng số này không đổi kết quả so
   với PA-2 (offset ước lượng lại trong cửa sổ). B0 = K của PA-2. B3: chỉ chép số PA-2.
2. **Cửa sổ hiệu chuẩn** như `run_pwp1_2.calibrated`: các ô có t ∈ [day0; day0 + C) và cả y lẫn ŷ hợp lệ (không dùng
   mặt nạ A2 trong cửa sổ). Với S, ŷ = P1-S ở δ = 0.
3. **Cửa sổ rỗng hoặc C = 0** (mọi cách hiệu chuẩn): tham số = 0 và trả lại đúng ŷ, không biến đổi (với F: không đi qua
   pf rồi đổi ngược). Khi cửa sổ có ô, F luôn đi qua pf: vì `pf` chặn ở 0,1 kPa, mọi ŷ ≥ −0,1 kPa thành −0,1 · 10^b_F;
   F không tạo được áp lực dương nên trên E2b F chỉ mang tính báo cáo.
4. **S khi kiểm tra.** `S' = clip(S + δ, 0,001; 1)` (S NaN giữ NaN), `u = clip(m61(S', tham số P1-S), lo, hi)`; với E2b
   bể nước treo chạy trên S' từ đầu chuỗi. Hàm mục tiêu của `minimize_scalar` là tổng bình phương trên các ô cửa sổ ở mục
   2, dùng `xatol` mặc định của scipy.
5. **Huấn luyện P1-S.** Phần dư `y − clip(m61(clip(S + δ_i, 0,001; 1)), lo, hi)` trên các mẫu giờ tròn có y và S hợp lệ
   (như PA-2), không trừ trung bình theo chuỗi (δ_i thay b_i). Tham số `[α, n, δ_1..δ_N]` (E2, a = 0) hoặc
   `[α, n, S*, a, τ, δ_1..δ_N]` (E2b), cận và điểm khởi đầu như `models.P1`. Với a = 0, ψ chỉ phụ thuộc từng ô, nên phần
   dư chỉ tính tại các mẫu huấn luyện (cùng giá trị, ít bộ nhớ hơn). Jacobian sai phân hữu hạn mặc định của scipy.
6. **Mặt nạ đánh giá chung** = tập ô của PA-2 (mặt nạ A2 sau cửa sổ C ∩ mọi mô hình PA-2 kể cả ba seed B3 đều có dự
   đoán) ∩ mọi biến thể PA-3 có dự đoán. Số ô thiếu của mỗi biến thể theo fold ghi vào `pwp1_3_errors.csv`; ô thiếu bị bỏ
   cho mọi biến thể cùng lúc.
7. **Oracle.** Tham số hiệu chuẩn ước lượng trên các ô của mặt nạ đánh giá (C = 14) của chính chuỗi kiểm tra; tính cho
   E2 và E2b. Nhãn: `ORACLE_K` (P1, B1), `ORACLE_S` (P1).
8. **Bootstrap.** Dòng gộp: khối = trạm (E2) hoặc hố (E2b), 1 000 lần rút, seed 17, mọi biến thể (cả B0 và oracle) tính
   trên cùng lần rút. Dòng theo trạm/hố: khối = đoạn giữa hai lần bắt đầu đợt mưa (B.11, `run_pwp1_2.event_blocks`). CI
   trong `pwp1_3_metrics.csv` là CI của SS; CI trong `pwp1_3_paired_diff.csv` là CI của hiệu RMSE.
9. **B1\*** ở các cấu hình khác E2 C = 14 (C = 3, 30, E2b) cũng là biến thể B1 có RMSE thấp hơn trong cấu hình đó; chỉ
   dùng cho bảng hiệu, không cho tiêu chí.
10. **Tái lập (2.2).** Mỗi fold E2: fit lại `models.B1` và `models.P1(fix_a=True, lo=−100, hi=0)` qua
    `run_pwp1_2.CFG["E2"]`; RMSE gộp C = 14 tính bằng `run_pwp1_2.calibrated` trên tập ô PA-2 sau khi thay cột B1, P1 bằng
    bản fit lại. Đạt khi |ΔRMSE| ≤ 0,05 kPa cho cả hai và |Δα|/α, |Δn|/n ≤ 1e-4 ở mọi fold. Ghi thêm sai khác lớn nhất của
    dự đoán thô (thông tin). Không đạt thì dừng trước khi fit P1-S.
11. **Cờ chạm biên** trong `pwp1_3_p1s_params.csv`: tham số cách cận dưới hoặc trên ít hơn 1e-6 · (cận trên − cận dưới);
    với δ_i ghi số chuỗi huấn luyện chạm biên. `status == 0` của `least_squares` ghi vào bảng lỗi.
12. **`pwp1_3_calib_params.csv`.** θ_r, θ_s (`features.theta_bounds`) tại ô cuối cùng của cửa sổ; trung bình S trên các
    ô cửa sổ (mục 2) và trên các ô của mặt nạ đánh giá.
13. **Hình.** `pwp1_3_fig_rmse_by_calib.png`: đường ngang B0 = RMSE B0 của E2 C = 14; điểm C = 0 của P1 và B1 lấy từ
    `pwp1_2_metrics.csv` (E2, C0, gộp). `pwp1_3_fig_ts_toronegro.png`: chuỗi `D2|Toro Negro|dep04|wc5_100cm|suction100`
    (chuỗi E2 duy nhất ở Toro Negro 100 cm), 90 ngày từ day0 + 14, chỉ các ô của mặt nạ đánh giá.
14. MAE vùng ướt: y > −10 kPa (E2), y > −2 kPa (E2b), như PA-2.
