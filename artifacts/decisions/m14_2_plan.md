# m14_2 plan: ổn định mái dốc vô hạn có lực hút trên HYDRUS-1D, đối chiếu với hai sự kiện 2017 ở Yên Bái

Ngày: 2026-11-03. Plan được commit trước khi viết code và không sửa sau khi commit. Deviation ghi vào `artifacts/decisions/m14_2_deviations.md` và commit trước khi chạy tiếp. Base: `main` tại `a2fb4a7`. Prototype thử nghiệm, không tuyên bố vận hành (invariant 5). Không dùng GeoStudio hay PLAXIS. Không sửa kết quả hay bản đồ LSA; m14_2 chỉ đọc điểm dương Amatya và độ dốc SRTM đã trích trong lsa2_3 và lsa2_5.

Không sửa: `src/` (chỉ gọi `src/temporal/warning/detectors.py`); `config/simulator_v1.yaml`; kết quả m12_x, m13_x, m14_1, m15_1, lsa2_x; dữ liệu trong `satelite_data/data/` (file GPM mới ghi vào `data/m14_2/`).

Provenance: mưa GPM, đất OpenLandMap và độ dốc SRTM là `HISTORICAL_REMOTE_SENSING`; ngày và vị trí sạt lở (Amatya et al.) là `HISTORICAL_EVENT`; θ, h và FS của HYDRUS là `SIMULATED_SENSOR` khi đưa vào W1, còn lại là đầu ra mô hình.

## 0. Vì sao có m14_2, và những gì đã thấy trước

Simulator dùng ngưỡng phá hủy θ_crit = θ_s,60 − δ, với δ rút đều trong [1,5; 7] điểm phần trăm (`src/iot/simulator/params.py`). Đây là giả định, không có cơ sở cơ học. m13_2 cho thấy mô hình bể chứa chỉ cảm nhận cường độ mưa qua runoff, nên mưa dữ dội làm giảm nguy hiểm. m14_1 đã dựng HYDRUS-1D cho điểm `YenBai_001` và thấy bộ giải không hội tụ khi mưa ngày xấp xỉ Ks.

m14_2 nối HYDRUS-1D với hệ số an toàn (FS) của mái dốc vô hạn có ứng suất hút (Lu & Godt 2008), để có ba thứ cho ĐATN: một δ có cơ sở vật lý, một ngưỡng mưa cường độ–thời gian (I–D) từ mô hình, và một phép đối chiếu với hai sự kiện thật năm 2017.

Đã thấy trước khi viết plan:
- m14_1: tham số van Genuchten (D3), thiết lập số học A và `hCritS` = 0 (D10), danh sách cấu hình hội tụ (D11). Rosetta Ks × 1, Rosetta Ks × 10 và CP Ks × 10 hội tụ 7/7 mùa với cột 150 cm, thoát nước tự do.
- File địa hình SRTM của `YenBai_001` có cùng tọa độ (21,81; 104,08) và cùng giá trị với `SonLa_001`. m14_2 không dùng file đó.
- **Chưa chạy** HYDRUS với cột sâu hơn 150 cm, với lớp nền thấm kém, hay với mưa giờ tổng hợp. Chưa tính FS nào. Chưa xem mưa GPM tại tâm các cụm Trạm Tấu và Mù Cang Chải.

Câu hỏi:
- **Q14_2a (verdict):** δ vật lý, tức θ_s − θ₆₀ tại lúc FS cắt xuống 1, có nằm trong dải δ của simulator không?
- **Q14_2b (verdict):** với mưa GPM thật 2017–2023, FS < 1 có xảy ra trong cửa sổ của hai sự kiện 2017, và hiếm ở các ngày khác không?
- **Q14_2c (mô tả):** ngưỡng I–D từ mô hình nằm đâu so với ngưỡng Caine (1980) và Guzzetti et al. (2008)? W1 trên θ₆₀ của HYDRUS bật trước FS < 1 bao lâu?

## 1. Dữ liệu

