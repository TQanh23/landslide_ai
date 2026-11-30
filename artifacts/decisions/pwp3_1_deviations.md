# pwp3_1: deviations so với `experiments/pwp/pwp3_0/pwp3_0_plan.md`

Plan commit `1aa55ce`, SHA256 `d1e35aca5e585fb57e2054671f77f555e02b0e39f5d33df196631a676dec8084`. Plan không bị sửa.

## D0. Câu hỏi bắt buộc (bước 0.3)

Hỏi Quynh (18/11/2026, trước mọi bước chạy): "Bạn đã tải hoặc mở Mukilteo hay BALT1 chưa?"
**Trả lời: "Chưa tải, chưa mở cả hai."** Mục 2 của plan không cần áp dụng. Cả hai bộ giữ vai trò kiểm định chính. Bước
này cũng không tải hay mở Mukilteo, BALT1 hoặc Portland.

## D1. Hysteresis: dùng tùy chọn của HYDRUS, không dùng xấp xỉ

`phydrus` 0.2.0 có tham số `hysteresis`, nhưng chỉ chấp nhận bảng vật liệu 6 cột. Bảng 10 cột (`thr ths Alfa n Ks l thm
thsW AlfaW KsW`, định dạng theo ví dụ `2HYSTER` của bản cài HYDRUS) được gán trực tiếp vào `ml.materials`.
- iHyst = 1 (chỉ đường giữ nước), iKappa = −1, AlfaW = 2·α, thsW = thm = θs, KsW = Ks.
- Đây là thực hiện ưu tiên thứ nhất của plan mục 3, nên **không phải** xấp xỉ hai đường cong.

## D2. Diễn giải "đoạn 3 năm" và spin-up

- Mưa = một cửa sổ 3 năm (26 280 giờ, năm 365 ngày) bắt đầu ở đầu một ngày.
- Năm spin-up là 8 760 giờ đầu của chính cửa sổ đó, đặt trước cửa sổ.
- Chạy 4 năm; đầu ra là 3 năm sau spin-up.
- Nguồn có ≥ 3 năm: 9 trạm D2, 1 máy đo D3 (dùng chung cho mọi hố, 1 096 ngày), D4 (1 307 ngày), và GPM ngày YenBai_001
  (tách ra 10 phút bằng `rain.gpm_rain`, dạng tam giác, rồi cộng theo giờ).
- Chọn nhóm nguồn đều nhau (D2/D3/D4/GPM), rồi chọn trạm. Cửa sổ phải có ≥ 90% số giờ hợp lệ; với GPM, cửa sổ không
  được thiếu ngày nào. NaN → 0.

## D3. Thiết lập số của HYDRUS và các cột không hội tụ

**Thiết lập kiểu m14_1** (biên 3 có dòng chảy mặt, hCritS = 0, lưới 1 cm) **không hội tụ** với phần lớn cột trong
pilot đầu tiên khi mưa theo giờ.

**Thiết lập đang dùng:**
- **S1:**
  - biên trên 2 (atmospheric có lớp nước mặt), hCritS = 2 cm;
  - lưới 0,25 cm trong 20 cm trên cùng, 1 cm bên dưới (261 nút);
  - MaxIt 50, TolTh 1e-3, TolH 1 cm, dt 1e-4 h, dtMin 1e-7 h, dtMax 1 h.
- **S2:** như S1, với MaxIt 100, TolH 2 cm, dtMax 0,25 h.
- Cột có hysteresis mà S1 và S2 đều lỗi thì chạy lại không có hysteresis. Cột đó được ghi `hyst_used = False`.
- Mỗi lần thử tối đa 300 s. Cột vẫn không hội tụ thì bị **loại** và không rút lại.

**Chẩn đoán trên các cột lỗi của pilot** (tất cả đều không sửa được tận gốc):
- model 3 (VG với điểm vào khí −2 cm);
- hCritS = 1, 10, 100 cm hoặc không giới hạn;
- hCritA = 1 000 hoặc 15 000 cm;
- không có bốc hơi;
- mưa giới hạn ≤ Ks (dòng chảy mặt kiểu Horton);
- bản ghi khí tượng 3 giờ hoặc theo ngày;
- bảng hTab mở rộng;
- TolTh 1e-2 hoặc 1e-4.

