# NYC TLC Geographic Analysis — Power BI Dashboard Suite

An interactive, three-page **Microsoft Power BI Desktop** spatial analytics suite (`1920 × 1080` Full HD) covering **263 geographic NYC Taxi Zones** (plus Zones `264` Unknown and `265` Outside of NYC) across all **4 regulated fleets** for **Full Year 2025 (`Jan – Dec 2025`)**.

Instead of crowding unrelated metrics onto a single screen, the suite separates **demand discovery**, **driver supply rebalancing**, and **traffic congestion & 2025 CBD policy auditing** into a guided left-to-right analytical workflow.

---

## 1. Business Context: 2025 NYC Urban Mobility Challenges

New York City's for-hire transport ecosystem (`NYC TLC`) operates across 263 geographic taxi zones with sharp spatial and temporal asymmetries:

1. **Multi-Fleet Competition:** High-Volume For-Hire Vehicles (**HVFHV — Uber/Lyft**) carry the largest share of citywide rides, while **Yellow Medallion Taxis**, **Green Boro Taxis**, and traditional **FHVs** compete in distinct airport, Manhattan core, and outer-borough niches.
2. **Simultaneous Local Supply Imbalance:** During the same rush hour, residential neighborhoods generate heavy outbound pickup demand while transit hubs and business districts absorb inbound dropoffs — leaving riders waiting in deficit zones while empty vehicles sit idle in surplus zones.
3. **Chronic Corridor Congestion & 2025 CBD Tolling:** Starting **January 5, 2025**, New York implemented the **Central Business District (CBD) Congestion Relief Zone** toll in Manhattan south of 60th Street (`$0.75` for taxis, `$1.50` for High-Volume FHVs). Both fleet operators and urban mobility teams need zone-level visibility into **speed collapse (`< 15 km/h`)**, **passenger app wait times**, and **CBD surcharge exposure**.

---

## 2. User-Needs Analysis: Target Stakeholders & Decisions

Every page in the dashboard suite is designed around specific operational questions and concrete actions for two primary stakeholders:

| Stakeholder | Business Pain Points | Core Questions Answered | Operational Decisions Supported |
| :--- | :--- | :--- | :--- |
| **1. Fleet Operations & Dispatch Manager** *(Uber/Lyft Base or Taxi Fleet)* | • Empty cruising and missed rush-hour pickups.<br>• Morning vs. evening reversal of pickup vs. dropoff hotspots.<br>• One-way airport or cross-river trips stranding idle vehicles. | **`Geo 1`:** *Where does trip demand concentrate, which fleets hold share, and which time buckets peak?*<br>**`Geo 2`:** *Which zones face driver deficit vs. surplus, and where do outbound riders travel?* | • Align driver shift coverage (`Weekday` vs. `Weekend`, 5 time buckets).<br>• Reposition idle cars from **Blue surplus** zones to **Red deficit** zones using the **Prescriptive Dispatch Advisory**.<br>• Stage vehicles around top outbound corridors. |
| **2. Urban Mobility & Policy Analyst** *(NYC DOT / TLC Team)* | • Citywide averages mask severe `< 15 km/h` street bottlenecks.<br>• Traffic delays compound passenger app wait times.<br>• Need empirical evidence on traffic inside vs. outside Manhattan's **2025 CBD zone**. | **`Geo 3`:** *Which zones combine severe slow speeds with long app wait times, and how does the 2025 CBD congestion fee distribute across NYC?* | • Prioritize top-left quadrant (`Slow Speed + Long Wait`) zones for curb/dispatch intervention.<br>• Compare rush-hour vs. off-peak speed drops.<br>• Quantify 2025 CBD toll penetration and revenue share by borough. |

---

## 3. Three-Page Story Architecture & Walkthrough

```mermaid
flowchart LR
    P1["Page 1: Geo 1 - Demand & Fleet<br/>Where is demand & which fleet leads?"] -->|"Drill-Through Button:<br/>Inspect Selected Zone Supply & Routes"| P2["Page 2: Geo 2 - Net Flow & OD<br/>Where to move drivers & where do trips go?"]
    P2 -->|"Top Nav Pill + Synced Slicers"| P3["Page 3: Geo 3 - Congestion & CBD<br/>Where does traffic stall & CBD impact?"]
```

