# m12_15 plan addendum 2: bộ mô phỏng sinh được bộ dữ liệu dùng được

Ngày: 2026-10-22. Addendum này bổ sung cho `m12_15_plan.md` (`9514b61`) và `m12_15_plan_addendum.md` (`ef57b60`). Nó được commit trước khi viết code m12_15. Khi có khác biệt, addendum mới hơn được ưu tiên. Plan và addendum 1 giữ nguyên.

## 0. Mục tiêu

Quynh muốn chứng minh rằng bộ mô phỏng có thể dùng để xây một bộ dữ liệu mô phỏng (2026-10-22). Không thể chứng minh trọn vẹn với dữ liệu thật hiện có: dữ liệu thật chỉ có hai nút, và nửa TEST hoàn toàn khô. Addendum vì vậy chốt trước **bốn bằng chứng** và giới hạn của từng cái. Báo cáo phải nêu đủ cả bốn, kể cả cái không đạt.

| # | Bằng chứng | Câu hỏi | Nguồn |
|---|---|---|---|
| E1 | Độ giống thật | Thống kê kênh đo của nút mô phỏng có nằm trong khoảng của dữ liệu thật không? | Đã có: `m12_7_realism.csv` và bảng so với nửa TEST thật (Bảng II của bài); chỉ trích lại, không chạy lại |
| E2 | Nhãn sự thật | Bộ dữ liệu có nhãn mà dữ liệu thật không có không? | Theo cấu trúc; kiểm bằng schema |
| E3 | Học trên mô phỏng, thử trên thật (TSTR) | Mô hình học trên nút mô phỏng có dự báo dữ liệu thật tốt bằng mô hình học trên dữ liệu thật không? | Mới, mục 2 |
| E4 | Khả năng phân biệt mô hình | Bộ dữ liệu có tách được các mô hình không, và thứ hạng trên mô phỏng có khớp thứ hạng trên dữ liệu thật không? | Mục 3, dùng kết quả của addendum 1 |

E2 cụ thể là các nhãn sau:
- độ ẩm thật θ ở 3 độ sâu;
- trạng thái nguy hiểm;
- thời điểm phá hủy;
- nhãn lỗi theo từng ô;
- tham số đất và biến dạng của từng nút.

## 1. Bộ dữ liệu xuất ra: LEWS-Sim v0

Xuất đúng các nút đã sinh cho m12_15, không sinh thêm:

| Tập | Nút | Mưa |
|---|---|---|
| TRAIN-M | 24 | Markov hiệu chỉnh |
| TRAIN-G | 24 | GPM 2017–2018 |
| VAL | 24 | GPM 2019–2023 |
| TEST-in | 24 | GPM 2010–2016 |
| TEST-out | 24 | GPM 2010–2016 |

**Tệp.** Thư mục `results/m12_15/dataset/`, gồm:
- mỗi tập một tệp parquet, `m12_15_dataset_{split}.parquet`, một dòng cho mỗi nút × ô 10 phút;
- `m12_15_dataset_nodes.parquet`: tham số của từng nút;
- `m12_15_dataset_manifest.json`: SHA256, số dòng, seed, commit;
- `m12_15_dataset_datasheet.md`: datasheet theo Gebru và cộng sự, tối đa 2 trang.

Mỗi tệp parquet có cột `split`; ngoài ra có các cột sau.

| Nhóm | Cột |
|---|---|
| Khóa | `node_id`, `timestamp_utc` |
| Số đo (cái bộ cảnh báo thấy) | `soil20_meas`, `soil40_meas`, `soil60_meas` (NaN khi mất gói), `tilt_meas`, `rain_bin_mm` |
| Nhãn lỗi | `label20`, `label40`, `label60` (đúng bộ nhãn của m12_7), `packet_lost` |
| Sự thật | `theta20_true`, `theta40_true`, `theta60_true`, `D_true_mm`, `danger` (θ₆₀ ≥ θ_cr), `failed_at_utc` (theo nút) |
| Provenance | `provenance` = `SIMULATED_SENSOR`, `rain_source` (`MARKOV` \| `HISTORICAL_REMOTE_SENSING:GPM_IMERG_daily`), `rain_site`, `rain_year` |