- **Sự kiện:** Mù Cang Chải (MCC) 2017-08-02 và Trạm Tấu (TT) 2017-10-10, ngày theo bảng Amatya của lsa2_2 (`results/lsa2_2/lsa2_2_amatya_event_table.csv`). Điểm dương: TT trong Yên Bái từ tập 2017-10-10 của lsa2_3; MCC từ tập 2017-08-02 của lsa2_5. Script ghi đường dẫn và SHA256 của hai file.
- **Tâm cụm:** trung bình tọa độ các điểm dương của mỗi sự kiện, tính trong EPSG:32648. Loại các điểm mơ hồ giữa hai footprint theo quy tắc của lsa2_3 (126 điểm TT nằm trong footprint MCC, 10 điểm MCC nằm trong footprint TT).
- **Độ dốc β:** độ dốc SRTM đã trích cho các điểm dương đó (cột `slope` của tập lsa2). Lấy p25, p50, p75 của từng sự kiện. Chỉ dùng điểm có độ dốc ≥ 10°, báo số bị loại.
- **Mưa:** GPM IMERG ngày tại hai tâm cụm, 2017-01-01 đến 2023-12-31, tải bằng đúng code GEE đã tạo các file `satelite_data/data/gpm_imerg_csv/YenBai_001_*` (cùng sản phẩm, cùng cách tổng hợp ngày). Ghi vào `data/m14_2/gpm_{TT,MCC}.csv`. Cùng lần tải, tải lại điểm `YenBai_001` để kiểm G1. Không tải được thì ghi deviation và dùng `YenBai_001` cho cả hai, ghi khoảng cách đến mỗi tâm.
- **Đất:** `YenBai_001_soil_properties.csv` cho cả hai sự kiện (file đất duy nhất của Yên Bái). Tham số van Genuchten lấy nguyên từ `m14_1_vg_params.csv`, không tính lại. γ_d = 10,89 kN/m³ (cột `gamma_kN_m3`).

## 2. HYDRUS-1D (chốt trước)

Giữ nguyên m14_1: `phydrus` + HYDRUS 4.17 của Quynh, `hCritS` = 0, thiết lập số học A (D10), mưa GPM ngày chia đều trong ngày, ngày < 0,1 mm đặt 0 (D6), ET = 0, mùa 1/4–31/10 với khởi động 1/4 như D5, lưới 1 cm.

**Đất:** Rosetta Ks × 1 (chính), Rosetta Ks × 10, CP Ks × 10. Ba cấu hình này hội tụ 7/7 mùa ở m14_1. Không chạy các cấu hình Ks nhỏ hơn.

**Cột và biên dưới:**
- **B1:** đồng nhất 400 cm, thoát nước tự do. Mặt trượt z ∈ {100, 150, 200, 300} cm.
- **B2(H):** lớp đất H cm trên lớp nền 100 cm cùng tham số giữ nước, Ks_nền = Ks / 100, thoát nước tự do ở đáy. H ∈ {150, 300}. Mặt trượt z = H.
- B2 là cơ chế mực nước treo trên đá gốc phong hóa. B1 là cơ chế chỉ mất lực hút.

**Ban đầu:** như m14_1 (thủy tĩnh, −100 cm ở đáy), đổi theo chiều dài cột.

**Điểm quan trắc:** 20, 40, 60, 100, 150, 200, 300 cm (trong phạm vi cột), in mỗi giờ. Nếu HYDRUS giới hạn số điểm quan trắc dưới 7 thì ghi deviation và bỏ từ dưới lên, giữ 60 cm và mọi z.

**Độ nhạy ET:** 2,39 mm/ngày (trung vị ET bể chứa, m14_1 D13), chỉ cho cấu hình chính. Mô tả, không vào verdict.

**Không hội tụ:** định nghĩa của m14_1 D10. Mùa không hội tụ không có FS và được báo như kết quả. Nếu mùa 2017 của cấu hình chính không hội tụ ở một sự kiện thì Q14_2b là `NOT_CONVERGED` cho sự kiện đó.

## 3. Hệ số an toàn (chốt trước)

Mái dốc vô hạn có ứng suất hút (Lu & Godt 2008), tại mặt trượt z (m), mỗi giờ:

FS = tan φ′ / tan β + 2c′ / (γ_t z sin 2β) − σ_s (tan β + cot β) tan φ′ / (γ_t z)

- σ_s = γ_w · h · S_e khi h < 0, và σ_s = γ_w · h khi h ≥ 0. h là cột áp tại z (m), S_e = (θ − θ_r)/(θ_s − θ_r), γ_w = 9,81 kN/m³. Lực hút cho σ_s < 0 (FS tăng); áp lực dương cho σ_s > 0 (FS giảm).
- γ_t = γ_d + θ_s γ_w (giá trị bão hòa, không đổi theo thời gian).
- Lưới tham số: c′ ∈ {2, 5, 10} kPa, φ′ ∈ {25, 30, 35}°, β ∈ {p25, p50, p75} của sự kiện. Không có lực dính của rễ. Dải c′, φ′ là giả định; report trích nguồn cho dải này nếu tìm được tài liệu đất tàn tích miền núi phía Bắc, không thì ghi "dải giả định".
- **Cấu hình chính:** Rosetta Ks × 1, B2(150), z = 150 cm, c′ = 5 kPa, φ′ = 30°, β = p50 của từng sự kiện, ET = 0.

