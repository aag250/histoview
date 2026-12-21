"""Import candidate events from Wikidata into data/imported/wikidata.yaml.

Imported records are marked `status: imported`: they are shown in the viewer
only when "Wikidata imports" is switched on, and are meant to be reviewed and
either promoted into data/records/ (move the line, drop `status`) or rejected
(add the QID to data/imported/rejected.txt). The file is regenerated on every
run; never edit it by hand.

Two ways in:
  located       the item, its location (P276) or its place of signing (P1071)
                has coordinates inside one of our leaf regions
  participant   the item has no coordinates at all, but its country (P17) or a
                participant (P710) is one of our polities: it goes to the
                regions that polity directly controlled at the time
"""

from __future__ import annotations

from collections import defaultdict
from pathlib import Path

import yaml

from .dates import jdn_to_civil, parse
from .load import Bundle
from .sources import is_wikipedia, wp_title
from .wikidata import WdDate, best, fetch_entities, save_cache, sparql

YEARS = (-3400, 1980)
# separate queries per era keep each one well inside the service's time limit
ERAS = [(-3400, -1), (1, 999), (1000, 1399), (1400, 1599), (1600, 1749), (1750, 1849),
        (1850, 1913), (1914, 1945), (1946, 1980)]
POLITY_BATCH = 20

# Wikidata class -> our categories (first is primary). Chosen from the classes
# that dated 1300-1800 items actually use (see docs/poc-findings.md).
CLASSES: dict[str, list[str]] = {
    # war
    "Q178561": ["war"],  # battle
    "Q188055": ["war"],  # siege
    "Q1261499": ["war"],  # naval battle
    "Q3199915": ["war"],  # massacre
    "Q198": ["war"],  # war
    "Q1384277": ["war", "exploration"],  # military expedition
    "Q19841484": ["war"],  # sack
    "Q476807": ["war"],  # military raid
    "Q831663": ["war"],  # military campaign
    "Q467011": ["war"],  # invasion
    "Q1361229": ["war", "political"],  # conquest
    "Q997267": ["war"],  # skirmish
    "Q646740": ["war"],  # landing operation
    "Q188686": ["war", "political"],  # military occupation
    "Q511866": ["war"],  # mutiny
    "Q350604": ["war"],  # armed conflict
    "Q645883": ["war"],  # military operation
    "Q1348385": ["war", "political"],  # war of succession
    "Q104212151": ["war"],  # series of wars
    "Q1827102": ["war", "religious"],  # religious war
    "Q177716": ["war", "religious"],  # pogrom
    # unrest
    "Q124734": ["war", "political"],  # rebellion
    "Q6107280": ["war", "political"],  # revolt
    "Q1155622": ["war", "political"],  # slave rebellion
    "Q13427116": ["war", "economic"],  # peasant revolt
    "Q124757": ["political"],  # riot
    "Q45382": ["political"],  # coup d'état
    # political
    "Q131569": ["political"],  # treaty
    "Q625298": ["political"],  # peace treaty
    "Q3882219": ["political"],  # assassination
    "Q1139665": ["political"],  # political murder
    "Q930164": ["political"],  # conspiracy
    "Q209715": ["political"],  # coronation
    # religious
    "Q29102902": ["religious"],  # papal election
    "Q186431": ["religious"],  # conclave
    "Q111161": ["religious"],  # synod
    "Q51645": ["religious"],  # ecumenical council
    "Q10551516": ["religious"],  # church council
    "Q19902850": ["religious"],  # witch trial
    "Q188494": ["religious"],  # witch hunt
    # disaster
    "Q7944": ["disaster"],  # earthquake
    "Q3839081": ["disaster"],  # disaster
    "Q8065": ["disaster"],  # natural disaster
    "Q838718": ["disaster"],  # city fire
    "Q168983": ["disaster"],  # conflagration
    "Q8070": ["disaster"],  # tsunami
    "Q121742": ["disaster"],  # storm surge
    "Q179057": ["disaster"],  # explosion
    "Q168247": ["disaster", "economic"],  # famine
    "Q44512": ["disaster"],  # epidemic
    "Q7692360": ["disaster"],  # volcanic eruption
    "Q8068": ["disaster"],  # flood
    # exploration
    "Q2401485": ["exploration"],  # expedition
}
# classes that may be placed by participant when they have no coordinates
PARTICIPANT_CLASSES = {
    c for c, cats in CLASSES.items() if cats[0] in ("war", "political", "religious")
}
PARTICIPANT_RELATIONS = {"direct", "personal_union"}
MAX_PARTICIPANT_REGIONS = 3
CORE_SHARE = 0.5