**Datasheet** có các mục:
- mục đích;
- cách sinh: bốn lớp, seed, các commit plan;
- phần nào hiệu chỉnh từ dữ liệu, phần nào giả định (theo bảng tham số của bài báo);
- tách tập và lý do;
- giới hạn: đáp ứng với mưa chưa được kiểm chứng; mất dữ liệu bị đánh giá thấp; độ bão hòa không có trong v0;
- giấy phép và trích dẫn: dòng ghi công Pukrongta (CC BY 4.0) và GPM IMERG;
- câu "không dùng cho vận hành".

**Tái tạo.** Sinh lại một nút bất kỳ từ seed phải cho đúng từng giá trị trong parquet (gate G8).

**Lưu trữ.** `data/` và `results/` bị gitignore. Bộ dữ liệu không commit vào repo; chỉ manifest và datasheet được chép sang `artifacts/results/m12_15/`. Việc công bố bộ dữ liệu (Zenodo hay nơi khác) **không** thuộc m12_15. Quynh quyết định sau.

## 2. E3: học trên mô phỏng, thử trên thật (TSTR)

**Dữ liệu thật.** TEST Pukrongta: nửa sau của Node1 và Node2, đọc bằng `m7.prepare_real`.
- Nửa này đã được đánh giá ở m12_7 với HGB. Báo cáo phải ghi điều đó.
- Mọi cặp TEST hợp lệ đều rơi vào lúc khô (m12_7). E3 vì vậy chỉ kiểm được hành vi lúc khô.

**Đích.** Δ 6 h ở 60 cm, cặp theo `m7.pair_t` trên mask TEST, giống cách đánh giá của m12_15.

**Nguồn huấn luyện.**
- **Sim:** 24 nút TRAIN-M (mưa Markov, hiệu chỉnh từ chính Pukrongta). Đây là nguồn gần chế độ của dữ liệu thật nhất.
- **Real:** TRAIN Pukrongta của chính nút đang đánh giá, như S0 của m12_7.

**Mô hình.**
- Cả 10 mô hình học được của addendum 1 (Ridge, RF, HGB, XGBoost, LightGBM, HGB-L1, MLP, LSTM, GRU, TCN), cùng siêu tham số. HGB-L1 được fit thêm trên nguồn M cho mục này; plan gốc chỉ fit nó trên nguồn G.
- Với nguồn Real, mô hình chuỗi early stop trên 20% cuối của nửa TRAIN thật. Nếu không đủ cặp (< 200), bỏ early stopping và huấn luyện đúng 30 epoch; ghi lại.
- Mốc P0 và P1.

**Chỉ số.** MAE theo nút thật × nguồn × mô hình; tỷ số TSTR/TRTR = MAE(Sim) / MAE(Real).

**Quy tắc (chốt trước).**
- Một mô hình có `TSTR_OK` khi MAE(Sim) ≤ MAE(Real) ở **cả** Node1 và Node2.
- E3 = `SUPPORTED` nếu ít nhất một nửa số mô hình học được (≥ 5/10) có `TSTR_OK`. E3 = `PARTIAL` nếu đạt ở một nút với ≥ 5/10 mô hình. Còn lại là `NOT_SUPPORTED`.
- Kết quả HGB của m12_7 là mốc tham chiếu, không tính vào quy tắc. Ở đó HGB(S1) tốt hơn HGB(S0) ở Node1 nhưng không ở Node2, tính trên trung bình 3 độ sâu.

**Diễn giải.** E3 chỉ cho biết dữ liệu mô phỏng có thay được dữ liệu thật **khi dữ liệu thật ít** hay không. E3 không chứng minh mô phỏng giống thật lúc mưa.

## 3. E4: khả năng phân biệt và thứ hạng

**Phân biệt.** Lấy từ addendum 1: kiểm định Friedman trên 12 bộ dự báo, 48 nút TEST. E4a = `DISCRIMINATES` nếu p < 0,05.

