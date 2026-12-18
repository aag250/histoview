"""Overlay Cliopatria polity shapes on the leaf regions -> derived control (FR-P10).

    uv run histoview overlay

Writes data/derived/cliopatria.yaml: one derived polity per Cliopatria polity
(unless the crosswalk maps it to a curated one) and one derived control row
per (polity, region, period) where the polity covers enough of the region.

Rules (docs/poc-findings.md, threshold proposal):
  * shares are fractions of the modern region's area, in an equal-area CRS
  * a row starts when the share reaches START (10%) and continues while it
    stays above STOP (5%): hysteresis, so shares hovering at the threshold
    do not split one holding into many short rows
  * rows shorter than MIN_YEARS are dropped unless the share is large
  * Cliopatria's parenthesized rows (composites, relations) are skipped
"""

from __future__ import annotations

import time
from collections import defaultdict
from pathlib import Path

import yaml

from .geo import EQUAL_AREA, ROOT, region_shapes, slug

CLIO = ROOT / "spike" / "downloads" / "cliopatria.geojson" / "cliopatria.geojson"
CROSSWALK = ROOT / "spike" / "crosswalk.yaml"
OUT = ROOT / "data" / "derived" / "cliopatria.yaml"

YEARS = (-3400, 1980)
START, STOP = 0.10, 0.05
MIN_YEARS = 5
MIN_YEARS_UNLESS = 0.5  # keep short rows above this share
SIMPLIFY_M = 2000  # geometry simplification tolerance, metres


def year_text(y: int) -> str:
    """Cliopatria years are signed; negative years are BCE."""
    return f"{-y} BCE" if y < 0 else ("1 BCE" if y == 0 else str(y))


def load_cliopatria():
    import geopandas as gpd
    import shapely
    from shapely.validation import make_valid

    if not CLIO.exists():
        raise SystemExit(f"missing {CLIO.relative_to(ROOT)}: run `uv run python spike/fetch.py`")
    g = gpd.read_file(CLIO)
    g = g[(g.Type == "POLITY") & ~g.Name.str.startswith("(")]
    g = g[(g.ToYear >= YEARS[0]) & (g.FromYear <= YEARS[1])].copy()
    g["geometry"] = g.geometry.apply(make_valid)
    g = g.to_crs(EQUAL_AREA)
    g["geometry"] = shapely.make_valid(g.geometry.simplify(SIMPLIFY_M).values)
    return g.reset_index(drop=True)


def overlay(regions, clio) -> list[dict]:
    """One dict per (Cliopatria row, region) with the share of the region covered."""
    import shapely

    reg_idx, clio_idx = regions.sindex.query(clio.geometry, predicate="intersects")[::-1]
    # query(clio) returns (clio_i, region_i); reversed above to (region_i, clio_i)
    a_geoms = shapely.from_wkb(shapely.to_wkb(regions.geometry.values))[reg_idx]
    b_geoms = shapely.from_wkb(shapely.to_wkb(clio.geometry.values))[clio_idx]
    inter = shapely.intersection(a_geoms, b_geoms)
    areas = shapely.area(inter)
    out = []
    for ri, ci, a in zip(reg_idx, clio_idx, areas, strict=True):
        share = a / regions.area.values[ri]
        if share < 0.001:
            continue
        row = clio.iloc[ci]
        out.append({
            "name": row.Name, "region": regions.region.values[ri],
            "y0": int(row.FromYear), "y1": int(row.ToYear), "share": float(share),
            "wikidata": row.Wikidata or None, "wikipedia": row.Wikipedia or None,
        })
    return out


