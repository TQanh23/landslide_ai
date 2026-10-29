# m14_1 deviations

Plan: `artifacts/decisions/m14_1_plan.md` (`d3313ed`, PR #26). Base: `main` sau merge m13_1 và m13_2 (`4cd0337`). Prototype thử nghiệm, không tuyên bố vận hành; không tính hệ số an toàn.

File này được ghi ngày 2026-10-29, sau khi viết code và chạy dev một lần, trước lần chạy chính thức. Dev chạy mùa 2017 với một cấu hình (Rosetta, Ks × 1): G1–G3 PASS. Dev có in T\*_HYDRUS trên 5 cửa sổ CAL năm 2017 (3,1 / 5,1 ngày). Không tham số, cấu hình hay quy tắc nào được đổi sau khi thấy số đó. D1–D9 do agent ghi, chưa qua duyệt.

## Công cụ (plan mục 1)

- **D1. HYDRUS-1D trên Windows, không biên dịch.**
  - Máy Quynh có sẵn HYDRUS-1D cài từ `Hydrus1D_4.17.0150.exe` (PC-Progress), tại `D:\HYDRUS-1D`. Module tính `H1D_CALC.EXE` tự báo "version 4.14"; SHA256 `63bc242cd4140c34acad088816aa43180d12616111ce42d64a825061a1634674`. File nhị phân không được commit.
  - Ví dụ mẫu tối thiểu theo `phydrus` (cột 100 cm, mưa không đổi, thoát nước tự do) chạy xong trước khi đụng dữ liệu Yên Bái.
  - Script nhận đường dẫn qua `--exe` hoặc biến môi trường `HYDRUS_EXE`, nên chạy được với bản biên dịch Linux, nhưng bản đó chưa được thử.
- **D2. `phydrus` 0.2.0 với pandas 3.**
  - Các hàm đọc output của `phydrus` dùng `read_csv(delim_whitespace=...)`, đã bị bỏ ở pandas 3. Script tự đọc `Obs_Node.out`, `Balance.out` và `ATMOSPH.IN` dưới dạng text. Đây không phải bộ giải; Richards vẫn do HYDRUS giải.
  - `add_atmospheric_bc` được gọi với các mặc định ở dạng số thực (0.0), vì mặc định số nguyên làm pandas 3 báo lỗi kiểu dữ liệu.
  - `write_input` chạy trong `pd.option_context("display.precision", 12)`, vì mặc định 6 chữ số thập phân (theo cm) làm G3 vượt 1e−6 mm.
  - Thư viện không được vá.

## Đất (plan mục 2)

- **D3. Tham số van Genuchten.**
  - **Rosetta 3** (`rosetta-soil` 0.3.2, `estimate_type="log"`, mô hình mã 3 = SSC+BD) với cát 33, bụi 29 (= 100 − 33 − 38), sét 38 (%), BD 1,11 g/cm³ (1110 kg/m³ trong file đất).
    - Rosetta trả θr và θs (v/v), log10(α) theo 1/cm, log10(n), và log10(Ks) theo cm/ngày. Ba đại lượng log được đưa về dạng thường bằng 10^x.
    - Kết quả: θr 0,117; θs 0,519; α 0,00801 1/cm; n 1,349; Ks 47,8 cm/ngày.
  - **Carsel & Parrish (1988), clay loam:** θr 0,095; θs 0,41; α 0,019 1/cm; n 1,31; Ks 0,26 cm/h = 6,24 cm/ngày.
    - Các số khớp bảng chép lại trong Leij, Alves & van Genuchten (1996), theo kết quả tìm kiếm ngày 29/10. Bài gốc (Water Resour. Res. 24, 755–769) không truy cập được, và catalog đất của HYDRUS không đọc được từ file nhị phân. Vì vậy nguồn ghi là "Carsel & Parrish (1988), qua Leij et al. (1996)".
  - Tham số kết nối lỗ rỗng l = 0,5 (mặc định HYDRUS, Mualem) cho cả hai bộ. Plan chỉ liệt kê θr, θs, α, n, Ks; giá trị L của Rosetta (−0,52) chỉ được ghi để tham khảo.
- **D4. Bốc thoát hơi.** `era5_land_csv` không có cột bốc hơi tiềm năng. File chỉ có `evaporation_sum_mm`, là bốc hơi thực (mm/ngày, âm là bốc lên). Theo plan mục 2:
  - ET = 0 cho 6 cấu hình chính.
  - Thêm một lần chạy độ nhạy 3 mm/ngày, chỉ cho cấu hình chính (Rosetta, Ks × 1). Kết quả này chỉ mô tả và không tính vào phép đếm "bền".
  - Không có rễ cây, nên ET áp hết vào bề mặt (`rSoil`). `hCritA` = 1e5 cm.

## HYDRUS (plan mục 2)

- **D5. Thời gian và đọc output.**
  - Mỗi năm là một lần chạy, từ 1/4 đến 31/10 (214 ngày, t = 0 lúc 1/4 00:00), với các bản ghi khí quyển theo ngày (mưa đều trong ngày).
  - Điểm quan trắc được in mỗi giờ (`tPrintInterval` = 1/24 ngày, `dtMax` = 1/24 ngày). θ ngày là trung bình 24 giá trị trong (k − 1, k] ngày. Bể chứa lấy trung bình 144 ô 10 phút.
  - `Balance.out` được in mỗi 7 ngày và cuối mùa. G1 lấy max |WatBalR| qua mọi lần in. HYDRUS in WatBalR đến 3 chữ số thập phân (%).
  - Biên trên mã 3 (khí quyển, có runoff bề mặt); biên dưới mã 4 (thoát nước tự do).
  - Ban đầu: h(x) = −100 − (x + 150) cm, tức −100 cm ở đáy và −250 cm ở mặt.
- **D6. Mưa vào HYDRUS.** Ngày có GPM < R_MIN (0,1 mm) được đặt bằng 0, như quy tắc chia mưa của simulator (m12_10), để HYDRUS và bể chứa nhận cùng lượng mưa. G3 so `Prec × 10` đọc lại từ `ATMOSPH.IN` với GPM theo đúng quy tắc này. API của T\* vẫn dùng GPM ngày gốc, như m12_14.

## So sánh (plan mục 3–4)

- **D7. Bể chứa, cửa sổ, chỉ số.**
  - **Cửa sổ:** 32 cửa sổ CAL Yên Bái của m12_14. Quy tắc `windows13` được chép, và script assert seed và năm khớp `m12_14_calibration.json`.
  - **Mưa của bể chứa:** chia `triangle`, như m12_14, để G2 kiểm được và để "nhánh C" đúng là nhánh đã hiệu chỉnh. HYDRUS nhận mưa đều theo ngày. m13_2 đã cho thấy kết quả nhạy với cách chia, nên đây là một giới hạn; không thêm lần chạy bể chứa `uniform24h`.
  - **"Nhánh P (m = 1)"** theo plan mục 3 là bể chứa C-ĐẤT với m = (1, 1). Đó là đường `m1` của m12_14 (`T_star_sim_m1`), không phải nhánh P không ràng buộc đất của m12_14. G2 so T\*_C với `T_star_sim_final` và `rho_sim_final`, và T\*_P với `T_star_sim_m1`, theo điểm lưới T.
  - **T\* HYDRUS:** cùng 32 cửa sổ trên chuỗi θ của mùa tương ứng, cùng API và quy tắc nút. Trong `tstar` có ghi thêm T của đỉnh ρ từng cửa sổ (p10, p50, p90), chỉ để mô tả dải.
  - **Hằng số suy giảm:** trận là ngày GPM ≥ 20 mm mà 5 ngày sau đều < 1 mm, nằm trọn trong chuỗi (mùa 1/5–31/10 cho HYDRUS, cửa sổ 60 ngày cho bể chứa). Gọi b là θ ngày trước trận, đỉnh là max θ từ ngày trận đến ngày +5. τ là số ngày từ đỉnh đến khi phần vượt b còn 1/e phần vượt ở đỉnh, nội suy tuyến tính. Không đạt trong cửa sổ thì là `CENSORED`; không có phần vượt thì là `NO_RESPONSE`. Báo trung vị các τ đạt, kèm số bị kiểm duyệt.
  - **Độ trễ đỉnh:** ngày đỉnh θ60 trừ ngày đỉnh θ20 trong cùng khoảng, theo ngày.
- **D8. Trường hợp ngoài bảng diễn giải.** Nếu d_C = d_P ≤ ln 2, bảng của plan không có loại; ghi `UNCLASSIFIED`. "Bền" nghĩa là ít nhất 4 trong 6 cấu hình (ET = 0) cùng loại với cấu hình chính. Phép so có TOL 1e−9.
- **D9. Đầu ra thêm.** Ngoài danh sách của plan mục 7: `m14_1_run_log.txt`, và hình `m14_1_fig_theta_2017.{png,pdf}` (năm nhỏ nhất). Thư mục làm việc `results/m14_1/hydrus_ws/` không được mirror hay commit.

## Lần chạy chính thức 1 thất bại (plan mục 6)

- **D10. Thiết lập số học A cho cả 7 cấu hình; cấu hình không hội tụ là một kết quả.** Ghi ngày 2026-10-29, sau lần chạy chính thức 1, trước lần 2; hướng xử lý do Quynh chọn (phương án 1).
  - **Lần 1 thất bại ở G1.** Ba cấu hình Rosetta chạy hết 7 mùa. Carsel & Parrish Ks × 0,1 dừng ở cả 7 mùa (`Error.msg`: "Numerical solution has been stopped since it has not converged in 10 consecutive time steps"), ở ngày 21–66. Carsel & Parrish Ks × 1 mùa 2017 tràn số từ t = 93,04 ngày (3/7/2017, GPM 62 mm): h in ra `****`, θ = θr ở cả ba độ sâu. Script dừng vì lỗi đọc dòng tràn số (`ValueError` trong `read_obs`) trước khi ghi file kết quả nào. Thư mục lần 1 được đổi tên thành `results/m14_1/run1_failed/` (không mirror, không commit).
  - **`hCritS` = 0 cm.** `phydrus` mặc định `hCritS` = 1e30 cm, tức nước đọng vô hạn trên mặt và không có runoff. Điều này trái với biên trên "khí quyển có runoff bề mặt" của plan mục 2, nên đây là sửa theo plan, không phải chỉnh tham số. Lần 1 chạy với 1e30.
  - **Thiết lập số học A:** MaxIt 20 (mặc định 10), TolTh 1e−4 (1e−3), dt ban đầu 1e−5 ngày (1e−3), dtMin 1e−8 ngày (1e−6). TolH 1 cm, dtMax 1/24 ngày, lưới 1 cm, mô hình van Genuchten–Mualem và tham số đất giữ nguyên. A áp cho cả 7 cấu hình, kể cả Rosetta, để mọi cấu hình cùng bộ giải.
  - **Cách chọn A.** Chỉ thử hội tụ trên CP Ks × 0,1 và × 1, mùa 2017 (riêng `hCritS` = 0 đơn lẻ và C thử thêm mùa 2020), không tính T\* hay θ. `hCritS` = 0 đơn lẻ không đủ: CP Ks × 0,1 vẫn dừng, CP Ks × 1 mùa 2017 vẫn tràn số. Ba thiết lập tiếp theo được thử: A (trên), B (MaxIt 50, TolH 0,1 cm, dtMin 1e−9, dt 1e−6, dtMax 0,01) và C (A với ha = hb = 1e−6, tức tắt bảng nội suy). A là thiết lập duy nhất chạy hết CP Ks × 1 mùa 2017 (WatBalR 0,002 %). Không thiết lập nào chạy hết CP Ks × 0,1 (A dừng ở ngày 42 năm 2017). Không thử thêm, vì bước kế tiếp là đổi mô hình thủy lực hoặc lưới.
  - **Không hội tụ.** Một lần chạy là hỏng nếu có `Error.msg`, mã thoát khác 0, hoặc có trường `****` trong `Obs_Node.out`. Một cấu hình hỏng ở bất kỳ mùa nào là `NOT_CONVERGED`: không có T\*, không vào bảng T\*, và trong phép đếm "bền" được tính là không cùng loại với cấu hình chính. "Bền" vẫn là ≥ 4/6. CP Ks × 0,1 được dự kiến không hội tụ và được báo như một kết quả. G1 ghi trạng thái theo từng cấu hình; G1 tổng là FAIL nếu có cấu hình không hội tụ.
  - **Dừng.** Nếu ở lần 2 cấu hình chính (Rosetta, Ks × 1) không hội tụ, hoặc một cấu hình khác ngoài CP Ks × 0,1 không hội tụ, hoặc một cấu hình hội tụ có |WatBalR| ≥ 1 %, thì dừng và báo Quynh, không sửa thêm.
  - **So với lần 1.** Lần 1 không ghi T\*, nhưng `Obs_Node.out` của 21 mùa Rosetta còn đủ. Script tính T\* và verdict từ các file đó bằng cùng hàm, chỉ đọc, và ghi vào `m14_1_run1_failed_summary.json` cùng trạng thái từng lần chạy của lần 1. Report đặt số này cạnh lần 2 và nói verdict có đổi không.
  - **Số lần chạy:** dev 1; chính thức 2 (lần 1 thất bại, lần 2 với D10).

- **D11. Lần 2: ba cấu hình không hội tụ; tính kết quả từ chính lần 2.** Ghi ngày 2026-10-29, sau lần 2 và trước khi tính T\* của lần 2; hướng xử lý do Quynh chọn (phương án 1). Khi ghi, T\* và θ của lần 2 chưa được tính hay xem.
  - **Lần 2 dừng ở G1.** Lần 2 chạy với thiết lập D10. Bốn cấu hình hội tụ đủ 7/7 mùa: Rosetta Ks × 1, Rosetta Ks × 10, Rosetta ET 3 mm/ngày, CP Ks × 10 (max |WatBalR| ≤ 0,003 %). Ba cấu hình không hội tụ, đều với `Error.msg` "not converged in 10 consecutive time steps" (mã thoát 0):
    - CP Ks × 0,1: 0/7 mùa (dừng ở ngày 17–42).
    - Rosetta Ks × 0,1: 5/7 mùa. Hỏng 12/7/2020, sau 52,8 và 43,9 mm, và 8/8/2023, sau 45,8 mm. Ks của cấu hình này là 47,8 mm/ngày.
    - CP Ks × 1: 5/7 mùa. Hỏng 6/7/2018 (61,5 mm) và 18/8/2020 (60,5 mm). Ks của cấu hình này là 62,4 mm/ngày.
  - Lần 2 chạm điều kiện dừng của D10. Script dừng trước khi tính T\*, ghi `m14_1_g1_stop.json` và log.
  - **Không chạy lần 3.** Script đọc lại thư mục làm việc của lần 2 (`results/m14_1/hydrus_ws/`) và không gọi HYDRUS (`--reuse-ws`). Mã thoát lấy từ `m14_1_g1_stop.json`. G1 và G3 được đánh giá lại trên cùng các file đó, nên phải ra đúng như lần dừng.
  - **Nhãn chính** theo plan mục 4: verdict 60 cm từ Rosetta Ks × 1. Cấu hình không đủ 7/7 mùa tính là không cùng loại (D10). "Bền" là ≥ 4/6, nên với 3/6 không hội tụ, nhãn chắc chắn là `SENSITIVE`. Report ghi cạnh nhãn rằng `SENSITIVE` là do 3/6 cấu hình không hội tụ.
  - **Phần mô tả, không có verdict:**
    - Số cấu hình đủ 7/7 mùa cùng loại với cấu hình chính.
    - T\* của Rosetta Ks × 0,1 và CP Ks × 1 trên 5 mùa hội tụ: bỏ mọi cửa sổ CAL của mùa hỏng, cùng quy tắc nút. Mùa bị bỏ là mùa có trận mưa lớn làm HYDRUS dừng. Kèm loại theo bảng của plan, so với T\* bể chứa trên 32 cửa sổ và trên đúng các cửa sổ còn lại (trung vị đường ρ của các nút bể chứa cùng seed).
    - CP Ks × 0,1 không có mùa nào, nên không có T\*.
    - Bảng T\* lần 1 (D10) được ghi là "hCritS = 1e30, không runoff".
  - Hằng số suy giảm và độ trễ đỉnh lấy từ mọi mùa hội tụ, kể cả của cấu hình không đủ 7/7 mùa, như D7.
  - **Giới hạn thêm**, ngoài plan mục 5: với biên có runoff (`hCritS` = 0), HYDRUS chỉ hội tụ khi mưa ngày thấp hơn Ks rõ rệt. Các ngày hỏng có mưa xấp xỉ hoặc vượt Ks. Vì vậy kiểm tra chỉ bao được một phần dải Ks của plan, và bỏ đúng những ngày mưa lớn nhất.
  - **Số lần chạy:** dev 1; chính thức 2, cả hai dừng ở G1. Kết quả m14_1 lấy từ lần 2, theo D11.

- **D12. Không có trận nào cho hằng số suy giảm và độ trễ đỉnh.** Ghi ngày 2026-10-29, khi tính kết quả lần 2 (`--reuse-ws`), trước khi T\* được tính hay xem.
  - Theo định nghĩa của plan mục 3 (D7), một trận là ngày GPM ≥ 20 mm mà 5 ngày sau đều < 1 mm. Chuỗi GPM `YenBai_001` tháng 5–10, 2017–2023 có 155 ngày ≥ 20 mm, nhưng không ngày nào có 5 ngày khô theo sau. Vì vậy chỉ số 2 và 3 của plan không có giá trị nào, cho cả HYDRUS và bể chứa.
  - Script dừng ở `recession_summary` vì bảng rỗng. Script được sửa để ghi bảng rỗng và tóm tắt `n_storms = 0`.
  - Định nghĩa không được nới (ví dụ ít ngày khô hơn hoặc ngưỡng khô cao hơn), vì đó là thêm chỉ số sau khi đã thấy dữ liệu.

- **D13. Bốc thoát hơi của bể chứa (post hoc, Quynh nêu sau khi có kết quả; nhãn không đổi).**
  - **Bể chứa có ET.** Bể chứa có bốc hơi bề mặt e = `et_max_mm` × sun × min(1, (θ20 − θr)/(θ_fc − θr)), với `et_max_mm` 0,02–0,08 mm mỗi ô 10 phút. Khi đất ướt, mức tối đa là 0,92–3,67 mm/ngày (Σsun = 45,8 mỗi ngày).
  - **ET thực trên 32 cửa sổ CAL** (`hydrology` trả `et_mm`), ghi vào `m14_1_verdict.json` dưới khóa `bucket_et_descriptive`:
    - trung vị 2,39 mm/ngày, p10–p90 1,2–3,0, ở nhánh C;
    - nhánh P gần như trùng (m không đổi lớp 20 cm).
  - **Hệ quả cho so sánh.** Cấu hình chính của HYDRUS (ET = 0, plan mục 2 và D4) không cùng điều kiện với bể chứa; lần chạy độ nhạy ET 3 mm/ngày gần với bể chứa hơn. Ở cấu hình chính d_C = 0,64, sát ngưỡng ln 2 = 0,69. Lần chạy ET 3 mm/ngày ra `SUPPORTS_P`.
  - **Nhãn vẫn tính theo plan mục 4.** Report ghi rằng `SUPPORTS_C` chỉ đúng với ET = 0, nên không đủ để nói HYDRUS ủng hộ hiệu chỉnh m12_14. Không thêm cấu hình ET nào.
