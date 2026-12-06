# NYC TLC Geographic Analysis — v2 Upgrade Guide (Business Context, 3-Page Split & Street Map)

> **Direct Answer First — Do NOT Delete Your Current Dashboard!**  
> You can **reuse ~85% of what you already built** (your entire Power Query Star Schema, all 5 Parquet tables, 25+ DAX measures, `TT_Zone_Hover` tooltip, Top-N Ranking logic, OD Matrix, and theme).  
> Instead of deleting your work, you will **duplicate your current page**, **prune non-relevant visuals**, and **swap the floating Shape Map for a Street-Level Base Map Choropleth**.
>
> **Course & Deadline Context:** `CO4033 — Big Data Analytics and Business Intelligence` | Final Submission: **23:00, Dec 20, 2026**  
> **Goals Solved in This Guide:**
> 1. **Anchor every page & visual to real Business Context & Stakeholder Decisions.**
> 2. **Split the crowded single page into 3 guided story pages (`Geo 1 → Geo 2 → Geo 3`)** where users immediately see what every button and filter controls.
> 3. **Upgrade `Shape Map` (`TopoJSON`) to a real street-level base map with colored NYC Taxi Zone polygons** (`Azure Maps` Data-Bound Reference Layer or `Icon Map`).

---

## Quick Table of Contents

