# m14_4 deviations

Plan: `artifacts/decisions/m14_4_plan.md` (`c8c64f3`). Base: `main` tại `398f4c6`. Prototype thử nghiệm, không tuyên bố vận hành. Sự thật ở đây là FS < 1 của mô hình, không phải sạt lở thật; đây không phải khuyến nghị lắp đặt đã kiểm chứng.

File này được ghi ngày 2026-11-04, sau khi viết code và chạy dev, trước lần chạy chính thức. D1–D6 do agent ghi, chưa qua duyệt. Phần lớn là chỗ phải nối mà plan chưa nói; không đổi bộ báo, lưới κ × r, h*, cách chia hay bảng diễn giải.

- **D1. Dùng lại m14_3.**
  - Import từ `run_m14_3_detector_truth.py`, không chép lại:
    - `check_inputs`, `run_table`, `seeds_of`, `check_seeds`, `check_params`, `self_check`;
    - `run_series` / `make_node` (nút ảo), `truth_cells` (sự thật), `ws_score`;
    - `cell_metrics`, `boot`, `scored`, `summary`.
  - Riêng phần chấm theo ô của m14_3 nằm trong thân `process_run` của nó (phát hiện, lead, báo sai) và không tách được thành hàm. m14_4 viết lại phần này theo cùng quy tắc (m14_3 D4–D5). Không sửa script m14_3.
  - G1 kiểm phần viết lại: WS60 phải tái lập `m14_3_cell_metrics.csv` (mục D5).
  - Hàm chọn tham số của m14_3 (`select_kappa`) chỉ biết κ, nên m14_4 viết `select` cho κ × r theo plan mục 2. Hàm này gọi `summary` của m14_3.
- **D2. Kênh sâu.**
  - Kênh sâu ở z là `run_series` của m14_3, với `theta_60` được thay bằng `theta_z`. Vì cùng seed, nút có cùng `sensor.draw`: cùng lệch, nhiễu, glitch và mất gói của cột thứ ba (60 cm).
  - `sensor.draw` được gọi lại cho mỗi (nút, z), không lưu lại. Kết quả giống hệt vì cùng seed (G2).
  - Chuỗi không nhiễu của kênh sâu là 100·θ_z lặp 6 ô, như m14_3.
  - Mỗi ô dùng kênh ở đúng z của ô. Cột B1 có 4 kênh sâu (100, 150, 200, 300 cm); B2(150) và B2′(150) có 150 cm; B2(300) và B2′(300) có 300 cm.
- **D3. Mưa 72 h.**
  - Mưa giờ = mưa ngày GPM / 24, như đầu vào HYDRUS (`season_rain`, ngày < 0,1 mm = 0; m14_2 D6). MCC dùng file `YenBai_001` (m14_2 D17), TT dùng `data/m14_2/gpm_TT.csv`.
  - R72 của giờ k là tổng mưa các giờ k − 71..k, tức (t − 72 h, t] với t là cuối giờ k, cùng mốc với θ in ở cuối giờ k. Giá trị lặp ở 6 ô 10 phút của giờ đó.
  - Đầu mùa (1/4) chỉ cộng các giờ đã có.
  - Không áp mất gói cho mưa (plan mục 1).
  - **G3:** ngày được hiểu là ngày UTC của mùa (ngày GPM). R72 ở giờ 24d + 23 được so với tổng GPM của ngày d − 2..d, với d ≥ 2, trên mọi lần chạy có dữ liệu.
- **D4. Bộ báo.**
  - WSR có điểm số `np.minimum(ws_score + κ, R72 − r)` và dùng `hold_alarm` với ngưỡng 0. Khi `ws_score` là NaN, điểm số là NaN và quyết định trước được giữ, như WS.
  - WP là `hold_alarm(h(z), h*)` trên h của HYDRUS (cm), lặp 6 ô. Chỉ có chuỗi không nhiễu, nên WP chỉ có ở chế độ `noiseless` và không có tham số chọn.
  - Chuỗi không nhiễu của WS60, WSz và WSR được chấm như m14_3, cho Q14_4c.
