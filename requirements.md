# World History Timeline Viewer — Requirements

**Status:** Draft v0.2 (2026-12-17)
**Repository:** `git@github.com:aag250/histoview.git`
**Purpose of this document:** Capture what the system must do and the decisions made so far, so the plan can be refined before implementation. Items marked **[OPEN]** need a decision.

**Changes in v0.2:** Added historical geography. Polity territory is stored as time-bounded polygons (one shape per polity per period) in PostGIS. Region control rows for the timeline lanes can be derived from those polygons by spatial overlay. Map view moved from non-goal to Phase 3.

---

## 1. Vision

A browser-based viewer for world history: several horizontal timelines (lanes) stacked on one shared time axis, so the user can see side by side what was happening in different parts of the world at the same moment, e.g. Western Europe next to South America in 1530.

The data lives in a store that does not depend on any one display. The timeline viewer is the first consumer of that data, not the only one. A map view of borders over time is the second.

## 2. Goals and non-goals

### Goals
- G1. Compare any set of regions side by side on a shared time axis.
- G2. Drill into a region hierarchy (Europe → Poland), with lanes that collapse and expand.
- G3. Filter by category (political, war, cultural, religious, science, economic, …).
- G4. Model how polities form, merge, split, get annexed and dissolve, including partial and contested control of territory.
- G5. Keep the data store independent of the display method.
- G6. Work well on large, high-resolution landscape monitors (4K/5K, ultrawide).
- G7. Record dates honestly: uncertainty, fuzzy dates, BCE.
- G8. Every fact can be traced to a source.
- G9. Represent the territory of polities over time as geometry, honest about uncertainty, from several sources that may disagree.

### Non-goals (for now)
- NG1. Mobile and portrait layouts. They shouldn't be impossible, but they aren't designed for.
- NG2. Public multi-user editing or wiki-style contributions.
- NG3. A single "true" border history. Geometry is stored per source; the system does not merge conflicting sources into one canonical map (see FR-G6).
- NG4. Settling historiographical debates. The system records claims and their sources; it does not decide between them.
- NG5. Prehistory and deep time. Coverage starts with written history (c. 3400 BCE).

## 3. Users

- **Primary:** the author, as curator and viewer.
- **Secondary (possible, later):** the public, read-only. The project starts as a personal tool but may be published. To keep that option open without extra work up front:
  - sources and licenses are recorded on every row from day one (FR-D11, FR-D12, NFR9), even though they aren't strictly needed for personal use
  - nothing in the architecture assumes a single user (static tiles + CDN already suit public hosting)
  - stricter sourcing rules and how contested history is presented are decided when publishing becomes a real plan

---

## 4. Functional requirements — Viewer

### Lanes and layout
- **FR-V1.** The screen shows N horizontal lanes that share one time axis.
- **FR-V2.** Each lane is defined by a query: a region (or set of regions), plus category filters, plus an optional importance threshold.
- **FR-V3.** The user can add, remove and reorder lanes, and save/load lane configurations ("views").
- **FR-V4.** Hierarchical lanes: a parent region (Europe) shows as one summary lane (high-importance items only) and expands into child lanes (France, Poland, …).
- **FR-V5.** Within a lane, overlapping spans are packed into sub-rows so they don't overlap visually.
- **FR-V6.** Polity control appears as colored bands within region lanes. Band style reflects the control relation (direct, vassal, occupied, contested, …).

### Time navigation
- **FR-V7.** Smooth pan and zoom, from millennia down to days.
- **FR-V8.** Linear time scale. With coverage limited to written history (NG5), a logarithmic scale is not required; it may be revisited if the distant past feels too compressed.
- **FR-V9.** Level of detail: the number of items shown scales with zoom, driven by each record's importance score.
- **FR-V10.** Uncertain or fuzzy dates are drawn visibly differently (faded or gradient edges, "c." markers).