Không có mưa thì mọi cột chạy được. Các cột lỗi là đất hạt mịn hoặc có Ks thấp (silt, clay loam, silty clay loam, sandy
clay, silty clay, clay, và loam nằm trên clay).

**Hệ quả:** corpus lệch về đất thấm tốt. Số cột theo cấp hạt nằm trong `results/pwp3_1/sim/pwp3_1_sim_runs.csv`, và
tóm tắt ở D3-bis dưới đây. Đây là giới hạn của bộ mô phỏng, được ghi vào báo cáo.

## D3-bis. Kết quả bộ mô phỏng 1200 cột

**Tổng số:** 635 cột OK (53 %) và 565 cột FAILED. Trong 635 cột OK có 512 cột huấn luyện và 123 cột hold-out.

**Solver:** 541 cột dùng S1 và 94 cột dùng S2 (xem D10 về cách khôi phục).

**Hysteresis:** 310 cột OK được rút có hysteresis, nhưng chỉ 160 cột thực sự chạy được với hysteresis. Như vậy chỉ 25 % số cột OK có trễ thủy lực. Có 28 cột hold-out có bản chạy đối chứng không hysteresis.

**Tỉ lệ OK theo loại đất lớp trên (mỗi loại 100 cột):**

| Loại đất | OK | Loại đất | OK |
|---|---|---|---|
| silty clay | 1 | silt | 59 |
| clay | 2 | silt loam | 74 |
| sandy clay | 6 | sand | 87 |
| silty clay loam | 7 | loam | 88 |
| clay loam | 39 | sandy clay loam | 89 |
| | | sandy loam | 90 |
| | | loamy sand | 93 |

Cột một lớp OK 59 %, cột hai lớp OK 38 %.

**Hệ quả:** gần như không có đất sét nặng trong dữ liệu huấn luyện mô phỏng. Clay loam, loại đất của m14_1, chỉ có 39 cột. Kết quả chuyển giao sang đất mịn vì vậy dựa vào ngoại suy, và báo cáo phải nói rõ điều này.

## D4. Cờ loại cảm biến trên dữ liệu thật

- D2 = MPS: Teros 21 là cảm biến điện môi (pwp1_0).
- D3 và D4 = tensiometer: cảm biến áp suất. pwp1_0 D1 chưa xác nhận được đó là tensiometer hay piezometer.

## D5. Lớp cảm biến mô phỏng

- **Nhiễu VWC Pukrongta** (`config/simulator_v1.yaml`, không sửa):
  - đơn vị "soil %" được coi là % VWC (× 0,01 m³/m³);
  - AR(1) bước 10 phút lấy mẫu theo giờ (φ^6, giữ nguyên độ lệch chuẩn dừng);
  - glitch theo giờ với xác suất 1 − (1 − p)^6, dài 1 giờ;
  - độ sâu > 60 cm dùng khoảng của 60 cm.
- **Tensiometer:** số đọc < −85 kPa bị coi là thiếu (cavitation), số đọc > 0 bị cắt về 0.
- **MPS:** số đọc > −9 kPa ghi là −9 (đầu ướt, như A2 của pwp2_2), số đọc < −500 kPa bị coi là thiếu.
- **PET** = bốc hơi đất trống (rSoil), không có hút nước của rễ. Đỉnh hình sin ở ngày 172 trong năm.
- **Vector đất của A-Z:** tham số của lớp chứa độ sâu cảm biến. Ks tính bằng cm/ngày, lấy log10.

## D6. Huấn luyện (chi tiết plan không ghi; chốt trước khi chạy và không đổi sau khi thấy kết quả)

- **Kích thước "epoch":**
  - mô phỏng: 1 000 000 mẫu (chuỗi, giờ) rút đều, mỗi epoch rút mới; tập kiểm tra cố định 200 000 mẫu từ 20% cột giữ lại;
  - dữ liệu thật: 250 000 mẫu rút không lặp từ các giờ tròn có mục tiêu.
