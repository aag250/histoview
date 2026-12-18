# Phase 0 POC: findings

**Date:** 2026-12-17 · **Covers:** requirements v0.2, §10 Phase 0

This document checks the Phase 0 exit criteria and lists what the POC taught
us, including proposed changes for requirements v0.3.

## What was built

| Area | Built | Requirements |
|---|---|---|
| Data | 236 hand-curated records, 44 polities, 97 control rows, 41 transitions, 16 continuity links. Covers 1300–1800 for Western Europe (France, Spain, Portugal, UK), Poland, Lithuania, Belarus, the Andes (Peru, Bolivia, Ecuador, Chile) and China. Every row cites a source, mostly Wikipedia. | FR-D1–D21 |
| Pipeline | Python: fuzzy-date parser (JDN + precision + bounds), Pydantic models, validation suite, Wikipedia/Wikidata enrichment (QIDs, lead text, sitelink counts), export of one `dataset.json` plus its JSON Schema. | FR-P1, P5, P6 (stand-in), P12 (first cut) |
| Shared types | Pydantic → JSON Schema → TypeScript (`json-schema-to-typescript`). | §7 "Shared types" |
| Viewer | SvelteKit (static adapter) + TypeScript + D3 scales, rendered as SVG. Hierarchical lanes, control bands styled by relation, transition markers, fuzzy edges, level of detail by importance, cursor and detail panel, cross-lane connectors, global category filters, search with jump, URL state, saved views, keyboard pan and zoom, dark mode. | FR-V1–V18 (V16 global only) |
| Geometry spike | Cliopatria × Natural Earth overlay in an equal-area projection. Produces derived control rows (`data/derived/cliopatria.yaml`), shown in the viewer behind a toggle, and a year-by-year comparison report (`spike/REPORT.md`). | FR-P10, FR-G2, FR-D7 `origin` |

The requirements name 1300–1700. The POC uses **1300–1800** so that the
partitions of Poland (1772–95), which §10 names as a test case, fall inside
the range.

## Exit criterion 1: does the data model handle the test cases without awkward workarounds?

**Mostly yes.** Unions, partitions, conquest, cession, secession, rename, the
Inca → Spanish transition, vassalage, protectorates, occupation, contested and
claimed territory all fit FR-D7/D8/D9 directly. The awkward cases:

1. **Composite states need a membership relation.** This is the main gap. The
   Commonwealth (1569–1795) is a federation of the Crown of Poland and the
   Grand Duchy of Lithuania, and both keep governing their own territory. The
   same goes for the Spanish Monarchy (Castile + Aragon, 1479–1716) and the
   Habsburg lands. Modelling the composite with its own `direct` control rows
   double-counts territory and trips the overlap validation. The POC added
   `member_of: [{parent, start, end}]` to polities. Control rows stay with the
   members, and the viewer shows "Part of: Polish–Lithuanian Commonwealth" in
   the detail panel. Cliopatria needs the same concept (its `Components` /
   `MemberOf` columns).
   **Proposal:** add this to FR-D6 as a time-bounded polity membership.

2. **A polity's lifespan can have gaps.** The English monarchy was abolished
   in 1649 and restored in 1660. One lifespan interval can't express that. The
   POC keeps England's lifespan continuous, ends its control rows in 1649,
   gives the Commonwealth of England 1649–60, and adds a `restoration`
   transition plus a continuity link.
   **Proposal:** store polity lifespans as a `datemultirange` (Postgres
   supports this natively), or accept that restorations are separate polities
   joined by continuity links. Either way, decide before Phase 1 builds the
   schema.

3. **"share" semantics are ambiguous when relations overlap.** France
   1420–35: the French crown is `direct` at 65% while England is `occupied` at
   25%. The overlay showed that this double-counts, since England's occupation
   ate into the French share.
   **Proposal:** define `share` as the fraction actually held under that
   relation, and add a validation rule: the sum over *all* relations except
   `claimed` and `nominal` must be ≤ 1.

4. **Two polities inside one modern region.** The England–Scotland personal
   union (1603) can't be a `personal_union` control row, because both
   kingdoms sit inside one region (UK). It shows only as a transition marker.
   This is acceptable, and it's the cost of modern-geography lanes (FR-G3).
   Admin-1 leaf regions (England, Scotland) would fix it.