### Cross-lane features
- **FR-V11.** A shared vertical cursor follows the pointer across all lanes.
- **FR-V12.** A detail panel (side panel, not popups) lists everything active at the cursor date, across all visible lanes.
- **FR-V13.** Selecting a record shows its full detail: dates with precision, regions, tags, related records, sources.
- **FR-V14.** Records touching several regions (wars, treaties) can draw connectors between the lanes involved.
- **FR-V15.** Polity transitions appear as markers in the relevant lanes.

### Filtering and search
- **FR-V16.** Category toggles, applied globally or per lane **[OPEN: global, per-lane, or both]**.
- **FR-V17.** Text search over records and polities that jumps to the result.
- **FR-V18.** Shareable URL state: lanes, time window, filters.

### Later
- **FR-V19.** Lineage view: polities as strands that merge, fork and end over time, generated from the transition graph.

### Map view (Phase 3)
- **FR-M1.** A map panel shows polity polygons valid at a selected date. It can sit beside the timeline or replace part of it on wide monitors.
- **FR-M2.** The map and timeline are linked both ways:
  - the timeline cursor (or a pinned date) sets the map date
  - clicking a polity or region on the map adds it as a lane, or highlights its existing lane
- **FR-M3.** Polygons are styled by control relation (direct, vassal, occupied, contested, claimed …), matching the timeline band styles (FR-V6).
- **FR-M4.** Low-confidence or frontier geometry is drawn visibly differently (soft or hatched edges, reduced opacity), not as crisp borders.
- **FR-M5. Showing disagreeing sources together.** When several sources have geometry for the same polity and date, all of them are shown at once:
  - **Agreement area** (territory every source includes) is filled solid.
  - **Disputed area** (territory only some sources include) is filled with hatching or reduced opacity, so the "maybe" zone is visible at a glance.
  - Each source's own outline can be drawn as a thin line in its own dash style, with a legend naming the sources.
  - Hovering or clicking a disputed area lists which sources include it.
  - The user can switch off individual sources, or switch to "outlines only" to compare them directly.
  - Agreement and disputed areas are precomputed by the pipeline (FR-P13), not in the browser.
- **FR-M6.** Scrubbing through time animates the border changes smoothly enough to follow (target: 30+ fps when scrubbing at the country level).
- **FR-M7.** Points of interest (capitals, battle sites) from records with coordinates can be overlaid **[OPEN: v1 of map view or later]**.

---

## 4a. Functional requirements — Editing UI (admin)

Long-term data entry happens through a browser-based editing UI. YAML/CSV import (FR-P1) remains for bulk loads and early phases.

- **FR-E1. Access:** admin-only, behind authentication. Public editing stays out of scope (NG2). One admin account is enough at first; the design shouldn't prevent a few more later.
- **FR-E2. Entities:** create, edit and delete records, polities (and their names/attributes over time), transitions with participants, control rows, continuity links, sources and regions.
- **FR-E3. Fuzzy-date input:** date fields accept human formats ("c. 1450", "early 14th century", "1569-07-01", "450 BCE") and show the resulting earliest/latest bounds and precision before saving.
- **FR-E4. Validation on save:** the same rules as the pipeline validation suite (FR-P5) run before a change is committed. Hard errors block the save; warnings (e.g. overlapping `direct` control) are shown but can be accepted.
- **FR-E5. Importance and categories:** set or clear `importance_override` (FR-D14) and assign categories with a primary one (FR-D19).
- **FR-E6. Pickers and search:** linking to polities, regions, sources and related records uses search-as-you-type, not raw IDs.
- **FR-E7. Edit from the viewer:** when logged in, selecting an item in the timeline (or map) offers an "Edit" action that opens it in the editor.
- **FR-E8. Review queue:** staged imports (FR-P2, FR-P8) and items flagged by validation appear in a queue to accept, edit or reject.
- **FR-E9. History:** every change is logged with who, when, and before/after values, with the ability to revert a change. This favors an audit table for FR-D13.
- **FR-E10. Publishing changes:** saving updates the database immediately; affected tiles are rebuilt (FR-P7) and appear in the viewer shortly after, not necessarily instantly.
- **FR-E11. Geometry (interim):** the first version of the editor does not edit polygons. Until the built-in geometry editor exists (FR-E12), shapes come from imports, with QGIS as a stopgap for fixes.
- **FR-E12. Built-in geometry editor (Phase 3, with the map view):**
  - edit polity shapes on the map: move, add and delete vertices; split and merge polygons
  - "copy forward": start a new shape for the next period from the previous one, then adjust only what changed
  - snap to neighboring polities' borders and region reference polygons, to avoid gaps and overlaps (FR-G4)
  - set valid range, relation, confidence, border type and source on save
  - geometry validation on save, and changes recorded in the audit log (FR-E9) like any other edit
  - likely built on MapLibre with an existing drawing library (e.g. Terra Draw) rather than from scratch

