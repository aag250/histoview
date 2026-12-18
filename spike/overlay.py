"""Geometry spike (Phase 0): Cliopatria polygons x region polygons.

1. Overlay every Cliopatria polity shape (1300-1800) with the POC's region
   polygons (Natural Earth admin-0) in an equal-area projection.
2. Turn the overlaps into derived control rows (FR-P10) and write them to
   data/derived/cliopatria.yaml, so the viewer can show them next to the
   hand-curated rows.
3. Compare derived and hand-curated control year by year and write
   spike/REPORT.md.

Run: uv run python spike/fetch.py && uv run python spike/overlay.py
"""

from __future__ import annotations

import re
from collections import defaultdict
from pathlib import Path

import geopandas as gpd
import pandas as pd
import yaml
from histoview import dates
from shapely.geometry import box
from shapely.validation import make_valid

ROOT = Path(__file__).resolve().parents[1]
DL = ROOT / "spike" / "downloads"
EQUAL_AREA = "EPSG:6933"  # what Cliopatria uses for its Area column
THRESHOLD = 0.10  # open question 12: minimum share for a derived row
THRESHOLDS = [0.05, 0.10, 0.20]
YEARS = range(1300, 1801)

# Keep only the mainland part of countries with far-flung territories.
CLIP = {
    "FRA": box(-6, 41, 10, 52),
    "ESP": box(-10, 35, 5, 44.5),
    "PRT": box(-10, 36.5, -6, 42.5),
    "CHL": box(-76, -56, -66, -17),
    "ECU": box(-82, -5.5, -75, 2),
}


def slug(name: str) -> str:
    return "clio_" + re.sub(r"[^a-z0-9]+", "_", name.lower()).strip("_")


def load_regions() -> gpd.GeoDataFrame:
    regions = [r for r in yaml.safe_load((ROOT / "data/regions.yaml").read_text()) if r.get("iso_a3")]
    ne = gpd.read_file(DL / "ne_10m_admin_0_countries" / "ne_10m_admin_0_countries.shp")
    rows = []
    for r in regions:
        m = ne[ne.ADM0_A3 == r["iso_a3"]]
        if m.empty:
            raise SystemExit(f"no Natural Earth polygon for {r['iso_a3']}")
        geom = m.geometry.union_all()
        if r["iso_a3"] in CLIP:
            geom = geom.intersection(CLIP[r["iso_a3"]])
        rows.append({"region": r["id"], "name": r["name"], "geometry": geom})
    g = gpd.GeoDataFrame(rows, crs="EPSG:4326").to_crs(EQUAL_AREA)
    g["area"] = g.area
    return g


def load_cliopatria() -> gpd.GeoDataFrame:
    cache = DL / "cliopatria_1300_1800.parquet"
    if cache.exists():
        g = gpd.read_parquet(cache)
    else:
        g = gpd.read_file(DL / "cliopatria.geojson" / "cliopatria.geojson")
        g = g[(g.ToYear >= YEARS[0]) & (g.FromYear <= YEARS[-1])]
        g.to_parquet(cache)
    # leaf polities only: parenthesized names are composites/relations
    g = g[(g.Type == "POLITY") & ~g.Name.str.startswith("(")].copy()
    g["geometry"] = g.geometry.apply(make_valid)
    return g.to_crs(EQUAL_AREA)


def overlay(regions: gpd.GeoDataFrame, clio: gpd.GeoDataFrame) -> pd.DataFrame:
    """One row per (Cliopatria row, region) with the share of the region covered."""
    out = []
    for _, reg in regions.iterrows():
        cand = clio.iloc[clio.sindex.query(reg.geometry, predicate="intersects")]
        for idx, row in cand.iterrows():
            share = row.geometry.intersection(reg.geometry).area / reg.area
            if share >= 0.001:
                out.append({
                    "row": idx, "name": row.Name, "region": reg.region,
                    "y0": int(row.FromYear), "y1": int(row.ToYear), "share": share,
                    "wikidata": row.Wikidata, "wikipedia": row.Wikipedia,
                })
    return pd.DataFrame(out)


