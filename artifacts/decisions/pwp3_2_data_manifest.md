# pwp3_2: data manifest, USGS Mukilteo 2015–2016

`THIRD_PARTY_SENSOR`. Đây là bộ kiểm định, chỉ được nhìn một lần. Bổ sung plan được commit trước khi tải dữ liệu (`34bb21b`).

- **Nguồn:** Smith, J.B., Baum, R.L., Mirus, B.B., Michel, A.R., Stark, B. (2017), *Results of Hydrologic Monitoring on Landslide-prone Coastal Bluffs near Mukilteo, Washington*. USGS data release, doi:10.5066/F7NZ85WX. Báo cáo kèm theo: USGS OFR 2017-1095 (doi:10.3133/ofr20171095).
- **URL:**
  - https://doi.org/10.5066/F7NZ85WX → ScienceBase item `58d9886ae4b0543bf7fc6494`.
  - Metadata catalog: https://data.usgs.gov/datacatalog/data/USGS:58d9886ae4b0543bf7fc6494
- **Cách tải, ngày 20/11/2026:**
  - ScienceBase chặn tải tự động (Cloudflare, HTTP 403), nên Quynh tải tay CSV, readme và XML vào `data/raw/pwp3/Mukilteo/`. Thư mục này không được commit.
  - Metadata `USGS.58d9886ae4b0543bf7fc6494.xml` do agent tải từ data.usgs.gov.
- **Giấy phép:** dữ liệu của USGS thuộc miền công cộng, không ràng buộc sử dụng (metadata ghi `useconst: none`).
- **Khoảng thời gian:** 11/7/2015 – 9/8/2016, mỗi 15 phút. Thời gian ghi dạng MATLAB datenum (UTC).

| file | byte | SHA256 |
|---|---|---|
| `20150711_20160809.csv` | 19 445 422 | `41a0bad23662ffc9fd151ec1bf55a13f9a03491ddaa7edd8a2886f3589be9a0f` |
| `readme (3).docx` | 17 558 | `7ca8b8eb22756f0315289c21807d7f65791608d12ef76388ce1d36bc66113904` |
| `Results_of_Hydrologic_Monitoring_on_Landslide-prone_Coastal_Bluffs_near_Mukilteo_Washington.xml` | 11 811 | `75ebd2f70c01d6c63cd4bc12956173d615bf4e5f556baa2e820af975d49d6e1b` |
| `USGS.58d9886ae4b0543bf7fc6494.xml` | 11 865 | `ccabd49ce4c69d50093a292b6839ddd4bf271c75e80d882b2ffe8ca80c65bb26` |

**Cảm biến** (theo readme, tiêu đề CSV và OFR 2017-1095):
- Hai điểm đo thủy văn, cách nhau khoảng 0,6 km: sườn có thực vật (VH) và vết trượt (LS). Mỗi điểm có 5 cụm đo, đánh số 1–5 từ đỉnh xuống chân sườn.
- Ở LS, hậu tố `a` và `b` là cảm biến nông và sâu **trong cùng một cụm**.
- VWC: 15 cột, đơn vị m³/m³.
- Mục tiêu: tensiometer UMS T8 (`swp`, kPa, lực hút mang dấu âm, dải đo −85…+100 kPa) ở VH2, VH3, VH4 và LS2, LS3, LS4; piezometer dây rung (`pwp`) ở VH1, VH5, LS1, LS5.
- Mưa: một gauge cho mỗi điểm (`precip_VH_mm`, `precip_LS_mm`), mm mỗi 15 phút.