- **D5. Chọn, so cặp, gate.**
  - **Chọn tham số:** trên SELECT, chuỗi đo, cho WS60, WSz, WSR riêng.
    - Chỉ xét tham số có báo sai trung vị ≤ 1,0 lần / 30 ngày; trong số đó lấy phát hiện trung vị cao nhất.
    - Hòa thì chọn κ nhỏ hơn, rồi r lớn hơn.
    - Không tham số nào đạt thì là `NO_CANDIDATE`, và phần mô tả dùng κ = 0 (WS60, WSz) hay κ = 0, r = 50 (WSR), theo plan mục 3.
  - **So cặp:** dùng các ô được chấm ở cả hai bộ báo, như m14_3 D5. Chênh báo sai là trung vị qua ô của hiệu tỷ lệ báo sai từng ô.
  - **Theo cột và z:** 6 nhóm (B1 ở 100, 150, 200, 300 cm; B2′(150) ở 150 cm; B2′(300) ở 300 cm).
  - **G1, lần chạy chính thức:** so mọi dòng WS_k0–2 của `m14_3_cell_metrics.csv` (SELECT và EVAL, mọi vị trí, cả hai chế độ, cả cột mô tả) với WS60_k0–2. Dùng 7 cột số, sai số ≤ 1e−9, và NaN phải cùng chỗ.
  - **G1, dev:** chỉ so được theo lần chạy:
    - so dòng WS60 của lần chạy dev với `m14_3_false_alarms.csv` (số đợt báo, số ngày, số báo sai xa mọi đợt nguy hiểm) và với `m14_3_episodes.csv` (phát hiện, lead) của cùng lần chạy và cùng nút;
    - lần chạy dev (MCC 2017, Rosetta Ks × 1, B1) không có đợt nguy hiểm nào, nên chỉ so được phần báo sai.
  - SHA256 kiểm 18 file: 6 file m14_2 (như m14_3 D1) và 12 file trong `m14_3_mirror_manifest.json`. Tất cả khớp.
- **D6. Dev, kiểm đường code, ổ đĩa.**
  - Dev là một lần chạy (MCC 2017, Rosetta Ks × 1, B1) với 2 nút, chỉ chấm WS60 trên lần chạy SELECT đó để so với m14_3. Dev không chấm EVAL và không chọn tham số. G4 là `NOT_APPLICABLE` ở dev.
  - **Kiểm đường code trên sự thật giả**, như m14_3 D7. Đã chạy hai lần:
    - giờ nguy hiểm tổng hợp mỗi 480 h, 5 lần chạy, không chạy pytest;
    - lần 2 nới ngưỡng báo sai để đi qua nhánh có tham số được chọn.
    - Kết quả bỏ đi. Không lần nào chấm sự thật FS < 1 của m14_2.
  - **Ổ đĩa.** Ổ C: (thư mục tạm) đầy lúc kiểm đường code lần 2.
    - Agent chỉ xóa thư mục smoke của chính nó trong scratchpad, rồi chạy lại lần 2 ra `results/_m14_4_smoke` trên D: (gitignored, đã xóa).
    - Lần chạy chính thức đặt `TMP`/`TEMP` sang D: để pytest (G5) không cần ghi lên C:.
  - **Kết quả dev** (2026-11-04, 22 s):

    | Gate | Kết quả |
    | --- | --- |
    | G1 | PASS: 18/18 SHA256; WS60 của lần chạy dev khớp 9/9 dòng báo sai của m14_3 (lần chạy không có đợt nguy hiểm) |
    | G2 | PASS: kênh sâu 100–300 cm giống hệt khi sinh lại; với θ_z = θ₆₀, kênh sâu trùng kênh 60 cm |
    | G3 | PASS: 37 179 cuối ngày, max \|Δ\| = 7,7e−12 mm |
    | G4 | `NOT_APPLICABLE` |
    | G5 | PASS: 199 test |

## Sau lần chạy chính thức (2026-11-04)

- **D7. G4 FAIL do độ phân giải đồng hồ, không do thứ tự.**
  - Lần chạy chính thức (356 s) cho G1, G2, G3, G5 PASS, G4 FAIL.
  - **Nguyên nhân:** G4 đòi `t_sel < t_eval` ngặt. Hai lần gọi `time.time()` trả về cùng giá trị 1793789066.956924:
    - lần 1 ngay sau khi ghi, flush và fsync `m14_4_selected.json`;
    - lần 2 ngay sau khi đọc lại file.
    - Trên Windows, `time.time()` có thể trả về cùng giá trị cho hai lần gọi cách nhau dưới 1 ms.
  - **Bằng chứng thứ tự:**
    - dòng log 10 ("selected.json written") đứng trước dòng 11 ("EVAL scoring start");
    - tham số đọc lại từ file bằng tham số đã chọn;
    - mtime của `m14_4_selected.json` là 10:44:26.9559 UTC, trước mốc bắt đầu EVAL khoảng 1 ms;
    - lượt EVAL đầu tiên ghi log lúc 10:44:59.
  - m14_3 dùng cùng phép kiểm và đã PASS, vì hai lần gọi rơi vào hai giá trị đồng hồ khác nhau.
  - **Chưa chạy lại**, chờ Quynh quyết. Code và kết quả của lần chạy này giữ nguyên trong `results/m14_4/`; `m14_4_gate_result.json` ghi G4 FAIL.
  - **Quyết định (2026-11-10, Quynh):** giữ lần chạy chính thức, ghi G4 FAIL với D7 làm bằng chứng (như m14_2 G1 / D17). Không sửa phép kiểm G4, không chạy lại.
