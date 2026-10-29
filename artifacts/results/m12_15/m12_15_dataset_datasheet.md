# Datasheet: LEWS-Sim v0 (m12_15)

Theo khung *Datasheets for Datasets* (Gebru và cộng sự, 2021). Tệp này do `run_m12_15_deep_baselines.py` sinh; SHA256,
số dòng và seed của từng tệp nằm trong `m12_15_dataset_manifest.json`.

**Không dùng cho vận hành.** Đây là dữ liệu mô phỏng của một prototype nghiên cứu, chưa kiểm chứng ngoài thực địa; không
được dùng để ra quyết định cảnh báo cho người hay công trình.

## Mục đích
Bộ dữ liệu cho phép thử chuỗi xử lý IoT cảnh báo sạt lở (QC, dự báo độ ẩm 6 h, cảnh báo) trên các nút LoRaWAN ảo có
**nhãn sự thật** mà dữ liệu thật không có: độ ẩm thật θ ở 20/40/60 cm, trạng thái nguy hiểm (θ₆₀ ≥ θ_cr), thời điểm phá
hủy, nhãn lỗi từng ô và tham số đất, biến dạng của từng nút.

## Thành phần
| Tệp | Tập | Nút | Dòng | Nút phá hủy |
|---|---|---|---|---|
| `m12_15_dataset_train_m.parquet` | TRAIN_M | 24 | 139 040 | 12 |
| `m12_15_dataset_train_g.parquet` | TRAIN_G | 24 | 92 440 | 20 |
| `m12_15_dataset_val.parquet` | VAL | 24 | 132 564 | 14 |
| `m12_15_dataset_test_in.parquet` | TEST_IN | 24 | 139 478 | 13 |
| `m12_15_dataset_test_out.parquet` | TEST_OUT | 24 | 154 149 | 13 |
| `m12_15_dataset_nodes.parquet` | ALL | 120 | 120 | – |

Một dòng = một nút × một ô 10 phút (chuỗi dừng tại lúc phá hủy). Cột: `split`, `node_id`, `timestamp_utc`, `soil20_meas`, `soil40_meas`, `soil60_meas`, `tilt_meas`, `rain_bin_mm`, `label20`, `label40`, `label60`, `packet_lost`, `theta20_true`, `theta40_true`, `theta60_true`, `D_true_mm`, `danger`, `failed_at_utc`, `provenance`, `rain_source`, `rain_site`, `rain_year`.
`soil*_meas` là số đo (làm tròn 1%, NaN khi mất gói); `label*` theo bộ nhãn m12_7 (`CLEAN`, `AMBIGUOUS_100`,
`FAULT_ZERO`, `FAULT_STARTUP`, `FAULT_GAP`); `rain_bin_mm` là lượng mưa đầu vào của ô (mm), không bị che khi mất gói;
`danger` = θ₆₀ thật ≥ θ_cr của nút; `failed_at_utc` là NaT nếu nút không phá hủy. `timestamp_utc` là đồng hồ mô phỏng bắt
đầu 2025-01-01 00:00 UTC cho mọi nút; ngày thật của cửa sổ mưa GPM nằm ở `rain_year` và cột `start_date` của
`m12_15_dataset_nodes.parquet`.

## Cách sinh
Bốn lớp, mỗi nút một seed (`numpy.random.default_rng(seed)`):
1. **Mưa:** TRAIN-M dùng chuỗi Markov ướt/khô với cường độ gamma của m12_7 (`rain_source = MARKOV`). Các tập còn lại
   dùng GPM IMERG V07 ngày ở 3 điểm lưới (Yên Bái, Lai Châu, Sơn La), cửa sổ 60 ngày trong mùa mưa, tách thành ô
   10 phút theo dạng trận tam giác (m12_10); TRAIN-G 2017–2018, VAL 2019–2023, TEST 2010–2016.