def derive(ov: list[dict]) -> list[dict]:
    """Merge each polity's rows in a region into control periods (with hysteresis)."""
    by_key: dict[tuple[str, str], list[dict]] = defaultdict(list)
    for r in ov:
        by_key[(r["name"], r["region"])].append(r)
    rows = []
    for (name, region), grp in by_key.items():
        grp.sort(key=lambda r: r["y0"])
        run: list[dict] = []

        def close(run: list[dict], name: str = name, region: str = region) -> None:
            if not run:
                return
            y0 = max(run[0]["y0"], YEARS[0])
            y1 = min(max(r["y1"] for r in run), YEARS[1])
            years = [max(r["y1"] - r["y0"] + 1, 1) for r in run]
            mean = sum(r["share"] * y for r, y in zip(run, years, strict=True)) / sum(years)
            peak = max(r["share"] for r in run)
            if y1 - y0 + 1 < MIN_YEARS and peak < MIN_YEARS_UNLESS:
                return
            rows.append({
                "name": name, "region": region, "from": y0, "to": y1,
                "share": round(mean, 3), "share_min": round(min(r["share"] for r in run), 3),
                "share_max": round(peak, 3),
                "wikidata": run[0]["wikidata"], "wikipedia": run[0]["wikipedia"],
            })

        for r in grp:
            contiguous = run and r["y0"] <= run[-1]["y1"] + 1
            if run and contiguous and r["share"] >= STOP:
                run.append(r)
            else:
                close(run)
                run = [r] if r["share"] >= START else []
        close(run)
    return rows


def run() -> dict[str, int]:
    t = time.time()
    crosswalk: dict[str, list[str]] = yaml.safe_load(CROSSWALK.read_text()) if CROSSWALK.exists() else {}
    regions = region_shapes()
    import shapely

    regions["geometry"] = shapely.make_valid(regions.geometry.simplify(SIMPLIFY_M / 2).values)
    clio = load_cliopatria()
    print(f"{len(clio)} Cliopatria polity rows, {len(regions)} regions ({time.time() - t:.0f}s)",
          flush=True)
    ov = overlay(regions, clio)
    print(f"{len(ov)} row-region overlaps ({time.time() - t:.0f}s)", flush=True)
    derived = derive(ov)

    one_to_one = {k: v[0] for k, v in crosswalk.items() if len(v) == 1}
    polities: dict[str, dict] = {}
    control = []
    for r in sorted(derived, key=lambda r: (r["region"], r["from"], r["name"])):
        pid = one_to_one.get(r["name"])
        if pid is None:
            pid = "clio_" + slug(r["name"])
            p = polities.setdefault(pid, {
                "id": pid, "name": r["name"], "start": r["from"], "end": r["to"],
                "qid": r["wikidata"],
                "sources": ["cliopatria"] + ([f"wp:{r['wikipedia'].replace(' ', '_')}"]
                                             if r["wikipedia"] else []),
                "cliopatria": [r["name"]],
            })
            p["start"] = min(p["start"], r["from"])
            p["end"] = max(p["end"], r["to"])
        control.append({
            "polity": pid, "region": r["region"], "relation": "direct",
            "start": year_text(r["from"]), "end": year_text(r["to"]), "share": r["share"],
            "sources": ["cliopatria"],
            "note": f"Derived by overlay from Cliopatria '{r['name']}'; "
                    f"share {r['share_min']:.0%}–{r['share_max']:.0%} over the period",
        })
    for p in polities.values():
        p["start"], p["end"] = year_text(p["start"]), year_text(p["end"])
        if not p["qid"]:
            del p["qid"]
    _write(OUT, sorted(polities.values(), key=lambda p: p["id"]), control)
    print(f"done in {time.time() - t:.0f}s")
    return {"overlaps": len(ov), "control rows": len(control), "polities": len(polities)}


def _write(out: Path, polities: list[dict], control: list[dict]) -> None:
    def flow(d: dict) -> str:
        return "  - " + yaml.safe_dump(d, default_flow_style=True, allow_unicode=True,
                                       sort_keys=False, width=10_000).strip()

    out.parent.mkdir(exist_ok=True)
    out.write_text(
        "# GENERATED by `histoview overlay` from Cliopatria (CC BY 4.0, Seshat Global History\n"
        f"# Databank). Derived control rows (FR-P10): start at {START:.0%} of the modern region's\n"
        f"# area, continue above {STOP:.0%}, at least {MIN_YEARS} years. Do not edit by hand.\n"
        "polities:\n" + "\n".join(flow(p) for p in polities) + "\n"
        "control:\n" + "\n".join(flow(c) for c in control) + "\n",
        encoding="utf-8",
    )
