# Geographic Analysis — In-Progress Presentation Deck (4–5 Minutes)

> **Target Segment:** **4 min 35 sec** (~650 spoken words across **5 slides**)  
> **Data Scope:** **Jan – Dec 2025 (Full Year 2025)** across **263 NYC Taxi Zones** and **4 fleets** (*High-Volume FHV (Uber/Lyft)*, *Yellow Medallion Taxi*, *For-Hire Vehicle (FHV)*, *Green Boro Taxi*)  
> **Structure:** **Slides 1–2** cover Overview & Data Flow; **Slides 3–5** cover **one map per slide** (*Demand Volume*, *Supply-Demand Net Flow*, *Congestion & CBD*), its dedicated visuals, and the shared controls used together.

---

## 1. 5-Slide Architecture & Timing Plan (~4m 35s)

| Slide | Title | Purpose | Visual on Slide | Time |
| :--- | :--- | :--- | :--- | :--- |
| **Slide 1** | **Geographic Analysis — Overview & 2 Analytics Levels** | What it is, concrete value, scope, Descriptive & Diagnostic analytics | 4 clean icon cards + NYC 263-zone mini-map | **0:50** |
| **Slide 2** | **Data Flow & Shared Controls** | How PySpark Gold tables & Power BI Star Schema connect all views | 3-step pipeline + Power BI Model View screenshot | **0:35** |
| **Slide 3** | **Map 1 — Demand Volume (`Map_Demand`)** | Map 1 + Features ③ & ④ (Zone KPIs, Fleet Mix, Trend, Top-N) + shared slicers | Screenshot on **`Demand Volume`** tab with **`①`–`⑤` callouts** | **1:05** |
| **Slide 4** | **Map 2 — Supply-Demand Net Flow (`Map_NetFlow`)** | Map 2 + driver gap & Origin–Destination views + shared time/tab filters | Screenshot on **`Supply-Demand Net Flow`** tab with **`①`–`④` callouts** | **1:00** |
| **Slide 5** | **Map 3 — Congestion & CBD (`Map_Congestion`) + Wrap-Up** | Map 3 + Corridor speeds & 2025 CBD zone + shared controls + progress | Screenshot on **`Congestion & CBD`** tab with **`①`–`④` callouts** + Progress bar | **1:05** |

**Total Time:** **4 min 35 sec** (fits comfortably inside a 5-minute presentation slot).

---

## 2. Slide-by-Slide Content (Copy-Paste Ready)

---

### SLIDE 1 — Geographic Analysis — Overview & 2 Analytics Levels
**Target Time:** `0:00 – 0:50` (50s)

#### On-Slide Text
**Title:** `Geographic Analysis — Where & Why NYC Rides Happen`  
**Subtitle:** `Turning Jan – Dec 2025 trips into zone-level mobility insights`

* **What It Is & Scope:**
  * An interactive map dashboard for **NYC ride-hailing and taxi trips**.
  * Covers **Jan – Dec 2025 (Full Year 2025)** across **263 NYC Taxi Zones** and **4 fleets**.
* **Why It Matters:**
  * City-wide averages hide opposite local problems — e.g., **airport trips are long and fast (~35 km/h)**, while **Midtown trips are short and slow (~15 km/h)**.
  * Helps **fleets move drivers to busy zones** and helps **city planners spot traffic bottlenecks**.
* **2 Levels of Analytics Covered:**
  1. **Descriptive** *(What is happening & where?)* — Pickup hotspots, Top-N zones, fares, distance, duration, fleet share, and popular routes.
  2. **Diagnostic** *(Why is it happening?)* — Supply–demand driver gaps (shortage vs surplus), slow-speed bottlenecks, Weekday vs Weekend peaks, and 2025 CBD congestion zone impact.

#### Speaker Script (50s)
> *"Hello everyone, I will present the Geographic Analysis module of our NYC Mobility platform.*  
> *City-wide averages hide opposite local problems: for example, airport trips are long and travel smoothly around 35 kilometers per hour, while Midtown trips are short and crawl near 15 kilometers per hour.*  
> *To make these local differences visible, our module analyzes **January to December 2025** trips across **263 NYC Taxi Zones** and **4 fleets**.*  
> *It covers **two levels of analytics**: **First, Descriptive** — showing where pickups concentrate, average fares, distances, fleet mix, and busiest routes. **Second, Diagnostic** — explaining why driver shortages, slow traffic corridors, rush-hour spikes, and **2025 CBD congestion patterns** happen."*