5. **Changes of relation with no change of territory.** The Treaty of Wehlau
   (1657) ended Polish suzerainty over Ducal Prussia. No territory moved; only
   the relation changed (vassal → direct). The POC records it as `secession`
   with both parties `continues`, which is readable but loose.
   **Proposal:** allow a transition participant to reference the control rows
   it ends and starts, as FR-G5 already does for shapes.

6. **Calendars matter even in v1.** Day-precision dates before 1582 are given
   in the Julian calendar in nearly every source, and England used it until
   1752. The POC rule: dates before 1582-10-15 are read as Julian; a trailing
   `OS` forces Julian later (`1649-01-30 OS`). Display uses the same rule, so
   values round-trip. This is a small part of FR-D3, not the whole of it.
   **Proposal:** move "Julian/Gregorian convention plus an OS flag" into v1
   and keep the rest of FR-D3 (regnal years, other calendars) in Phase 3.

7. **"Circa" is too blunt.** `c. 1450` becomes ±10 years for every record.
   That's wrong for both "c. 1438" (Pachacuti, a few years either way) and
   "c. 900" (Chimor). The parser also accepts `1438/1471` for explicit bounds,
   but an explicit ± would be better: `c. 1438 ±5`.

8. **Transitions outside the lanes.** Muscovy → Tsardom (1547) and → Empire
   (1721) touch no POC region, so they're drawn nowhere. That's fine, but the
   lineage view (FR-V19) will need them.

What worked well: colonial entities as polities with `member_of` the crown
(viceroyalties, the Captaincy General of Chile); the `claimed` relation for the
English claim to France (1340–1801); `nominal` for the disputed Ming authority
over Tibet (NG4: recorded with its source, not resolved); continuity kept
separate from transitions (FR-D9), e.g. Southern Ming as a *claimed* successor.

## Exit criterion 2: is the side-by-side view actually useful?

**Yes.** Some things only become visible with lanes side by side:
- *Western Europe vs the Andes, 1450–1650* (a preset): the Catholic Monarchs,
  Columbus and the Inca expansion line up. The Spanish band appears in the
  Peru lane in 1532–33, the same years as the Italian Wars and the English
  Reformation.
- *Poland–Lithuania*: the personal-union stretches (1386–92, 1447–92,
  1501–69) show as dash-outlined Polish bands in the Lithuanian lane. They make
  the Union of Lublin legible as the end of a long process, not a single event.
- *Ming → Qing next to the Commonwealth, 1600–1700*: the Deluge and the fall
  of the Ming happen within a decade of each other.

UI lessons:
- Level of detail needs tuning, not just a formula. The threshold is
  `30·log10(years/8) − detail` (≈54 for a 500-year window), and summary lanes
  add 22. A "Detail" slider covers personal taste. Phase 1 should tune it on
  item density per lane (items per 100 px) rather than time span alone.
- An expanded parent lane now shows only its *own* records. Showing
  high-importance child records too duplicated what the child lanes show.
- Polity colors are assigned by graph colouring: polities that share a region
  within ±50 years get different colors. Hash-based colors collided at once
  (Teutonic Order and Prussia).
- Band labels need contrast-aware text color. This is done (WCAG luminance).

## Exit criterion 3: does the overlay approach produce sensible control rows?

**Yes, and it found errors in the hand-curated data.** See `spike/REPORT.md`.
Summary at a 10% threshold:

| Region | Years where the dominant holder agrees | Mean share error |
|---|---:|---:|
| France / Spain / Portugal / UK | 95% / 100% / 100% / 98% | 0.11 / 0.20 / 0.02 / 0.06 |
| Poland / Lithuania / Belarus | 96% / 96% / 96% | 0.05 / 0.07 / 0.15 |
| China | 98% | 0.07 |
| Peru / Bolivia / Ecuador / Chile | 69% / 86% / 97% / 92% | 0.13 / 0.23 / 0.27 / 0.30 |

The disagreements are informative:
- Real errors in the curated data: France 1420s (point 3 above). Poland
  1309–19 (no curated row before the 1320 coronation).
- Real historiographical differences: Samogitia (Cliopatria gives the
  Teutonic Order most of modern Lithuania 1402–14), the Principality of Minsk
  before Lithuanian rule, and Cliopatria's "Pro-Swedish Poland" during the
  Great Northern War.