### Page 1 — `Geo 1 - Demand & Fleet`
* **Purpose:** Identify high-demand zones, fleet market share, seasonality, and hourly demand peaks.
* **Key Visuals:** Street-level **Pickup Demand Choropleth** (`263` NYC zones), 4 core KPIs (`Total Pickups`, `Pickups MoM %`, `Avg Fare`, `Avg Distance`), **Fleet Share Donut**, **Monthly Trend Line**, **Demand Rhythm by Time Bucket** (`Weekday` vs. `Weekend`), and a **Card-Scoped Top-N Zone Ranking** (`Top 5–25` zones switchable across `Pickups`, `Revenue`, `Avg Speed`, and `Density/km²`).
* **Smart UX:** Clicking a zone on the map filters KPIs, Fleet Mix, and Demand Rhythm while keeping the Top-N ranking intact for borough comparison. A dynamic **Drill-Through button** below the map jumps directly to that zone's supply balance and outbound routes on Page 2.

### Page 2 — `Geo 2 - Net Flow & OD`
* **Purpose:** Detect local vehicle shortages vs. surpluses and trace outbound rider corridors.
* **Key Visuals:** **Prescriptive Dispatch Advisory Banner** (identifying top surplus-to-deficit rebalancing pairs), diverging **Supply-Demand Net Flow Map** (`Pickups − Dropoffs`: Red = driver deficit, Gray = balanced, Blue = idle surplus), 4 balance KPIs (`Total Pickups`, `Total Dropoffs`, `Net Flow`, `Imbalance Ratio %`), **Top 10 Outbound Corridors** table, and the `6 × 6` **Inter-Borough Mobility Matrix** (`Origin → Destination`).
* **Smart UX:** Fully synchronized with temporal filters (`Month`, `Fleet`, `Day Type`, `Time Bucket`, `Borough`) via the underlying temporal OD Star Schema, plus a header **`<- Back`** button to return cleanly from Drill-Through.

### Page 3 — `Geo 3 - Congestion & CBD`
* **Purpose:** Pinpoint severe traffic bottlenecks and measure the 2025 Manhattan CBD Congestion Relief Zone footprint.
* **Key Visuals:** Traffic-light **Avg Speed Choropleth** (`Red < 15 km/h`, `Amber 15–25 km/h`, `Green > 25 km/h`), 4 policy KPIs (`Avg Speed`, `Avg App Wait Time`, `Total CBD Congestion Fee`, `CBD Trip Penetration %`), **Congestion Quadrant Scatter** (with dashed thresholds at `18 km/h` and `4.5 min` wait), **2025 CBD Fee Collection by Borough**, and **Avg Speed by Time Bucket**.
* **Smart UX:** Bidirectional filtering between the Speed Map and the Congestion Quadrant Scatter lets analysts click any top-left bottleneck bubble to immediately isolate that zone on the street map.

### Cross-Page Navigation & Usability Features
* **Synchronized Global Filter Strip:** `Month`, `Fleet`, `Day Type`, `Time Bucket`, and `Borough` stay synced across all 3 pages.
* **Live `Active Filter Context Banner`:** Displays the exact active scope (`Month | Fleet | Day | Hours | Borough | Focused Zone`) at the top of every page.
* **`Reset All` & `ⓘ How to Use`:** Each page includes a one-click **`Reset All`** bookmark and an interactive **`ⓘ How to Use`** callout overlay explaining every control zone.
* **Offline Failsafe (`Backup_v1_Offline`):** A hidden backup page retains local `TopoJSON` Shape Maps so the report remains 100% functional even without Internet access.

---

## 4. Business-to-Visual Traceability Matrix