FS chỉ tính lại từ đầu ra HYDRUS, nên lưới c′, φ′, β không cần chạy lại HYDRUS.

## 4. Chạy

**R-GPM:** 2 sự kiện × 7 mùa × 3 đất × 3 cột (B1, B2(150), B2(300)) = 126 lần, cộng 14 lần ET. Mỗi lần chạy dùng mưa tại tâm cụm của chính sự kiện đó.

**R-ID (mưa tổng hợp):** chỉ cấu hình chính và cột B1, B2(150).
- Mưa đều cường độ I trong D giờ, rồi 72 h không mưa. D ∈ {1, 3, 6, 12, 24, 48, 72} h; I ∈ {1, 2, 5, 10, 20, 50, 100} mm/h. Bỏ ô có I·D > 600 mm.
- Hai trạng thái ban đầu: khô (thủy tĩnh, −300 cm tại z) và ướt (thủy tĩnh, −50 cm tại z).
- Ngưỡng tại mỗi D: I nhỏ nhất trong lưới có min FS < 1 trong lúc mưa hoặc 72 h sau. Báo dưới dạng khoảng [I dưới; I ngưỡng] của lưới. Ô không hội tụ được báo riêng; nếu ô không hội tụ nằm giữa ô FS ≥ 1 và ô FS < 1 thì ngưỡng tại D đó là `UNRESOLVED`.

Dev: chỉ mùa 2017 của MCC, cấu hình chính, và 3 ô R-ID (D = 24 h, I ∈ {1, 5, 20}). Dev không tính FS trong cửa sổ sự kiện và không đếm ngày FS < 1.

## 5. Bảng diễn giải (chốt trước)

**Q14_2a (δ vật lý).** Trên R-GPM của cấu hình chính, ở cả hai sự kiện, mỗi lần FS cắt xuống 1 (từ ≥ 1 sang < 1) cho một δ = 100·(θ_s − θ₆₀) điểm phần trăm, θ₆₀ là θ của HYDRUS ở 60 cm cùng giờ. Lấy trung vị các lần cắt.
- `WITHIN`: trung vị trong [1,5; 7].
- `BELOW`: trung vị < 1,5 (phải gần bão hòa ở 60 cm mới phá hủy).
- `ABOVE`: trung vị > 7 (phá hủy khi 60 cm còn khô hơn simulator giả định).
- `NO_CROSSING`: không có lần cắt nào.

Mô tả thêm: phân bố δ trên toàn lưới c′, φ′, β, đất, cột, và trên R-ID.

**Q14_2b (sự kiện).** Cửa sổ sự kiện là [ngày sự kiện − 2; ngày sự kiện + 1] (UTC+7). Một sự kiện **trúng** nếu FS < 1 ở ít nhất một giờ trong cửa sổ. **Tỷ lệ ngày khác** = số ngày có FS < 1 ở ít nhất một giờ, ngoài mọi cửa sổ sự kiện, chia cho số ngày 1/5–31/10 của các mùa hội tụ, tính ở cả hai vị trí gộp lại.
- `CONSISTENT`: trúng cả hai, tỷ lệ ngày khác ≤ 2 %.
- `PARTIAL`: trúng một, tỷ lệ ngày khác ≤ 2 %.
- `UNSPECIFIC`: trúng ít nhất một, tỷ lệ ngày khác > 2 %.
- `MISSED`: không trúng sự kiện nào.

Verdict lấy ở cấu hình chính. Mô tả: lớp của từng ô trong lưới (c′ × φ′ × β × đất × cột), và vùng lưới cho `CONSISTENT`. Vùng này là phép kiểm nhất quán, không phải hiệu chỉnh: không chọn tham số "tốt nhất" từ nó.

**Q14_2c (mô tả).** Đường ngưỡng I–D của R-ID cạnh Caine (1980), I = 14,82 D^−0,39, và Guzzetti et al. (2008), I = 2,20 D^−0,44 (I mm/h, D h). Báo tỷ số I_mô hình / I_tài liệu tại D = 1, 6, 24, 72 h. Mưa của hai sự kiện (tổng 1, 3, 7 ngày đến ngày sự kiện, đổi thành I–D theo ngày) vẽ trên cùng hình. W1: áp `w1_relative` (ρ = 10, Yên Bái, `config/simulator_v1.yaml`) lên 100·θ₆₀ của HYDRUS, lặp mỗi giờ thành 6 ô 10 phút, không nhiễu. Với mỗi đợt FS < 1 ở cấu hình chính, báo thời gian từ lần W1 bật gần nhất trước đó (trong 72 h) đến lúc FS < 1, hoặc "không bật".