2. **Thủy văn:** ba bể đất 20/40/60 cm có field capacity, bão hòa, thấm xuống và bốc thoát hơi theo ngày.
3. **Biến dạng:** v = A·max(0, θ₆₀ − θ_crit)ⁿ·(1 + D/D₀); phá hủy khi D ≥ D_fail; góc nghiêng = góc đầu + c·D + nhiễu.
4. **Cảm biến:** offset, 0–3 lần lắp lại (nhảy ±40 điểm), nhiễu AR(1) và gai, kẹt 100 ở 20 cm, mất gói
   Gilbert–Elliott, mất nhiều ngày, số 0 khi khởi động.

Seed: TRAIN-M và TRAIN-G `3000 + i` (i = 0–23; cùng đất, khác mưa); VAL i = 24–31, TEST-in i = 32–39, TEST-out
i = 40–47, mỗi nhóm × `seed_base` {8000, 8100, 8200}. Commit: plan `9514b61`, addendum `ef57b60`,
addendum 2 `54dc888`, deviations `f5a3878`, code `f5a3878`.

## Phần hiệu chỉnh từ dữ liệu và phần giả định
- **Hiệu chỉnh từ nửa TRAIN của Pukrongta (Node1, Node2):** khoảng tham số nhiễu AR(1), xác suất và độ lớn gai, độ dài
  gai, nhiễu góc nghiêng (phương pháp mô-men mô phỏng, m12_7 D6); các thống kê kênh đo được so với dữ liệu thật trước
  mọi đánh giá (m12_7, `m12_7_realism.csv`).
- **Dữ liệu lịch sử:** mưa ngày GPM IMERG V07 (`HISTORICAL_REMOTE_SENSING`).
- **Giả định:** khoảng tham số đất và thoát nước, bốc thoát hơi, luật biến dạng và θ_crit = θ_s,60 − δ, offset và
  nhảy khi lắp lại, kẹt 100, mất gói và mất nhiều ngày, cách tách mưa ngày thành 10 phút, nhiệt độ và độ ẩm không khí
  (không xuất trong v0).

## Tách tập và lý do
Năm mưa TEST (2010–2016) không có ở TRAIN-G hay VAL; seed VAL/TEST không trùng seed TRAIN. TEST-out khác TEST-in ở tốc
độ thoát nước nằm ngoài khoảng TRAIN, để thử mô hình ngoài miền. VAL chỉ dùng để chọn ngưỡng.

## Giới hạn
- Đáp ứng của độ ẩm với mưa chưa được kiểm chứng với số đo thật lúc mưa (nửa TEST Pukrongta hoàn toàn khô).
- Mất dữ liệu có thể bị đánh giá thấp so với nút thật triển khai dài ngày.
- Không có trạng thái bão hòa trong v0 (θ_s ≤ 98% và không mô phỏng mực nước ngầm).
- Chỉ lớp mưa là của Việt Nam; đất, biến dạng và lớp cảm biến là giả định hoặc chỉnh theo 2 nút ở Thái Lan.
- Các nút dùng chung điểm-năm mưa nên không độc lập hoàn toàn.

## Bằng chứng (m12_15)
E1 (độ giống thật, m12_7): 26/26 chỉ số kênh đo đạt quy tắc của m12_7. E2 (nhãn sự thật): PASS. E3 (TSTR): PARTIAL. E4a: DISCRIMINATES; E4b: RANK_AGREES.
E3 và E4b chỉ kiểm được chế độ khô.

## Giấy phép và trích dẫn
Nhiễu cảm biến hiệu chỉnh từ bộ dữ liệu LoRaWAN của Pukrongta và cộng sự (CC BY 4.0); mưa từ NASA GPM IMERG V07
(Huffman và cộng sự, NASA GES DISC). Khi dùng bộ dữ liệu, ghi công cả hai nguồn. Việc công bố bộ dữ liệu chưa được quyết
định (addendum 2 mục 1); bộ dữ liệu không được commit vào repo.
