# m14_2 deviations

Plan: `artifacts/decisions/m14_2_plan.md` (`3c4d4c3`). Base: `main` tại `a747d7c`. Prototype thử nghiệm, không tuyên bố vận hành. FS < 1 là của mô hình với đất và tham số giả định, không phải dự báo sạt lở.

File này được ghi ngày 2026-11-04, sau khi viết code và chạy dev một lần, trước lần chạy chính thức. Phạm vi dev theo plan mục 4: MCC mùa 2017, cấu hình chính, 3 ô R-ID, cộng lần chạy G2. Dev không tính FS của R-GPM (cả trong lẫn ngoài cửa sổ sự kiện) và không đếm ngày FS < 1. D1–D15 do agent ghi, chưa qua duyệt. **Chưa có lần chạy chính thức** (D14).

## Công cụ

- **D1. HYDRUS, dùng lại m14_1.**
  - `H1D_CALC.EXE` cùng SHA256 với m14_1 D1 (`63bc242c…1634674`). File nhị phân không được commit.
  - Các hàm của `run_m14_1_hydrus.py` được import, không chép lại:
    - `SOLVER` (thiết lập A, D10), `hCritS` = 0, `hCritA`, `season_rain` (D6);
    - `run_status` (quy tắc không hội tụ của D10), `read_balance`, `read_atm_prec`;
    - `read_obs` và `hydrus_daily` (cho G2), `hydrus_version`.
  - `run_hydrus2` mới là `run_hydrus` của m14_1, thêm lớp nền B2, các độ sâu quan trắc mới, profile ban đầu `h0(x)` và `tAtm` tùy ý.
  - **Gọi HYDRUS.** Script gọi trực tiếp `[exe, ws, "-1"]`, đúng lệnh mà `phydrus` `simulate` dùng.
    - stdout bị bỏ.
    - Giới hạn 3600 s; quá giờ cho mã thoát −1, tức `RC_-1`, tức không hội tụ.
  - **Chạy song song.** 8 lần chạy cùng lúc (luồng, mỗi lần một thư mục). `write_input` chạy trong khóa, vì `pd.option_context("display.precision", 12)` (m14_1 D2) là biến toàn cục.
- **D2. Đọc `Obs_Node.out`.**
  - Mỗi nút có 3 cột: `h theta Temp`.
  - Thời gian in 4 chữ số thập phân (ngày), θ 4 chữ số, h 2 chữ số (cm). Vì vậy:
    - kiểm tra đủ giờ dùng sai số 0,01 h;
    - δ có độ phân giải 0,01 điểm phần trăm.
  - Hàm đọc assert số nút trong header bằng độ sâu + 1.
  - HYDRUS nhận 7 điểm quan trắc, nên không bỏ điểm nào (plan mục 2).

## Dữ liệu (plan mục 1)

- **D3. Tập điểm và tâm cụm.**
  - **TT:** `label == 1` và `district == "Tram Tau"` của `lsa2_3_dataset_2017-10-10.parquet` (1258 điểm).
  - **MCC:** `district == "Mu Chang Chai"` của `lsa2_5_explore_20170802_positives_features.parquet` (1171 điểm).
    - Tập 2017-08-02 còn có Mường La (751 điểm, Sơn La).
    - Plan gọi sự kiện là "MCC" và "hai sự kiện 2017 ở Yên Bái", và giới hạn TT trong Yên Bái, nên bỏ Mường La.
    - Con số "10 điểm MCC nằm trong footprint TT" của plan là 3 điểm Mù Cang Chải + 7 điểm Mường La trong bảng lsa2_2.
  - Hai file đã loại sẵn các điểm mơ hồ theo quy tắc lsa2_3. Script assert số điểm bằng `n_assigned` của bảng Amatya.
  - β lấy từ cột `slope` của cùng file.
  - Script assert `x, y` là EPSG:32648 (lệch ≤ 1 m so với chiếu lại lon/lat bằng pyproj).
  - Kết quả (`m14_2_sites.csv`):

    | Sự kiện | Tâm (vĩ độ; kinh độ) | Cách `YenBai_001` | Điểm < 10° bị loại | β p25 / p50 / p75 |
    | --- | --- | --- | --- | --- |
    | MCC | 21,806; 104,085 | 0,70 km | 67 | 17 / 22 / 28° |
    | TT | 21,528; 104,375 | 43,6 km | 26 | 24 / 30 / 35° |