---

## 5. Functional requirements — Data model

### Dates
- **FR-D1.** All dates are stored as integer day numbers on a proleptic calendar, so BCE works and there is no year 0.
- **FR-D2.** Every date carries a precision (day, month, year, decade, century, circa) and earliest/latest bounds.
- **FR-D3.** Original-calendar notation (Julian, regnal years, etc.) can be kept as display metadata. **Deferred to Phase 3.** v1 stores proleptic day numbers only (FR-D1).

### Core entities
- **FR-D4. Region:** a geographic unit in a hierarchy (parent/child). Regions are mostly stable geography, not polities. Leaf regions carry a fixed reference polygon (FR-G3) so they can be overlaid with polity geometry. **Decided:** the hierarchy is fixed (no date ranges on parent/child links) to keep things simple. Changing political affiliation is handled by control rows and polity shapes, not by the region tree.
- **FR-D5. Record (event or span):** id, title, description, date or date range, one or more regions, category tags, importance score, sources, optional point location (lat/lon). Events are points; spans have a start and end.
- **FR-D6. Polity:** id, lifespan, plus attributes that change over time (names, capitals, type of government), each with its own date range. Names and all text are English only (see FR-D21).
- **FR-D7. Control:** links a polity to a region for a date range, with:
  - `relation`: direct, vassal, protectorate, personal_union, occupied, contested, claimed, nominal
  - `overlord_id` (for vassal/protectorate)
  - optional `share` (partial coverage of the region)
  - `origin`: `manual` or `derived` (computed from polity geometry by overlay, FR-P10). Manual rows take precedence over derived rows for the same polity, region and period.
  - Overlapping control rows are **allowed**. Suspicious overlaps are flagged by validation, not blocked by constraints.
  - Control rows drive the timeline lanes. Polygons (§5a) drive the map.
- **FR-D8. Transition:** a dated event with a type (union, annexation, split, secession, partition, cession, succession/rename, conquest, restoration) and a list of participants. Each participant has:
  - `side`: in or out
  - `role`: ends, continues, new, gains, cedes
  - the regions transferred, if any
  - Transitions can be linked to the polity shapes they end and begin (FR-G5).
- **FR-D9. Continuity:** an optional link between polities (successor, restoration, claimed successor), with a source. This is kept separate from transitions so that judgments about identity ("is it the same country?") are explicit and sourced.
- **FR-D10. Relations between records:** part-of (battle → war), caused-by, related-to.
- **FR-D11. Source:** a citation for any fact. Every record, control row, transition, continuity link and polity shape references at least one source **[OPEN: required or encouraged?]**.

### Provenance
- **FR-D12.** Each row tracks where it came from (manual, Wikidata, Cliopatria, OpenHistoricalMap, …), its external IDs, and when it was created and last modified.
- **FR-D13.** Edit history is kept, either as an audit table or as regular text dumps of the database in git **[OPEN: which]**.

### Importance
- **FR-D14.** Records, polities and transitions each carry two importance values:
  - `importance_computed`: filled automatically by the pipeline (FR-P12)
  - `importance_override`: optional, set by an admin
  - The effective importance used for level of detail (FR-V9, T2, T8) is the override if set, otherwise the computed value.
