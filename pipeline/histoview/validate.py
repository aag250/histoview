"""Validation suite (FR-P5). Errors block export; warnings are reported."""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass
from itertools import combinations
from typing import Literal

from . import dates
from .load import Bundle
from .models import Relation, Role
from .sources import is_wikidata, is_wikipedia

YEAR = 366
SHARE_TOLERANCE = 0.05


@dataclass(frozen=True)
class Issue:
    level: Literal["error", "warning"]
    where: str
    message: str

    def __str__(self) -> str:
        return f"{self.level.upper():7} {self.where}: {self.message}"


def _overlaps(a: dates.FuzzyDate, b: dates.FuzzyDate, tol: int = YEAR) -> bool:
    """True if the two uncertain dates could be the same, within tol days."""
    return a.earliest - tol <= b.latest and b.earliest - tol <= a.latest


def validate(b: Bundle) -> list[Issue]:
    issues: list[Issue] = [Issue("error", "load", e) for e in b.errors]

    def where(obj: object) -> str:
        return b.origin.get(id(obj), "?")

    def err(obj: object, msg: str) -> None:
        issues.append(Issue("error", where(obj), msg))

    def warn(obj: object, msg: str) -> None:
        issues.append(Issue("warning", where(obj), msg))

    def parse(obj: object, text: str | None, label: str) -> dates.FuzzyDate | None:
        if text is None:
            return None
        try:
            return dates.parse(text)
        except ValueError as e:
            err(obj, f"{label}: {e}")
            return None

    # unique ids
    def unique(items, kind):
        seen: dict[str, object] = {}
        for it in items:
            if it.id in seen:
                err(it, f"duplicate {kind} id {it.id!r} (also {where(seen[it.id])})")
            seen[it.id] = it
        return seen

    categories = unique(b.categories, "category")
    regions = unique(b.regions, "region")
    sources = unique(b.sources, "source")
    polities = unique(b.polities, "polity")
    records = unique(b.records, "record")
    unique(b.transitions, "transition")

    def check_sources(obj: object, refs: list[str]) -> None:
        if not refs:
            err(obj, "no source (FR-D11: at least one source is required)")
        for r in refs:
            if not is_wikipedia(r) and not is_wikidata(r) and r not in sources:
                err(obj, f"unknown source {r!r}")

    # regions: parents exist, no cycles
    for r in b.regions:
        if r.parent and r.parent not in regions:
            err(r, f"unknown parent region {r.parent!r}")
        seen, cur = set(), r
        while cur and cur.parent:
            if cur.id in seen:
                err(r, "region hierarchy has a cycle")
                break
            seen.add(cur.id)
            cur = regions.get(cur.parent)

    # polities
    life: dict[str, tuple[dates.FuzzyDate | None, dates.FuzzyDate | None]] = {}
    for p in b.polities:
        start = parse(p, p.start, "start")
        end = parse(p, p.end, "end")
        life[p.id] = (start, end)
        if start and end and start.earliest > end.latest:
            err(p, "start is after end")
        for n in [*p.names, *p.capitals]:
            parse(p, n.start, f"{n.name} start")
            parse(p, n.end, f"{n.name} end")
        for m in p.member_of:
            if m.parent not in polities:
                err(p, f"member_of unknown polity {m.parent!r}")
            parse(p, m.start, "member_of start")
            parse(p, m.end, "member_of end")
        check_sources(p, p.sources)

    def alive(pid: str, d: dates.FuzzyDate) -> bool:
        start, end = life.get(pid, (None, None))
        if start and d.latest + YEAR < start.earliest:
            return False
        return not (end and d.earliest - YEAR > end.latest)

    # control rows
    by_region: dict[str, list[tuple[object, dates.FuzzyDate, dates.FuzzyDate]]] = defaultdict(list)
    has_control: set[str] = set()
    for c in b.control:
        if c.polity not in polities:
            err(c, f"unknown polity {c.polity!r}")
        if c.region not in regions:
            err(c, f"unknown region {c.region!r}")
        if c.overlord and c.overlord not in polities:
            err(c, f"unknown overlord {c.overlord!r}")
        if c.relation in (Relation.vassal, Relation.protectorate) and not c.overlord:
            warn(c, f"{c.relation} control without overlord")
        check_sources(c, c.sources)
        s, e = parse(c, c.start, "start"), parse(c, c.end, "end")
        if not (s and e):
            continue
        if s.earliest > e.latest:
            err(c, "start is after end")
        has_control.add(c.polity)
        if c.polity in life and (not alive(c.polity, s) or not alive(c.polity, e)):
            warn(c, f"control of {c.region} by {c.polity} falls outside the polity's lifespan")
        if c.relation == Relation.direct:
            by_region[c.region].append((c, s, e))

    # overlapping direct control: flag, don't block (FR-D7)
    for region, rows in by_region.items():
        for (c1, s1, e1), (c2, s2, e2) in combinations(rows, 2):
            lo, hi = max(s1.latest, s2.latest), min(e1.earliest, e2.earliest)
            if hi - lo < YEAR:  # touching or overlapping only within uncertainty
                continue
            if c1.share is not None and c2.share is not None:  # type: ignore[attr-defined]
                continue  # partial rows; totals are checked below
            if c1.polity == c2.polity:  # type: ignore[attr-defined]
                warn(c2, f"overlaps another direct row of the same polity ({where(c1)})")
            else:
                warn(
                    c2,
                    f"direct control of {region} overlaps {c1.polity} ({where(c1)}) "  # type: ignore[attr-defined]
                    "and at least one row has no share",
                )
    # total share of direct control per region over time
    for region, rows in by_region.items():
        points = sorted({s.latest for _, s, _ in rows} | {e.earliest for _, _, e in rows})
        for t in points:
            active = [c for c, s, e in rows if s.latest <= t < e.earliest]
            total = sum(c.share or 0 for c in active)  # type: ignore[attr-defined]
            if total > 1 + SHARE_TOLERANCE:
                y = dates.jdn_to_civil(t)[0]
                names = ", ".join(f"{c.polity}={c.share}" for c in active)  # type: ignore[attr-defined]
                issues.append(
                    Issue("warning", f"control.yaml [{region}]",
                          f"direct shares sum to {total:.2f} in {dates.format_year(y)}: {names}")
                )
                break

    for p in b.polities:
        is_parent = any(m.parent == p.id for q in b.polities for m in q.member_of)
        if p.id not in has_control and not is_parent:
            warn(p, "polity has no control rows")

    # transitions
    for t in b.transitions:
        d = parse(t, t.date, "date")
        check_sources(t, t.sources)
        if t.record and t.record not in records:
            err(t, f"unknown record {t.record!r}")
        if not t.participants:
            err(t, "transition has no participants")
        names = {p.polity for p in t.participants}
        for f in t.flows:
            for pid in (f.source, f.target):
                if pid not in names:
                    err(t, f"flow refers to {pid!r}, which is not a participant")
        for part in t.participants:
            if part.polity not in polities:
                err(t, f"unknown participant {part.polity!r}")
                continue
            for r in part.regions:
                if r not in regions:
                    err(t, f"unknown region {r!r}")
            if not d:
                continue
            start, end = life[part.polity]
            if part.role == Role.ends and (end is None or not _overlaps(end, d)):
                warn(t, f"{part.polity} 'ends' here but its lifespan ends "
                        f"{end.text if end else 'never'}")
            elif part.role == Role.new and (start is None or not _overlaps(start, d)):
                warn(t, f"{part.polity} is 'new' here but its lifespan starts "
                        f"{start.text if start else '?'}")
            elif part.role in (Role.continues, Role.gains, Role.cedes) and not alive(part.polity, d):
                warn(t, f"{part.polity} '{part.role}' here but does not exist at {d.text}")

    for c in b.continuity:
        for pid in (c.source, c.target):
            if pid not in polities:
                err(c, f"unknown polity {pid!r}")
        check_sources(c, c.sources)

    # derived rows: references only (overlaps between sources are expected, FR-G2)
    derived_ids = {p.id for p in b.derived_polities}
    for p in b.derived_polities:
        if p.id in polities:
            err(p, f"derived polity id {p.id!r} clashes with a curated polity")
        check_sources(p, p.sources)
    for c in b.derived_control:
        if c.polity not in polities and c.polity not in derived_ids:
            err(c, f"unknown polity {c.polity!r}")
        if c.region not in regions:
            err(c, f"unknown region {c.region!r}")
        check_sources(c, c.sources)
        s, e = parse(c, c.start, "start"), parse(c, c.end, "end")
        if s and e and s.earliest > e.latest:
            err(c, "start is after end")

    # records
    for r in b.records:
        for reg in r.regions:
            if reg not in regions:
                err(r, f"unknown region {reg!r}")
        for cat in r.categories:
            if cat not in categories:
                err(r, f"unknown category {cat!r}")
        for ref in [*([r.part_of] if r.part_of else []), *r.caused_by, *r.related]:
            if ref not in records:
                err(r, f"unknown related record {ref!r}")
        check_sources(r, r.sources)
        if r.date:
            parse(r, r.date, "date")
        else:
            s, e = parse(r, r.start, "start"), parse(r, r.end, "end")
            if s and e and s.earliest > e.latest:
                err(r, f"start ({s.text}) is after end ({e.text})")
        if r.location:
            lat, lon = r.location
            if not (-90 <= lat <= 90 and -180 <= lon <= 180):
                err(r, "location out of range")

    return issues
