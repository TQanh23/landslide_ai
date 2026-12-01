**Kết luận: `M13_4_FINDINGS`.** G1 đạt, G2 không đạt, G3 đạt. 190/198 ca khớp oracle, 8 ca lệch, đều ở E4 H = 90 và đều thuộc loại "luật không bao phủ"; 0 ca "lỗi code". 84 ca của plan không chạy được vì chuỗi ngắn (D1).

Đây là kiểm thử phần mềm, không phải kiểm chứng khoa học.

Phương trình, hằng số và kịch bản gốc của hộp đất là của Hoàng Khắc Anh Nhật.

# m13_4: kiểm thử QC và health bằng lỗi cảm biến cài sẵn

- Mọi bản ghi là `SIMULATED_SENSOR`, truyền kiểu `SIMULATED_REPLAY`. Ngưỡng `PLACEHOLDER_UNCALIBRATED`, không đổi. Không sửa `src/` hay `config/`.
- Plan: `artifacts/decisions/m13_4_plan.md` (SHA256 `8217cf9a8d1e39da25b0c4f8db51df6bd3c388c767b9626a1be5a35e4ac1441e`). Deviation D1–D7: `artifacts/decisions/m13_4_deviations.md`, ghi trước khi chạy.
- Oracle chỉ đọc bảng mục 4 của plan, không gọi `apply_qc` hay `evaluate_node_health`. Oracle không đổi sau khi chạy. Script chạy một lần; trong lần đó toàn bộ ma trận được tính hai lượt để lấy G3.

## Gate

| gate | nội dung | kết quả |
| --- | --- | --- |
| G1 | 6 lần chạy sạch đi qua cả chuỗi, nhãn nguồn giữ nguyên, số dòng mỗi bước khớp số gói | đạt |
| G2 | mọi ca đã chạy khớp oracle từng dòng | không đạt (190/198) |
| G3 | chạy lại cùng seed 42 trùng từng ô (612 lần gọi `run_pipeline`) | đạt |

## Khớp và lệch theo mã lỗi

| mã | lỗi | ca chạy | khớp | lệch | lệch ở phút 40/150 | lệch ở ALT | NOT_RUN | provenance |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| E1 | mất gói | 36 | 36 | 0 | 0/20 | 0/16 | 16 | SIMULATED_SENSOR |
| E2 | gai ngoài dải | 12 | 12 | 0 | 0/8 | 0/4 | 4 | SIMULATED_SENSOR |
| E3 | gai trong dải | 24 | 24 | 0 | 0/16 | 0/8 | 8 | SIMULATED_SENSOR |
| E4 | kẹt (soil) | 24 | 16 | 8 | 3/12 | 5/12 | 12 | SIMULATED_SENSOR |
| E5 | trôi | 6 | 6 | 0 | 0/2 | 0/4 | 10 | SIMULATED_SENSOR |
| E6 | kẹt và gai `rotation_x` | 24 | 24 | 0 | 0/14 | 0/10 | 10 | SIMULATED_SENSOR |
| E7 | hỏng gói | 60 | 60 | 0 | 0/40 | 0/20 | 20 | SIMULATED_SENSOR |
| E8 | trùng gói | 12 | 12 | 0 | 0/8 | 0/4 | 4 | SIMULATED_SENSOR |
| **tổng** |  | 198 | 190 | 8 | 3/120 | 5/78 | 84 | SIMULATED_SENSOR |

- "Phút 40/150" là các ca đúng chữ của plan. "ALT" là các ca thay thế khi phút 150 (hoặc trọn đoạn lỗi) vượt quá chuỗi (D1). G2 tính trên cả hai.
- Plan có 204 ca (6 kịch bản × 2 thời điểm × 17 ca): 120 chạy được, 84 không; 78 ca ALT chạy thêm. E5 chỉ có 6 ca vì đoạn trôi dài 121 phút.
- Số cờ ngoài cửa sổ lỗi (kênh được so, mọi ca): 0.

## Các ca lệch