| Page | Business Question | Primary Stakeholder | Visuals & KPIs | Operational Purpose |
| :--- | :--- | :--- | :--- | :--- |
| **`Geo 1`** | *"Where does demand peak?"* | Fleet Operations | **Street-Backed Demand Map** (`Total Pickups`) | Reveals spatial clustering across 263 zones with real NYC street/river context. |
| **`Geo 1`** | *"What are unit economics & momentum?"* | Fleet Operations | **4 Core KPIs**: `Total Pickups`, `Pickups MoM (%)`, `Avg Fare (USD)`, `Avg Distance (km)` | Tracks trip volume, month-over-month change, average fare, and distance. |
| **`Geo 1`** | *"Who leads market share & seasonality?"* | Fleet Operations | **Fleet Share Donut** + **Monthly Trend Line** | Compares HVFHV vs. Yellow/FHV/Green share and 2025 monthly seasonality. |
| **`Geo 1`** | *"Which top zones lead inside this borough?"* | Fleet Operations | **Top-N Bar Chart** + Card-Scoped `Top-N Slider` & `Metric Switcher` | Ranks Top `5–25` zones by `Pickups`, `Revenue`, `Avg Speed`, or `Density/km²`. |
| **`Geo 1`** | *"Which shift hours need cars?"* | Fleet Operations | **Demand Rhythm** (`Weekday` vs. `Weekend`) | Matches driver shift coverage to the 5 daily time buckets. |
| **`Geo 2`** | *"Where should idle drivers move now?"* | Dispatch Team | **Prescriptive Dispatch Advisory** + **Diverging Net Flow Map** (`Red–Gray–Blue`) | Converts `Pickups − Dropoffs` into actionable rebalancing guidance. |
| **`Geo 2`** | *"How unbalanced is this zone?"* | Dispatch Team | **4 Balance KPIs**: `Total Pickups`, `Total Dropoffs`, `Net Flow`, `Imbalance Ratio (%)` | Quantifies exact vehicle shortage/surplus and directional skew. |
| **`Geo 2`** | *"Where do outbound riders go next?"* | Dispatch Team | **Top 10 Outbound Corridors** + **Inter-Borough Mobility Matrix** | Exposes top destination zones, speeds, fares, and cross-borough flows. |
| **`Geo 3`** | *"Where does traffic stall & wait spike?"* | Policy Analyst | **Traffic-Light Speed Map** + **Congestion Quadrant Scatter** | Flags double-pain zones (`Slow Speed + Long App Wait`). |
| **`Geo 3`** | *"How big is the 2025 CBD fee impact?"* | Policy Analyst | **4 Policy KPIs** + **CBD Fee by Borough** + **Speed by Time Bucket** | Evaluates 2025 CBD toll concentration and rush-hour speed drops. |

---

## 5. Quick Start: Opening & Refreshing on Another Computer

Because `NYC_TLC_Geographic.pbix` (`~115.6 MB`) and `gold_geo_od_matrix.parquet` (`~120.6 MB`) exceed GitHub's 100 MB file limit, they are shared externally or regenerated locally:

1. **Place the files in their expected folders:**
   * Put `NYC_TLC_Geographic.pbix` inside `NYC_TLC/dashboards/`.
   * Ensure all 7 `.parquet` files and 2 map files (`.geojson`, `.topojson`) exist inside `NYC_TLC/data/gold/powerbi/` (either copied from the shared folder or regenerated via PySpark — see [Section 8 of the main README](../README.md#8-geographic-analysis-power-bi-dashboard-suite-nyc_tlc_geographicpbix)).
2. **Open in Power BI Desktop:**
   * Double-click `NYC_TLC_Geographic.pbix` to explore the embedded snapshot immediately.
3. **Reconnect / Refresh local Parquet data:**
   * Go to **Home $\to$ Transform data $\to$ Edit parameters**.
   * Set **`pGoldFolderPath`** to your local absolute path to `NYC_TLC\data\gold\powerbi` (with **no** trailing `\`).
   * Click **OK** $\to$ **Apply changes** $\to$ **Home $\to$ Refresh**.
4. **Map tiles note:** The 3 main pages use **Icon Map** (`OpenStreetMap Light` + GitHub Raw GeoJSON, requiring Internet access with **no login required**). If offline, unhide **`Backup_v1_Offline`** for local `TopoJSON` Shape Maps.