---

### SLIDE 2 — Data Flow & Shared Controls
**Target Time:** `0:50 – 1:25` (35s)

#### On-Slide Text
**Title:** `How PySpark & Power BI Power All 3 Maps`  
**Subtitle:** `Pre-aggregated tables feed one shared Star Schema`

* **Step 1 — Input:** Combine **Jan – Dec 2025** trips with the **263-zone NYC map**.
* **Step 2 — PySpark Gold Tables:** Pre-aggregate zone demand, origin–destination corridors, time buckets, and **2025 CBD** metrics into compact Parquet tables.
* **Step 3 — Power BI Star Schema:** Link shared dimensions (*Zones*, *Months*, *Fleets*) to Fact tables (`1 → *`) so one filter set updates all **3 maps**.

**Visual:** Simple 3-step horizontal flow diagram + screenshot of **Power BI Model View**.

#### Speaker Script (35s)
> *"Before looking at each map, here is the data pipeline behind the dashboard.*  
> *First, we join **January to December 2025** trip data with the official **263-zone NYC map**.*  
> *Second, **PySpark** pre-aggregates zone activity, origin-to-destination routes, time-of-day buckets, and 2025 CBD metrics into compact Gold Parquet tables.*  
> *Third, **Power BI** connects shared dimensions — Zones, Months, and Fleets — in a clean **Star Schema**. Because Power BI reads pre-aggregated tables instead of raw trip files, every shared filter stays responsive across all three map views."*

---

### SLIDE 3 — Map 1: Demand Volume (`Map_Demand`)
**Target Time:** `1:25 – 2:30` (65s)

#### Slide Setup
Show a clean full screenshot of your dashboard with the **`Demand Volume`** tab active and **5 numbered callouts (`①`–`⑤`)**:
* **`①`** → **`Demand Volume`** tab + **263-zone blue map (`Map_Demand`)**
* **`②`** → **Selected Zone Title + 6 KPI Cards** *(Feature ③)*
* **`③`** → **Fleet Share Donut + Monthly Trend (`Jan–Dec 2025`)**
* **`④`** → **Top N Slider (`10`), Metric Switcher & `Top N in Selected Borough`** *(Feature ④)*
* **`⑤`** → **Shared Top Slicer Bar & `Reset` (`Month`, `Fleet`, `Day Type`, `Time Bucket`, `Borough`)**

#### On-Slide Text
**Title:** `Map 1 — Demand Volume & Top Hotspots`  
**Subtitle:** `Descriptive view of where riders book trips across 263 zones`

* **`①` Map 1 (`Demand Volume`):**
  * Darker blue = higher pickup demand (**LaGuardia**, **JFK**, and **Midtown** stand out clearly).
* **`②`–`④` Functions That Come With Map 1:**
  * **Zone KPI Strip (`②`, Feature ③):** Pickups, MoM %, Borough Share %, **$25.65 Avg Fare**, **7.63 km**, **19.83 min**.
  * **Fleet Mix & Trend (`③`):** **Uber/Lyft (~77.6%)** vs **Yellow Taxi (~14.2%)**, plus **Jan–Dec 2025** trend line.
  * **Dynamic Top-N (`④`, Feature ④):** Slider (`Top 5 / 10 / 25`) + Metric selector ranks **LaGuardia**, **JFK**, and **Midtown Center**.
* **`⑤` Shared Functions Used Together:**
  * Filter all visuals by **Month, Fleet, Day Type, Time Bucket, Borough**, or **Reset**; click any zone to cross-filter KPIs while keeping Top-N intact, or hover for the custom tooltip.

#### Speaker Script (65s)
> *"Slide 3 introduces **Map 1: Demand Volume**, which handles descriptive analysis.*  
> *At **`①`**, darker blue zones show higher pickup demand — led by **Queens airports** and **Midtown Manhattan**.*  
> *Several dedicated visuals work directly with this map. Clicking any zone updates panel **`②`**, our Feature 3 KPI strip: city-wide in 2025, an average ride costs **$25.65**, covers **7.63 kilometers**, and takes **19.8 minutes**. At **`③`**, the donut shows **Uber and Lyft hold 77.6%** while **Yellow Taxis hold 14.2%**, alongside the **Jan-to-Dec 2025** monthly trend. At **`④`**, our Feature 4 Top-N slider ranks the busiest zones — **LaGuardia**, **JFK**, and **Midtown Center**.*  
> *Finally at **`⑤`**, shared top slicers let you filter by **Month, Fleet, Day Type, Time Bucket, or Borough**, hover for a summary tooltip, or click **Reset**."*