| kịch bản | ca | slot | t0 (phút) | dòng lệch: oracle -> kết quả | phân loại | provenance |
| --- | --- | --- | --- | --- | --- | --- |
| HIGH_40mmh_10min | E4 H90 | 40 | 40 | soil_moisture_20cm 98: VALID/NONE/VALID -> STUCK/STUCK_VARIANCE/FAILED | luật không bao phủ | SIMULATED_SENSOR |
| HIGH_40mmh_20min | E4 H90 | ALT | 56 | soil_moisture_20cm 114: VALID/NONE/VALID -> STUCK/STUCK_VARIANCE/FAILED | luật không bao phủ | SIMULATED_SENSOR |
| HIGH_40mmh_30min | E4 H90 | ALT | 66 | soil_moisture_20cm 124: VALID/NONE/VALID -> STUCK/STUCK_VARIANCE/FAILED | luật không bao phủ | SIMULATED_SENSOR |
| LOW_20mmh_10min | E4 H90 | 40 | 40 | soil_moisture_20cm 95-98: VALID/NONE/VALID -> STUCK/STUCK_VARIANCE/FAILED | luật không bao phủ | SIMULATED_SENSOR |
| LOW_20mmh_10min | E4 H90 | ALT | 46 | soil_moisture_20cm 104: VALID/NONE/VALID -> STUCK/STUCK_VARIANCE/FAILED | luật không bao phủ | SIMULATED_SENSOR |
| LOW_20mmh_20min | E4 H90 | 40 | 40 | soil_moisture_20cm 98: VALID/NONE/VALID -> STUCK/STUCK_VARIANCE/FAILED | luật không bao phủ | SIMULATED_SENSOR |
| LOW_20mmh_20min | E4 H90 | ALT | 56 | soil_moisture_20cm 114: VALID/NONE/VALID -> STUCK/STUCK_VARIANCE/FAILED | luật không bao phủ | SIMULATED_SENSOR |
| LOW_20mmh_30min | E4 H90 | ALT | 66 | soil_moisture_20cm 124: VALID/NONE/VALID -> STUCK/STUCK_VARIANCE/FAILED | luật không bao phủ | SIMULATED_SENSOR |

**Vì sao lệch.** Bảng oracle đếm 60 mẫu từ mẫu kẹt đầu tiên. Khi mẫu ngay trước t0 đã có cùng giá trị sau khi mã hóa 0,1 điểm, chuỗi không đổi dài hơn đoạn kẹt, nên STUCK bật sớm 1–4 phút. Luật trong code ("60 phút liền không đổi") được làm đúng: kết quả trùng `rule_reference` (bản viết lại độc lập của luật) trên mọi dòng của cửa sổ so. Ba trong 8 ca nằm ở phút 40 của plan, nên kết luận không phụ thuộc các ca ALT. Bảng mục 4 không bao phủ tình huống này, nên phân loại là "luật không bao phủ". Không sửa oracle, không sửa code.

## STUCK: `variance` (mặc định) so với `exact`, E4 H = 90

| kịch bản | slot | t0 | dòng STUCK, exact | dòng STUCK, variance (mặc định) | dòng variance sót | khớp oracle (exact) | provenance |
| --- | --- | --- | --- | --- | --- | --- | --- |
| HIGH_40mmh_10min | 40 | 40 | 32 | 0 | 32 | không | SIMULATED_SENSOR |
| HIGH_40mmh_10min | ALT | 46 | 31 | 0 | 31 | có | SIMULATED_SENSOR |
| HIGH_40mmh_20min | 40 | 40 | 31 | 0 | 31 | có | SIMULATED_SENSOR |
| HIGH_40mmh_20min | ALT | 56 | 32 | 0 | 32 | không | SIMULATED_SENSOR |
| HIGH_40mmh_30min | 40 | 40 | 31 | 31 | 0 | có | SIMULATED_SENSOR |
| HIGH_40mmh_30min | ALT | 66 | 32 | 32 | 0 | không | SIMULATED_SENSOR |
| LOW_20mmh_10min | 40 | 40 | 35 | 0 | 35 | không | SIMULATED_SENSOR |
| LOW_20mmh_10min | ALT | 46 | 32 | 0 | 32 | không | SIMULATED_SENSOR |
| LOW_20mmh_20min | 40 | 40 | 32 | 0 | 32 | không | SIMULATED_SENSOR |
| LOW_20mmh_20min | ALT | 56 | 32 | 0 | 32 | không | SIMULATED_SENSOR |
| LOW_20mmh_30min | 40 | 40 | 31 | 31 | 0 | có | SIMULATED_SENSOR |
| LOW_20mmh_30min | ALT | 66 | 32 | 0 | 32 | không | SIMULATED_SENSOR |

