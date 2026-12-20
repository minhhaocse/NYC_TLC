# NYC TLC Unified Dashboard (All 4 Modules: 3.1 + 3.2 + 3.3 + 3.4)

Dashboard Power BI hợp nhất đầy đủ **4 phân hệ** của **Group 6 (HCMUT CO4033)** trong **1 file PBIP duy nhất**:
- **14 trang** (`01–13` hiển thị + `TT_Forecast_Zone` tooltip ẩn), **467 visual**, **36 bảng**, **36 quan hệ**.
- **Khung thời gian thống nhất**: **21 tháng (`2025-01` → `2026-09`)** cho 3.1/3.2/3.3 và **Jan–Sep 2025 Train → Q4 2025 Holdout** (`diff = 0` với `UnifiedGold`) cho 3.4.

| Module | Pages | Nội dung chính |
|---|---|---|
| Hub | `01 · Project Hub` | Trang tổng quan, Live System Pulse & launcher 4 module |
| **3.1 · Historical** | `02–05` | Demand Story, Drivers & Calendar Paradox (Feb 2026), Silver Data Reliability (97.87%), Single-Fleet Playbook |
| **3.2 · Geographic** | `06–08` | Geo Demand & Fleet, Net Flow & OD Matrix (6.80M dòng), Congestion & CBD Fees |
| **3.3 · Clusters** | `09–11` | Spatial Segmentation (K-Means `K=4` & DBSCAN), Profiles & Fleet Ops, Validation & 24h Rhythm (31 periods) |
| **3.4 · Forecast** | `12–13` | Q4 Demand Forecast (P10/P50/P90) & 5-Model Holdout Validation (`WAPE = 6.49%`), Fleet Capacity, Risk & What-If Shock |

---

## Cách mở trên máy của bạn (3 bước nhanh)

1. **Pull code & dữ liệu mới nhất**:
   ```bash
   git pull origin main
   ```
2. **Chạy script cấu hình đường dẫn local (chỉ cần 1 lần sau khi clone/pull)**:
   - Windows: double-click **`dashboards/unified/setup_local_paths.bat`**
   - Hoặc terminal:
     ```bash
     python dashboards/unified/setup_local_paths.py
     ```
   Script tự động trỏ 2 tham số `pGoldFolderPath` và `pClusterGoldFolderPath` về đúng thư mục `data/gold/unified/` trên máy của bạn.
3. **Mở & Refresh trong Power BI Desktop**:
   - Mở **`dashboards/unified/NYC_TLC_Dashboard.pbip`** bằng Power BI Desktop (bản hỗ trợ PBIR/TMDL).
   - Nhấn nút **Refresh** trên thanh Home để nạp dữ liệu từ `data/gold/unified/` (lần đầu mất khoảng ~40–60 giây do nạp đủ 6.8M dòng OD).

> **Lưu ý Windows `MAX_PATH` (nếu mở `.pbip` bị hiện trang trắng `Untitled`)**: Một file custom visual (`iconMapV3...pbiviz.json`) có tên khá dài — nếu bạn clone repo trong thư mục lồng quá sâu khiến đường dẫn vượt 260 ký tự, hãy clone repo gần ổ đĩa gốc hơn (ví dụ `D:\NYC_TLC`) hoặc tạo ổ ảo ngắn trước khi mở:
> ```cmd
> subst Y: "<đường-dẫn-repo>\dashboards\unified"
> ```
> rồi mở `Y:\NYC_TLC_Dashboard.pbip`.

> **Cách chỉnh tay nếu không dùng Python**: Mở `.pbip` → **Home → Transform data → Edit parameters** → đổi:
> - `pGoldFolderPath` = `<đường-dẫn-repo>\data\gold\unified`
> - `pClusterGoldFolderPath` = `<đường-dẫn-repo>\data\gold\unified\clustering`
> rồi nhấn **Close & Apply → Refresh**.

---

## Cấu trúc dữ liệu `data/gold/unified/`
Để không vượt giới hạn kích thước file của GitHub (tất cả file đều `< 50 MB`), bảng OD lớn (`6,800,364` dòng / `531,887,437` chuyến) đã được nén ZSTD và tách thành **4 file** trong `data/gold/unified/od_parts/` — Power BI tự gộp lại bằng `Table.Combine` không mất bất kỳ dòng nào (`diff = 0`).

- **KHÔNG commit** `**/.pbi/cache.abf` hoặc `**/.pbi/localSettings.json` (đã cấu hình sẵn trong `.gitignore`).
- Nếu cần file `.pbix` nhúng sẵn dữ liệu để gửi nộp, chỉ cần nhấn **File → Save as → `.pbix`** sau khi Refresh xong.
