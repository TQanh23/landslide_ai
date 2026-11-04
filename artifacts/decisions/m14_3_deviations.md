# m14_3 deviations

Plan: `artifacts/decisions/m14_3_plan.md` (`d373556`). Base: `main` tại `df0b282`. Prototype thử nghiệm, không tuyên bố vận hành. Sự thật ở đây là FS < 1 của mô hình, không phải sạt lở thật.

File này được ghi ngày 2026-11-04, sau khi viết code và chạy dev, trước lần chạy chính thức. D1–D8 do agent ghi, chưa qua duyệt. Phần lớn là chỗ phải nối mà plan chưa nói; không đổi bộ báo, lưới κ, cách chia hay bảng diễn giải.

## Đầu vào và code (plan mục 1)

- **D1. Dùng lại m14_2 và m14_1.**
  - Import từ `run_m14_2_slope_fs.py`, không chép lại:
    - `fs_infinite_slope`, `season_axis` (ngày địa phương UTC+7, khoảng 1/5–31/10), `crossings`;
    - lưới `SOILS`, `GPM_COLUMNS`, `EVENTS`, `SLIP_CM`, `C_KPA`, `PHI_DEG`, `BETA_Q`, `MAIN`;
    - `load_site_gpm`, `run_pytest`.
  - Từ m14_1: `season_rain`, `YEARS`, `log`, `sha256`.
  - β p25/p50/p75 đọc từ `results/m14_2/m14_2_sites.csv` (đầu ra m14_2), không đọc lại tập điểm lsa2. m14_3 không có nội dung LSA.
  - SHA256 kiểm cho 6 file m14_2 theo `m14_2_mirror_manifest.json`: hai parquet (plan), cùng `m14_2_events.csv`, `m14_2_w1_lead.csv`, `m14_2_run_status.csv`, `m14_2_sites.csv`. Tất cả khớp.

## Nút ảo (plan mục 2)

- **D2. Lần chạy và seed.**
  - r chạy qua 210 lần chạy R-GPM, ET = 0, theo thứ tự:
    - đất theo `SOILS` của m14_2 (Rosetta Ks × 1, Rosetta Ks × 10, CP Ks × 10);
    - cột theo `GPM_COLUMNS` (B1, B2(150), B2(300), B2′(150), B2′(300));
    - vị trí (MCC, TT), rồi năm 2017–2023.
  - 4 lần chạy CP Ks × 10 cột B2 không hội tụ ở m14_2. Chúng giữ chỉ số r, nhưng không có nút.
    - Tổng là 206 lần chạy × 5 = 1030 nút (prompt ghi 1050).
    - Trong đó miền verdict (B1, B2′) là 126 lần chạy × 5 = 630 nút.
  - Seed 140000–142094. Đã kiểm với 3773 seed đã dùng; không trùng:
    - `used_seeds()` của m13_1;
    - seed m13_1 (`M131_SEEDS` của m13_2);
    - seed chính thức và dev của m13_2 (`seeds(False)`, `seeds(True)`);
    - seed thăm dò 99000–99059.