- [Part 1 — Business Context & User-Needs Analysis (Requirement 1)](#part-1--business-context--user-needs-analysis-requirement-1)
  - [1.1. Why v1 Felt Technical Rather Than Business-Driven](#11-why-v1-felt-technical-rather-than-business-driven)
  - [1.2. Grounded 2025 NYC Mobility Context](#12-grounded-2025-nyc-mobility-context)
  - [1.3. Two Target Stakeholders & Concrete Decisions](#13-two-target-stakeholders--concrete-decisions)
  - [1.4. Business-to-Visual Traceability Matrix](#14-business-to-visual-traceability-matrix)
  - [1.5. Team Time-Range Unification Note](#15-team-time-range-unification-note)
- [Part 2 — Unified Step-by-Step Build Tutorial: 3-Page Split + Street Map Upgrade (Merged Requirements 2 & 3)](#part-2--unified-step-by-step-build-tutorial-3-page-split--street-map-upgrade-merged-requirements-2--3)
  - [Stage 0 — Safety Backup, Reuse Inventory & v2 DAX Measures](#stage-0--safety-backup-reuse-inventory--v2-dax-measures)
  - [Stage 1 — Pre-Flight Map & Data Prep (`nyc_taxi_zones.geojson` + Azure Maps / Icon Map)](#stage-1--pre-flight-map--data-prep-nyc_taxi_zonesgeojson--azure-maps--icon-map)
  - [Stage 2 — Build Page 2A: `Geo 1 - Demand & Fleet` (Duplicate → Prune → 3-Zone UX → Map 1)](#stage-2--build-page-2a-geo-1---demand--fleet-duplicate--prune--3-zone-ux--map-1)
  - [Stage 3 — Build Page 2B: `Geo 2 - Net Flow & OD` (Duplicate → Prune → Advisory → Map 2 → Drill-Through)](#stage-3--build-page-2b-geo-2---net-flow--od-duplicate--prune--advisory--map-2--drill-through)
  - [Stage 4 — Build Page 2C: `Geo 3 - Congestion & CBD` (Clone Page 2B → Swap Visuals → Map 3)](#stage-4--build-page-2c-geo-3---congestion--cbd-clone-page-2b--swap-visuals--map-3)
  - [Stage 5 — Cross-Page Wiring: Navigation Bar, `Sync Slicers`, `Reset All` & `ⓘ How to Use` Overlay](#stage-5--cross-page-wiring-navigation-bar-sync-slicers-reset-all--how-to-use-overlay)
- [Part 3 — Map Technology Comparison (For Final Report Bonus) & 10-Point QA Checklist](#part-3--map-technology-comparison-for-final-report-bonus--10-point-qa-checklist)

---

## Part 1 — Business Context & User-Needs Analysis (Requirement 1)

### 1.1. Why v1 Felt Technical Rather Than Business-Driven

In your current single-page dashboard (`Geographic Analysis`), every chart works technically, **but three unrelated business problems compete on one `16:9` screen**:
1. **Demand Discovery** (*Where do trips concentrate across fleets?*)
2. **Driver Rebalancing** (*Where do empty cars pile up vs. run short, and where do riders go?*)
3. **Traffic Speed & Policy Auditing** (*Where does congestion happen and how does Manhattan's 2025 CBD fee zone behave?*)

Because all controls sit in one row without visual separation, a first-time user cannot tell:
* *Which person* is supposed to use which chart;
* *Why* clicking a zone shrinks some visuals but not `Top N in Selected Borough`; or
* *Why* switching `Day Type` / `Time Bucket` updates the map and `Demand Rhythm` but does **not** change `Top 10 Outbound Corridors` or `Inter-Borough Mobility Matrix`.

### 1.2. Grounded 2025 NYC Mobility Context

New York City's for-hire transport ecosystem (`NYC TLC`) runs across **263 geographic taxi zones** with strong operational asymmetries:
1. **Multi-Fleet Competition:** High-Volume FHVs (**Uber/Lyft**) carry the largest market share, while **Yellow Medallion Taxis**, **Green Boro Taxis**, and traditional **FHVs** compete in specific airport, core Manhattan, and outer-borough niches.
2. **Simultaneous Local Supply Imbalance:** At the exact same rush hour, residential zones generate heavy outbound pickup demand while transit hubs or business districts absorb inbound dropoffs — leaving riders waiting in one zone while empty vehicles sit idle in another.
3. **Chronic Corridor Congestion & 2025 CBD Tolling:** Starting **January 5, 2025**, New York implemented the **Central Business District (CBD) Congestion Relief Zone** toll in Manhattan south of 60th Street (`$0.75` for taxis, `$1.50` for High-Volume FHVs). Both fleet operators and city mobility teams need zone-level visibility into **speed collapse (`< 15 km/h`)**, **app wait time**, and **CBD surcharge exposure**.

### 1.3. Two Target Stakeholders & Concrete Decisions

Every page in the upgraded `v2` design serves a real decision-maker:

| Stakeholder | Business Pain Points | Core Question Answered | Operational Decision Taken |
| :--- | :--- | :--- | :--- |
| **1. Fleet Operations & Dispatch Manager** *(Uber/Lyft Base or Taxi Fleet)* | • Empty cruising and missed rush-hour pickups.<br>• Morning vs. evening reversal of pickup vs. dropoff zones.<br>• One-way trips (e.g., outbound airport or cross-river dropoffs) stranding vehicles. | **Page 2A:** *Where is trip demand concentrated, which fleets hold share, and what time buckets peak?*<br>**Page 2B:** *Which zones suffer driver deficit vs. surplus, and where do riders travel outbound?* | • Set shift coverage (`Weekday` vs. `Weekend`, 5 time buckets).<br>• Dispatch idle vehicles from **Blue surplus** zones to **Red deficit** zones using the **Prescriptive Advisory**.<br>• Stage drivers around top outbound hubs. |
| **2. Urban Mobility & Policy Analyst** *(NYC DOT / TLC Team)* | • City averages mask severe `< 15 km/h` bottlenecks.<br>• High traffic delay pushes up passenger wait times.<br>• Need evidence on traffic inside vs. outside Manhattan's **2025 CBD zone**. | **Page 2C:** *Which zones combine severe slow speeds with long app wait times, and how does the 2025 CBD fee distribute across NYC?* | • Prioritize top-left quadrant (`Slow Speed + Long Wait`) zones for curb/dispatch intervention.<br>• Compare rush-hour vs. night speeds.<br>• Quantify 2025 CBD toll penetration across boroughs. |

### 1.4. Business-to-Visual Traceability Matrix

Use this matrix directly in your **Final Report** to justify every visual on every page:

| Page | Business Question | Stakeholder | Visual / KPI Retained | Operational Purpose |
| :--- | :--- | :--- | :--- | :--- |
| **Page 2A** *(Geo 1)* | *"Where does demand peak?"* | Fleet Operations | **Street-Backed Demand Map** (`Total Pickups`) | Shows spatial clustering across 263 zones with real NYC street/river context. |
| **Page 2A** *(Geo 1)* | *"What are the unit economics & momentum?"* | Fleet Operations | **4 Core KPIs**: `Total Pickups`, `Pickups MoM (%)`, `Avg Fare (USD)`, `Avg Distance (km)` | Tracks scale, MoM change, average fare, and trip length. |
| **Page 2A** *(Geo 1)* | *"Who wins market share & seasonality?"* | Fleet Operations | **Fleet Share Donut** + **Monthly Trend Line** | Compares Uber/Lyft vs. Yellow/FHV/Green and seasonal swings across 2025. |
| **Page 2A** *(Geo 1)* | *"Which top zones lead inside this borough?"* | Fleet Operations | **Top-N Bar Chart** + Card-Scoped `Top-N Slider` & `Metric Switcher` | Ranks Top `5–25` zones by `Pickups`, `Revenue`, `Avg Speed`, or `Density/km²`. |
| **Page 2A** *(Geo 1)* | *"Which shift hours need cars?"* | Fleet Operations | **Demand Rhythm** (`Weekday` vs. `Weekend`) | Matches driver supply to the 5 daily time buckets. |
| **Page 2B** *(Geo 2)* | *"Where should idle drivers move right now?"* | Dispatch Team | **Prescriptive Dispatch Advisory Banner** + **Diverging Net Flow Map** (`Red–Gray–Blue`) | Converts `Pickups − Dropoffs` into exact rebalancing guidance. |
| **Page 2B** *(Geo 2)* | *"How unbalanced is this zone?"* | Dispatch Team | **4 Balance KPIs**: `Total Pickups`, `Total Dropoffs`, `Net Flow`, `Imbalance Ratio (%)` | Quantifies exact vehicle shortage/surplus and directional skew. |
| **Page 2B** *(Geo 2)* | *"Where do outbound riders go next?"* | Dispatch Team | **Top-10 Outbound Corridors** + **Inter-Borough Mobility Matrix** | Exposes top destinations, speeds, fares, and one-way inter-borough corridors. |
| **Page 2C** *(Geo 3)* | *"Where does traffic stall & wait time spike?"* | Policy Analyst | **Traffic-Light Speed Map** (`Red < 15`, `Amber`, `Green > 25`) + **Congestion Quadrant Scatter** | Flags double-pain zones (`Slow Speed + High Wait Time`). |
| **Page 2C** *(Geo 3)* | *"How big is the 2025 CBD fee footprint?"* | Policy Analyst | **4 Policy KPIs** (`Avg Speed`, `Avg App Wait`, `Total CBD Fee`, `CBD Penetration %`) + **CBD Fee by Borough** + **Speed by Time Bucket** | Evaluates 2025 CBD toll concentration and rush-hour speed drop. |

### 1.5. Team Time-Range Unification Note
Before recording your 20–30 minute final video, align `dim_calendar[year_month]` across Sections `3.1 Historical Overview`, `3.2 Geographic Analysis`, `3.3 Zone Cluster Outlook`, and `3.4 Q4 Demand Forecast` (recommended baseline: **Full Year `Jan – Dec 2025`** across all historical/GIS pages, with `Q4 2025` used cleanly for forecasting).

---

## Part 2 — Unified Step-by-Step Build Tutorial: 3-Page Split + Street Map Upgrade (Merged Requirements 2 & 3)

### Story Flow Across the 3 Pages

```mermaid
flowchart LR
    P1["Page 2A: Geo 1 - Demand & Fleet<br/>Question: Where is demand & which fleet leads?"] -->|"Drill-Through Button:<br/>Inspect Selected Zone Supply & Routes"| P2["Page 2B: Geo 2 - Net Flow & OD<br/>Question: Where to move drivers & where do trips go?"]
    P2 -->|"Top Nav Pill + Synced Slicers"| P3["Page 2C: Geo 3 - Congestion & CBD<br/>Question: Where does traffic stall & CBD impact?"]
```

---

### Stage 0 — Safety Backup, Reuse Inventory & v2 DAX Measures

#### 0.1. Protect Your Current Dashboard First (NEVER Delete Your `.pbix`!)
1. Open your current Power BI `.pbix` file.
2. Click **File → Save as** → save a new version named **`NYC_TLC_Geographic_v2.pbix`** inside `NYC_TLC/dashboards/`. *(Your working v1 file stays 100% safe as a restore point!)*
3. Double-click your current report page tab name at the bottom → rename it to **`Backup_v1_Offline`**.
4. Right-click **`Backup_v1_Offline`** → check **Hide page**.
   * **Why keep it?** (a) All your pre-styled slicers, cards, and tables sit ready to copy/duplicate, and (b) if campus Wi-Fi blocks online street-map tiles on presentation day, your hidden offline `Shape Map` page works 100% locally!

#### 0.2. What We Reuse vs. Upgrade vs. Remove

| Component in Current `.pbix` | Action in `v2` | Details |
| :--- | :--- | :--- |
| **All 5 Power Query tables + 6 Star Schema relationships (`1 → *`)** | **KEEP 100%** | Zero changes needed in Model View unless adding optional Option-1 hourly OD filtering. |
| **`TT_Zone_Hover` custom tooltip page** | **KEEP 100%** | Works identically on the upgraded `Azure Maps` / `Icon Map` visuals! |
| **Light/Dark Theme JSON + Existing `_Measures` (25+ measures)** | **KEEP 100% + ADD 4 NEW** | Add 4 small UX/Color helper measures below; keep all existing KPI, Top-N, OD, Net Flow, and CBD measures. |
| **5 Top Slicers (`Month`, `Fleet`, `Day Type`, `Time Bucket`, `Borough`)** | **REUSE & SYNC** | Keep exact styling; wire across all 3 pages via `View → Sync slicers`. |
| **3 Stacked `Shape Map` layers (`Map_Demand`, `Map_NetFlow`, `Map_Congestion`) + 3 Map-Switch Bookmarks** | **REPLACE ON PAGES 2A/2B/2C** | Delete the 3 old map layers from the new split pages (they stay safely inside `Backup_v1_Offline`) and replace each page with **1 clean Street-Level Map** (`Azure Maps` or `Icon Map`). |
| **`Top N Value`, `Metric Name`, `Top N Bar Chart`, `Fleet Donut`, `Monthly Trend`, `Demand Rhythm`** | **REUSE ON PAGE 2A ONLY** | Keep cleanly on `Geo 1 - Demand & Fleet`; delete from Pages `2B` and `2C`. |
| **`Top 10 Outbound Corridors`, `Inter-Borough Matrix`, `Prescriptive Dispatch Advisory`** | **REUSE ON PAGE 2B ONLY** | Keep cleanly on `Geo 2 - Net Flow & OD`; delete from Pages `2A` and `2C`. |
| **`Congestion Quadrant Scatter`, CBD KPIs (`Speed`, `Wait`, `CBD Fee`)** | **BUILD / REUSE ON PAGE 2C ONLY** | Dedicated to `Geo 3 - Congestion & CBD`. |

#### 0.3. Add 4 New UX & Map Helper Measures to `_Measures`

1. In **Data** pane, click your `_Measures` table → click **New measure** on the ribbon (`Home` or `Table tools`).
2. Add **2 UX storytelling measures** inside folder `01_Core_KPIs`:

```dax
// --- Folder: 01_Core_KPIs ---

Active Filter Context Banner =
VAR _Month =
    IF(HASONEVALUE(dim_calendar[month_label]), SELECTEDVALUE(dim_calendar[month_label]), "All Months (2025)")
VAR _Fleet =
    IF(ISFILTERED(dim_fleet[fleet_label]), CONCATENATEX(VALUES(dim_fleet[fleet_label]), dim_fleet[fleet_label], ", "), "All 4 Fleets")
VAR _Day =
    IF(HASONEVALUE(gold_geo_zone_activity[day_type]), SELECTEDVALUE(gold_geo_zone_activity[day_type]), "Weekday + Weekend")
VAR _Bucket =
    IF(HASONEVALUE(gold_geo_zone_activity[time_bucket]), SELECTEDVALUE(gold_geo_zone_activity[time_bucket]), "All Hours")
VAR _Boro =
    IF(ISFILTERED(dim_taxi_zone[borough]), CONCATENATEX(VALUES(dim_taxi_zone[borough]), dim_taxi_zone[borough], ", "), "All Boroughs")
VAR _Zone =
    IF(HASONEVALUE(dim_taxi_zone[zone_name]), SELECTEDVALUE(dim_taxi_zone[zone_name]), "All Zones (Click map or bar to focus)")
RETURN
"Active Scope:  Month: " & _Month &
"  |  Fleet: " & _Fleet &
"  |  Day: " & _Day &
"  |  Hours: " & _Bucket &
"  |  Borough: " & _Boro &
"  |  Focused Zone: " & _Zone

Drillthrough Button Label =
IF(
    HASONEVALUE(dim_taxi_zone[zone_name]),
    "Inspect Supply Balance & Outbound Routes for: " & SELECTEDVALUE(dim_taxi_zone[zone_name]) & " ->",
    "Click any zone on the map to inspect its Supply Balance & Outbound Routes ->"
)
```

3. Add **2 HEX Color measures** inside a new Display Folder `06_Map_Colors` *(needed if you use **Path B: Icon Map**, or for scatter/bar conditional formatting; harmless to keep even on Path A)*:

```dax
// --- Folder: 06_Map_Colors ---

Map Color NetFlow HEX =
VAR _Net = [Net Flow]
RETURN
SWITCH(
    TRUE(),
    ISBLANK(_Net), "#E5E7EB",
    _Net > 50000,  "#B91C1C",
    _Net > 10000,  "#EF4444",
    _Net > 1000,   "#FCA5A5",
    _Net < -50000, "#1D4ED8",
    _Net < -10000, "#3B82F6",
    _Net < -1000,  "#93C5FD",
    "#E5E7EB"
)

Map Color Speed HEX =
VAR _Spd = [Avg Speed (km/h)]
RETURN
SWITCH(
    TRUE(),
    ISBLANK(_Spd), "#E5E7EB",
    _Spd < 15,     "#DC2626",
    _Spd < 20,     "#F97316",
    _Spd <= 25,    "#FACC15",
    _Spd <= 35,    "#4ADE80",
    "#16A34A"
)
```

4. **Quick Measure Verification Check:** Ensure your `_Measures` table already contains these existing measures from `GEOGRAPHIC_DASHBOARD_INSTRUCTION.md` (if any of the Net Flow or CBD measures were skipped during v1, paste them now from Sections 8.1 and 9.1 of `GEOGRAPHIC_DASHBOARD_INSTRUCTION.md`):
   * Page 2B needs: `Total Pickups`, `Total Dropoffs`, `Net Flow`, `Imbalance Ratio (%)`, `Prescriptive Dispatch Advisory`, `OD Trips`, `OD Share of Outflow (%)`, `OD Avg Distance (km)`, `OD Avg Duration (min)`, `OD Avg Speed (km/h)`, `OD Avg Fare (USD)`.
   * Page 2C needs: `Avg Speed (km/h)`, `Avg App Wait Time (min)`, `Total CBD Congestion Fee (USD)`, `CBD Trip Penetration (%)`, `Congestion Tier`.

---

### Stage 1 — Pre-Flight Map & Optional Data Prep (`nyc_taxi_zones.geojson` + Azure Maps / Icon Map)

#### 1.1. Check Your Ready-Made GeoJSON File
You already generated `C:\Uni\261\Big Data Analytics and Business Intelligence\NYC_TLC\data\gold\powerbi\nyc_taxi_zones.geojson` (`339,921 bytes`, `263 features`). Each polygon has feature properties:
```json
{"LocationID": 1, "borough": "EWR", "zone": "Newark Airport"}
```
* **Important Match Key:** In Power BI, your table column is `dim_taxi_zone[location_id]` (`1..263`), while the GeoJSON property is **`LocationID`** (`1..263`). You will map `dim_taxi_zone[location_id]` → GeoJSON **`LocationID`** when setting up the map!
* *(Optional `src/prepare_geo_assets.py` polish)* If you want both `"LocationID"` and `"location_id"` inside the GeoJSON, you can duplicate the key before exporting:

```python
# Optional snippet inside src/prepare_geo_assets.py before exporting nyc_taxi_zones.geojson:
map_gdf["location_id"] = map_gdf["LocationID"].astype(int)
map_gdf = map_gdf[["LocationID", "location_id", "borough", "zone", "geometry"]].copy()
```

#### 1.2. Enable `Azure Maps` in Power BI Desktop & Choose Path A vs. Path B

1. In Power BI Desktop, go to **File → Options and settings → Options**.
2. Under **Global → Security**, verify **Use Map and Filled Map visuals** is **Checked**.
3. Under **Current File / Global → Preview features**, verify **Azure Maps visual** is **Checked** *(if it was unchecked, check it, click **OK**, and restart Power BI Desktop)*.
4. **Choose your Map Visual Path right now:**
   * **Path A — Native `Azure Maps` with Data-Bound Reference Layer (Recommended Default):** Uses your local `nyc_taxi_zones.geojson` file directly on disk (zero GitHub hosting needed!), shows clean **`Grayscale (light)`** NYC streets & rivers underneath semi-transparent colored polygons, and includes Zoom `+`/`-` buttons + Scale bar.
   * **Quick 60-Second Compatibility Test for Path A:** Before styling all 3 pages, drop 1 test `Azure Maps` visual onto a blank canvas, put `dim_taxi_zone[location_id]` in **Location**, `Total Pickups` in **Size/Tooltips**, turn **Reference layer = On**, upload `nyc_taxi_zones.geojson`, and look under **Reference layer → Fill color**:
     * **If you see the `fx` button next to Fill color:** **Path A works natively!** Follow **Path A** steps in Stages 2, 3, and 4.
     * **If your Power BI build shows only a static color picker (no `fx`):** Switch immediately to **Path B (`Icon Map`)** below — OR use the **Azure Maps Hybrid Fallback** (semi-transparent dark zone outlines in Reference Layer + data-colored **Heat map / Bubble layer** via `centroid_lat` / `centroid_lon`).
   * **Path B — Free `Icon Map` Custom Visual (Exact Choropleth + Bonus Curved OD Arcs):**
     1. In Visualizations pane click **`...` → Get more visuals** → search **`Icon Map`** → **Add**.
     2. Push `NYC_TLC/data/gold/powerbi/nyc_taxi_zones.geojson` to a public GitHub repo and copy its **Raw URL** (`https://raw.githubusercontent.com/<user>/<repo>/main/NYC_TLC/data/gold/powerbi/nyc_taxi_zones.geojson`).

#### 1.3. Solve the `Day Type / Time Bucket` Filter Mismatch on OD Corridors (Choose Option 1 or Option 2)

Currently in `src/spark_geo_marts.py` (line 207), `gold_geo_od_matrix.parquet` does **not** include `day_type` or `time_bucket`. Pick one approach so users are **never misled**:
* **Option 1 (Zero Python Re-run — Fast & Transparent):** Keep existing Parquet tables as-is. Add a subtle pill subtitle on Page 2B's `Top 10 Outbound Corridors` and `Inter-Borough Matrix`: **`Scope: Monthly x Fleet x Zone (Independent of Day Type / Hour slicers)`**, AND in **Format → Edit interactions** explicitly disable (`None`) interaction from the `Day Type` & `Time Bucket` slicers to those two visuals.
* **Option 2 (Best UX — Enable Full Hour/Day Filtering on OD Tables):** Inside `src/spark_geo_marts.py` (`build_od_matrix_mart`), include `"day_type", "time_bucket"` in `.groupBy(...)` (using `min_od_trips=5` to keep Parquet compact), re-run `python -m src.spark_geo_marts`, create tiny `dim_day_type` & `dim_time_bucket` bridge tables in Power BI linking (`1 → *`) to both `gold_geo_zone_activity` and `gold_geo_od_matrix`, and bind the top slicers to those bridge tables:

```python
# Optional Option 2 snippet inside build_od_matrix_mart() in src/spark_geo_marts.py:
od_agg = (
    silver_enriched.groupBy(
        "year_month", "fleet_type", "day_type", "time_bucket",
        "pickup_zone_id", "dropoff_zone_id"
    )
    .agg(F.count("*").cast("long").alias("trip_count"))
    .filter(F.col("trip_count") >= min_od_trips)
)
```

---

### Stage 2 — Build Page 2A: `Geo 1 - Demand & Fleet` (Duplicate → Prune → 3-Zone UX → Map 1)

#### 2.1. Duplicate `Backup_v1_Offline` & Set Clean `16:9` Canvas
1. Right-click **`Backup_v1_Offline`** tab → click **Duplicate page**.
2. Rename the duplicated tab to **`Geo 1 - Demand & Fleet`** (unhide it by unchecking **Hide page**), and drag it right after Section 3.1 (`Historical Overview`).
3. Confirm **Format page → Canvas settings**: Type = **Custom**, Height = **`1080 px`**, Width = **`1920 px`** (`16:9` Full HD widescreen).

#### 2.2. Prune Clutter (Exact Selection Pane Delete vs. Keep List)
Open **View → Selection** pane so you see every object clearly by name:
* **DELETE these objects from `Geo 1 - Demand & Fleet`:**
  - `Shape Map` (`Map_Demand`, `Map_NetFlow`, `Map_Congestion`)
  - Old 3 Map-Switcher Tab buttons (`Demand Volume`, `Supply-Demand Net Flow`, `Congestion & CBD`)
  - `Top 10 Outbound Corridors` table *(moves to Page 2B)*
  - `Inter-Borough Mobility Matrix` *(moves to Page 2B)*
  - `Zone Share of Borough (%)` & `Avg Duration (min)` cards *(reduces 6 KPIs down to 4 focused cards; `Avg Duration` appears on Hover Tooltip & Page 2C)*
* **KEEP & REUSE on `Geo 1 - Demand & Fleet`:**
  - Header bar + `Reset` button
  - All 5 global slicers (`Month`, `Fleet`, `Day Type`, `Time Bucket`, `Borough`)
  - `Selected Zone Title` card + 4 KPI cards (`Total Pickups`, `Pickups MoM (%)`, `Avg Fare (USD)`, `Avg Distance (km)`)
  - `Fleet Share` Donut + `Total Pickups by month_label` Line Chart
  - `Demand Rhythm by Time Bucket` Clustered Bar Chart
  - `Top N Value` slider + `Metric Name` dropdown + `Top N in Selected Borough` bar chart

#### 2.3. Arrange `Geo 1 - Demand & Fleet` Into the 3-Zone Layout (`1920 × 1080`)

```text
+---------------------------------------------------------------------------------------------------+
| [Geo 1: Demand*] [Geo 2: Net Flow & OD] [Geo 3: Congestion & CBD]       [i How to Use] [Reset All] |  Y=0..64
| Active Scope: Month: All (2025) | Fleet: All | Day: All | Hours: All | Borough: All | Zone: None  |  Y=68..102
+---------------------------------------------------------------------------------------------------+
| PAGE FILTERS (Apply to Map & KPIs):  [Month]  [Fleet]  [Day Type]  [Time Bucket]  [Borough]       |  Y=106..176
+---------------------------------------------------------+-----------------------------------------+
| STREET MAP: PICKUP DEMAND (263 NYC Zones)               | [Selected Zone Title] (Y=190..238)      |
| Intensity = Total Pickups | Click = Filter | Hover=Stats| [Pickups] [MoM %] [Avg Fare] [Avg Dist] |
|                                                         +--------------------+--------------------+
|        Azure Maps / Icon Map (GeoJSON Choropleth)       | Fleet Share Donut  | Monthly Trend Line |
|        Grayscale Light Streets + Blue Fill (70% op.)    +--------------------+--------------------+
|                                                         | +-------------------------------------+ |
| [Inspect Supply & Outbound Routes for: Zone ->] (H=48)  | | CHART CONTROLS ONLY: TopN | Metric  | |
+---------------------------------------------------------+ | Top-N Ranking Bar Chart             | |
| Demand Rhythm by Time Bucket (Weekday vs Weekend)       | | (Card-Scoped Container)             | |
+---------------------------------------------------------+-----------------------------------------+
```

Set exact **Size & Position (`Format → General → Properties`)** for clean visual alignment:

1. **Zone 1 — Top Navigation Header (`X=0, Y=0, W=1920, H=64`, Fill `#1E3A8A`):**
   * Left title text (`X=20, Y=10, W=500, H=44`): `NYC TLC | 3.2 GEOGRAPHIC ANALYSIS` (`Segoe UI Semibold 16 pt`, White).
   * Add 3 Page Nav Buttons (**Insert → Buttons → Blank**) side-by-side (`Y=12, H=40`):
     * `Btn_Nav_2A` (`X=550, W=252`): Text = `1. Demand & Fleet` — **Active style:** White fill `#FFFFFF`, bold `#1E3A8A` text, `20 px` corner radius.
     * `Btn_Nav_2B` (`X=816, W=264`): Text = `2. Supply & OD Routes` — **Inactive style:** `#2563EB` outline, transparent fill, white text.
     * `Btn_Nav_2C` (`X=1094, W=264`): Text = `3. Congestion & CBD` — **Inactive style:** same inactive style.
   * Right utility buttons (`Y=12, H=40`):
     * `Btn_Help_2A` (`X=1572, W=154`): Text = `i How to Use`, light border.
     * Reuse your `Reset` button (`X=1740, W=160`): Rename text to `Reset All` (wired in Stage 5).
2. **Active Filter Context Banner (`X=20, Y=68, W=1880, H=34`):**
   * Insert a **Card** (or **New Card**) → Value = `_Measures[Active Filter Context Banner]`.
   * Turn **Category label = Off**, Background = `#EEF2FF`, Text = `Segoe UI 11 pt`, `#1E3A8A`, Left-aligned, Border radius `6 px`.
3. **Zone 2 — Global Page Filter Strip (`X=20, Y=106, W=1880, H=70`):**
   * Insert a light rectangle shape (`Background #F1F5F9`, Border `#CBD5E1`, Radius `8 px`) behind the 5 global slicers so they look visibly unified.
   * Left micro-label (`X=32, Y=128, W=168, H=28`): `PAGE FILTERS:` (`Segoe UI Bold 10 pt`, `#475569`).
   * Place the 5 reused slicers neatly from `X=204` to `X=1884` (`Y=114, H=54`): `Month` (`W=264`), `Fleet` (`W=348`), `Day Type` Tile (`W=312`), `Time Bucket` (`W=384`), `Borough` (`W=324`).
4. **Upgrade Map 1 (`X=20, Y=190, W=1040, H=564`) — Street-Level Demand Choropleth:**
   * **Using Path A (`Azure Maps`):**
     1. Insert **Azure Maps** at `X=20, Y=190, W=1040, H=564`.
     2. Field wells: **Location** = `dim_taxi_zone[location_id]` (`Don't summarize`); **Tooltips** = `dim_taxi_zone[zone_name]`, `_Measures[Total Pickups]`, `_Measures[Avg Fare (USD)]`. *(Leave Latitude/Longitude empty so no circular bubbles cover the zone polygons!)*
     3. **Filters on this visual:** `dim_taxi_zone[has_geometry]` = **`True`**.
     4. **Format visual → Map settings:** Style = **`Grayscale (light)`**, Show labels = **On**, Auto zoom = **On**.
     5. **Format visual → Map controls:** Navigation controls = **On** (Zoom `+`/`-`), Scale bar = **On**.
     6. **Format visual → Bubble layer:** **Off**.
     7. **Format visual → Reference layer:** **On** → File upload: `nyc_taxi_zones.geojson` → Key mapping: **`LocationID`** ↔ `dim_taxi_zone[location_id]` → **Transparency:** **`30%`** (lets NYC streets, rivers, and bridges show cleanly underneath!) → **Outline color:** `#334155`, **Outline width:** `0.8 px`.
     8. **Fill color → `fx` (Gradient):** Based on `_Measures[Total Pickups]` → Lowest value `#E0F2FE` → Highest value `#0369A1`.
     9. **Format → General → Tooltips:** Page = **`TT_Zone_Hover`**.
     10. **Title & Subtitle:** Title = `Pickup Demand Volume Across 263 NYC Taxi Zones`; Subtitle = `Darker blue = higher pickups | Click any zone to filter KPIs & Fleet Mix | Hover for summary`.
   * **Using Path B (`Icon Map` fallback if Reference Layer `fx` is unavailable):**
     1. Insert **Icon Map** at `X=20, Y=190, W=1040, H=564`, filter `dim_taxi_zone[has_geometry] = True`.
     2. **Category** = `dim_taxi_zone[location_id]`; **Size** = `_Measures[Total Pickups]`.
     3. **Format → Background Layers:** Choose **`OpenStreetMap Light`** / **`Positron`**; Zoom buttons = **On**.
     4. **Format → Data Layers → GeoJSON:** **On** → paste your GitHub raw URL for `nyc_taxi_zones.geojson`, property key = `LocationID`.
     5. **Format → Formatting → Fill color → `fx` (Gradient):** Minimum `#E0F2FE` → Maximum `#0369A1`, Transparency = **`30%`**, Border `#334155`.
5. **Cross-Page Drill-Through Action Button (`X=20, Y=764, W=1040, H=48`):**
   * Insert **Button → Blank** at `X=20, Y=764, W=1040, H=48`.
   * Background `#EFF6FF`, Border `#2563EB` (`1.5 px`), Radius `8 px`.
   * **Button → Text → `fx`:** Bind to `_Measures[Drillthrough Button Label]`. *(Action will be wired to `Geo 2 - Net Flow & OD` in Stage 3.4 once Page 2B exists!)*
6. **Bottom-Left `Demand Rhythm by Time Bucket` (`X=20, Y=820, W=1040, H=240`):**
   * Resize your existing `Demand Rhythm` chart here. Title = `When Demand Peaks: Weekday vs. Weekend Across 5 Time Buckets`.
7. **Right Column Top — `Selected Zone Title` & 4 KPI Cards (`X=1080, Y=190`):**
   * `Selected Zone Title` (`X=1080, Y=190, W=820, H=48`).
   * Row of 4 KPI cards (`Y=246, H=74`, width `196 px` each, `12 px` gap):
     - `Total Pickups` (`X=1080`)
     - `Pickups MoM (%)` (`X=1288`)
     - `Avg Fare (USD)` (`X=1496`)
     - `Avg Distance (km)` (`X=1704`)
8. **Right Column Middle — `Fleet Share` Donut & `Monthly Trend` (`Y=330, H=182`):**
   * `Fleet Share Donut` (`X=1080, Y=330, W=404, H=182`).
   * `Total Pickups by month_label` (`X=1496, Y=330, W=404, H=182`).
9. **Zone 3 — Card-Scoped `Top-N` Container (`X=1080, Y=522, W=820, H=538`):**
   * Put a clean white Card shape (`X=1080, Y=522, W=820, H=538`, Border `#CBD5E1`, Radius `10 px`) as background.
   * Inside its top strip (`X=1090, Y=532, W=800, H=74`), place a pale gray bar (`#F8FAFC`) containing:
     - Label: `CARD CONTROLS (Affect Only This Ranking):` (`X=1100, Y=550, W=252, H=34`)
     - Reused `Top N Value` slider (`X=1358, Y=536, W=264, H=64`)
     - Reused `Metric Name` dropdown (`X=1632, Y=536, W=250, H=64`)
   * Below that strip (`X=1090, Y=614, W=800, H=436`), place your reused `Top N in Selected Borough` bar chart (transparent background so it melts seamlessly into the container!).
   * Set chart Title = `Top-N Zones in Selected Borough`, Subtitle = `Adjusted by Card Controls above | Ignores single map click so borough rankings stay comparable`.
   * Select all elements of this Top-N box in Selection Pane → right-click → **Group** → name `Grp_TopN_Card`.

#### 2.4. Page 2A `Edit Interactions` Matrix
Select the source visual on the left (`Format → Edit interactions`) and verify every target icon:

| Source Visual Clicked | Map 1 | 4 KPIs | Fleet Donut | Monthly Trend | Demand Rhythm | Top-N Bar Chart |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: |
| **Global Page Slicers** (`Month`, `Fleet`, `Day`, `Bucket`, `Borough`) | **Filter** | **Filter** | **Filter** | **Filter** | **Filter** | **Filter** |
| **Card-Scoped `Top N Value` & `Metric Name`** | *No effect* | *No effect* | *No effect* | *No effect* | *No effect* | **Filter** |
| **Map 1 (`Azure / Icon Map`)** | — | **Filter** | **Filter** | **Filter** | **Filter** | **None** *(Keep full Top-N list!)* |
| **Top-N Bar Chart** | **Filter** | **Filter** | **Filter** | **Filter** | **Filter** | — |
| **Fleet Donut / Demand Rhythm** | **Filter** | **Filter** | **Filter** | **Filter** | **Filter** | **Filter** |

---

### Stage 3 — Build Page 2B: `Geo 2 - Net Flow & OD` (Duplicate → Prune → Advisory → Map 2 → Drill-Through)

#### 3.1. Create Page 2B by Reusing BOTH `Backup_v1_Offline` and Your Styled Nav Header
1. Right-click **`Backup_v1_Offline`** → **Duplicate page** → rename to **`Geo 2 - Net Flow & OD`** → unhide it and place right after `Geo 1 - Demand & Fleet`.
2. In **Selection** pane on **`Geo 2 - Net Flow & OD`**, **DELETE** everything EXCEPT:
   - The 5 global slicers (`Month`, `Fleet`, `Day Type`, `Time Bucket`, `Borough`)
   - `Selected Zone Title` card + `Total Pickups` KPI card
   - `Top 10 Outbound Corridors (Monthly x Fleet)` table
   - `Inter-Borough Mobility Matrix (Origin → Destination)` matrix
3. Switch to **`Geo 1 - Demand & Fleet`**, select Top Navigation Bar + `Active Filter Context Banner` + `Global Page Filter Background` → **`Ctrl + C`** → switch to **`Geo 2 - Net Flow & OD`** → **`Ctrl + V`**.
   * On the pasted Nav bar, flip the **Active white pill style** onto **`2. Supply & OD Routes`** (`Btn_Nav_2B`) and make **`1. Demand & Fleet`** inactive!

#### 3.2. Wireframe & Exact Coordinates (`1920 × 1080`)

```text
+---------------------------------------------------------------------------------------------------+
| [Geo 1: Demand] [Geo 2: Net Flow & OD*] [Geo 3: Congestion & CBD]       [i How to Use] [Reset All] | Y=0..64
| Active Scope: Month: ... | Fleet: ... | Day: ... | Hours: ... | Borough: ... | Focused Zone: ...  | Y=68..102
+---------------------------------------------------------------------------------------------------+
| PAGE FILTERS:  [Month]  [Fleet]  [Day Type]  [Time Bucket]  [Borough]                             | Y=106..176
+---------------------------------------------------------------------------------------------------+
| DISPATCH ACTION: Reposition idle drivers from [Surplus Zone] (+4.2K) -> [Deficit Zone] (5.1K)     | Y=186..238
+-----------------------------------------------------+---------------------------------------------+
| [Selected Zone Title] (X=20, Y=248..292, W=990)     | TOP 10 OUTBOUND CORRIDORS                   |
| [Pickups] [Dropoffs] [Net Flow] [Skew %] (Y=300..370| Scope Badge: Synced with all filters        |
+-----------------------------------------------------+ Dest | Boro | Trips | Share | Dist|Spd|Fare | Y=248..708
| STREET MAP 2: SUPPLY-DEMAND NET FLOW (Pickups-Drops)| (X=1030, W=870, H=460)                      |
| Red = Driver Deficit | Gray = Balanced | Blue = Surp+---------------------------------------------+
|                                                     | INTER-BOROUGH MOBILITY MATRIX (Orig->Dest)  |
|        Azure Maps / Icon Map (Red-Gray-Blue GeoJSON)| Bronx|Bklyn|EWR|Manh|Qns|SI|Total [Heatmap] | Y=720..1060
|        (X=20, Y=380, W=990, H=680)                  | (X=1030, W=870, H=340)                      |
+-----------------------------------------------------+---------------------------------------------+
```

Set exact **Size & Position** on **`Geo 2 - Net Flow & OD`**:

1. **Prescriptive Dispatch Advisory Banner (`X=20, Y=186, W=1880, H=52`):**
   * Insert a **Card** (or **New Card**) → Value = `_Measures[Prescriptive Dispatch Advisory]`.
   * Style: Background `#FEF2F2` (soft alert rose) or `#EFF6FF`, Left accent border `#DC2626` (`4 px`), Text = `Segoe UI Semibold 12 pt`, `#0F172A`, Category label = **Off**.
   * *Why it sits above the map:* Immediately tells dispatchers the actionable takeaway for the active Borough/Time filter before they inspect the zones.
2. **Left Column Top — `Selected Zone Title` & 4 Supply Balance KPIs (`X=20, W=990`):**
   * Place `Selected Zone Title` at `X=20, Y=248, W=990, H=44`.
   * Place 4 uniform KPI cards (`Y=300, H=70`, `W=240 px` each, `10 px` gap):
     - `Total Pickups` (`X=20`)
     - `Total Dropoffs` (`X=270`)
     - `Net Flow` (`X=520`) *(Format as `+#,##0;-#,##0;0` so `+` shortage vs `-` surplus is obvious!)*
     - `Imbalance Ratio (%)` (`X=770`)
3. **Upgrade Map 2 (`X=20, Y=380, W=990, H=680`) — Street-Level Net Flow Map:**
   * Insert **Azure Maps** (or **Icon Map**) at `X=20, Y=380, W=990, H=680`.
   * **Location** = `dim_taxi_zone[location_id]`; **Filters on visual** = `dim_taxi_zone[has_geometry] is True`; **Tooltip Page** = `TT_Zone_Hover`.
   * **Map settings:** Style = **`Grayscale (light)`**, Zoom + Scale bar = **On**, Bubble layer = **Off**.
   * **Path A (`Azure Maps` Reference Layer):** Upload `nyc_taxi_zones.geojson` (`LocationID` key), **Transparency = `30%`**, Outline `#334155` (`0.8 px`).
     * **Fill color → `fx` (Gradient, check Add a middle color):**
       - **Minimum** (Custom = `-100000` or Lowest value): `#2563EB` (**Surplus Blue** — excess empty cars)
       - **Center** (Custom = `0`): `#E5E7EB` (**Balanced Gray**)
       - **Maximum** (Custom = `100000` or Highest value): `#DC2626` (**Deficit Red** — unmet rider demand)
   * **Path B (`Icon Map`):** Bind GeoJSON raw URL (`LocationID`), Background `OpenStreetMap Light`, **Fill color → `fx` → Field value** = `_Measures[Map Color NetFlow HEX]` (`Transparency 30%`). *(Optional Bonus: turn **On** Icon Map's OD lines layer using `gold_geo_od_matrix[pickup_lon]`, `[pickup_lat]` → `[dropoff_lon]`, `[dropoff_lat]` weighted by `[OD Trips]` when a single pickup zone is selected!)*
   * **Title & Subtitle:** Title = `Supply-Demand Net Flow Over NYC Street Network`; Subtitle = `Pickups minus Dropoffs | Red = Driver Deficit (Need Cars) | Blue = Excess Idle Vehicles`.
4. **Right Column Top — Reused `Top 10 Outbound Corridors` (`X=1030, Y=248, W=870, H=460`):**
   * **Card Style:** Background `#FFFFFF`, Border `#CBD5E1` (`10 px` radius), Table Preset = **`Minimal`**, Totals = **Off**, Row padding = `2–3 px`, Horizontal gridlines `#E2E8F0`, Vertical gridlines = **Off**.
   * Rename columns cleanly (`Destination`, `Borough`, `Trips`, `Share %`, `Dist (km)`, `Dur (min)`, `Speed (km/h)`, `Fare ($)`) to eliminate wrapping/horizontal scrollbars inside `W=870`.
   * **Conditional Formatting:** `Trips` → **Data bars** (`#93C5FD` / `#3B82F6`); `Speed (km/h)` → **Background gradient** (`#FEE2E2` → `#FEF3C7` → `#DCFCE7`).
   * Set explicit subtitle based on your Stage 1.3 choice:
     - If **Option 1 (no Python change):** Subtitle = `Top 10 destinations from selected zone | Scope: Month x Fleet (Ignore Day Type & Hour filters)`.
     - If **Option 2 (added `day_type`/`time_bucket` to Spark OD mart):** Subtitle = `Top 10 destinations from selected zone (Synced with all filters)`.
5. **Right Column Bottom — Reused `Inter-Borough Mobility Matrix` (`X=1030, Y=720, W=870, H=340`):**
   * **Card Style:** Background `#FFFFFF`, Border `#CBD5E1` (`10 px` radius), Matrix Preset = **`Minimal`**, Gridlines `#E2E8F0` (`1 px`), Plus/minus icons = **Off**, Auto-size width = **Off** (size all 8 columns evenly across `W=870` so `Bronx`, `Brooklyn`, `EWR`, `Manhattan`, `Queens`, `Staten Island`, `Total` fill edge-to-edge without wasted whitespace).
   * **Heatmap (`Cell elements → Background color → fx`):** Gradient `#F8FAFC` → `#3B82F6` (or `#60A5FA`), **Apply to = `Values only`** *(excludes Totals so large sums do not wash out borough cells)*.
   * Set subtitle clearly (`Origin Row -> Destination Col | Scope: Monthly x Fleet` or `Synced with all filters` if temporal bridge tables are connected).

#### 3.3. Wire Cross-Page `Drill-Through` (`Page 2A → Page 2B`)
1. Stay on **`Geo 2 - Net Flow & OD`**. Make sure no visual is selected (click blank margin).
2. In **Visualizations** pane → find **Drill through** section → turn **Keep all filters = On** → drag `dim_taxi_zone[zone_name]` into **Add drill-through fields here**.
3. Power BI automatically generates a **Back (`←`)** button in the top-left of Page 2B. Move/restyle it into your header (`X=1452, Y=12, W=108, H=40`, Text = `<- Back`, `#FFFFFF` text on `#1E40AF` pill) so users can return cleanly to Page 2A after inspecting a zone's routes.
4. Now switch back to **`Geo 1 - Demand & Fleet`**, select the Drill-Through action button (`X=20, Y=764`):
   * **Format → Action = On** → **Type = `Drill through`** → **Destination = `Geo 2 - Net Flow & OD`**.
   * Test it: click `LaGuardia Airport` on Map 1 → button text updates automatically to `"Inspect Supply Balance & Outbound Routes for: LaGuardia Airport ->"` and lights up active! Click it (or `Ctrl + Click` in Desktop) → jumps directly to Page 2B filtered to LaGuardia!

#### 3.4. Page 2B `Edit Interactions` Matrix
* **Map 2 → Dispatch Advisory Banner:** **`None`** *(critical! `Prescriptive Dispatch Advisory` already computes borough-wide surplus vs deficit cleanly, and keeping `None` ensures it stays readable without unexpected blanking; or keep `Filter` if `REMOVEFILTERS(dim_taxi_zone)` is inside your DAX as built in `GEOGRAPHIC_DASHBOARD_INSTRUCTION.md` lines 1211–1243)*.
* **Map 2 → 4 KPIs & `Top 10 Outbound Corridors`:** **`Filter`**.
* **Slicers (`Day Type`, `Time Bucket`) → `Top 10 Outbound Corridors` & `Inter-Borough Matrix`:** **`None`** *(if using Option 1)* OR **`Filter`** *(if using Option 2 temporal OD mart)*.

---

### Stage 4 — Build Page 2C: `Geo 3 - Congestion & CBD` (Smart Shortcut: Clone Page 2B)

#### 4.1. Fast Cloning Shortcut (`Geo 2` → `Geo 3`)
1. Right-click **`Geo 2 - Net Flow & OD`** tab → **Duplicate page** → rename to **`Geo 3 - Congestion & CBD`**.
2. Notice the huge time-saver: Header Nav Bar, `Active Filter Context Banner`, Global Filter Strip, and your aligned `Azure Maps` / `Icon Map` base visual are **already in place!**
3. Flip the active white nav pill onto **`3. Congestion & CBD`** (`Btn_Nav_2C`).
4. In **Selection** pane on **`Geo 3`**, **DELETE** only the Page 2B-specific visuals:
   - `Prescriptive Dispatch Advisory` Banner
   - `Total Pickups`, `Total Dropoffs`, `Net Flow`, `Imbalance Ratio (%)` KPIs
   - `Top 10 Outbound Corridors` table & `Inter-Borough Mobility Matrix`
   - Drill-through `<- Back` button (and clear `dim_taxi_zone[zone_name]` from Page 2C's **Drill through** bucket in Visualizations pane!).

#### 4.2. Wireframe & Exact Visual Updates (`1920 × 1080`)

```text
+---------------------------------------------------------------------------------------------------+
| [Geo 1: Demand] [Geo 2: Net Flow & OD] [Geo 3: Congestion & CBD*]       [i How to Use] [Reset All] | Y=0..64
| Active Scope: Month: ... | Fleet: ... | Day: ... | Hours: ... | Borough: ... | Focused Zone: ...  | Y=68..102
+---------------------------------------------------------------------------------------------------+
| PAGE FILTERS:  [Month]  [Fleet]  [Day Type]  [Time Bucket]  [Borough]                             | Y=106..176
+---------------------------------------------------------+-----------------------------------------+
| STREET MAP 3: AVG SPEED & 2025 CBD CONGESTION           | [Selected Zone Title] (Y=190..234)      |
| Red < 15 km/h | Amber 15-25 | Green > 25 km/h           | [Avg Speed] [Wait Time] [CBD Fee][CBD %]| Y=238..308
|                                                         +-----------------------------------------+
|        Azure Maps / Icon Map (Speed Choropleth)         | CONGESTION QUADRANT SCATTER             |
|        Clearly frames Midtown CBD south of 60th St      | X: Avg Speed (km/h) | Y: App Wait (min) |
|                                                         | Top-Left Quadrant = Severe Bottleneck   | Y=316..766
+---------------------------------------------------------+-----------------------------------------+
| CBD CONGESTION FEE BY BOROUGH (Clustered Column)        | AVG SPEED BY TIME BUCKET (Line/Column)  |
| Highlights >85% CBD surcharge concentration in Manhattan| Shows morning/evening rush speed drop   | Y=776..1060
+---------------------------------------------------------+-----------------------------------------+
```

Configure exact **Size, Position & Fields** on **`Geo 3 - Congestion & CBD`**:

1. **Upgrade Map 3 (`X=20, Y=190, W=1030, H=576`) — Street-Level Congestion Choropleth:**
   * Resize the existing street map (`Y=190, H=576`) to fill the freed Advisory banner space cleanly.
   * Keep `Grayscale (light)`, `30%` Transparency, Zoom + Scale bar, `has_geometry = True`, `TT_Zone_Hover`.
   * **Path A (`Azure Maps`):** Format → Reference layer → Fill color → **`fx` (Gradient, Middle color On)** based on `_Measures[Avg Speed (km/h)]`:
     - **Minimum (Custom = `10`):** `#DC2626` (Severe Red)
     - **Center (Custom = `22`):** `#F59E0B` (Moderate Amber)
     - **Maximum (Custom = `40`):** `#16A34A` (Smooth Green)
   * **Path B (`Icon Map`):** Bind Fill color `fx` to `_Measures[Map Color Speed HEX]`.
   * **Title & Subtitle:** Title = `Traffic Speed & Congestion Hotspots (km/h)`; Subtitle = `Red < 15 km/h | Amber 15-25 km/h | Green > 25 km/h | Zoom in to inspect Manhattan CBD (< 60th St)`.
2. **4 Congestion & 2025 CBD Policy KPIs (`X=1070, Y=190`):**
   * Move `Selected Zone Title` to `X=1070, Y=190, W=830, H=44`.
   * Insert 4 KPI cards (`Y=238, H=70`, `W=200 px` each, `10 px` gap):
     - `Avg Speed (km/h)` (`X=1070`)
     - `Avg App Wait Time (min)` (`X=1280`)
     - `Total CBD Congestion Fee (USD)` (`X=1490`)
     - `CBD Trip Penetration (%)` (`X=1700`)
3. **`Congestion Quadrant Scatter` (`X=1070, Y=316, W=830, H=450`):**
   * Insert **Scatter chart**:
     - **Values / Details:** `dim_taxi_zone[zone_name]`
     - **X-Axis:** `_Measures[Avg Speed (km/h)]`
     - **Y-Axis:** `_Measures[Avg App Wait Time (min)]`
     - **Size:** `_Measures[Total Pickups]`
     - **Legend:** `dim_taxi_zone[borough]`
     - **Filters on this visual:** `dim_taxi_zone[has_geometry]` = **`True`**.
   * **Add Analytical Threshold Lines (Format → Analytics / magnifying glass icon):**
     - **X-Axis Constant Line:** Value = **`18`**, Color `#DC2626`, Dashed, Data label On (`18 km/h`).
     - **Y-Axis Constant Line:** Value = **`4.5`**, Color `#DC2626`, Dashed, Data label On (`4.5 min`).
   * **Title & Subtitle:** Title = `Congestion Quadrant: Trip Speed vs. App Wait Time`; Subtitle = `Top-Left Quadrant (< 18 km/h & > 4.5 min wait) = Priority Bottlenecks | Bubble size = Pickups`.
4. **Bottom Row — Policy Impact & Hourly Speed Drop (`Y=776, H=284`):**
   * **Left (`X=20, Y=776, W=930, H=284`) — `CBD Congestion Fee by Borough`:**
     - Clustered column chart: **X-Axis** = `dim_taxi_zone[borough]`, **Y-Axis** = `_Measures[Total CBD Congestion Fee (USD)]`, **Tooltips** = `_Measures[CBD Trip Penetration (%)]`, `_Measures[CBD Fee Share of Revenue (%)]`.
     - Title = `2025 CBD Congestion Fee Collection by Pickup Borough`.
   * **Right (`X=970, Y=776, W=930, H=284`) — `Avg Speed by Time Bucket`:**
     - Line or Clustered column chart: **X-Axis** = `gold_geo_zone_activity[time_bucket]`, **Y-Axis** = `_Measures[Avg Speed (km/h)]`, **Legend** = `gold_geo_zone_activity[day_type]`.
     - Title = `How Average Traffic Speed Drops During Rush Hours`.
5. **Page 2C `Edit Interactions`:** Ensure **Speed Map ↔ Congestion Quadrant Scatter** uses **`Filter`** in both directions so clicking any Top-Left bottleneck bubble immediately highlights that exact zone on the street map!

---

### Stage 5 — Cross-Page Wiring: Navigation Bar, `Sync Slicers`, `Reset All` & `ⓘ How to Use` Overlay

#### 5.1. Wire Top Navigation Buttons Across All 3 Pages
On **every page (`2A`, `2B`, `2C`)**, click each nav button in the header and set **Format → Action = On**:
* `Btn_Nav_2A` → **Type:** `Page navigation` → **Destination:** `Geo 1 - Demand & Fleet`
* `Btn_Nav_2B` → **Type:** `Page navigation` → **Destination:** `Geo 2 - Net Flow & OD`
* `Btn_Nav_2C` → **Type:** `Page navigation` → **Destination:** `Geo 3 - Congestion & CBD`

#### 5.2. Configure `View → Sync slicers` Across All 3 Pages
Open **View → Sync slicers** and verify every global slicer on Page 2A has exact checkmarks across `2A`, `2B`, `2C`:

| Slicer | `2A` Sync | `2A` Visible | `2B` Sync | `2B` Visible | `2C` Sync | `2C` Visible |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: |
| `Month` (`dim_calendar[month_label]`) | ☑ | ☑ | ☑ | ☑ | ☑ | ☑ |
| `Fleet` (`dim_fleet[fleet_label]`) | ☑ | ☑ | ☑ | ☑ | ☑ | ☑ |
| `Day Type` (`day_type`) | ☑ | ☑ | ☑ | ☑ | ☑ | ☑ |
| `Time Bucket` (`time_bucket`) | ☑ | ☑ | ☑ | ☑ | ☑ | ☑ |
| `Borough` (`dim_taxi_zone[borough]`) | ☑ | ☑ | ☑ | ☑ | ☑ | ☑ |
| `Top N Value` & `Metric Name` | ☐ | ☑ | ☐ | ☐ | ☐ | ☐ |

#### 5.3. Create 1 Clean `Reset All` Bookmark per Page
1. On **Page 2A**, clear every slicer (`All` across Month, Fleet, Day Type, Time Bucket, Borough), set `Top N Value = 10`, `Metric Name = Pickups`, and click a blank spot so no zone is selected.
2. Open **View → Bookmarks → Add** → name **`BM_Reset_2A`**. Click `...` next to it → confirm **`Data` = Checked** and **`Current page` = Checked**.
3. Select the **`Reset All`** button on Page 2A → **Action = On**, **Type = `Bookmark`**, **Bookmark = `BM_Reset_2A`**.
4. Repeat cleanly on Page 2B (`BM_Reset_2B`) and Page 2C (`BM_Reset_2C`).

#### 5.4. Build the One-Click `ⓘ How to Use` Guide Overlay (Storytelling Aid)
Help any lecturer or new user understand every control zone in 3 seconds:
1. On **Page 2A**, insert a full-canvas semi-transparent dark backdrop (`X=0, Y=64, W=1920, H=1016`, Fill `#0F172A`, **Transparency `45%`**).
2. Place **4 crisp white callout rectangles** (`#FFFFFF`, Border `2 px #2563EB`, Radius `10 px`) directly near each control zone:
   - Card 1 (near Top Nav): **`1. Story Navigation (3 Steps)`** — *"Move left-to-right: 1. Demand → 2. Supply Balance & Routes → 3. Congestion & 2025 CBD. Selected filters stay synced across all 3 pages."*
   - Card 2 (near Global Bar): **`2. Global Page Filters + Active Scope Banner`** — *"Filter the entire page by Month, Fleet, Day Type, Hour, or Borough. Check the light-blue Active Scope bar anytime to see what is filtered."*
   - Card 3 (near Map): **`3. Interactive Street Map`** — *"Click any zone to drill down KPIs & Fleet Mix; hover for quick stats; click the bottom button to inspect that zone's Outbound Routes on Page 2."*
   - Card 4 (near `Grp_TopN_Card`): **`4. Card-Only Controls`** — *"Top-N Slider and Metric Switcher update ONLY the Top-N ranking chart (not the map or KPIs)."*
3. Add a **`Close Guide (X)`** button (`X=1704, Y=82, W=180, H=44`, `#DC2626` fill, White bold text).
4. In **Selection** pane, **Group** the backdrop + 4 callout cards + Close button → name **`Grp_Help_Overlay_2A`**.
5. Open **View → Bookmarks**:
   - With `Grp_Help_Overlay_2A` **Visible** (eye icon open) → **Add** bookmark **`BM_Help_Open_2A`** → click `...` → **UNCHECK `Data`!** (keep `Display = Checked`, `Current page = Checked`).
   - Click the eye icon on `Grp_Help_Overlay_2A` to **Hide** it → **Add** bookmark **`BM_Help_Close_2A`** → **UNCHECK `Data`!**
6. Wire `Btn_Help_2A` (`i How to Use`) → **Action = `BM_Help_Open_2A`**; temporarily unhide the group to wire `Close Guide (X)` → **Action = `BM_Help_Close_2A`**, then re-hide `Grp_Help_Overlay_2A` and save!
7. *(Copy-paste `Grp_Help_Overlay_2A` onto Pages 2B and 2C, update Card 3/4 text for Net Flow / Scatter, and bind `BM_Help_Open_2B/2C` & `BM_Help_Close_2B/2C` in 5 minutes!)*

---

## Part 3 — Map Technology Comparison (For Final Report Bonus) & 10-Point QA Checklist

### 3.1. Comparison With Alternative Solutions *(Ready Table for Final Report PDF)*

| Solution | Base Street Layer | 263 Zone Polygons | OD Flow Arcs | Performance & Offline Safety | Verdict |
| :--- | :---: | :---: | :---: | :--- | :--- |
| **Power BI `Shape Map` *(v1)*** | None (blank white canvas) | Native `TopoJSON` (`99.5 KB`) | Not supported | Fastest, **100% offline**; lacks street context & zoom bar. | Kept hidden on `Backup_v1_Offline` for Wi-Fi failsafe. |
| **Power BI `Azure Maps` *(v2 Primary)*** | Yes (`Grayscale Light` + roads/water + zoom + scale bar) | **Data-Bound `GeoJSON` Reference Layer** (`339.9 KB` local file) | Straight/bubble overlays only | Native Microsoft visual; needs Internet for map tiles; uses pre-aggregated Gold Parquet. | **Best native upgrade** balancing street realism and setup simplicity. |
| **Power BI `Icon Map` *(v2 Alternative)*** | Yes (OpenStreetMap / Carto Light) | `GeoJSON` via public GitHub URL + DAX HEX fill | **Native curved OD flow lines** (`pickup → dropoff`) | Free certified AppSource visual; needs Internet + public `.geojson` URL. | **Best option if curved OD flow arcs are desired on Page 2B**. |
| **Python (`Streamlit` + `PyDeck / Folium`)** | Yes (`Mapbox` / `Carto`) | Direct `GeoJSON` | Full 3D extruded arcs | High flexibility, requires hosting external Python web server outside unified BI `.pbix`. | Less cohesive for a unified multi-page group Power BI submission. |

### 3.2. Final 10-Point QA Verification Checklist (Before Recording Video)

- [ ] **1. Zero-Loss Backup Check:** `Backup_v1_Offline` exists, stays hidden, and retains the original offline Shape Maps.
- [ ] **2. Stakeholder Traceability:** Each page (`2A`, `2B`, `2C`) clearly answers its own business question with 4–5 spacious visuals (`1920 × 1080`) and zero horizontal table scrollbars.
- [ ] **3. Live Scope Truth:** Selecting `Apr 2025` + `Yellow Medallion Taxi` + `Weekday` updates `Active Filter Context Banner` identically across all 3 pages.
- [ ] **4. Cross-Page Slicer Sync:** Switching `1. Demand` → `2. Supply & OD Routes` → `3. Congestion & CBD` keeps active Month, Fleet, Day, Hour, and Borough slicers synced.
- [ ] **5. Card-Scoped Clarity:** Moving `Top N Value` to `15` or `Metric Name` to `Revenue` on Page 2A changes **only** the Top-N bar chart, not the map or KPIs.
- [ ] **6. Non-Collapsing Top-N:** Clicking *Midtown Center* on Map 1 filters the 4 KPIs & Donut without collapsing Top-N down to 1 bar (`Edit Interactions = None`).
- [ ] **7. Working Drill-Through (`2A → 2B`):** Clicking *LaGuardia Airport* updates the bottom button to `"Inspect Supply Balance & Outbound Routes for: LaGuardia Airport ->"`, and clicking it lands on Page 2B focused on LaGuardia + returns cleanly via `<- Back`.
- [ ] **8. Transparent OD Scope (`Page 2B`):** Changing `Morning Rush (06-09)` visibly updates the Net Flow map, and the user knows explicitly whether OD tables match or ignore hourly filters (Option 2 vs. Option 1).
- [ ] **9. Street-Level Map Legibility (`2A`, `2B`, `2C`):** Zooming into Midtown and JFK shows NYC streets, bridges, water bodies, zone outlines, and semi-transparent colored polygons (`30%` transparency) clearly together, plus working `TT_Zone_Hover`.
- [ ] **10. Reset & Help Overlay:** `ⓘ How to Use` opens & closes without wiping filters (`Data = Unchecked`), and `Reset All` cleanly clears every slicer back to default (`Data = Checked`).