def derive(ov: pd.DataFrame, threshold: float) -> list[dict]:
    """Merge consecutive Cliopatria rows above the threshold into control rows."""
    rows = []
    for (name, region), grp in ov[ov.share >= threshold].groupby(["name", "region"]):
        run: list = []
        for r in grp.sort_values("y0").itertuples():
            if run and r.y0 > run[-1].y1 + 1:
                rows.append(_run(name, region, run))
                run = []
            run.append(r)
        if run:
            rows.append(_run(name, region, run))
    return rows


def _run(name: str, region: str, run: list) -> dict:
    years = [r.y1 - r.y0 + 1 for r in run]
    mean = sum(r.share * y for r, y in zip(run, years)) / sum(years)
    return {
        "name": name, "region": region,
        "from": max(run[0].y0, YEARS[0]), "to": min(max(r.y1 for r in run), YEARS[-1]),
        "share": round(mean, 3),
        "share_min": round(min(r.share for r in run), 3),
        "share_max": round(max(r.share for r in run), 3),
        "wikidata": run[0].wikidata, "wikipedia": run[0].wikipedia,
    }


# --- comparison with the hand-curated rows ---------------------------------


def year_of(text: str) -> float:
    d = dates.parse(text)
    return dates.jdn_to_decimal_year(d.mid)


def manual_by_year() -> dict[str, dict[int, dict[str, float]]]:
    rows = yaml.safe_load((ROOT / "data/control.yaml").read_text())
    out: dict[str, dict[int, dict[str, float]]] = defaultdict(lambda: defaultdict(dict))
    for c in rows:
        if c["relation"] != "direct":
            continue
        s, e = year_of(str(c["start"])), year_of(str(c["end"]))
        for y in YEARS:
            if s <= y + 0.5 < e:
                held = out[c["region"]][y]
                held[c["polity"]] = held.get(c["polity"], 0) + (c.get("share") or 1.0)
    return out


def derived_by_year(ov: pd.DataFrame) -> dict[str, dict[int, dict[str, float]]]:
    out: dict[str, dict[int, dict[str, float]]] = defaultdict(lambda: defaultdict(dict))
    for r in ov.itertuples():
        for y in range(max(r.y0, YEARS[0]), min(r.y1, YEARS[-1]) + 1):
            held = out[r.region][y]
            held[r.name] = max(held.get(r.name, 0), r.share)
    return out


def runs(flags: list[tuple[int, str]]) -> list[tuple[int, int, str]]:
    """Collapse (year, label) pairs into (from, to, label) runs."""
    out: list[tuple[int, int, str]] = []
    for y, lab in flags:
        if out and out[-1][2] == lab and out[-1][1] == y - 1:
            out[-1] = (out[-1][0], y, lab)
        else:
            out.append((y, y, lab))
    return out


def compare(ov: pd.DataFrame, crosswalk: dict[str, list[str]], region_names: dict[str, str]) -> str:
    man = manual_by_year()
    der = derived_by_year(ov)
    lines = [
        "| Region | Years compared | Dominant holder agrees | Mean share error (matched) | Years with no derived holder |",
        "|---|---:|---:|---:|---:|",
    ]
    details = []
    for region, rname in region_names.items():
        agree = compared = no_derived = 0
        errors: list[float] = []
        mism: list[tuple[int, str]] = []
        for y in YEARS:
            m = man[region].get(y, {})
            d = {k: v for k, v in der[region].get(y, {}).items() if v >= THRESHOLD}
            if not m:
                continue
            compared += 1
            if not d:
                no_derived += 1
                mism.append((y, "no Cliopatria polity ≥10%"))
                continue
            top_m = max(m, key=m.get)
            top_d = max(d, key=d.get)
            if top_m in crosswalk.get(top_d, []):
                agree += 1
            else:
                mism.append((y, f"curated **{top_m}** vs Cliopatria **{top_d}**"))
            # share error for each curated polity that Cliopatria also covers
            for p, s in m.items():
                ds = sum(v for k, v in der[region].get(y, {}).items() if p in crosswalk.get(k, []))
                if ds > 0:
                    errors.append(abs(min(ds, 1.0) - min(s, 1.0)))
        pct = f"{100 * agree / compared:.0f}%" if compared else "–"
        mae = f"{sum(errors) / len(errors):.2f}" if errors else "–"
        lines.append(f"| {rname} | {compared} | {pct} | {mae} | {no_derived} |")
        rr = [r for r in runs(mism) if r[1] - r[0] >= 2]
        if rr:
            details.append(f"\n**{rname}**: disagreements lasting 3+ years\n")
            details.extend(f"- {a}–{b}: {lab}" for a, b, lab in rr)
    return "\n".join(lines) + "\n" + "\n".join(details)