Với mặc định `variance`, 9/12 ca không có dòng STUCK nào; tổng cộng sót 289/383 dòng STUCK của `exact` (dư số float, m12_28 D2). Các dòng này được báo, không tính vào G2 (plan mục 5). Đây là phát hiện lớn nhất của bước: với tín hiệu này, kẹt 90 phút thường không bị thấy ở cấu hình mặc định.

## Lần chạy sạch (6 kịch bản, không cài lỗi)

| lần chạy | kênh | số chuỗi | số dòng | MISSING | OUTLIER | STUCK | provenance |
| --- | --- | --- | --- | --- | --- | --- | --- |
| variance | 3 kênh có dữ liệu | 18 | 2700 | 0 | 0 | 0 | SIMULATED_SENSOR |
| variance | 10 kênh trống | 60 | 9000 | 9000 | 0 | 0 | SIMULATED_SENSOR |
| exact | 3 kênh có dữ liệu | 18 | 2700 | 0 | 0 | 0 | SIMULATED_SENSOR |
| exact | 10 kênh trống | 60 | 9000 | 9000 | 0 | 0 | SIMULATED_SENSOR |
| 10min | 3 kênh có dữ liệu | 18 | 288 | 0 | 0 | 0 | SIMULATED_SENSOR |
| 10min | 10 kênh trống | 60 | 960 | 960 | 0 | 0 | SIMULATED_SENSOR |

- Cờ báo nhầm trên kênh có dữ liệu: **0** ở cả ba cách chạy. Dự đoán của plan (độ phân giải 0,1 điểm làm STUCK bật khi θ giảm chậm) **không xảy ra**: khi khô dần, giá trị mã hóa đổi ít nhất một lần trong mỗi 60 phút.
- 10 kênh trống là NaN theo thiết kế nên mọi dòng là MISSING; không phải báo nhầm.

## Độ trễ phát hiện

| mã | ca | số ca có cờ | độ trễ nhỏ nhất (phút) | độ trễ lớn nhất (phút) | provenance |
| --- | --- | --- | --- | --- | --- |
| E1 | D20 | 12 | 0 | 0 | SIMULATED_SENSOR |
| E1 | D5 | 12 | 0 | 0 | SIMULATED_SENSOR |
| E1 | D60 | 12 | 0 | 0 | SIMULATED_SENSOR |
| E2 | 120pct | 12 | 0 | 0 | SIMULATED_SENSOR |
| E3 | +20 | 12 | 0 | 0 | SIMULATED_SENSOR |
| E4 | H90 | 12 | 55 | 59 | SIMULATED_SENSOR |
| E7 | hex | 12 | 0 | 0 | SIMULATED_SENSOR |
| E7 | len31 | 12 | 0 | 0 | SIMULATED_SENSOR |
| E7 | prov | 12 | 0 | 0 | SIMULATED_SENSOR |
| E7 | unreg | 12 | 0 | 0 | SIMULATED_SENSOR |
| E7 | ver3 | 12 | 0 | 0 | SIMULATED_SENSOR |

Độ trễ 0 là cờ ở chính mẫu lỗi. E4 H = 90 (chạy `exact`) trễ 55–59 phút: bằng cửa sổ 60 phút trừ phần mẫu trước t0 trùng giá trị. Ca không có cờ nào không có độ trễ: E3 +3, E4 H = 30, E5, E6 và E8.

## Ma trận bao phủ (dùng cho chương 4)