**Ổn định.** Kendall τ giữa thứ hạng (hạng trung bình theo nút) trên TEST-in và trên TEST-out, nguồn G. Chỉ để mô tả.

**Khớp với dữ liệu thật.**
- Kendall τ giữa thứ hạng 12 bộ dự báo trên TEST mô phỏng và thứ hạng của cùng 12 bộ trên TEST thật.
- Thứ hạng trên mô phỏng: nguồn M, nút TEST-in, chế độ khô (`since ≥ 144`), để cùng chế độ với dữ liệu thật.
- Thứ hạng trên thật: nguồn Sim của mục 2, MAE gộp cặp của hai nút.
- E4b = `RANK_AGREES` nếu τ ≥ 0,5 và khoảng tin cậy bootstrap 95% (theo nút mô phỏng, 2000 lần, `rng(17)`) không chứa 0. Ngược lại là `RANK_DIFFERS`.
- Ngưỡng 0,5 được chốt trước. Chỉ có 2 nút thật, nên khoảng tin cậy không tính được ở phía dữ liệu thật. Báo cáo phải ghi điều này.

## 4. Kết luận cho bài báo (chốt trước)

| E3 | E4b | Câu trong bài |
|---|---|---|
| SUPPORTED | RANK_AGREES | Bộ dữ liệu mô phỏng thay được dữ liệu thật khan hiếm khi học mô hình, và xếp hạng mô hình giống trên dữ liệu thật (lúc khô). |
| SUPPORTED hoặc PARTIAL | RANK_DIFFERS | Học trên mô phỏng có ích khi dữ liệu thật ít, nhưng thứ hạng mô hình trên mô phỏng không dự đoán được thứ hạng trên dữ liệu thật; bộ dữ liệu dùng để kiểm thử chuỗi xử lý, không để chọn mô hình. |
| NOT_SUPPORTED | bất kỳ | Bộ dữ liệu cung cấp nhãn sự thật (E2) và độ giống thật về nhiễu (E1), nhưng chưa cho thấy giá trị khi học mô hình cho dữ liệu thật. |

Ở mọi trường hợp, bài phải nêu ba điều:
- E3 và E4b chỉ kiểm được chế độ khô;
- dữ liệu thật có 2 nút ở Thái Lan;
- câu "không dùng cho vận hành".

## 5. Gate thêm

- **G8 (tái tạo bộ dữ liệu).** Sinh lại 3 nút ngẫu nhiên (`rng(17)`) từ seed; mọi cột của parquet bằng nhau (NaN-aware). SHA256 trong manifest khớp tệp.
- **G9 (rò rỉ).** Không nút nào xuất hiện ở hai tập. Năm mưa của TEST không có ở TRAIN-G hay VAL. TSTR không đọc nửa TEST thật khi huấn luyện, kể cả khi chuẩn hóa hay early stop.
- **G6** thêm cột `train_source` ∈ {`Sim`, `Real`} cho bảng TSTR, và `provenance` = `THIRD_PARTY_SENSOR` cho mọi dòng chấm trên dữ liệu thật.

## 6. Đầu ra thêm

- `m12_15_tstr.csv` (mô hình × nút thật × nguồn).
- `m12_15_rank_agreement.json` (τ, khoảng tin cậy, E4a, E4b).
- Thư mục `dataset/` (mục 1).
- Báo cáo có thêm mục "Bộ dữ liệu", với bảng E1–E4 và verdict. Báo cáo được dài tối đa 4 trang.

## 7. Thời gian

TSTR thêm 10 mô hình × 2 nút thật. Phần Real học trên rất ít cặp nên nhanh; phần Sim dùng lại mô hình TRAIN-M đã huấn luyện cho addendum 1, không huấn luyện lại. Xuất parquet mất vài phút.

Nếu không kịp trước 24/10 12:00, bài AI4CONS chỉ thêm một câu về bộ dữ liệu (E1, E2 và kết quả TSTR của m12_7). Phần đầy đủ dành cho ĐATN.