- **FR-D15.** Importance is normalized to a fixed scale (e.g. 0–100) so computed and manual values can be compared and mixed.
- **FR-D16.** Overrides survive recomputation: rerunning the pipeline never overwrites `importance_override`.

### Categories
- **FR-D17.** Categories come from a fixed list maintained in the schema (initially: political, war, cultural, religious, science/technology, economic, exploration, disaster). Adding a category is a deliberate schema/config change, not a free-form tag.
- **FR-D18.** A record can belong to several categories (many-to-many), e.g. the Reformation is both religious and political.
- **FR-D19.** Each record has one primary category, used for its color in the viewer. The others are secondary and affect filtering only.
- **FR-D20.** Filtering (FR-V16): a record is shown if **any** of its categories is enabled.

### Language
- **FR-D21.** All names, titles, descriptions and UI text are English only. Name tables keep a language code column (always `en` for now), so other languages could be added later without a schema change.

---

## 5a. Functional requirements — Historical geography

**Decision:** territory geometry is stored as **time-bounded polygons per polity** ("one shape per polity per period"). Each row holds a polity's full extent for one interval between changes. This matches how the main sources (Cliopatria, OpenHistoricalMap) publish data, so imports need little transformation.

- **FR-G1. Polity shape:** a table `polity_shape` with:
  - `polity_id`
  - `valid` (date range, using the same fuzzy-date conventions as FR-D1/D2)
  - `geometry` (PostGIS MultiPolygon, stored in WGS 84 / EPSG:4326)
  - `relation` (same enum as FR-D7, so occupied or claimed territory can be drawn separately from core territory)
  - `confidence`: high / medium / low / schematic
  - `border_type`: line (well-defined border) or frontier (zone of uncertain extent)
  - `source_id`, plus the external ID in that source
  - optional `overlord_id` for vassal or protectorate shapes
- **FR-G2. Multiple sources side by side:** shapes from different sources for the same polity and period are stored as separate rows. They are never merged or overwritten on import. No source is "preferred"; all are displayed together (FR-M5).
- **FR-G3. Region reference polygons:** leaf regions have a fixed polygon, used only for overlay with polity shapes (FR-P10) and for "click on map → add lane" (FR-M2). **Decided:** leaf regions are modern first-level administrative units (states, provinces, voivodeships).
  - Hierarchy: world region (e.g. Western Europe) → modern country → admin-1 unit. This matches the fixed hierarchy in FR-D4.
  - Candidate source: Natural Earth admin-1 (public domain), so there are no licensing problems if the project goes public. geoBoundaries is an alternative if more detail is needed (check attribution terms).
  - Lanes are named after modern geography: a "Poland" lane means the territory of modern Poland, whoever controlled it.
  - Known limitation: where a historical border cut through a modern province, the overlay gives a partial `share` rather than a clean split. That's acceptable; finer units can be added later for specific areas if needed.
- **FR-G4. Shared-border consistency:** because neighboring polities each store their own copy of a border, validation must detect:
  - overlaps between `direct` shapes of different polities at the same date beyond a tolerance
  - gaps (slivers) between neighbors that should share a border
  - shapes with invalid geometry (self-intersections, etc.)

  Small slivers below a tolerance are snapped or ignored; larger ones are flagged for review.
- **FR-G5. Link to transitions:** a transition can reference the shapes that end and begin at it (e.g. the 1772 partition ends one Commonwealth shape and begins a smaller one, plus enlarged Russian, Prussian and Austrian shapes). This lets the map show *why* a border changed.
- **FR-G6. No canonical merge:** the system does not try to reconcile disagreeing sources into one map. Disagreement is visible data (see NG3, FR-M5).
- **FR-G7. Geometry is optional:** a polity can exist with transitions and control rows but no shapes. The timeline must work fully without geometry.
- **FR-G8. Coastlines and physical base map:** a modern physical base layer (coastlines, rivers, terrain) is used for all dates. Historical coastline and river changes are out of scope.