| lỗi | ca | kênh | số ca | 1 phút, mặc định | 1 phút, exact | 10 phút | kết quả 1 phút | kết quả 10 phút | provenance |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| E1 | D5 | `soil_moisture_20cm` | 12 | 12 | 12 | 0 | bắt được | không bắt được | SIMULATED_SENSOR |
| E1 | D5 | `rotation_x` | 12 | 12 | 12 | 0 | bắt được | không bắt được | SIMULATED_SENSOR |
| E1 | D5 | `acceleration_z` | 12 | 12 | 12 | 0 | bắt được | không bắt được | SIMULATED_SENSOR |
| E1 | D20 | `soil_moisture_20cm` | 12 | 12 | 12 | 12 | bắt được | bắt được | SIMULATED_SENSOR |
| E1 | D20 | `rotation_x` | 12 | 12 | 12 | 12 | bắt được | bắt được | SIMULATED_SENSOR |
| E1 | D20 | `acceleration_z` | 12 | 12 | 12 | 12 | bắt được | bắt được | SIMULATED_SENSOR |
| E1 | D60 | `soil_moisture_20cm` | 12 | 12 | 12 | 12 | bắt được | bắt được | SIMULATED_SENSOR |
| E1 | D60 | `rotation_x` | 12 | 12 | 12 | 12 | bắt được | bắt được | SIMULATED_SENSOR |
| E1 | D60 | `acceleration_z` | 12 | 12 | 12 | 12 | bắt được | bắt được | SIMULATED_SENSOR |
| E2 | 120pct | `soil_moisture_20cm` | 12 | 12 | 12 | 0 | bắt được | không bắt được | SIMULATED_SENSOR |
| E3 | +20 | `soil_moisture_20cm` | 12 | 12 | 12 | 0 | bắt được | không bắt được | SIMULATED_SENSOR |
| E3 | +3 | `soil_moisture_20cm` | 12 | 0 | 0 | 0 | không bắt được | không bắt được | SIMULATED_SENSOR |
| E4 | H30 | `soil_moisture_20cm` | 12 | 0 | 0 | 0 | không bắt được | không bắt được | SIMULATED_SENSOR |
| E4 | H90 | `soil_moisture_20cm` | 12 | 3 | 12 | 2 | một phần | một phần | SIMULATED_SENSOR |
| E5 | +5in120 | `soil_moisture_20cm` | 6 | 0 | 0 | 0 | không bắt được | không bắt được | SIMULATED_SENSOR |
| E6 | stuck90 | `rotation_x` | 12 | 0 | 0 | 0 | không bắt được | không bắt được | SIMULATED_SENSOR |
| E6 | spike30 | `rotation_x` | 12 | 0 | 0 | 0 | không bắt được | không bắt được | SIMULATED_SENSOR |
| E7 | hex | `soil_moisture_20cm` | 12 | 12 | 12 | 0 | bắt được | không bắt được | SIMULATED_SENSOR |
| E7 | hex | `rotation_x` | 12 | 12 | 12 | 0 | bắt được | không bắt được | SIMULATED_SENSOR |
| E7 | hex | `acceleration_z` | 12 | 12 | 12 | 0 | bắt được | không bắt được | SIMULATED_SENSOR |
| E7 | len31 | `soil_moisture_20cm` | 12 | 12 | 12 | 0 | bắt được | không bắt được | SIMULATED_SENSOR |
| E7 | len31 | `rotation_x` | 12 | 12 | 12 | 0 | bắt được | không bắt được | SIMULATED_SENSOR |
| E7 | len31 | `acceleration_z` | 12 | 12 | 12 | 0 | bắt được | không bắt được | SIMULATED_SENSOR |
| E7 | ver3 | `soil_moisture_20cm` | 12 | 12 | 12 | 0 | bắt được | không bắt được | SIMULATED_SENSOR |
| E7 | ver3 | `rotation_x` | 12 | 12 | 12 | 0 | bắt được | không bắt được | SIMULATED_SENSOR |
| E7 | ver3 | `acceleration_z` | 12 | 12 | 12 | 0 | bắt được | không bắt được | SIMULATED_SENSOR |
| E7 | unreg | `soil_moisture_20cm` | 12 | 12 | 12 | 0 | bắt được | không bắt được | SIMULATED_SENSOR |
| E7 | unreg | `rotation_x` | 12 | 12 | 12 | 0 | bắt được | không bắt được | SIMULATED_SENSOR |
| E7 | unreg | `acceleration_z` | 12 | 12 | 12 | 0 | bắt được | không bắt được | SIMULATED_SENSOR |
| E7 | prov | `soil_moisture_20cm` | 12 | 12 | 12 | 0 | bắt được | không bắt được | SIMULATED_SENSOR |
| E7 | prov | `rotation_x` | 12 | 12 | 12 | 0 | bắt được | không bắt được | SIMULATED_SENSOR |
| E7 | prov | `acceleration_z` | 12 | 12 | 12 | 0 | bắt được | không bắt được | SIMULATED_SENSOR |
| E8 | resend | `soil_moisture_20cm` | 12 | 0 | 0 | 0 | không bắt được | không bắt được | SIMULATED_SENSOR |
| E8 | resend | `rotation_x` | 12 | 0 | 0 | 0 | không bắt được | không bắt được | SIMULATED_SENSOR |
| E8 | resend | `acceleration_z` | 12 | 0 | 0 | 0 | không bắt được | không bắt được | SIMULATED_SENSOR |

