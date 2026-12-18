"""Build the viewer dataset (Phase 0 stand-in for the tile export, FR-P6)."""

from __future__ import annotations

import datetime as _dt
import hashlib
import json
import math
from pathlib import Path

from . import dates
from .load import Bundle
from .models import (
    Category,
    Continuity,
    Control,
    Dataset,
    FuzzyDate,
    Importance,
    Origin,
    Participant,
    Polity,
    PolityMembership,
    Record,
    RecordLink,
    RecordRelation,
    Region,
    Source,
    TimedValue,
    Transition,
)
from .sources import WP_LICENSE, is_wikipedia, wp_title, wp_url

DEFAULT_IMPORTANCE = 30
DEFAULT_RANGE = ("1300", "1800")

# Muted, distinguishable polity colors; picked deterministically per polity id.
POLITY_PALETTE = [
    "#4e79a7", "#f28e2b", "#e15759", "#76b7b2", "#59a14f", "#edc948", "#b07aa1",
    "#ff9da7", "#9c755f", "#86bcb6", "#d37295", "#a0cbe8", "#8cd17d", "#b6992d",
    "#499894", "#f1ce63", "#79706e", "#d4a6c8", "#fabfd2", "#ffbe7d",
]


def _color_for(pid: str) -> str:
    h = int(hashlib.sha1(pid.encode()).hexdigest(), 16)
    return POLITY_PALETTE[h % len(POLITY_PALETTE)]


def _fd(text: str | None) -> FuzzyDate | None:
    return FuzzyDate.of(text) if text else None


def computed_importance(cache: dict[str, dict], refs: list[str], max_links: int) -> int | None:
    """FR-P12, first cut: log-scaled count of language Wikipedias, 0-100.
    Not yet normalized per era/region (open question 4)."""
    links = [
        cache[wp_title(r)]["sitelinks"]
        for r in refs
        if is_wikipedia(r) and wp_title(r) in cache and cache[wp_title(r)]["sitelinks"]
    ]
    if not links or max_links <= 0:
        return None
    return round(100 * math.log1p(max(links)) / math.log1p(max_links))


