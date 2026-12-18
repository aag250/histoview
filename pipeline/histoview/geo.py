"""Point-in-region lookup for leaf regions with an ISO code (needs the `geo` extra
and the Natural Earth download from spike/fetch.py)."""

from __future__ import annotations

from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[2]
NE = ROOT / "spike" / "downloads" / "ne_10m_admin_0_countries" / "ne_10m_admin_0_countries.shp"

# Keep only the mainland part of countries with far-flung territories
# (shared with spike/overlay.py).
CLIP_BOXES = {
    "FRA": (-6, 41, 10, 52),
    "ESP": (-10, 35, 5, 44.5),
    "PRT": (-10, 36.5, -6, 42.5),
    "CHL": (-76, -56, -66, -17),
    "ECU": (-82, -5.5, -75, 2),
}
COAST_DEG = 0.6  # points this close to a region (sea battles, coastal sieges) belong to it


class RegionLocator:
    def __init__(self, regions_yaml: Path = ROOT / "data" / "regions.yaml") -> None:
        try:
            import geopandas as gpd
            from shapely.geometry import box
        except ImportError as e:  # pragma: no cover
            raise SystemExit("needs the geo extra: uv sync --extra geo") from e
        if not NE.exists():
            raise SystemExit(f"missing {NE.relative_to(ROOT)}: run `uv run python spike/fetch.py`")
        ne = gpd.read_file(NE)
        self.shapes = {}
        for r in yaml.safe_load(regions_yaml.read_text(encoding="utf-8")):
            iso = r.get("iso_a3")
            if not iso:
                continue
            g = ne[ne.ADM0_A3 == iso].geometry.union_all()
            if iso in CLIP_BOXES:
                g = g.intersection(box(*CLIP_BOXES[iso]))
            self.shapes[r["id"]] = g

    def locate(self, lat: float, lon: float) -> str | None:
        from shapely.geometry import Point

        pt = Point(lon, lat)
        for rid, g in self.shapes.items():
            if g.contains(pt):
                return rid
        best, dist = None, COAST_DEG
        for rid, g in self.shapes.items():
            d = g.distance(pt)
            if d < dist:
                best, dist = rid, d
        return best