## 6. Giới hạn (chốt trước)

- Hai sự kiện, mỗi sự kiện một điểm GPM 0,1° và một ngày. Một phép kiểm với hai sự kiện không đủ để hiệu chỉnh hay đánh giá ngưỡng.
- Đất của một điểm từ dữ liệu toàn cầu, dùng chung cho hai vị trí. c′, φ′ là dải giả định, không phải số đo. Không có lực dính của rễ, không có lỗ rỗng lớn, không có dòng chảy ngang theo mái dốc.
- Mưa GPM ngày chia đều trong ngày, nên cường độ giờ bị làm phẳng. Mưa nửa giờ IMERG để dành cho m12_24.
- Mái dốc vô hạn chỉ hợp lệ khi chiều dài mặt trượt lớn hơn nhiều chiều sâu. Không áp được cho mô hình hộp đất thu nhỏ.
- FS < 1 ngoài cửa sổ sự kiện không chắc là sai: kho Amatya chỉ ghi sự kiện lớn có ảnh vệ tinh. Tỷ lệ ngày khác là cận trên của tỷ lệ báo sai.
- Phá hủy trong m14_2 là của mô hình (FS < 1), không phải dự báo sạt lở.

## 7. Gate

- G1: SHA256 của tham số m14_1, tập điểm lsa2 và GPM `YenBai_001` khớp; GPM `YenBai_001` tải lại trùng file cũ trên 2017–2023 (sai số ≤ 1e−6 mm), hoặc deviation ghi lý do.
- G2: tái lập m14_1: cột 150 cm, Rosetta Ks × 1, mùa 2017 chạy bằng code m14_2 cho θ ngày ở 20 và 60 cm trùng `Obs_Node.out` của m14_1 (sai số ≤ 1e−6). Nếu thư mục làm việc m14_1 không còn, so T\* với `m14_1_tstar.csv`.
- G3: mọi lần chạy hội tụ có |WatBalR| < 1 %; mưa vào HYDRUS cộng theo ngày bằng GPM (≤ 1e−6 mm), và tổng mưa R-ID bằng I·D.
- G4: hàm FS cho đúng ba ca kiểm tay: có lực hút (h < 0: FS lớn hơn FS cùng tham số với σ_s = 0), bão hòa h = 0 (FS = tan φ′/tan β + 2c′/(γ_t z sin 2β)), và một ca số có sẵn kết quả viết trong test.
- G5: `pytest tests/` PASS (ngoại lệ đã biết của test exact-assert m13_1 trên Linux ghi rõ nếu gặp).

## 8. Đầu ra

`experiments/temporal/m14/run_m14_2_slope_fs.py`; `results/m14_2/`:
- `m14_2_sites.csv` (tâm cụm, β p25/p50/p75, số điểm, khoảng cách đến `YenBai_001`);
- `m14_2_fs_hourly.parquet` (cấu hình chính và B1/B2 của R-GPM; các ô lưới khác tính lại được từ `m14_2_hydrus_obs.parquet`);
- `m14_2_hydrus_obs.parquet` (h, θ theo giờ ở các điểm quan trắc, mọi lần chạy hội tụ);
- `m14_2_delta.csv`, `m14_2_events.csv` (lớp Q14_2b từng ô lưới), `m14_2_id_threshold.csv`, `m14_2_w1_lead.csv`, `m14_2_run_status.csv`;
- `m14_2_verdict.json`, `m14_2_gate_result.json`, `m14_2_environment.json`, `m14_2_experiment_config.json`, `m14_2_run_log.txt`;
- hình: FS và θ₆₀ quanh mỗi sự kiện (cấu hình chính); đường I–D cạnh hai ngưỡng tài liệu và mưa hai sự kiện;
- `m14_2_report.md`, tối đa 1 trang, tiếng Việt. Câu bắt buộc: "FS < 1 là của mô hình với đất và tham số giả định, không phải dự báo sạt lở."

Mirror sang `artifacts/results/m14_2/`, `artifacts/gates/`, `reports/`. Không commit file nhị phân HYDRUS hay thư mục làm việc. Cập nhật dòng M14 trong `README.md`.
