# m16_1 report: gói dữ liệu cho dashboard thử nghiệm

**G1–G7 đều PASS. Gói dữ liệu có 13 file, 5,9 MB; timeline có 697 366 dòng (5,5 MB parquet).** m16_1 dựng sẵn mọi chuỗi mà dashboard m16_2 cần (3 kịch bản × 2 dict QC × 2 quy tắc) và kiểm chúng khớp các artifact đã có. Không chọn lại ngưỡng, không đổi ma trận.

- **Gate:**
  - G1: 84 file đầu vào khớp manifest (`gpm_TT.csv` không có manifest, kiểm gián tiếp qua G4, D2).
  - G2: `MCC_S1` với QC placeholder trùng ca A của m15_2 ở 155 520 dòng, mọi cột chung.
  - G3: dict m12_30 tái lập `health_ok`, `NODE_DEGRADED` và nhãn QC 60 cm của m12_30 (tỷ lệ so ở rtol 1e−12, D9).
  - G4: t_FS = 10/10/2017 22:00 UTC; alarm WSR trước pipeline 648 / 375 ô như m15_2; lead 8,8 h như `m14_4_episodes.csv`.
  - G5: Pukrongta trùng bảng QC và health của m12_6. G6: 0 vi phạm thứ tự lớp. G7: provenance hợp lệ, không trộn nhãn; 238 test và smoke test PASS.
- **Căn cứ:** plan `20c0931`, deviation D1–D11 (`f0a50ae`). Dev 3 lần, kiểm đường code 2 lần (lần 1: G3 lệch chữ số cuối do CSV, pytest con crash `0xC0000005`; đã sửa, D11), chạy chính thức 1 lần (100 s).
- **Nhãn:** nút mô phỏng và nút phát lại HYDRUS `SIMULATED_SENSOR`; Pukrongta `THIRD_PARTY_SENSOR` (truyền `SIMULATED_REPLAY`); mưa GPM `HISTORICAL_REMOTE_SENSING`; bản đồ lsa2_8 `HISTORICAL_EVENT`; FS là đầu ra mô hình m14_2.

**Thời lượng mỗi mức (giờ, quy tắc `wsr`, cộng các nút).** `MCC_S1`: 3 nút × 1 440 h = 4 320 h mỗi vị trí. `TT_2017`: 1 nút, 5 136 h (1/4–31/10/2017) mỗi vị trí. Placeholder → m12_30.

| Kịch bản · vị trí | NORMAL | ADVISORY | WATCH | WARNING | DANGER | NODE_DEGRADED |
| --- | --- | --- | --- | --- | --- | --- |
| MCC_S1 · HIGH | 0 → 0 | 0 → 0 | 1 738,8 → 3 637,0 | 63,7 → 157,2 | 0,2 → 0,2 | 2 517,3 → 525,7 |
| MCC_S1 · MEDIUM | 0 → 0 | 1 738,8 → 3 637,0 | 63,7 → 157,2 | 0,2 → 0,2 | 0 → 0 | 2 517,3 → 525,7 |
| MCC_S1 · LOW | 1 738,8 → 3 637,0 | 63,7 → 157,2 | 0 → 0 | 0,2 → 0,2 | 0 → 0 | 2 517,3 → 525,7 |
| TT_2017 · HIGH | 0 → 0 | 0 → 0 | 1 514,2 → 4 705,7 | 21,7 → 56,8 | 0 → 0,5 | 3 600,2 → 373,0 |
| TT_2017 · MEDIUM | 0 → 0 | 1 514,2 → 4 705,7 | 21,7 → 56,8 | 0 → 0,5 | 0 → 0 | 3 600,2 → 373,0 |
| TT_2017 · LOW | 1 514,2 → 4 705,7 | 21,7 → 56,8 | 0 → 0 | 0 → 0,5 | 0 → 0 | 3 600,2 → 373,0 |

- Tỷ lệ `NODE_DEGRADED`: `MCC_S1` 58,3 % → 12,2 %; `TT_2017` 70,1 % → 7,3 %.
- `PUKRONGTA` không có vị trí và không có mức ghép (chỉ QC, health, W1).

**Mốc phát lại `TT_2017`** (`m16_1_milestones.csv`, quy tắc `wsr`, giờ UTC, lead tính đến t_FS):

| Mốc | Placeholder | m12_30 |
| --- | --- | --- |
| t_FS − 72 h | 7/10 21:50 (72 h) | như bên trái |
| R72 ≥ 80 mm lần đầu | 10/10 13:00 (8,8 h), `health_ok` sai | 10/10 13:00 (8,8 h), `health_ok` đúng |
| WSR bật lần đầu (alarm thô) | 10/10 13:00 (8,8 h) | 10/10 13:00 (8,8 h) |
| ≥ `ADVISORY` ở HIGH · MEDIUM | 7/10 21:50 (72 h; WATCH · ADVISORY) | như bên trái |
| ≥ `ADVISORY` ở LOW | 10/10 14:30 (7,3 h) | 10/10 13:00 (8,8 h) |
| t_FS (FS = 0,914) | 10/10 22:00 (ô 21:50) | như bên trái |

- Lead ở HIGH và MEDIUM chỉ là ô đầu cửa sổ: lớp không gian một mình đã cho WATCH và ADVISORY, không đến từ WSR (như m15_2).

Mức ghép của `TT_2017` tại Trạm Tấu là số mới, chỉ mô tả: trong cửa sổ [t_FS − 72 h, t_FS], mức cao nhất ở HIGH · MEDIUM · LOW là WARNING · WATCH · ADVISORY với cả hai dict, và số ô `NODE_DEGRADED` giảm từ 285/433 xuống 25/433.

**Giới hạn** (plan mục 4, nguyên văn):

- Mọi giới hạn của m14_4, m15_2 và m12_30 áp dụng. Dict m12_30 chỉ có căn cứ từ Node2 Pukrongta, bắt lỗi kẹt chậm (khoảng 23 h).
- Đặt nút `TT_2017` tại Trạm Tấu dùng mưa và đất của chính Trạm Tấu (m14_2) nhưng nhiễu cảm biến và ngưỡng W1/W3 của `YenBai_001`.
- Pukrongta là dữ liệu Thái Lan, mùa khô; chỉ dùng để cho thấy QC/health trên chuỗi đo thật.
- Mức ghép là trạng thái hiển thị của prototype, không phải cảnh báo.

Prototype thử nghiệm, không tuyên bố vận hành. **Mức ghép là trạng thái hiển thị của một prototype; sự thật ở đây là FS < 1 của mô hình, không phải sạt lở thật.**
