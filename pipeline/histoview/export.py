"""Build the viewer dataset (Phase 0 stand-in for the tile export, FR-P6)."""

from __future__ import annotations

import datetime as _dt
import hashlib
import json
import math
from pathlib import Path

from . import dates
from .lineage import flows_for
from .load import Bundle
from .models import (
    Category,
    Continuity,
    Control,
    Dataset,
    FuzzyDate,
    HistoryRecord,
    Importance,
    Origin,
    Participant,
    Polity,
    PolityMembership,
    RecordLink,
    RecordRelation,
    Region,
    Source,
    TimedValue,
    Transition,
)
from .sources import (
    WD_LICENSE,
    WP_LICENSE,
    is_wikidata,
    is_wikipedia,
    wd_qid,
    wd_url,
    wp_title,
    wp_url,
)
from .wikidata import sitelinks_importance

DEFAULT_IMPORTANCE = 30
DEFAULT_RANGE = ("1300", "1800")

# Muted, distinguishable polity colors; picked deterministically per polity id.
POLITY_PALETTE = [
    "#4e79a7", "#f28e2b", "#e15759", "#76b7b2", "#59a14f", "#edc948", "#b07aa1",
    "#ff9da7", "#9c755f", "#86bcb6", "#d37295", "#a0cbe8", "#8cd17d", "#b6992d",
    "#499894", "#f1ce63", "#79706e", "#d4a6c8", "#fabfd2", "#ffbe7d",
]


def assign_colors(b: Bundle) -> dict[str, str]:
    """Give polities that appear in the same region at overlapping times
    different colors (greedy graph coloring), so bands in a lane stay apart."""
    spans: dict[str, list[tuple[str, int, int]]] = {}
    for c in [*b.control, *b.derived_control]:
        s, e = dates.parse(c.start), dates.parse(c.end)
        spans.setdefault(c.polity, []).append((c.region, s.earliest, e.latest))
    margin = 50 * 366
    conflicts: dict[str, set[str]] = {p.id: set() for p in [*b.polities, *b.derived_polities]}
    ids = list(spans)
    for i, a in enumerate(ids):
        for bb in ids[i + 1 :]:
            if any(
                ra == rb and sa - margin <= eb and sb - margin <= ea
                for ra, sa, ea in spans[a]
                for rb, sb, eb in spans[bb]
            ):
                conflicts[a].add(bb)
                conflicts[bb].add(a)
    for p in [*b.polities, *b.derived_polities]:  # members and their parent should differ too
        for m in p.member_of:
            conflicts[p.id].add(m.parent)
            conflicts.setdefault(m.parent, set()).add(p.id)
    colors: dict[str, str] = {p.id: p.color for p in [*b.polities, *b.derived_polities] if p.color}
    order = sorted(conflicts, key=lambda pid: (-len(conflicts[pid]), pid))
    for pid in order:
        if pid in colors:
            continue
        used = {colors[o] for o in conflicts[pid] if o in colors}
        start = int(hashlib.sha1(pid.encode()).hexdigest(), 16) % len(POLITY_PALETTE)
        for k in range(len(POLITY_PALETTE)):
            cand = POLITY_PALETTE[(start + k) % len(POLITY_PALETTE)]
            if cand not in used:
                colors[pid] = cand
                break
        else:
            colors[pid] = POLITY_PALETTE[start]
    return colors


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


def build(b: Bundle, cache: dict[str, dict], wd_cache: dict[str, dict] | None = None) -> Dataset:
    wd_cache = wd_cache or {}
    max_links = max((v["sitelinks"] or 0 for v in cache.values()), default=0)
    colors = assign_colors(b)

    def importance(override: int | None, refs: list[str]) -> Importance:
        computed = computed_importance(cache, refs, max_links)
        eff = override if override is not None else computed
        return Importance(
            computed=computed,
            override=override,
            effective=eff if eff is not None else DEFAULT_IMPORTANCE,
        )

    def record_importance(r) -> Importance:
        imp = importance(r.importance, r.sources)
        if imp.computed is None and r.qid and (e := wd_cache.get(r.qid)):
            computed = sitelinks_importance(e.get("sitelinks") or 0, max_links)
            eff = r.importance if r.importance is not None else computed
            imp = Importance(computed=computed, override=r.importance,
                             effective=eff if eff is not None else DEFAULT_IMPORTANCE)
        return imp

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
    groups = (b.records, b.polities, b.control, b.transitions, b.continuity,
              b.derived_polities, b.derived_control)
    for group in groups:
        for item in group:
            for ref in item.sources:
                if is_wikidata(ref) and ref not in srcs:
                    q = wd_qid(ref)
                    label = (wd_cache.get(q) or {}).get("label") or q
                    srcs[ref] = Source(id=ref, title=f"Wikidata: {label}", url=wd_url(q),
                                       license=WD_LICENSE, wikidata=q)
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
            color=colors[p.id],
            importance=importance(p.importance, p.sources),
            sources=p.sources,
        )
        for p in [*b.polities, *b.derived_polities]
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
    ] + [
        Control(
            id=f"d{i}",
            polity=c.polity,
            region=c.region,
            relation=c.relation,
            start=FuzzyDate.of(c.start),
            end=FuzzyDate.of(c.end),
            overlord=c.overlord,
            share=c.share,
            origin=Origin.derived,
            sources=c.sources,
            note=c.note,
        )
        for i, c in enumerate(b.derived_control)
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
            if c.origin == Origin.manual and c.polity in pids and c.start.earliest <= d.latest and d.earliest <= c.end.latest:
                regs.append(c.region)
        transitions.append(
            Transition(
                id=t.id, type=t.type, date=d, title=t.title,
                participants=[
                    Participant(polity=p.polity, side=p.side, role=p.role, regions=p.regions)
                    for p in t.participants
                ],
                flows=flows_for(t),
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
            HistoryRecord(
                id=r.id, kind=kind, title=r.title, description=r.description,
                summary=summary(r.sources),
                start=start, end=end, regions=r.regions,
                categories=r.categories, primary_category=r.categories[0],
                importance=record_importance(r), sources=r.sources,
                location=r.location, relations=rel, status=r.status, qid=r.qid,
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
    out.write_text(ds.model_dump_json(), encoding="utf-8")


def _tidy_schema(node: object, *, in_properties: bool = False) -> object:
    """Make the Pydantic schema friendlier to TypeScript generators: drop
    per-field titles (which become noisy type aliases) and express tuples as
    draft-07 ``items`` arrays."""
    if isinstance(node, list):
        return [_tidy_schema(x) for x in node]
    if not isinstance(node, dict):
        return node
    out = {}
    for k, v in node.items():
        if k == "title" and in_properties:
            continue
        if k == "prefixItems":
            out["items"] = [_tidy_schema(x) for x in v]
            out["additionalItems"] = False
            continue
        if k == "properties":
            out[k] = {name: _tidy_schema(sub, in_properties=True) for name, sub in v.items()}
            continue
        out[k] = _tidy_schema(v, in_properties=in_properties and k in ("anyOf", "items"))
    return out


def write_schema(out: Path) -> None:
    out.parent.mkdir(parents=True, exist_ok=True)
    schema = _tidy_schema(Dataset.model_json_schema(mode="serialization"))
    out.write_text(json.dumps(schema, indent=2) + "\n", encoding="utf-8")