---

### SLIDE 4 — Map 2: Supply-Demand Net Flow (`Map_NetFlow`)
**Target Time:** `2:30 – 3:30` (60s)

#### Slide Setup
Switch Power BI to the **`Supply-Demand Net Flow`** tab, capture a screenshot, and add **4 numbered callouts (`①`–`④`)**:
* **`①`** → **`Supply-Demand Net Flow`** tab + **Red / Gray / Blue diverging map**
* **`②`** → **Zone Net Flow / Repositioning Hint** *(shortage vs surplus readout)*
* **`③`** → **`Inter-Borough Mobility Matrix` + `Top 10 Outbound Corridors`**
* **`④`** → **Shared Map Tabs + `Demand Rhythm by Time Bucket` + Top Slicers**

#### On-Slide Text
**Title:** `Map 2 — Supply-Demand Net Flow & Origin–Destination`  
**Subtitle:** `Diagnostic view showing where drivers run short vs accumulate`

* **`①` Map 2 (`Supply-Demand Net Flow`):**
  * **Pickups − Dropoffs** per zone: **Red** = driver shortage (more pickups); **Blue** = excess empty cars (more dropoffs); **Gray** = balanced.
* **`②`–`③` Functions That Come With Map 2:**
  * **Supply–Demand Readout (`②`):** Flags high-deficit vs high-surplus zones inside the selected borough.
  * **Origin–Destination Flow (`③`):** **Inter-Borough Matrix** shows most trips stay inside the same borough, while **Manhattan → EWR** is strongly one-way; **Top 10 Corridors** lists top destinations from any selected zone.
* **`④` Shared Functions Used Together:**
  * **Bookmark map tabs preserve all active slicers** (*Month*, *Fleet*, *Borough*, *Day Type*, *Time Bucket*) when switching from Map 1.
  * Paired with **Demand Rhythm by Time Bucket** to see *when* shortages form (**Weekday Midday & Rush** vs steadier **Weekend evenings**).

#### Speaker Script (60s)
> *"Switching tabs brings us to **Map 2: Supply-Demand Net Flow**, which moves into diagnostic analysis.*  
> *At **`①`**, the map subtracts **pickups minus dropoffs**. **Red zones** have a driver shortage because more riders leave than arrive; **Blue zones** have excess empty cars waiting after dropoffs.*  
> *With this map, **`②`** highlights which zones need drivers inside the selected borough, while **`③`** combines the **Inter-Borough Matrix** and **Top 10 Outbound Corridors**. Notice that most trips stay inside the same borough, except **Manhattan to Newark Airport**, which is heavily one-way.*  
> *At **`④`**, our shared bookmark tabs keep every active slicer when you switch maps, and the **Demand Rhythm chart** connects these spatial gaps to **Weekday rush peaks** versus **Weekend evenings**."*

---

### SLIDE 5 — Map 3: Congestion & CBD (`Map_Congestion`) + Progress Wrap-Up
**Target Time:** `3:30 – 4:35` (65s)

#### Slide Setup
Switch Power BI to the **`Congestion & CBD`** tab, capture a screenshot, add **4 numbered callouts (`①`–`④`)**, and place a clean **2-line Progress Strip** at the bottom of the slide:
* **`①`** → **`Congestion & CBD`** tab + **Red / Yellow / Green speed map**
* **`②`** → **`Top 10 Outbound Corridors`** *(Green vs Red `Speed (km/h)` shading)*
* **`③`** → **CBD & Speed Metrics** *(Selected Zone Avg Duration / Speed / 2025 CBD focus)*
* **`④`** → **Shared Controls (`Day Type`, `Time Bucket`, `Fleet`, `Zone Click`, `Reset`)**

#### On-Slide Text
**Title:** `Map 3 — Traffic Congestion, 2025 CBD & Progress`  
**Subtitle:** `Diagnostic speed analysis and current module status`

* **`①` Map 3 (`Congestion & CBD`):**
  * Speed & **2025 CBD Congestion Fee** view: **Red** = slow traffic (`< 15 km/h`), **Yellow** = moderate, **Green** = smooth (`> 25 km/h`), centered on **Manhattan south of 60th Street**.