- **D4. GPM.**
  - Tải bằng `crawl()` của `experiments/iot/m12/crawl_m12_11_gpm_2010_2016.py`. Hàm này là cell 2–6 của notebook, thêm timeout và thử lại:
    - IMERG V07 `precipitation`;
    - vùng đệm 15 km;
    - tổng ngày của các ảnh nửa giờ × 0,5;
    - trung bình ở scale 11132.
  - Script chỉ đổi khoảng ngày (2017-01-01 đến 2023-12-31) và thư mục (`data/m14_2/`, các phần theo năm ở `data/m14_2/chunks/`).
  - Như file gốc, `filterDate` không gồm ngày END, nên 2023-12-31 là NaN (ngoài mùa).
  - Ngày GPM là ngày UTC.
  - File `YenBai_001` tải lại có SHA256 khác file gốc (cách ghi số thực khác). G1 so giá trị, không so hash.

## Thời gian và cách đếm (plan mục 2 và 5)

- **D5. UTC và UTC+7.**
  - t = 0 của HYDRUS là 1/4 00:00 UTC. Mưa ngày chia đều trong ngày UTC (m14_1 D5, D6).
  - Giá trị in ở cuối mỗi giờ là trạng thái tại thời điểm đó. Ngày địa phương của nó là ngày của (thời điểm + 7 h).
  - Cửa sổ sự kiện, đếm ngày và khoảng phân tích dùng ngày địa phương UTC+7.
- **D6. Khoảng phân tích.**
  - Lần cắt (Q14_2a), ngày FS < 1 (Q14_2b) và đợt FS < 1 (W1) chỉ tính giờ có ngày địa phương 1/5–31/10. Tháng 4 là khởi động, như m14_1 D5.
  - Một lần cắt cần cả hai giờ nằm trong khoảng này.
  - **Mẫu số của tỷ lệ ngày khác:** mọi ngày 1/5–31/10 của các mùa hội tụ (184 ngày mỗi mùa), đúng chữ của plan. Ngày trong cửa sổ không bị trừ khỏi mẫu số.
  - "Ngoài mọi cửa sổ sự kiện" bỏ cả hai cửa sổ ở cả hai vị trí: MCC 31/7–3/8 và TT 8/10–11/10, năm 2017.
- **D7. Q14_2b khi một mùa không hội tụ.**
  - Trúng hay không xét trên lần chạy 2017 của chính vị trí sự kiện.
  - Sự kiện có mùa 2017 không hội tụ là `NOT_CONVERGED`. Trong bảng của plan, nó được tính là không trúng.
  - Lớp tổng chỉ là `NOT_CONVERGED` khi cả hai sự kiện đều `NOT_CONVERGED`. Trạng thái từng sự kiện ghi cạnh lớp.

## Cột và R-ID (plan mục 2 và 4)

- **D8. Cột B2 và điểm quan trắc.**
  - Lớp nền có cùng θr, θs, α, n, l; Ks = Ks của đất × 0,01.
  - Nút tại z = H thuộc lớp đất.
  - Điểm quan trắc nằm trong cột:
    - B1 và B2(300): 7 điểm;
    - B2(150), dài 250 cm: 6 điểm, không có 300 cm.
  - Ban đầu của R-GPM: h(x) = −100 − (x + L), tức −100 cm ở đáy.