### Candidate geometry sources

| Source | Coverage | Strengths | Caveats |
|---|---|---|---|
| Cliopatria (Seshat) | Global, 3400 BCE–2024 CE, ~1,800 polities | Best global backbone; single GeoJSON; linked to Seshat polity pages | One interpretation of territory; varying timesteps and resolution; check license before redistribution |
| OpenHistoricalMap | Uneven; strong in 19th-c. Europe, US | start/end dates, EDTF uncertainty, `start_date:cause`, Wikidata IDs | Licensing is per object; coverage gaps; volunteer quality varies |
| CShapes 2.0 | Modern states, late 1800s onward | Clean, scholarly | Narrow time range |
| Newberry Atlas of Historical County Boundaries | US states/counties | Precise, CC0 | US only |
| China Historical GIS | China | Detailed admin history | Regional only; check terms |
| aourednik/historical-basemaps | Global snapshots at fixed years | Easy to use | Snapshots only; GPL-3.0, so reference only, do not redistribute |

---

## 6. Functional requirements — Data pipeline (Python)

- **FR-P1.** Import hand-curated batches from YAML/CSV, validating them before writing to the database.
- **FR-P2.** Import from Wikidata via SPARQL (P1365/P1366 replaces/replaced by, P155/P156 follows/followed by, start/end dates, locations), into a staging area for review before merging.
- **FR-P3.** Import polity data from Cliopatria/Seshat; optionally CShapes and Correlates of War for the modern state system.
- **FR-P4.** Deduplicate and match records against existing records.
- **FR-P5.** Validation suite, including:
  - referential integrity
  - spans with start ≤ end
  - transitions consistent with polity lifespans
  - overlapping `direct` control rows flagged
  - polities with no control rows
  - geometry checks from FR-G4
  - polity shapes whose valid range falls outside the polity's lifespan
- **FR-P6.** Tile export: build static timeline tiles keyed by region × time bucket × level of detail (see §8).
- **FR-P7.** Incremental rebuild: only tiles affected by a change are regenerated.
- **FR-P8. Geometry import:** load polygons from Cliopatria and OpenHistoricalMap (and others in §5a) into staging, with:
  - polity matching (by Wikidata ID where available, otherwise by name and dates, with manual review)
  - date conversion into FR-D1/D2 form, keeping EDTF uncertainty from OHM
  - geometry repair (make valid) and reprojection to EPSG:4326
  - license recorded per shape; shapes with incompatible licenses are not exported to public tiles
- **FR-P9. Simplification:** store full-resolution geometry; generate simplified versions per zoom level at export, preserving shared borders where possible (topology-aware simplification).
- **FR-P10. Overlay → derived control:** for each polity shape, intersect with region reference polygons (FR-G3). Where coverage of a region exceeds a threshold **[OPEN: e.g. 10%]**, create or update a `derived` control row with `share` = covered fraction, the shape's relation, and the shape's source. Re-run when shapes or regions change.
  - When several sources produce derived rows for the same polity, region and period, the timeline shows **one** band, not duplicates. If the sources disagree on coverage, the band is drawn with the same "disputed" styling as the map (FR-M5), and the detail panel lists each source's share.
- **FR-P13. Source comparison:** for each polity and time interval covered by more than one source, compute the agreement area (intersection of all sources) and the disputed area (union minus intersection), tagged with which sources include each part. Intervals are split wherever any source's shape changes. These derived geometries go into the map tiles alongside the raw shapes.
- **FR-P12. Importance computation:** derive `importance_computed` from popularity signals for items with a Wikidata/Wikipedia link:
  - Wikipedia page views (averaged over a long window to smooth out news spikes)
  - number of Wikipedia language editions (sitelinks)
  - incoming link counts
  - Signals are combined and normalized per era and per region **[OPEN: weighting]**, so recent and Western topics don't drown out everything else.
  - Items with no linked article get a default value, flagged for manual review.
  - Recomputed periodically; only `importance_computed` changes.