- **D3. Nối nút ảo** (những chỗ plan chưa nói).
  - **Chỉ số nút:** `sample_params` cần chỉ số i. Dùng i = 24 + k, thuộc dải VAL như m13_1 (i 24–39). i chỉ chọn nhóm tham số, mà VAL và TEST_IN có cùng dải.
  - **Thứ tự rng:** giữ như `node.py` (m13_1) trên `rng(seed)`:
    1. `sample_params`;
    2. `constrain` với nhánh C, m của `YenBai_001` (rng riêng `40000 + seed`);
    3. ba lần rút Markov (bỏ kết quả);
    4. `sensor.draw`.
  - **Kích thước mảng:**
    - `sensor.draw` rút trên cả mùa: n = 214 ngày × 144 = 30816 ô (1/4–31/10).
    - `sensor.apply` áp đến giờ dừng HYDRUS: m = 6 × số giờ có trong `m14_2_hydrus_obs.parquet`. Với B2 `SATURATED`, số giờ này ngắn hơn.
    - Như vậy lần rút không phụ thuộc giờ dừng, đúng như docstring của `sensor.draw`.
  - `constrain` có thể báo lỗi khi θ0 > θs. Đã kiểm cả 1030 seed trước khi sinh chuỗi: không lỗi.
  - **θ:** mảng (m, 3) gồm 100·θ ở 20, 40, 60 cm. Mỗi giá trị giờ được lặp ở 6 ô.
    - Ô 6k..6k+5 mang giá trị in ở cuối giờ k, như m14_2 D10.
    - Vì vậy t_FS của giờ k là ô 6(k+1) − 1.
  - **`Dv`:** mảng 0 dài m. `apply` vẫn tính độ nghiêng nhưng không dùng.
  - **`rain_mm` (chỉ cho raindrop, nhiệt độ, độ ẩm; không chấm):**
    - mưa ngày GPM / 144, chia đều trong ngày UTC, như đầu vào HYDRUS (`season_rain`, ngày < 0,1 mm = 0);
    - MCC dùng file `YenBai_001` (m14_2 D17), TT dùng `data/m14_2/gpm_TT.csv` (chỉ đọc).
  - **`local_h`:** `hydrology.local_hour(n)`, ô 0 là 1/4 00:00 UTC.
  - **W1:** `w1_relative(x60, ρ)` đã áp R0 (`layer0`) bên trong, như m13_1. W1 với ρ = 3 và 5 là `hold_alarm` trên cùng điểm số, giống hệt gọi `w1_relative` với ρ đó.

## Sự thật và chấm (plan mục 1, 5)

- **D4. Đợt nguy hiểm và ô.**
  - **Lần cắt:** `crossings` của m14_2 (FS ≥ 1 sang < 1, cả hai giờ trong 1/5–31/10 địa phương).
  - **Gộp:** "hai đợt cách nhau dưới 24 h" được hiểu là: lần cắt đến sau cuối chuỗi FS < 1 trước đó ít hơn 24 giá trị giờ có FS ≥ 1. t_FS là lần cắt đầu.
  - **B2 nền Ks/100:** dùng chuỗi như đã lưu trong parquet, đến và gồm giờ dừng `SATURATED` (m14_2 D16).
  - **Ô:** ô lưới của m14_2 (đất, cột, z, c′, φ′, nhóm β), gộp hai vị trí như `m14_2_events.csv`; β khác nhau theo vị trí. Mô tả theo vị trí là cùng ô, chỉ lấy một vị trí.
  - **Ô được chấm:** trong mỗi tập (SELECT, EVAL), ô có ≥ 1 đợt nguy hiểm trong tập đó. Verdict chỉ dùng cột B1, B2′(150), B2′(300).
- **D5. Chấm.**
  - **Phát hiện:** đợt báo (`episodes`, 6 h) bắt đầu ở ô s ∈ [b − 432, b], với b là ô của t_FS.
  - **Báo sai:** đợt báo thỏa cả hai điều kiện sau thì là báo sai:
    - bắt đầu trong 1/5–31/10 địa phương;
    - không giao [b − 432, b + 144] của đợt nguy hiểm nào của ô đó trong cùng lần chạy.
  - **Tỷ lệ báo sai:**
    - Báo sai được đếm theo (nút, ô).
    - Tỷ lệ của ô = tổng báo sai / (tổng ngày nút-mùa / 30).
    - "Ngày mùa có dữ liệu" là ngày địa phương 1/5–31/10 có giờ HYDRUS, như `n_days` của m14_2. Mẫu số này giống nhau cho chuỗi đo và chuỗi không nhiễu, nên ngày mất gói vẫn được tính.
  - **Ngưỡng báo sai** (chọn κ và Q14_3b): "báo sai ≤ 1,0" là trung vị qua các ô được chấm của tỷ lệ báo sai từng ô.
  - **Lead trung vị:** gộp mọi (đợt × nút) được phát hiện của các ô được chấm.
  - **Không nhiễu:** chuỗi giống nhau cho K nút, nên được đếm một lần mỗi lần chạy. Tỷ lệ gộp không đổi.
  - **Bootstrap:**
    - Mỗi thống kê dùng chỉ số mới từ `rng(17)`, kích thước (2000, số ô); KTC là phân vị 2,5–97,5 của trung vị.
    - Phép so cặp (WS − W1, không nhiễu − đo) dùng các ô được chấm ở cả hai.
  - **Nhãn 60 cm:** tỷ lệ ô có nhãn khác `CLEAN` trong [b − 432, b].
  - **`m14_3_false_alarms.csv`:** theo (lần chạy, nút, bộ báo): số đợt báo trong mùa, số ngày, và số đợt báo xa đợt nguy hiểm của mọi ô. Số này không phụ thuộc ô. Tỷ lệ theo ô nằm trong `m14_3_cell_metrics.csv`.