- Andes: Cliopatria has no polity at ≥10% before c. 1440. Chimor and Cusco
  were small relative to modern Peru, and the overlay can't see the hand
  estimates' assumption that the Amazon was outside Inca rule. Hand shares for
  the Andes are off by 0.13–0.30, so overlay shares should replace them.

Lessons for FR-P8/P10/P13:
1. **Polity matching is many-to-many and time-dependent.** Wikidata QIDs
   matched 33 of 44 polities automatically, and they're on every Cliopatria
   row. But Cliopatria models some periods as different entities: "House of
   Jagiellon" (Poland + Lithuania 1450–1571), "Spanish Empire" (all the
   viceroyalties), "Iberian Union", "Tibet" (three Tibetan regimes). The
   crosswalk (`spike/crosswalk.yaml`) maps one Cliopatria name to several
   polities. FR-P8's "match by Wikidata ID, else name + dates" is not enough;
   the crosswalk needs to be a reviewed table.
2. **Exclude Cliopatria's parenthesized rows.** They are composites and
   relations ("(Kingdom of England)", "(Teutonic Order nominally subject to
   Holy Roman Empire)"). Overlaying them double-counts territory. They map
   naturally onto `member_of` and relation rows.
3. **Threshold (open question 12):** 5% gives 116 derived rows, 10% gives 94
   and 20% gives 60. The threshold matters less than **flicker**: shares
   hovering near the cutoff split one holding into many short rows (Bohemian
   Silesia in the Poland lane). **Proposal:** 10% to start a row, 5% to end
   it (hysteresis), plus a minimum duration of about 5 years.
4. **Cliopatria has data errors.** Silesia in 1550 is "Kingdom of Spain" (an
   artifact of its Spanish–Habsburg union row). Scotland 1650 has no polity,
   and Scotland 1700 is "Kingdom of England". This supports FR-G2/NG3: keep
   sources side by side and never treat one as truth.
5. **Licensing (open question 10, partly resolved):** Cliopatria is **CC BY
   4.0** (its `LICENSE.md`). It can be redistributed with attribution,
   including derived rows and future tiles. Wikipedia lead text in record
   summaries is **CC BY-SA 4.0**: fine for personal use, but a public build
   inherits share-alike for those texts. Consider writing our own summaries
   before publishing.

## Other findings

- **Computed importance (FR-P12):** using language-edition counts on the
  cited article is a decent first signal, but it breaks when the article is
  about something bigger than the record. "Founding of Santiago" cites
  *Santiago* (251 editions) and "Founding of Lima" cites *Lima*. Records need
  an article *about the event* for this signal, or a field for which link is
  the importance link. Curator overrides (all set in the POC) mask the problem
  for now.
- **Sources:** all 295 Wikipedia titles were checked through the API. One
  didn't exist and one was a disambiguation page; both are fixed. The check
  should stay in the pipeline. Wikimedia's API rejects `httpx` requests (403)
  but accepts the standard library's urllib with a descriptive User-Agent.
- **Size and speed:** `dataset.json` is 421 KB, or 91 KB gzipped, for the
  whole POC. That's within the T5 tile budget, so one region-century tile will
  be far smaller. SVG handles ~600 visible items at about one dropped frame
  per zoom step (headless Chromium, 2560×1440). The NFR1 target (10k items,
  60 fps) needs the Canvas/WebGL renderer planned for Phase 1.
- **Stack notes:** this is SvelteKit 3 / Svelte 5 / Vite 8. `$lib` is gone;
  imports use the `#lib/…` package import map with explicit `.ts` extensions.

## Lineage view (FR-V19, built after the first findings pass)

The "Lineage" toggle in the toolbar (URL `v=lineage`) draws each polity as a
horizontal strand. At each transition, strands fork and merge with curves
coloured from the source polity to the target polity.

- **Edges:** transitions gained an optional `flows: [{from, to, regions,
  share}]` field. When it's missing, flows are inferred
  (`pipeline/histoview/lineage.py`): each participant that ends or cedes links
  to each participant that is new or gains, wherever their regions overlap. If
  nothing ends or cedes, participants on the "out" side that continue are the
  sources. If nothing is new or gains, participants on the "in" side that
  continue are the targets (Castile + Aragon → Spain, 1716). All 41
  transitions in the POC produce sensible flows this way, including the three
  partitions. None needed curated flows. Explicit flows will matter once
  shares are known (e.g. Lithuania → Russia 1795 was most of the territory).