- **Thông số chung:** batch 1 024, patience 3. Chuẩn hóa đầu vào và mục tiêu theo một mẫu của tập huấn luyện.
- **Mục tiêu:** MSE trên ψ, không trừ trung bình theo chuỗi (plan mục 4).
- **NoSim:** plan nói dừng sớm "theo tập mô phỏng giữ lại", nhưng NoSim không có mô phỏng. Vì vậy NoSim dừng sớm theo
  một trạm D2 để riêng: `next_alpha` như B3 của PA-2, tối đa 50 000 mẫu. Trạm này không có trong tập học của NoSim.
- **A-RK:** fine-tune cố định 10 epoch, không dừng sớm.
- **Tập học trên dữ liệu thật:**
  - fold D2 (bỏ một trạm): các trạm D2 còn lại + toàn bộ D3 + D4, đúng "D2 + D3 + D4" của plan mục 4;
  - báo cáo D3/D4: học trên toàn bộ D2, như prompt yêu cầu; NoSim dừng sớm theo Adjuntas, như E4 của PA-1.

## D7. A-Z

- Nelder–Mead chạy từ mỗi điểm trong 12 điểm đầu (trung bình cấp hạt), tối đa 100 lần tính hàm cho mỗi điểm. Lấy kết quả
  tốt nhất.
- **Hàm mục tiêu:** phương sai phần dư (offset được tách riêng) trên các ô giờ tròn của cửa sổ k ngày.
- Vector đất được cắt về khoảng của tập học mô phỏng.
- Offset cuối cùng tính trên mọi ô của cửa sổ.
- **Oracle A-Z:** dùng vector đất tìm ở k = 7.

## D8. B1/B0 trên D3/D4 (chỉ báo cáo)

- Hệ số góc A7 fit lại trên các chuỗi khác của cùng bộ (bỏ một chuỗi). D4 chỉ có 2 chuỗi, nên mỗi fold học trên 1 chuỗi.
- Mục tiêu cắt về [−100; 0].
- **Tập ô:** mặt nạ A2, sau ngày 0 + 90, và S hợp lệ.

## D9. G-sim

- **"Tắt mọi nhiễu":** VWC = θ thật, mục tiêu = clip(ψ thật, −100, 0). Trễ thủy lực giữ nguyên vì là quá trình vật lý.
- **Ô đánh giá:** các giờ sau ngày 90, mỗi 24 giờ một ô (kiểm code, để giảm thời gian suy luận).
- **Hiệu chỉnh:** k = 14 ngày tính từ giờ đầu của đầu ra.

## D10. Dừng giữa chừng khi dựng bộ mô phỏng và chạy tiếp

- **Dừng.** Quynh yêu cầu tạm dừng lúc khoảng 18:28 ngày 2026-11-18, khi đã chạy đến khoảng cột 1180/1200. Lần chạy này dùng code viết trước khi có checkpoint JSON; log tiến độ theo cột bị mất (đệm qua `grep`). Cả 624 parquet đều đọc được.
- **Khôi phục tự động.** 624 cột OK được lấy từ parquet. 457 cột FAILED được lấy từ `Error.msg`: thư mục của chúng chứa lần thử cuối của chuỗi (S2, tắt hysteresis; kiểm trong SELECTOR.IN), và chỉ HYDRUS ghi `Error.msg` khi không hội tụ. 119 cột còn lại được chạy lại.
- **Một suy luận sai, đã sửa.** Ban đầu tôi coi các cột không có parquet và không có `Error.msg`, mà thư mục không đổi sau 18:25, là đã hỏng do hết giờ. Có 98 cột như vậy. Kiểm lại cho thấy suy luận này không đứng:
  - lần thử cuối của chúng dừng sau khoảng 20 s, không phải 300 s, nên không phải hết giờ;
  - 4 trong số 10 cột không xác minh được (60, 61, 62, 63) chạy lại thì OK.

  Vì vậy **cả 98 cột đã được chạy lại thật**. Kết quả: 94 cột FAILED và 4 cột OK. Nhóm 10 cột chạy trước cho 6 FAILED và 4 OK; nhóm 88 cột chạy sau đều FAILED. Không cột nào còn được xếp loại bằng suy luận.