- **FR-P11. Map tile export:** build vector map tiles (PMTiles) containing polity shapes with `start`/`end` attributes as decimal years, so the browser can filter by date client-side.

---

## 7. Architecture

```
 YAML/CSV ──────┐
 Wikidata ──────┤
 Cliopatria ────┼─► Python import + validation ─► PostgreSQL + PostGIS (master copy)
 OpenHistMap ───┘                │                      │
                                 │                      ├─► Timeline tile builder ─► static JSON tiles ─┐
                       overlay (FR-P10)                 ├─► Map tile builder ─────► PMTiles file ───────┼─► CDN ─► Browser app (TS)
                       derived control rows             └─► FastAPI (search, detail, editing) ──────────┘
```

| Layer | Choice | Notes |
|---|---|---|
| Master data store | PostgreSQL + PostGIS | Range types + GiST indexes, recursive queries for lineage, spatial overlay and validation |
| Data pipeline | Python | Pydantic models, SPARQL client, pandas/polars, GeoPandas/Shapely for geometry |
| API | Python / FastAPI | Search, detail lookups, editing. Not on the pan/zoom path |
| Timeline tiles | Static JSON (or binary) | Region × time bucket × detail level; served from CDN |
| Map tiles | PMTiles (vector), built with tippecanoe or similar | Single static file on the CDN; no tile server needed |
| Frontend | TypeScript | Svelte (SvelteKit, static adapter) for UI chrome and the editing UI; Canvas/WebGL (PixiJS) for the timeline; D3 for scales/axes; MapLibre GL JS for the map |
| Shared types | Pydantic → JSON Schema/OpenAPI → generated TS types | Single source of truth for data shapes |

### Principles
- **A1.** The browser never queries the database while the user pans, zooms or scrubs time. Timeline and map are served entirely from static tiles.
- **A2.** The tile formats are versioned contracts between backend and frontend.
- **A3.** v1 can ship with static hosting only (tiles + frontend, no live API). The API is added when search or editing needs it.
- **A4.** Polygons are the master copy for geography; region control rows derived from them are computed data and can always be rebuilt.

---

## 8. Tile formats (initial thinking)

### Timeline tiles
- **T1.** Keyed by `region_id / time_bucket / detail_level`. Bucket size depends on detail level (e.g. 1000 years at the coarsest, 10 years at the finest) **[OPEN: exact scheme]**.
- **T2.** Each tile contains the records, control bands and transitions that overlap its bucket at or above its importance threshold.
- **T3.** Records that cross bucket boundaries appear in every tile they touch, deduplicated by id on the client.
- **T4.** A separate small index file lists the regions, categories and polity names, for the UI and client-side search.
- **T5.** Target tile size is under ~100 KB compressed **[to validate]**.

### Map tiles
- **T6.** Vector tiles in a single PMTiles archive. Each feature carries `polity_id`, `start`, `end` (decimal years), `relation`, `confidence`, `border_type`, `source_id`.
- **T7.** The client filters features by the selected date (`start ≤ date < end`); no per-date tile sets.
- **T8.** Geometry simplified per zoom level (FR-P9). Low zoom shows only high-importance polities.
- **T9.** Separate PMTiles per source, or one archive with a source attribute **[OPEN]**. Separate archives make license-based exclusion easier.

---

## 9. Non-functional requirements

- **NFR1. Performance:** 60 fps pan/zoom on a 4K/5K display with ~20 lanes and ~10k visible items (WebGL path).
- **NFR2. Initial load:** first meaningful render in under 2 s on broadband.
- **NFR3. Scale:** designed for up to ~2M records, ~50k polities, ~500k control rows and ~200k polity shapes without architectural change.
- **NFR4. Browsers:** current Chrome, Firefox, Safari, Edge on desktop.
- **NFR5. Display:** optimized for ≥ 2560 px wide landscape; must still work at 1920 px.
- **NFR6. Accessibility:** keyboard navigation for pan/zoom/selection; category colors meet contrast guidelines and don't rely on color alone.
- **NFR7. Cost:** hobby-scale hosting (static CDN + small managed Postgres with PostGIS) at well under $25/month.
- **NFR8. Map performance:** map date scrubbing stays at 30+ fps at country-level zoom (FR-M6).
- **NFR9. Licensing:** every exported feature's license is known; public builds include only redistributable data, with attribution generated automatically.