def _values(qids: set[str] | list[str]) -> str:
    return " ".join(f"wd:{q}" for q in sorted(qids))


def _xsd(y: int, end: bool = False) -> str:
    """xsd:dateTime literal for 1 Jan of historical year y (negative = BCE)."""
    astro = y + 1 if y < 0 else y  # SPARQL dates are astronomical (1 BCE = 0)
    if end:
        astro += 1
    sign = "-" if astro < 0 else ""
    return f'"{sign}{abs(astro):04d}-01-01T00:00:00Z"^^xsd:dateTime'


def _date_filter(a: int, b: int) -> str:
    return f"FILTER(?d >= {_xsd(a)} && ?d < {_xsd(b, end=True)})"


def query_located(min_sitelinks: int) -> list[dict]:
    rows: list[dict] = []
    for a, b in ERAS:
        part = sparql(f"""
SELECT ?item ?cls ?sl (SAMPLE(?coord) AS ?c) WHERE {{
  VALUES ?cls {{ {_values(CLASSES)} }}
  ?item wdt:P31 ?cls; (wdt:P585|wdt:P580|wdt:P571) ?d; wikibase:sitelinks ?sl .
  FILTER(?sl >= {min_sitelinks}) {_date_filter(a, b)}
  ?item (wdt:P625|wdt:P276/wdt:P625|wdt:P1071/wdt:P625) ?coord .
}} GROUP BY ?item ?cls ?sl""")
        print(f"  {a}..{b}: {len(part)}", flush=True)
        rows.extend(part)
    return rows


def query_participants(polity_qids: set[str], min_sitelinks: int) -> list[dict]:
    """Small batches of polities: the service rate-limits by query time, and a
    single join over all polities and classes is too expensive."""
    rows: list[dict] = []
    pols = sorted(polity_qids)
    for i in range(0, len(pols), POLITY_BATCH):
        batch = pols[i : i + POLITY_BATCH]
        rows.extend(sparql(f"""
SELECT DISTINCT ?item ?cls ?sl ?pol WHERE {{
  VALUES ?pol {{ {_values(batch)} }}
  VALUES ?cls {{ {_values(PARTICIPANT_CLASSES)} }}
  ?item (wdt:P17|wdt:P710) ?pol .
  ?item wdt:P31 ?cls; wikibase:sitelinks ?sl; (wdt:P585|wdt:P580|wdt:P571) ?d .
  FILTER(?sl >= {min_sitelinks}) {_date_filter(*YEARS)}
}}"""))
        print(f"  polities {min(i + POLITY_BATCH, len(pols))}/{len(pols)}: {len(rows)} rows",
              flush=True)
    return rows


def _parse_point(wkt: str) -> tuple[float, float] | None:
    # "Point(lon lat)"
    try:
        lon, lat = wkt[wkt.index("(") + 1 : wkt.index(")")].split()
        return float(lat), float(lon)
    except ValueError:
        return None


def _qid_map(items, wp_cache: dict[str, dict]) -> dict[str, str]:
    """our id -> QID, through the Wikipedia articles the items cite"""
    out = {}
    for it in items:
        for r in it.sources:
            if is_wikipedia(r) and (c := wp_cache.get(wp_title(r))) and c.get("qid"):
                out[it.id] = c["qid"]
                break
    return out


