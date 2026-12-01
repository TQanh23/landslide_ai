# m14_6 amendment A3: lần chạy HYDRUS `SATURATED` trên CONFIRM

Ngày 2026-12-01. Quynh chọn cách 1 của deviation D12 sau khi bước `extend` cho G2 FAIL. Plan gốc (SHA256 LF `f9024b5f52b2bdc91e68b827b06e65a5428e0a947aba61e06263e9ca1a913ed7`), A1 (`77ce6d7443823e5cda3fa00b863680c485129885f117ef535b24721511290028`) và A2 (`e341a48d1f418b9cf5be5a56b744798a122f6705bcc35b005284e033d8ab83c9`) không sửa. Chỗ nào A3 nói khác thì A3 thắng.

**Đã thấy khi viết A3:** mưa CONFIRM đã tải, trạng thái 198 lần chạy HYDRUS và giờ bắt đầu bão hòa của ba lần chạy (D12). **Chưa thấy:** FS, đợt nguy hiểm, chuỗi nút, đặc trưng, báo động, chỉ số nào của CONFIRM.

## 1. Vấn đề

195/198 lần chạy `OK`, 3 lần `SATURATED` theo m14_2 D16 (h ≥ 0 ở mọi điểm quan trắc trong lớp đất ≥ 24 h liền). HYDRUS của cả ba chạy hết mùa, mã trả về 0. Plan mục 7 (G2) chỉ cho phép `OK`.

| r | Lần chạy | Bão hòa từ (giờ địa phương) |
| --- | --- | --- |
| 42 | `TT_ROSETTA3_Ks1_B2p_150_ET0_2024` | 8/9/2024 03:00 |
| 43 | `TT_ROSETTA3_Ks1_B2p_150_ET0_2025` | 30/9/2025 02:00 |
| 174 | `TT_CARSEL_PARRISH_CL_Ks10_B2p_150_ET0_2024` | 8/9/2024 04:00 |

## 2. Quy tắc

1. Đúng ba lần chạy ở bảng trên được dùng, với chuỗi h, θ đến và gồm giờ bắt đầu bão hòa (m14_2 D16, như m14_3 đã dùng cột B2 nền Ks/100). Không chạy lại HYDRUS. `m14_6_run_status.csv` và `m14_6_hydrus_obs_confirm.parquet` giữ nguyên.
2. Mọi phép tính của ba lần chạy này (FS, đợt nguy hiểm, chuỗi nút, đặc trưng, báo động, số ngày nút-mùa) chỉ dùng phần chuỗi đó. Phần mùa sau giờ bão hòa không vào tử số hay mẫu số nào.
3. Giữ 11 mùa, 22 lần chạy mỗi tầng. Bootstrap, seed, chỉ số, biên và verdict không đổi.
4. **G2 sửa:** trạng thái là `OK` hoặc là một trong ba lần chạy `SATURATED` ở bảng; các điều kiện khác của G2 không đổi. G2 được chấm lại từ kết quả đã lưu bằng bước `g2_a3` (không chạy HYDRUS); kết quả FAIL ban đầu được giữ trong `m14_6_gate_result.json`.
5. Hình Yagi: đường FS và báo động của TT dừng ở 8/9 03:00. Ghi rõ trên hình.

## 3. Giới hạn thêm (chép vào report)

- Ở ba lần chạy `SATURATED`, các đợt nguy hiểm, báo sai và giờ bật sau giờ bão hòa không được tính. Một đợt báo bắt đầu trước giờ bão hòa mà đợt nguy hiểm tương ứng nằm sau giờ đó sẽ bị tính là báo sai. Điều này áp như nhau cho mọi bộ báo.
- Ba lần chạy đều ở TT, cột B2′(150), và đều thuộc thời kỳ 2024–2025. So sánh theo thời kỳ, vị trí và cột chịu ảnh hưởng của việc cắt này.

Không có thay đổi nào khác.
