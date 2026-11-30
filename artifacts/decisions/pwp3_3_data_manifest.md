# pwp3_3 data manifest: BALT1

Viết 20/11/2026. Chỉ đọc metadata XML, PDF nhật ký khoan, tiêu đề cột, số dòng và dấu thời gian đầu/cuối. **Chưa đọc giá trị VWC, lực hút, áp lực hay mưa nào; chưa tính thống kê nào.**

## Nguồn
- **Tên:** Field data used to support numerical simulations of variably-saturated flow focused on variability in soil-water retention properties for the USGS Bay Area Landslide Type (BALT) Site #1 in the East Bay region of California, USA.
- **Tác giả:** Thomas MA, Collins BD, Stock JD, Corbett SC, Schmidt KM, Reid ME, Mirus BB, Lu N, Godt JW, Coe JA (2018). U.S. Geological Survey.
- **DOI:** 10.5066/F7M0449D, ScienceBase item `597f50bbe4b0a38ca2774b95`.
- **Giấy phép:** metadata không ghi ràng buộc sử dụng; dữ liệu USGS thuộc phạm vi công cộng; kèm disclaimer "no warranty".
- **Báo cáo đi kèm:** Thomas et al. 2018, *Landslides*, doi:10.1007/s10346-018-0950-z. Không mở truy cập và chưa đọc.
- **Nhãn nguồn gốc:** `THIRD_PARTY_SENSOR`.
- **Cách tải:** ScienceBase trả 403 (Cloudflare) cho tải tự động, nên Quynh tải tay vào `data/raw/pwp3/BALT1/` ngày 20/11/2026. Thư mục này bị gitignore.

## File (SHA256, byte)
| file | SHA256 | byte |
|---|---|---|
| BALT1-nov2010-sep2016-soil-moisture-and-suction.csv | `4c5a23bc0c716c1d7e302e203aac53f8a64ba1e69f65ae28937af8f31aa5cf6e` | 24 857 306 |
| BALT1-may2009-mar2017-geologic-and-instrumentation-logs.pdf | `a33062d7d6ed88cd40df160f59fcbdd93747e9325b08fbf17eae1ebe089d4f74` | 1 962 904 |
| Field_data_used_to_support_numerical_simulations_of_variably-saturated_flow_BALT1.xml | `06cdda0ab47123422518047405085205a42b60a4dc22494c7441961268bb9685` | 8 245 |
| BALT1-nov2016-mar2017-soil-moisture.csv | `ede1424460a1406aebffcaf783e91dfc5b61f7268fb1001619bf937fa7bab5ef` | 851 295 |
| BALT1-jan2017-feb2017-positive-pressure.csv | `9dfcfb2977fba46027f6686fb88ac12ac1b39d375ab5779273e0b7b2bb357291` | 330 909 |
| BALT1-nov2016-mar2017-rainfall.csv | `8f6696325eee90d2eabac943b300732d554ff5a130ec23e898a99d5a8d923d1b` | 397 261 |
| BALT1-upslope-nov2016-mar2017-model-output.csv | `9dd2d91d14a284be3dd4033a3937668b28352b0c3e44746f78f54ff7c867c02d` | 19 534 954 |
| BALT1-downslope-nov2016-mar2017-model-output.csv | `40ced671eca478f904f32842207edc9659ec794edc1809ff410f0bdaa4263643` | 19 538 663 |
| BALT1-may2017-permeameter.csv | `af86a9a809a6fe36180371e3694a7585551df9c631d0d7d2e5365829f8348ab0` | 1 870 |
| BALT1-may2017-infiltrometer-summary.csv | `b6b7e8448f756d327b0de30da0bf5d2639ac4607818149ed34213a8d148716cd` | 636 |
| BALT1-may2017-infiltrometer-T1-raw.csv | `9414af64205ae7ceef8f06df10035ad6c903d6ccd32dfacfe533dac9c70d06d0` | 2 329 |
| BALT1-may2017-infiltrometer-T2-raw.csv | `13ed19a9981fa9fe04e0d4f318fc0b596c57fb61c299d387fc191652bbadbbab` | 2 332 |
| BALT1-may2017-infiltrometer-T3-raw.csv | `f23f604ee6405977e6f7816cb5caf6b753c8bf468ad1ad53c0242b72b60a9e99` | 2 181 |
| BALT1-may2017-infiltrometer-T4-raw.csv | `38caa16efd0b5510f7d7c489b29946b84d8a8dcea4d7a445ea6eee0c5d7eaf9e` | 2 482 |
| BALT1-may2017-infiltrometer-T5-raw.csv | `dfbc58c5dc67a88ff9cef175594c65e15534ba951d635a69406efd5941c516ca` | 2 220 |
| BALT1-may2017-infiltrometer-T6-raw.csv | `81c43d708032f634e619d2f3f8a33e623aa00515527e18efc9e40b379ac49320` | 2 188 |
| BALT1-may2017-infiltrometer-T7-raw.csv | `2c1e152864f153f0f25b3bd71a8e3bd2596571122f4679535e04d033ebcc7796` | 2 196 |
| Alameda-County-2001-permeameter.csv | `47327e012a8b8cbbeec17ca53c7634ed0f4dbcfe900b01d70b9923f231c97d4d` | 2 524 |

## Bộ dùng cho H4: lực hút và độ ẩm 2010–2016
- **Thiết bị:** Decagon MPS-1 (lực hút, kPa) và Decagon EC-5 (VWC).
- **Cột:** S1–S12 là lực hút, M1–M12 là VWC. Độ sâu lặp theo chu kỳ 0,2 / 0,4 / 0,6 / 0,8 m, tức 3 dãy × 4 độ sâu.
- **Vị trí:** "Location (arrays, approximate): (37.761508, −122.075939)". Cả ba dãy chung **một** toạ độ gần đúng; khoảng cách giữa các dãy không được ghi.
- **Thời gian:** 17/11/2010 9:30 đến 22/9/2016 15:00, giờ PST, bước 15 phút.
- **Số dòng:** 148 423 dòng, gồm 3 dòng tiêu đề. 148 420 bước 15 phút ứng với khoảng 1 546 ngày, trong khi khoảng thời gian dài khoảng 2 136 ngày, nên có khoảng trống. Có ít nhất một dấu thời gian lặp ngay ở đầu file.
- **Dải đo của MPS-1:** theo thông số nhà sản xuất (không có trong bản phát hành), khoảng −10 đến −500 kPa. Cảm biến không đọc được đầu ướt trên khoảng −10 kPa.

## Các bộ 2016–2017 (không dùng cho H4)
- **Nhật ký khoan (PDF scan 2 trang, viết tay, 3/2017):**
  - Hai tổ cảm biến, "Upslope Nest" và "Downslope Nest".
  - Mỗi tổ có cảm biến độ ẩm (SM) và piezometer (PP), với lịch thay độ sâu 2009–2015.
  - Nhật ký **không** mô tả ba dãy MPS-1/EC-5 của bộ 2010–2016.
- **Toạ độ (UTM 10N):** tổ trên và tổ dưới cách nhau 7,2 m. Cả hai cách toạ độ gần đúng của các dãy 2010–16 khoảng 15–16 m.
- **Không có mục tiêu lực hút:**
  - Độ ẩm 2016–17: EC-5 ở 0,25/0,7 m (trên) và 0,3/1,4 m (dưới).
  - Áp lực dương: Stevens PS7000, chỉ từ 1/2017 đến 2/2017.
  - Mưa: 11/2016 – 3/2017.
- **Không có mưa cho 2010–2016.**