def main() -> None:
    crosswalk: dict[str, list[str]] = yaml.safe_load((ROOT / "spike/crosswalk.yaml").read_text())
    regions = load_regions()
    clio = load_cliopatria()
    print(f"{len(clio)} Cliopatria polity rows, {len(regions)} regions")
    ov = overlay(regions, clio)
    print(f"{len(ov)} row-region overlaps")

    # threshold sensitivity (open question 12)
    sens = []
    for t in THRESHOLDS:
        d = derive(ov, t)
        short = sum(1 for r in d if r["to"] - r["from"] < 5)
        sens.append(f"| {t:.0%} | {len(d)} | {len({r['name'] for r in d})} | {short} |")

    derived = derive(ov, THRESHOLD)
    one_to_one = {k: v[0] for k, v in crosswalk.items() if len(v) == 1}
    polities, control = {}, []
    for r in derived:
        pid = one_to_one.get(r["name"])
        if pid is None:
            pid = slug(r["name"])
            polities.setdefault(pid, {
                "id": pid, "name": f"{r['name']} (Cliopatria)",
                "start": str(r["from"]), "end": str(r["to"]),
                "sources": ["cliopatria"], "cliopatria": [r["name"]],
            })
            p = polities[pid]
            p["start"] = str(min(int(p["start"]), r["from"]))
            p["end"] = str(max(int(p["end"]), r["to"]))
        control.append({
            "polity": pid, "region": r["region"], "relation": "direct",
            "start": str(r["from"]), "end": str(r["to"]), "share": r["share"],
            "sources": ["cliopatria"],
            "note": f"Derived by overlay from Cliopatria '{r['name']}'; share {r['share_min']:.0%}–{r['share_max']:.0%} over the period",
        })
    out = ROOT / "data" / "derived" / "cliopatria.yaml"
    out.parent.mkdir(exist_ok=True)
    out.write_text(
        "# GENERATED by spike/overlay.py from Cliopatria (CC BY 4.0, Seshat Global History Databank).\n"
        "# Derived control rows (FR-P10), threshold "
        f"{THRESHOLD:.0%} of the modern region's area. Do not edit by hand.\n"
        + yaml.safe_dump({"polities": sorted(polities.values(), key=lambda p: p["id"]), "control": control},
                         allow_unicode=True, sort_keys=False, width=200),
        encoding="utf-8",
    )
    print(f"wrote {out.relative_to(ROOT)}: {len(control)} derived rows, {len(polities)} Cliopatria-only polities")

    region_names = dict(zip(regions.region, regions.name))
    unmapped = sorted({r["name"] for r in derived} - set(crosswalk))
    report = f"""# Geometry spike report

Generated by `spike/overlay.py`. Cliopatria © Seshat Global History Databank, CC BY 4.0.
Region polygons: Natural Earth 1:10m admin-0 (public domain), mainland parts only.
Areas computed in {EQUAL_AREA} (equal area). Comparison runs year by year, 1300–1800.

## Hand-curated vs derived control

"Dominant holder agrees": in what share of years the polity with the largest
hand-curated direct share matches (via `spike/crosswalk.yaml`) the Cliopatria
polity covering the most of the region. "Mean share error": average absolute
difference between the hand-estimated share and the overlay share, for
polities both sides place in the region.

{compare(ov, crosswalk, region_names)}

## Threshold sensitivity (open question 12)

| Threshold | Derived rows | Distinct Cliopatria polities | Rows shorter than 5 years |
|---|---:|---:|---:|
{chr(10).join(sens)}

## Cliopatria polities above the threshold with no crosswalk entry

{chr(10).join(f"- {n}" for n in unmapped) or "None."}
"""
    (ROOT / "spike" / "REPORT.md").write_text(report, encoding="utf-8")
    print("wrote spike/REPORT.md")


if __name__ == "__main__":
    main()