* **`②`–`③` Functions That Come With Map 3:**
  * **Corridor Speed Table (`②`):** **Airport highways run green (~35 km/h)** (**LaGuardia $48.98**, **JFK $65.96**), while **Midtown Center crawls red (14.68 km/h, $26.35)**.
  * **CBD & Congestion Metrics (`③`):** Tracks trips paying the **2025 CBD Congestion Fee** and highlights slow-speed zones.
* **`④` Shared Functions Used Together:**
  * Filter slow zones with **Day Type** (*Weekday* vs *Weekend*), **Time Bucket** (*Rush Hour* vs *Night*), **Fleet**, **Zone Click**, and **Reset**.
* **Progress & Next Steps:**
  * **Done:** Full-year **Jan – Dec 2025** PySpark geo tables, Star Schema, and all **3 maps**.
  * **Next (Before Dec 20):** Final visual polish, merge with team pages, **Final PDF Report**, and **Demo Video** → *Next: Demand Forecast & Modeling*.

#### Speaker Script (65s)
> *"Finally, Slide 5 covers **Map 3: Congestion and CBD** and wraps up our progress.*  
> *At **`①`**, the speed map uses traffic-light colors — **Red** for slow zones under 15 kilometers per hour and **Green** for smooth corridors over 25 — highlighting **Manhattan's 2025 Congestion Relief Zone** south of 60th Street.*  
> *Paired with this map, **`②`** compares corridor speeds side by side: routes from **LaGuardia and JFK Airports** run smoothly in green around **35 kilometers per hour**, while **Midtown Center** drops to **14.7 kilometers per hour** in red. Panel **`③`** also tracks trips affected by the **2025 CBD Congestion Fee**.*  
> *At **`④`**, users reuse the shared **Day Type**, **Time Bucket**, **Fleet**, and **Zone Click** controls to compare rush hours against nights, or click **Reset**.*  
> *To summarize progress: our **January to December 2025** pipeline and all three Geographic maps are **complete**. Before December 20, we only need final visual polish, team page integration, and our final report and demo video. Next, my teammate will present Demand Forecasting."*

---

## 3. Short Visual Design Checklist (10-Minute Polish)

- [ ] **3 matching high-res screenshots:** Capture one clean full-screen (`F11`) image for each map tab (`Demand Volume` → Slide 3, `Supply-Demand Net Flow` → Slide 4, `Congestion & CBD` → Slide 5).
- [ ] **Consistent callout circles:** Add bold **`①`–`⑤`** (Slide 3) and **`①`–`④`** (Slides 4 & 5) using matching navy/orange circles so the audience immediately sees where each feature sits.
- [ ] **Move scripts to Presenter Notes:** Keep slide bullets short (~35–45 words per slide) and paste Speaker Scripts into **PowerPoint / Google Slides Presenter Notes**.
- [ ] **Course & group metadata:** Add **Group #**, **Course Code (`CO4033`)**, and **Student IDs** on Slide 1 / Cover Slide and in the PDF filename.
- [ ] **16:9 widescreen:** Match Power BI's `16:9` aspect ratio so screenshots fit cleanly without distortion.

---

## 4. Backup Q&A — 5 Short Answers (~15 Seconds Each)

1. **"What are the 2 levels of analytics in Geographic Analysis?"**  
   > *"**Descriptive** covers where rides start and end, top zones, fares, distances, and fleet mix. **Diagnostic** explains why patterns occur using **Net Flow** driver gaps, corridor speeds, time-of-day peaks, and the **2025 CBD zone**."*

2. **"How do the 3 map tabs share the same slicers?"**  
   > *"All three maps bind to the same **Star Schema** dimensions — Zones, Months, and Fleets. Each map tab uses a Power BI **Bookmark** with data state disabled, so switching maps keeps your active filters intact."*

3. **"Why aggregate in PySpark instead of loading raw trips into Power BI?"**  
   > *"Aggregating by zone, month, fleet, day type, and time bucket in **PySpark** gives Power BI compact Gold tables. That avoids importing massive raw trip logs and keeps shared cross-filtering responsive."*

4. **"How is Supply–Demand Net Flow calculated?"**  
   > *"We subtract **pickups minus dropoffs** for each zone. Positive values in **Red** signal more riders waiting than arriving cars; negative values in **Blue** show excess dropoffs where empty vehicles build up."*

5. **"How do you measure the 2025 CBD Congestion Fee?"**  
   > *"PySpark summarizes the official TLC **CBD Congestion Surcharge** column alongside zone speed metrics, letting users inspect **Manhattan south of 60th Street** inside the **Congestion & CBD** map tab."*