- **Styling:** a full flow (the source ends) is a curve as wide as the
  strands. The source strand is cut back where the curve leaves and the
  target strand starts where it arrives, so a merge reads as one line
  bending into another. Curves are drawn above the strands with a
  background-coloured casing, so they read as bridges where they pass over
  unrelated strands. A partial
  flow (a cession; the source continues) is thinner and dashed. Continuity
  links without a matching flow are grey dotted lines. `member_of` is a
  vertical dotted tie in the parent's colour. Transitions with no flows
  (personal unions such as Krewo and Lublin's predecessors) are a grey dashed
  tie. Each transition has a clickable junction bar.
- **Layout:** polities are grouped under the top-level lane where most of
  their controlled territory lies. Rows are ordered to minimise the number
  of live strands each curve crosses (a barycentre start, then moving
  single rows while the cost falls). The first version used barycentre
  ordering alone, drew curves under the strands and capped them at
  ~60 px. Merges were drawn but couldn't be seen. A successor that starts when its
  predecessor ends continues on the same row (Cusco → Inca Empire,
  Later Jin → Qing, Muscovy → Tsardom → Russian Empire).
- **Focus:** hovering or selecting a polity highlights its whole ancestry and
  descent along flows and continuity links. Selecting a transition highlights
  its participants.
- **Not done yet:** strand thickness is constant. Weighting it by territory
  (the sum of control shares over time) would show the Commonwealth shrinking
  across 1772–95. Crossing minimisation is heuristic, so the late-18th-century
  Central Europe group still has crossings. The view has no level of detail,
  which is fine at 44 polities but not at thousands.

## Wikidata cross-check and import

### Cross-check (`histoview wd-check`, report in `reports/wikidata-crosscheck.md`)

Each curated record and polity is matched to Wikidata through the Wikipedia
article it cites (273 items). Its dates are compared with point in time,
start/end time, or inception/dissolution, as appropriate.

- **139 agree, 22 where Wikidata is more precise** (e.g. we have "1558" for
  the start of the Livonian War; Wikidata has 7 January 1558).
- **Real errors in the curated data, now fixed:** the Old Style calendar.
  Britain and Russia used the Julian calendar after 1582, but the Acts of
  Union (1 May 1707), the Commonwealth of England and the Restoration
  (1649, 1660), the East India Company charter (1600) and the Treaty of
  Nerchinsk (1689) were entered as Gregorian. That's 20 dates across
  records, polities, control rows and transitions, now marked `OS`.
- **19 mismatches of two years or more, none of them errors.** They are
  differences of convention:
  - the Habsburg Monarchy ending in 1804 or in 1918
  - the Crown of Aragon dating from 1137 or 1162
  - the Spanish Monarchy dating from 1479 or 1516
  - Wikidata items that cover a narrower period than our polity, such as
    "Kingdom of Poland (1385–1569)"

  One looks like a Wikidata error: "Siege of La Paz" carries an 1847 date.
- **74 items can't be compared** because the cited article is about a
  person, a place or a broader topic. Examples: *Versailles* for "court
  moves to Versailles", *Watt steam engine* for the 1769 patent, *Voyages
  of Christopher Columbus* for the first voyage. These are the same
  records whose computed importance is skewed (see Other findings). Both
  problems point to an explicit "about" link per record.
- **Wikidata's calendar tags before 1582 are unreliable.** In all 14
  pre-1582 day-date differences, Wikidata's numerals were identical to ours
  (the Julian dates the sources give), but tagged Gregorian, so taken at
  face value they shift by 8–10 days. The importer therefore reads pre-1582
  day numerals as Julian whatever the tag. After 1582 the tag is used. Six
  English dates are tagged Gregorian with Julian numerals there as well, so
  the reform year is not a perfect cut-off.

### Import (`histoview wd-import`, output in `data/imported/wikidata.yaml`)

- **Which classes:** the importer queries the event classes that dated
  1300–1800 items actually use. These are mostly battle, siege and naval
  battle, then earthquake, conclave, massacre, treaty, city fire,
  rebellion and about 50 others. Guessing class IDs failed: 3 of the
  first 10 guesses were wrong (one was a person, one a film festival).
- **Placing events:** by the coordinates of the item, its location (P276)
  or its place of signing (P1071), matched against the leaf-region
  polygons. Points within ~60 km of a country, such as sea battles, go to
  the nearest one.
- **Result:** 1,623 candidate events at ≥3 language Wikipedias.
  - 62 were skipped because they are already curated, and 3,701 because
    they lie outside our regions.
  - By region: France 663, UK 290, Spain 248, Poland 188, Belarus 55,
    China 59, Portugal 43, Lithuania 38, Chile 20, Peru 13, Ecuador 5,
    Bolivia 1.
  - By category: 83% war, 13% political, 2% disaster, 1% religious.
  - The coverage bias is stark. Wikidata's located events are
    overwhelmingly European battles. China and the Andes get very little,
    and cultural, scientific and economic events (which have no
    coordinates) are absent. Imports can thicken the war and politics
    layer but cannot replace curation elsewhere.
- **Imports are marked `status: imported`** and appear only with the
  "Wikidata" toggle (URL `w=1`), drawn as hollow, dashed markers with
  italic labels.
  - Wikidata's "part of" (P361) links them to curated parents
    automatically (e.g. Battle of Patay → Hundred Years' War).
  - Computed importance from sitelinks keeps most of them out of the wide
    zoom levels. At the full 500-year view, only well-known battles show.
- **Review workflow:** to accept a record, move its line into
  `data/records/`. To reject one, add its QID to
  `data/imported/rejected.txt`. The file is regenerated on each run.
- **Not yet run: placing events without coordinates by participant**
  (wars and treaties with our polities as country or participant). The
  query service's front end returns HTTP 429 to our GET queries while
  the entity API works. The likely cause is Wikimedia's User-Agent policy,
  which expects contact details (a URL or email) from automated clients.
  To fix: set a User-Agent with a contact URL or email, then run
  `histoview wd-import` without `--located-only`. Query results are cached
  for a week in `data/cache/sparql/`.
- **Size:** with imports, `dataset.json` is 1.9 MB (288 KB gzipped). That
  is still fine for one file, but it is the first sign of the tiling need
  (T1–T5).

## Decisions taken for the POC (to confirm or revisit)

| Item | POC choice |
|---|---|
| FR-V16 category filters | Global only (right-click a category to show only it) |
| FR-D11 sources | Required: validation fails without one |
| Open question 6: polity bands | Inside region lanes only, leaf lanes only |
| Open question 12: overlay threshold | 10% (see the hysteresis proposal) |
| Date range | 1300–1800 |
| Leaf regions | Modern countries (admin-1 deferred) |
| Calendar | Julian before 1582-10-15, `OS` suffix to force Julian |
| Importance | Curator overrides for all records; computed value from sitelinks shown alongside |

## Proposed changes for requirements v0.3

1. FR-D6: add time-bounded polity membership (`member_of`) for composite states.
2. FR-D6: lifespans as multiranges, or a stated rule that restorations are new polities.
3. FR-D7: define `share` precisely; validate the sum across relations.
4. FR-D8: transition participants can reference the control rows they end and start.
5. FR-D3: split out the Julian/Gregorian convention into v1.
6. FR-D2: explicit uncertainty (±N years) in addition to precision.
7. FR-P8: a reviewed, many-to-many crosswalk to external polity models; ignore composite rows.
8. FR-P10: start/stop hysteresis and a minimum duration for derived rows.
9. FR-P12: an explicit "importance article" per record, not the first cited source.
10. Open question 10: record Cliopatria as CC BY 4.0, and Wikipedia extracts as CC BY-SA.

## Suggested next steps (Phase 1)

- Postgres + PostGIS schema with the v0.3 changes. Migrate the YAML in with
  the same validation.
- Replace `dataset.json` with the index file plus region × bucket × detail tiles (T1–T5).
- Canvas/WebGL lane renderer; keep the Svelte UI for chrome and panels.
- Admin-1 leaf regions for Western Europe, to test the finer overlay and the
  England/Scotland case.
- Add OpenHistoricalMap as a second geometry source for one region, to
  exercise FR-M5/FR-P13 (agreement and disputed areas).