- Số trong ô là số ca bắt được trên số ca chạy. "Bắt được" = có cờ khác VALID mà lần chạy sạch không có, trong [t0, mẫu ngay sau đoạn lỗi].
- Ở E7, gói hỏng đều vào quarantine với đúng lý do, ở bước nhận gói, trước khi chia lưới nên không phụ thuộc chu kỳ; cột 10 phút chỉ nói cờ trên lưới.
- E8 không gắn cờ theo thiết kế: lưới giữ gói đến sau và `n_packets_in_bin` = 2.

**Chuỗi 1 phút không thấy:** E3 +3 điểm, E4 H = 30 (ngắn hơn cửa sổ), E5 (không có luật cho trôi), E6 (`rotation_x` không có `qc_profile`); E4 H = 90 chỉ thấy một phần với mặc định.

## Báo thêm 1: chạy lại ở chu kỳ 10 phút

- Bắt được ở 1 phút và biến mất ở 10 phút: E1 D5, E2 120pct, E3 +20, E7 hex, E7 len31, E7 ver3, E7 unreg, E7 prov. Mỗi ô 10 phút chỉ giữ gói cuối, nên lỗi ngắn không rơi vào gói cuối thì không để lại dấu.
- E1 D = 20 và D = 60 vẫn thấy (ô trống thành MISSING). E4 H = 90 chỉ thấy ở 2/12 ca (chạy `variance`).

## Báo thêm 2: E6 nếu `rotation_x` dùng profile `tilt`

| ca | QC trong hợp đồng v2 (MISSING_ONLY) | `apply_qc` trực tiếp, profile `tilt` (variance) | provenance |
| --- | --- | --- | --- |
| stuck90 | 0/12 | 12/12 | SIMULATED_SENSOR |
| spike30 | 0/12 | 12/12 | SIMULATED_SENSOR |

Cùng giá trị, gọi `apply_qc` trực tiếp với sensor `tilt` (±90°, ROC 10° mỗi 10 phút). Gai +30° bị bắt ở mẫu gai và mẫu sau; kẹt 90 phút bị bắt từ mẫu thứ 60. Lần chạy sạch không có cờ nào. Hợp đồng v2 không đổi; đoạn này chỉ chạy tới phút 160, trước khi lịch của M4 chuyển sang DEFORMATION (phút 180), nên không nói gì về độ nghiêng lớn.

## Giới hạn

- Tín hiệu sạch là mô phỏng tất định; lỗi thật của cảm biến có hình dạng phức tạp hơn lỗi cài vào.
- Ngưỡng là `PLACEHOLDER_UNCALIBRATED`; kết quả cho biết code làm đúng luật, không cho biết luật đúng với cảm biến thật.
- IMU của hộp đất chạy theo lịch thời gian, không theo vật lý.
- Bước 1 phút khác mặc định 10 phút của hợp đồng v2.