def _record_dates(ent: dict) -> tuple[WdDate, WdDate] | None:
    p585 = best(ent.get("P585"))
    if p585:
        return p585, p585
    s, e = best(ent.get("P580")), best(ent.get("P582"))
    if s and e:
        return s, e
    if s:
        return s, s
    if p571 := best(ent.get("P571")):
        return p571, p571
    return None


def _civil_year(j: int) -> int:
    return jdn_to_civil(j)[0]


def _dates_ok(a: str, b: str) -> bool:
    """Wikidata has a few impossible values (29 February 1955, an end before
    the start); our parser rejects them, so leave those items out."""
    try:
        s, e = parse(a), parse(b)
    except ValueError:
        return False
    return s.earliest <= e.latest


_parsed: dict[str, tuple[int, int]] = {}


def _covers(row, j: float) -> bool:
    for t in (row.start, row.end):
        if t not in _parsed:
            f = parse(t)
            _parsed[t] = (f.earliest, f.latest)
    return _parsed[row.start][0] <= j <= _parsed[row.end][1]


def run(b: Bundle, wp_cache: dict[str, dict], wd_cache: dict[str, dict], wd_cache_path: Path,
        out: Path, rejected_path: Path, *, min_sitelinks: int = 3,
        participants: bool = True) -> dict[str, int]:
    from .geo import RegionLocator

    stats: dict[str, int] = defaultdict(int)
    curated_qids = set(_qid_map(b.records, wp_cache).values())
    polity_qid = _qid_map(b.polities, wp_cache)
    for p in b.derived_polities:
        if p.qid and p.id not in polity_qid:
            polity_qid[p.id] = p.qid
    qid_polity: dict[str, str] = {}
    for p, q in polity_qid.items():
        qid_polity.setdefault(q, p)
    rejected = set()
    if rejected_path.exists():
        for line in rejected_path.read_text(encoding="utf-8").splitlines():
            if q := line.split("#", 1)[0].strip():
                rejected.add(q)

    # --- candidates -----------------------------------------------------------
    print("querying located events…", flush=True)
    located = query_located(min_sitelinks)
    print(f"  {len(located)} rows")
    by_part: list[dict] = []
    if participants:
        print("querying events by participant…", flush=True)
        by_part = query_participants(set(qid_polity), min_sitelinks)
        print(f"  {len(by_part)} rows")

    loc = RegionLocator()
    cand: dict[str, dict] = {}
    for row in located:
        q = row["item"]
        pt = _parse_point(row.get("c", ""))
        if not pt:
            continue
        region = loc.locate(*pt)
        if not region:
            stats["outside regions"] += 1
            continue
        c = cand.setdefault(q, {"classes": [], "regions": set(), "how": "located", "pt": pt})
        c["classes"].append(row["cls"])
        c["regions"].add(region)
    has_coords = {row["item"] for row in located}
    for row in by_part:
        q = row["item"]
        if q in has_coords:
            # it has coordinates; if they are outside our regions, leave it out
            continue
        c = cand.setdefault(q, {"classes": [], "polities": set(), "how": "participant"})
        c["classes"].append(row["cls"])
        c["polities"].add(qid_polity[row["pol"]])

    for q in list(cand):
        if q in curated_qids:
            stats["already curated"] += 1
            del cand[q]
        elif q in rejected:
            stats["rejected"] += 1
            del cand[q]

    # --- details --------------------------------------------------------------
    print(f"fetching {len(cand)} entities…")
    ents = fetch_entities(sorted(cand), wd_cache, wd_cache_path)

    control_by_polity = defaultdict(list)
    for c in [*b.control, *b.derived_control]:
        if c.relation.value in PARTICIPANT_RELATIONS:
            control_by_polity[c.polity].append(c)
    leaf = {r.id for r in b.regions if r.iso_a3}
    record_by_qid = {q: rid for rid, q in _qid_map(b.records, wp_cache).items()}

    records = []
    for q, c in cand.items():
        ent = ents.get(q) or {}
        if ent.get("missing") or not ent.get("label"):
            stats["no English label"] += 1
            continue
        dates = _record_dates(ent)
        if not dates:
            stats["no usable date"] += 1
            continue
        start, end = dates
        y_lo, y_hi = (y + 1 if y < 0 else y for y in YEARS)  # astronomical
        if _civil_year(end.latest) < y_lo or _civil_year(start.earliest) > y_hi:
            stats["outside date range"] += 1
            continue
        if c["how"] == "located":
            regions = sorted(c["regions"])
        else:
            mid = (start.earliest + end.latest) / 2
            # each participant's core regions then: where it held most of the region
            held: dict[str, float] = {}
            for p in c["polities"]:
                for row in control_by_polity[p]:
                    if row.region in leaf and _covers(row, mid):
                        share = row.share if row.share is not None else 1.0
                        if share >= CORE_SHARE:
                            held[row.region] = max(held.get(row.region, 0), share)
            if not held:
                stats["participant held no region then"] += 1
                continue
            regions = sorted(sorted(held, key=lambda r: -held[r])[:MAX_PARTICIPANT_REGIONS])
        cats: list[str] = []
        for cls in [x for x in ent.get("P31", []) if x in CLASSES] or c["classes"]:
            for cat in CLASSES.get(cls, []):
                if cat not in cats:
                    cats.append(cat)
        if not _dates_ok(start.text, end.text):
            stats["impossible date on Wikidata"] += 1
            continue
        rec: dict = {"id": f"wd_{q.lower()}", "title": ent["label"]}
        if start is end or start.text == end.text:
            rec["date"] = start.text
        else:
            rec["start"], rec["end"] = start.text, end.text
        rec["regions"] = regions
        rec["categories"] = cats or ["political"]
        if c["how"] == "located" and ent.get("coords"):
            rec["location"] = ent["coords"]
        elif c["how"] == "located":
            rec["location"] = list(c["pt"])
        if ent.get("description"):
            rec["description"] = ent["description"]
        for parent in ent.get("P361", []):
            if parent in record_by_qid:
                rec["part_of"] = record_by_qid[parent]
                break
            if parent in cand and parent != q:
                rec["part_of"] = f"wd_{parent.lower()}"
                break
        rec["sources"] = [f"wd:{q}"] + ([f"wp:{ent['enwiki'].replace(' ', '_')}"]
                                        if ent.get("enwiki") else [])
        rec["qid"] = q
        rec["status"] = "imported"
        rec["placed"] = c["how"]
        records.append((start.earliest, rec))
        stats[f"imported ({c['how']})"] += 1
    # a part_of target may itself have been dropped above
    kept = {rec["id"] for _, rec in records} | set(record_by_qid.values())
    for _, rec in records:
        if rec.get("part_of") and rec["part_of"] not in kept:
            del rec["part_of"]

    # drop part_of links to records that were filtered out
    ids = {r["id"] for _, r in records} | {r.id for r in b.records}
    for _, r in records:
        if r.get("part_of") and r["part_of"] not in ids:
            del r["part_of"]

    records.sort(key=lambda x: (x[0], x[1]["id"]))
    _write(out, [r for _, r in records])
    save_cache(wd_cache, wd_cache_path)
    return dict(stats)


def _write(out: Path, records: list[dict]) -> None:
    out.parent.mkdir(parents=True, exist_ok=True)
    header = (
        "# GENERATED by `histoview wd-import` from Wikidata (CC0). Do not edit by hand:\n"
        "# promote a record by moving its line into data/records/ (drop `status` and\n"
        "# `placed`), or reject it by adding its QID to data/imported/rejected.txt.\n"
    )
    lines = []
    for r in records:
        dumped = yaml.safe_dump(r, default_flow_style=True, allow_unicode=True, sort_keys=False,
                                width=10_000).strip()
        lines.append(f"- {dumped}")
    out.write_text(header + "\n".join(lines) + "\n", encoding="utf-8")