- **Kết quả cuối.** 635 cột OK và 565 cột FAILED. Mỗi cột có seed riêng, nên kết quả giống như chạy liền một mạch.
- **Solver của 624 cột khôi phục từ parquet.** `recover_solver.py` chạy lại lần thử S1 với đúng thiết lập hysteresis đã lưu trong parquet. S1 hội tụ thì cột dùng S1, và đầu ra phải giống hệt parquet; S1 không hội tụ thì cột dùng S2. Chi tiết ở `pwp3_1_solver_recovery.csv`. Giới hạn: một lần S1 gần mức 300 s có thể cho kết quả khác giữa hai lần chạy; đầu ra của các cột S2 không được so lại.
- **Thời gian.** Với các cột khôi phục, `seconds`, `rain_t0_utc` và `rain_total_mm_out` để trống trong `pwp3_1_sim_runs.csv`. Các trường ước tính thời gian trong manifest để `null`, vì sau khi chạy tiếp chúng chỉ phản ánh lần chạy cuối. Ước tính dùng để quyết định giữ 1200 cột lấy từ `pwp3_1_pilot_manifest.json`.

## D11. G-sim không đạt; không có lỗi code; dừng theo quyết định của Quynh

**Kết quả** (`pwp3_1_gate_result.json`). A-K với k = 14 trên 123 cột hold-out:
- **Check 1:** RMSE 7,03 kPa khi tắt nhiễu. Ngưỡng là < 5, nên không đạt.
- **Check 2:** RMSE 6,42 kPa khi bật đủ nhiễu, tức là giảm chứ không tăng. Không đạt.

**Chẩn đoán** (`experiments/pwp/pwp3_1/diag_gsim.py`, kết quả ở `pwp3_1_gsim_diagnosis.csv`):
- **Thời gian khớp.** Dịch mục tiêu ±1 h cho RMSE 7,03 và 7,03, nên không có lệch thời gian.
- **Pipeline đúng.** A-Z, cùng pipeline nhưng có vector đất thật, đạt 4,43 kPa khi tắt nhiễu và 4,00 kPa khi bật đủ nhiễu. Như vậy hiệu chỉnh K, chuẩn hóa và cửa sổ hoạt động đúng.
- **Sai số của A-K là giới hạn thông tin, không phải lỗi.**
  - Theo khoảng mục tiêu: 2,1 kPa ở (−2, 0], 3,7 kPa ở (−9, −2], 17,7 kPa ở (−50, −20], 29,0 kPa ở (−100, −50].
  - Theo loại đất: cát và loamy sand 1,6–2,1 kPa; clay loam 21,3; clay 16,2; silty clay loam 11,7.
  - A-K không có thông tin đất, nên không thể suy ra ψ khô của đất mịn từ VWC. Bộ mô phỏng lại có ít đất mịn (D3-bis).
- **Vì sao check 2 không thể đúng ở đây.** A-K được huấn luyện trên dữ liệu đủ nhiễu, nên kịch bản tắt nhiễu là dữ liệu lạ với nó. Mục tiêu từ cảm biến cũng dễ đoán hơn: MPS chặn mọi giá trị ướt ở −9 kPa, nên số ô trong (−20, −9] tăng từ 102 nghìn lên 400 nghìn; tensiometer bỏ các giá trị dưới −85 kPa, chính là các ô khô nhất. Trên cùng một tập ô, kết quả vẫn là 6,85 kPa (tắt nhiễu) so với 6,42 kPa (đủ nhiễu).

**Quyết định.** Plan (mục 3) chỉ cho phép sửa code, không cho đổi thiết kế, mà ở đây không có code nào để sửa. Ngày 2026-11-19, Quynh chọn dừng và báo cáo G-sim FAIL. Hệ quả:
- không chạy phát triển trên D2/D3/D4 và G-dev;
- không đóng băng mô hình, không viết `pwp3_2_plan.md`;
- Mukilteo và BALT1 vẫn chưa mở.

Kết luận ghi `STOPPED_AT_G_SIM`. Plan không có nhãn cho trường hợp này, nên đây không phải `SIM2REAL_NOT_SUPPORTED_DEV`, vì G-dev chưa được kiểm. Nếu thiết kế lại (ngưỡng G-sim, A-K có thông tin đất, hoặc bộ mô phỏng có nhiều đất mịn hơn), việc đó cần một plan hoặc amendment mới, đăng ký trước khi chạy.