---

## 10. Phased plan

### Phase 0 — Prototype (prove the concept)
- Hand-curate 150–300 records for 3–4 regions over 1300–1700 (e.g. Western Europe, Poland, Andes, China).
- Include a polity transition case: Poland–Lithuania union, partitions, and the Inca → Spanish transition.
- YAML → Python → JSON (no database yet); D3/SVG viewer with lanes, cursor, zoom, category toggles.
- **Geometry spike:** load Cliopatria shapes for the same polities and dates into GeoPandas, overlay with a handful of region polygons, and check whether derived control rows match the hand-curated ones.
- **Exit criteria:** the data model handles the test cases without awkward workarounds; the side-by-side view is actually useful; the overlay approach produces sensible control rows.

### Phase 1 — Real foundation
- Postgres + PostGIS schema (including `polity_shape` and region polygons), Python import and validation, timeline tile builder.
- TypeScript frontend on Canvas/WebGL, hierarchical lanes, detail panel, URL state.
- Polity control bands and transition markers.

### Phase 2 — Scale the data
- Wikidata, Cliopatria (records and shapes) and OpenHistoricalMap imports with a staging/review workflow.
- Overlay pipeline producing derived control rows (FR-P10); geometry validation (FR-G4).
- Deduplication, importance scoring, full validation suite.
- Editing UI (§4a): FastAPI endpoints with auth, entity forms, fuzzy-date input, validation on save, review queue for staged imports, audit log.

### Phase 3 — Extend
- Map view (FR-M1–M7): PMTiles export, MapLibre panel, linked cursor.
- Built-in geometry editor (FR-E12).
- Search API, lineage view, optional public deployment.
- Original-calendar display metadata (FR-D3).

---

## 11. Open questions

1. ~~Personal or public~~ **Decided:** starts as a personal tool; may become public later. See §3.
2. ~~Time range~~ **Decided:** written history only (c. 3400 BCE onward). See NG5 and FR-V8.
3. ~~Region hierarchy~~ **Decided:** fixed, for simplicity. See FR-D4.
4. ~~Importance scoring~~ **Decided:** computed from page views and similar signals to start, with admin overrides. See FR-D14–D16 and FR-P12. Still open: how the signals are weighted and normalized.
5. ~~Categories~~ **Decided:** fixed list; records can have several categories, one of them primary. See FR-D17–D20.
6. Where do polity bands live: in region lanes only, or also as their own lanes?
7. ~~Languages~~ **Decided:** English only. See FR-D21.
8. ~~Data entry~~ **Decided:** an admin editing UI long-term; YAML/CSV import stays for bulk loads. See §4a.
9. ~~UI framework~~ **Decided:** Svelte (SvelteKit). The heavy rendering is in Canvas/WebGL and MapLibre, so the framework only handles panels, forms and controls; Svelte is lighter and simpler for a solo project, builds to static files, and has adequate MapLibre bindings. React remains a fine fallback if a needed library turns out to be React-only.
10. Licensing of the curated dataset and of the imported sources. Wikidata is CC0; check Cliopatria and CShapes terms; OpenHistoricalMap licensing is per object; historical-basemaps is GPL-3.0 (reference only).
11. ~~Region base units~~ **Decided:** modern admin-1 units. See FR-G3.
12. Overlay threshold for creating derived control rows (FR-P10).
13. ~~Preferred geometry source~~ **Decided:** no preferred source; all are shown together, with agreement and disputed areas styled differently. See FR-M5, FR-P13.
14. ~~Geometry editing~~ **Decided:** built-in editor in Phase 3 (FR-E12); QGIS only as a stopgap before then.