## Thứ tự, dev và gate (plan mục 3, 8)

- **D6. Hai lượt.**
  - Lượt 1 chấm các lần chạy SELECT (năm lẻ) và chọn κ.
  - Sau đó ghi `m14_3_selected.json` (flush, fsync), đọc lại, log thời điểm.
  - Lượt 2 chấm EVAL.
  - G4 kiểm ba điều: thời điểm ghi < thời điểm bắt đầu EVAL, κ đọc lại bằng κ đã chọn, và thứ tự dòng log.
- **D7. Dev và gate.**
  - **Phạm vi dev, plan và prompt khác nhau.** Plan mục 3 ghi dev "chỉ kiểm G2–G4"; prompt ghi "kiểm G1–G3, G5".
    - Dev chạy G1, G2, G3, G5.
    - G4 là `NOT_APPLICABLE`, vì chọn κ cần chấm sự thật trên SELECT mà dev không được làm.
    - Phần đếm lần cắt của G1 và G3 chỉ tái lập số đã công bố của m14_2. Dev không chấm bộ báo nào với sự thật.
  - **G1:**
    - SHA256 của 6 file;
    - FS (c′ = 5, φ′ = 30, β p50) của cả 346 chuỗi R-GPM và R-ET trong `m14_2_fs_hourly.parquet`;
    - số lần cắt của cả 675 ô trong `m14_2_events.csv`, gồm 27 ô ET.
  - **G2:** chạy hai lần cùng seed cho 2 nút của lần chạy dev, rồi so chuỗi 60 cm (NaN-aware) và nhãn.
  - **G3:** đợt nguy hiểm (sau khi gộp) và W1 không nhiễu trên cấu hình chính phải cho đúng 4 thời điểm và 4 `NOT_ON` của `m14_2_w1_lead.csv`.
  - **Kiểm đường code trên sự thật giả.** Đã chạy hai lần, ra thư mục scratch, kết quả bỏ đi.
    - Script thay giờ nguy hiểm bằng mốc tổng hợp (mỗi 480 h), chỉ dùng 5 lần chạy, không chạy pytest.
    - Lần 2 nới ngưỡng báo sai để đi qua nhánh có κ.
    - Mục đích là bắt lỗi code trước lần chạy chính thức. Không lần nào chấm sự thật FS < 1 của m14_2.
  - **Tự kiểm trong script:** `self_check()` kiểm quy tắc gộp, mép cửa sổ M(t) (24 h) và ngưỡng 144 ô hợp lệ.
- **D8. Kết quả dev** (2026-11-04; MCC 2017, Rosetta Ks × 1, B1, 2 nút; 16 s).

  | Gate | Kết quả |
  | --- | --- |
  | G1 | PASS: SHA256 khớp; 346/346 chuỗi FS, max \|Δ\| = 0; 675/675 ô khớp số lần cắt (tổng 2184) |
  | G2 | PASS: không trùng seed; 2 nút giống hệt |
  | G3 | PASS: 4 đợt (TT 2017-10-10 22:00, 2018-06-25 00:00, 2018-08-30 16:00, 2022-08-26 00:00 UTC), cả 4 `NOT_ON` |
  | G4 | `NOT_APPLICABLE` (D7) |
  | G5 | PASS: 199 test |

  Nút dev (chỉ đếm đợt báo, không chấm sự thật):
  - Mất gói ở 60 cm khoảng 11 %; nhãn khác `CLEAN` khoảng 12 %.
  - Số đợt báo cả mùa W1 ρ = 10: 0 (không nhiễu), 0 và 0 (hai nút).
  - Số đợt báo cả mùa WS κ = 0/1/2: 9/8/9 (không nhiễu), 19/24/48 và 31/31/42 (hai nút).