def build(b: Bundle, cache: dict[str, dict]) -> Dataset:
    max_links = max((v["sitelinks"] or 0 for v in cache.values()), default=0)

    def importance(override: int | None, refs: list[str]) -> Importance:
        computed = computed_importance(cache, refs, max_links)
        eff = override if override is not None else computed
        return Importance(
            computed=computed,
            override=override,
            effective=eff if eff is not None else DEFAULT_IMPORTANCE,
        )

    def summary(refs: list[str]) -> str | None:
        for r in refs:
            if is_wikipedia(r) and (c := cache.get(wp_title(r))) and c.get("extract"):
                return c["extract"]
        return None

    # regions with children/depth
    children: dict[str, list[str]] = {r.id: [] for r in b.regions}
    for r in b.regions:
        if r.parent:
            children[r.parent].append(r.id)
    by_id = {r.id: r for r in b.regions}

    def depth(rid: str) -> int:
        d, cur = 0, by_id[rid]
        while cur.parent:
            d, cur = d + 1, by_id[cur.parent]
        return d

    regions = [
        Region(id=r.id, name=r.name, parent=r.parent, children=children[r.id], depth=depth(r.id))
        for r in b.regions
    ]

    # sources: explicit ones plus every wp: shorthand in use
    srcs = {
        s.id: Source(id=s.id, title=s.title, url=s.url, license=s.license) for s in b.sources
    }
    for group in (b.records, b.polities, b.control, b.transitions, b.continuity):
        for item in group:
            for ref in item.sources:
                if is_wikipedia(ref) and ref not in srcs:
                    title = wp_title(ref)
                    c = cache.get(title, {})
                    final = c.get("title", title)
                    srcs[ref] = Source(
                        id=ref, title=f"Wikipedia: {final}", url=wp_url(final),
                        license=WP_LICENSE, wikidata=c.get("qid"),
                    )

    polities = [
        Polity(
            id=p.id,
            name=p.name,
            names=[TimedValue(value=n.name, start=_fd(n.start), end=_fd(n.end)) for n in p.names],
            start=FuzzyDate.of(p.start),
            end=_fd(p.end),
            government=p.government,
            capitals=[
                TimedValue(value=n.name, start=_fd(n.start), end=_fd(n.end)) for n in p.capitals
            ],
            member_of=[
                PolityMembership(parent=m.parent, start=_fd(m.start), end=_fd(m.end))
                for m in p.member_of
            ],
            color=p.color or _color_for(p.id),
            importance=importance(p.importance, p.sources),
            sources=p.sources,
        )
        for p in b.polities
    ]

    control = [
        Control(
            id=f"c{i}",
            polity=c.polity,
            region=c.region,
            relation=c.relation,
            start=FuzzyDate.of(c.start),
            end=FuzzyDate.of(c.end),
            overlord=c.overlord,
            share=c.share,
            origin=Origin.manual,
            sources=c.sources,
            note=c.note,
        )
        for i, c in enumerate(b.control)
    ]

    # Draw each transition in the regions it names, plus regions where any
    # participant held direct control at that moment.
    transitions = []
    for t in b.transitions:
        d = FuzzyDate.of(t.date)
        regs: list[str] = []
        for p in t.participants:
            regs.extend(p.regions)
        pids = {p.polity for p in t.participants}
        for c in control:
            if c.polity in pids and c.start.earliest <= d.latest and d.earliest <= c.end.latest:
                regs.append(c.region)
        transitions.append(
            Transition(
                id=t.id, type=t.type, date=d, title=t.title,
                participants=[
                    Participant(polity=p.polity, side=p.side, role=p.role, regions=p.regions)
                    for p in t.participants
                ],
                regions=sorted(set(regs)),
                record=t.record,
                importance=importance(t.importance, t.sources),
                sources=t.sources,
            )
        )

    records = []
    for r in b.records:
        if r.date:
            start = end = FuzzyDate.of(r.date)
            kind = "event"
        else:
            start, end, kind = FuzzyDate.of(r.start), FuzzyDate.of(r.end), "span"  # type: ignore[arg-type]
        rel = [RecordRelation(type=RecordLink.part_of, target=r.part_of)] if r.part_of else []
        rel += [RecordRelation(type=RecordLink.caused_by, target=x) for x in r.caused_by]
        rel += [RecordRelation(type=RecordLink.related_to, target=x) for x in r.related]
        records.append(
            Record(
                id=r.id, kind=kind, title=r.title, description=r.description,
                summary=summary(r.sources), start=start, end=end, regions=r.regions,
                categories=r.categories, primary_category=r.categories[0],
                importance=importance(r.importance, r.sources), sources=r.sources,
                location=r.location, relations=rel,
            )
        )

    lo, hi = (dates.parse(x) for x in DEFAULT_RANGE)
    return Dataset(
        generated=_dt.datetime.now(_dt.UTC).isoformat(timespec="seconds"),
        time_range=(lo.earliest, hi.latest),
        categories=[Category(id=c.id, label=c.label, color=c.color) for c in b.categories],
        regions=regions,
        polities=polities,
        sources=sorted(srcs.values(), key=lambda s: s.id),
        records=records,
        control=control,
        transitions=transitions,
        continuity=[
            Continuity(source=c.source, target=c.target, type=c.type, sources=c.sources)
            for c in b.continuity
        ],
    )


def write(ds: Dataset, out: Path) -> None:
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(ds.model_dump_json(exclude_none=True), encoding="utf-8")


def write_schema(out: Path) -> None:
    out.parent.mkdir(parents=True, exist_ok=True)
    schema = Dataset.model_json_schema(mode="serialization")
    out.write_text(json.dumps(schema, indent=2) + "\n", encoding="utf-8")