- **D9. R-ID.**
  - **β:** cấu hình chính dùng β = p50 "của từng sự kiện". Vì vậy ngưỡng được báo cho cả hai β p50 (MCC 22°, TT 30°). FS tính lại, không chạy lại HYDRUS.
  - **Thiết lập:** z = 150 cm cho cả hai cột. Mưa vào bằng bản ghi khí quyển theo giờ: I mm/h trong D giờ, rồi 72 h bằng 0. Cân bằng nước in tại D và cuối.
  - **Ban đầu:** thủy tĩnh, h(x) = h_z − z − x.
    - Ở trạng thái ướt (h_z = −50 cm), mực nước ban đầu ở 200 cm.
    - Ở B1, h dương đến đáy (+200 cm). Biên dưới vẫn thoát nước tự do theo plan.
  - **Phá hủy:** min FS lấy trên cả D + 72 giờ. Nếu FS < 1 ngay giờ đầu, giờ đó được tính vào δ.
  - **Ngưỡng tại mỗi D:**
    - Ngưỡng là I nhỏ nhất có min FS < 1.
    - Cận dưới là I hội tụ lớn nhất nhỏ hơn ngưỡng mà có FS ≥ 1; không có thì là 0.
    - `UNRESOLVED` nếu có ô không hội tụ nằm giữa cận dưới và ngưỡng.
    - Không ô nào phá hủy thì là `NO_FAILURE`. Ngoại lệ: nếu có ô không hội tụ lớn hơn I hội tụ lớn nhất thì là `UNRESOLVED`.
    - Tỷ số với Caine và Guzzetti là `NaN` khi `UNRESOLVED` hoặc `NO_FAILURE`.
- **D10. W1.**
  - 100·θ₆₀ theo giờ được lặp thành 6 ô 10 phút của giờ đó. ρ = 10 (`YenBai_001`, `config/simulator_v1.yaml`).
  - Một đợt FS < 1 là một chuỗi giờ liên tiếp có FS < 1 trong khoảng phân tích. Lúc bắt đầu đợt được so ở ô cuối của giờ đó.
  - Thời gian báo trước tính từ lần W1 bật gần nhất trong 72 h. Trạng thái:
    - `ON_WITHIN_72H`: W1 bật trong 72 h trước;
    - `ON_SINCE_BEFORE_72H`: W1 đang bật nhưng đã bật từ hơn 72 h trước;
    - `NOT_ON`: W1 không bật.

## Đầu ra và gate (plan mục 7 và 8)

- **D11. Đầu ra.**
  - `m14_2_delta.csv`: mỗi ô một dòng tóm tắt (n, trung vị, p10, p90). Các lần cắt riêng lẻ của cấu hình chính nằm trong `m14_2_verdict.json`.
  - `m14_2_fs_hourly.parquet`: FS ở c′ = 5, φ′ = 30, β = p50 cho mọi lần chạy R-GPM và R-ET, mọi z.
  - Đầu ra thêm:
    - `m14_2_id_cells.csv` (min FS từng ô R-ID);
    - `m14_2_event_rain.csv`;
    - `m14_2_fig_events.{png,pdf}`, `m14_2_fig_id.{png,pdf}`.
- **D12. Gate.**
  - **G1:**
    - `m14_1_vg_params.csv` so với bản ở `artifacts/results/m14_1/`;
    - tập lsa2_3 so với `lsa2_3_dataset_manifest.json`;
    - tập lsa2_5 so với `lsa2_5_explore_20170802_artifact_manifest.parquet`;
    - file GPM `YenBai_001` so với `config/simulator_v1.yaml` (`rain.load_gpm`);
    - bản tải lại: cùng ngày, cùng NaN, max |Δ| ≤ 1e−6 mm.
  - **G2:** thư mục m14_1 `results/m14_1/hydrus_ws/ROSETTA3_Ks1_ET0_2017` còn, nên so θ ngày ở 20 và 60 cm (không so T\*).
  - **G4:** `tests/temporal/test_m14_2_fs.py`, script gọi bằng pytest.
  - **G5:** script chạy ở lần chính thức, và chạy lại trước PR.
- **D13. Dải c′, φ′.** Một lượt tìm (Consensus, 2026-11-04) không ra số đo c′, φ′ của đất tàn tích miền núi phía Bắc Việt Nam. Report ghi "dải giả định".

## Kết quả dev (2026-11-04) và dừng trước lần chạy chính thức

Dev chạy một lần (3610 s): 5 lần chạy HYDRUS, 3 hội tụ.

| Gate | Kết quả |
| --- | --- |
| G1 | FAIL (D15) |
| G2 | PASS: θ ngày 20 và 60 cm trùng `Obs_Node.out` của m14_1, sai số 0,0 |
| G3 | PASS: max \|WatBalR\| 0,001 %; sai số mưa ≤ 5e−12 mm |
| G4 | PASS: 4 test |

R-ID dev (B2(150), khô, D = 24 h):

- I = 1 và 5 mm/h hội tụ, min FS > 1 ở cả hai β.
- I = 20 mm/h không hội tụ (`Error.msg` sau 0,42 ngày). 20 mm/h ≈ Ks Rosetta (47,8 cm/ngày ≈ 20 mm/h).

- **D14. Cột B2(150) bão hòa hoàn toàn và bộ giải bò; dừng theo quyết định của Quynh.**
  - **Hiện tượng.** Lần chạy dev của cấu hình chính (MCC 2017, Rosetta Ks × 1, B2(150), ET 0) chạy bình thường đến khoảng t = 97,7 ngày (7/7/2017).
    - Từ lúc đó cả cột 250 cm bão hòa: θ = θs = 0,5189 ở mọi điểm quan trắc, h bằng đúng độ sâu (mực nước ở mặt đất), hTop = 0.
    - Dòng ra đáy bằng Ks nền (0,478 cm/ngày ≈ 4,8 mm/ngày). Mưa 7–11/7 là 12–19 mm/ngày.
  - **Bộ giải.** Mỗi bước vẫn hội tụ trong 2 vòng lặp, nhưng dt bị giữ ở 1e−8 đến 3e−8 ngày (≈ dtMin của thiết lập A). HYDRUS tiến khoảng 1 giờ mô phỏng mỗi phút thực và không ghi `Error.msg`.
    - Đến giới hạn 3600 s (D1) lần chạy mới tới t = 99,96 ngày. Trạng thái là `RC_-1`, tức không hội tụ.
  - **Hệ quả nếu chạy chính thức như cũ.** Lớp nền thoát ít hơn mưa mùa mưa nhiều, nên phần lớn các mùa B2 (2/3 R-GPM, gồm cấu hình chính) có khả năng dừng như vậy. Khi đó:
    - Q14_2b là `NOT_CONVERGED` ở cấu hình chính (plan mục 2);
    - mỗi lần dừng tốn 1 h máy.
  - **Quyết định (Quynh, 2026-11-04).** Không chạy chính thức. Commit code và deviation hiện tại; Quynh xem lại plan (ví dụ biên trên, Ks nền, định nghĩa không hội tụ) trong một plan mới.
    - Không thử thiết lập bộ giải nào khác.
    - Không tính FS nào của R-GPM.
- **D15. G1 FAIL: GPM `YenBai_001` tải lại khác file cũ ở ngày 1 mỗi tháng.**
  - Hash của `m14_1_vg_params.csv`, tập lsa2_3, tập lsa2_5 và hai file GPM `YenBai_001` (so với `config/simulator_v1.yaml`) đều khớp.
  - Bản tải lại 2017–2023 có cùng ngày và cùng NaN. 2475/2555 ngày trùng tuyệt đối. 80 ngày khác, đều là ngày 1 của tháng:
    - 12 ngày mỗi năm 2017–2022, 8 ngày năm 2023 (đến 1/8/2023);
    - |Δ| trung vị nhỏ, p99 0,11 mm, max 2,20 mm;
    - tổng 2017–2023: 12 877,4 so với 12 876,5 mm;
    - tương quan 0,999985.
  - Code tải là cùng một hàm, nên nguyên nhân có thể là collection `NASA/GPM_L3/IMERG_V07` trên Earth Engine đã đổi ảnh ở mốc đầu tháng sau lần tải cũ. Chưa kiểm được.
  - File GPM của MCC và TT tải cùng lần với bản `YenBai_001` mới, nên cùng trạng thái collection.
  - File trong `satelite_data/data/` không bị sửa.
