"""Cross-check curated records and polities against Wikidata.

Each curated item is matched to a Wikidata item through the Wikipedia article
it cites (QIDs come from the enrichment cache). Its dates are compared with
Wikidata's point in time / start and end time / inception and dissolution.

Findings fall into kinds:
  mismatch      the date ranges are two or more years apart: one of us is wrong
  minor         they are less than two years apart
  calendar      day-precision dates 8-13 days apart: a Julian/Gregorian mix-up
  imprecise     they overlap, but Wikidata is more precise than our date
  off_topic     the cited article is about a person, place or broader topic,
                so it has no matching dates (and skews computed importance)
  undated       the item is an event-like thing but has no dates on Wikidata
  agree         ranges overlap
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

from .dates import Precision, parse
from .load import Bundle
from .sources import is_wikipedia, wp_title
from .wikidata import WdDate, best, fetch_entities

# P31 classes that mean "this article is not about the event itself"
PERSON = {"Q5"}
PLACE = {
    "Q515", "Q1549591", "Q5119", "Q486972", "Q1637706", "Q200250", "Q1093829", "Q3957",
    "Q15284", "Q532", "Q2616791", "Q7930989", "Q1907114", "Q174844", "Q1187811",
}

KINDS = ("mismatch", "minor", "calendar", "imprecise", "off_topic", "undated", "agree")
SLACK = 2  # days: inclusive/exclusive end conventions


@dataclass
class Finding:
    kind: str
    what: str  # "record" or "polity"
    id: str
    title: str
    qid: str
    field: str = ""
    ours: str = ""
    theirs: str = ""
    diff_years: float = 0.0
    note: str = ""


@dataclass
class Report:
    findings: list[Finding] = field(default_factory=list)
    unmatched: list[tuple[str, str]] = field(default_factory=list)  # (id, why)

    def of(self, kind: str) -> list[Finding]:
        return [f for f in self.findings if f.kind == kind]


def _qid_for(sources: list[str], wp_cache: dict[str, dict]) -> str | None:
    for r in sources:
        if is_wikipedia(r) and (c := wp_cache.get(wp_title(r))) and c.get("qid"):
            return c["qid"]
    return None


def _years(days: float) -> float:
    return round(days / 365.2425, 1)


def _compare(lo: int, hi: int, prec: Precision, t_lo: int, t_hi: int, t_prec: Precision) -> tuple[str, float]:
    """Compare our [lo, hi] with Wikidata's [t_lo, t_hi]; return (kind, gap in years)."""
    if t_hi < lo - SLACK or t_lo > hi + SLACK:
        gap = lo - t_hi if t_hi < lo else t_lo - hi
        if prec == Precision.day and t_prec == Precision.day and 8 <= gap <= 13:
            return "calendar", _years(gap)
        return ("mismatch" if gap >= 2 * 365 else "minor"), _years(gap)
    if (t_hi - t_lo) < (hi - lo) and t_prec in (Precision.day, Precision.month):
        return "imprecise", 0.0
    return "agree", 0.0


def _fmt(d: WdDate | None) -> str:
    return d.text if d else "—"


def _classes_note(ent: dict) -> str | None:
    cls = set(ent.get("P31", []))
    if cls & PERSON:
        return "Wikidata item is a person"
    if cls & PLACE:
        return "Wikidata item is a place"
    return None


def check(b: Bundle, wp_cache: dict[str, dict], wd_cache: dict[str, dict],
          wd_cache_path: Path | None) -> Report:
    rep = Report()
    targets: list[tuple[str, object, str]] = []
    for r in b.records:
        if getattr(r, "status", "curated") != "curated":
            continue
        if q := _qid_for(r.sources, wp_cache):
            targets.append(("record", r, q))
        else:
            rep.unmatched.append((r.id, "no Wikipedia source with a Wikidata item"))
    for p in b.polities:
        if q := _qid_for(p.sources, wp_cache):
            targets.append(("polity", p, q))
        else:
            rep.unmatched.append((p.id, "no Wikipedia source with a Wikidata item"))

    ents = fetch_entities([q for _, _, q in targets], wd_cache, wd_cache_path)

    for what, item, qid in targets:
        ent = ents.get(qid) or {}
        title = getattr(item, "title", None) or getattr(item, "name", "")
        base = {"what": what, "id": item.id, "title": title, "qid": qid}
        p585 = best(ent.get("P585"))
        p580, p582 = best(ent.get("P580")), best(ent.get("P582"))
        p571, p576 = best(ent.get("P571")), best(ent.get("P576"))
        if not any((p585, p580, p582, p571, p576)):
            note = _classes_note(ent)
            rep.findings.append(Finding(kind="off_topic" if note else "undated", note=note or
                                        f"no dates on {ent.get('label') or qid}", **base))
            continue
        note = _classes_note(ent)
        if note and what == "record":
            # a person's birth/death or a city's founding is not the record's date
            rep.findings.append(Finding(kind="off_topic", note=note, **base))
            continue

        # (field, our text, their [lo, hi], their precision, their text, property)
        pairs: list[tuple[str, str, int, int, Precision, str, str]] = []

        def add(fld: str, ours_text: str | None, lo: WdDate | None, hi: WdDate | None,
                prop: str, pairs: list = pairs) -> None:
            if not ours_text or (lo is None and hi is None):
                return
            t_lo = lo.earliest if lo else -(10**9)
            t_hi = hi.latest if hi else 10**9
            prec = (lo or hi).precision if (lo is None or hi is None) else max(
                lo.precision, hi.precision, key=lambda p: list(Precision).index(p))
            text = lo.text if lo is hi else f"{_fmt(lo)} – {_fmt(hi)}"
            pairs.append((fld, ours_text, t_lo, t_hi, prec, text, prop))

        if what == "record" and item.date:
            # an event: inside Wikidata's point, period, or (for foundings) inception
            if p585:
                add("date", item.date, p585, p585, "P585")
            elif p580 or p582:
                add("date", item.date, p580, p582, "P580–P582")
            elif p571:
                add("date", item.date, p571, p571, "P571")
        elif what == "record":
            if p580 or p582:
                add("start", item.start, p580, p580, "P580")
                add("end", item.end, p582, p582, "P582")
            elif p585:
                # Wikidata models it as a single date: it should fall in our span
                pairs.append(("span", f"{item.start}/{item.end}", p585.earliest, p585.latest,
                              p585.precision, p585.text, "P585"))
            elif p571 or p576:
                add("start", item.start, p571, p571, "P571")
                add("end", item.end, p576, p576, "P576")
        else:
            s_, e_ = (p571, p576) if (p571 or p576) else (p580, p582)
            add("start", item.start, s_, s_, "P571/P580")
            if item.end:
                add("end", item.end, e_, e_, "P576/P582")

        worst: Finding | None = None
        for fld, ours_text, t_lo, t_hi, t_prec, t_text, prop in pairs:
            if fld == "span":
                a_, b_ = parse(item.start), parse(item.end)
                lo, hi, prec, ours_label = a_.earliest, b_.latest, Precision.year, f"{a_.text} – {b_.text}"
            else:
                o = parse(ours_text)
                lo, hi, prec, ours_label = o.earliest, o.latest, o.precision, o.text
            kind, gap = _compare(lo, hi, prec, t_lo, t_hi, t_prec)
            f = Finding(kind=kind, field=fld, ours=ours_label, theirs=t_text, diff_years=gap,
                        note=prop, **base)
            if worst is None or KINDS.index(kind) < KINDS.index(worst.kind):
                worst = f
        if worst:
            rep.findings.append(worst)
    return rep


def to_markdown(rep: Report) -> str:
    def link(q: str) -> str:
        return f"[{q}](https://www.wikidata.org/wiki/{q})"

    counts = {k: len(rep.of(k)) for k in KINDS}
    total = sum(counts.values())
    lines = [
        "# Wikidata cross-check",
        "",
        "Generated by `histoview wd-check`. Each curated record and polity is matched to",
        "Wikidata through the Wikipedia article it cites, and its dates are compared with",
        "Wikidata's (point in time; start/end time; inception/dissolution).",
        "",
        f"Checked **{total}** items; {len(rep.unmatched)} had no Wikidata match.",
        "",
        "| Result | Count | Meaning |",
        "|---|---:|---|",
        f"| Agree | {counts['agree']} | date ranges overlap |",
        f"| Wikidata more precise | {counts['imprecise']} | ranges overlap; Wikidata has a day or month where we have less |",
        f"| **Mismatch** | {counts['mismatch']} | two or more years apart |",
        f"| Minor | {counts['minor']} | apart by less than two years |",
        f"| Calendar | {counts['calendar']} | day dates 8–13 days apart: Julian/Gregorian mix-up on one side |",
        f"| Cited article off-topic | {counts['off_topic']} | the article is about a person or place, not the event |",
        f"| Undated on Wikidata | {counts['undated']} | nothing to compare |",
        "",
    ]
    sections = [
        ("mismatch", "Mismatches", "Sorted by size of the gap."),
        ("minor", "Minor differences", "Less than two years apart; often a different convention for when something started or ended."),
        ("calendar", "Calendar differences", "Usually the Wikidata value carries the wrong calendar model, or ours does."),
        ("imprecise", "Wikidata is more precise", "Candidates for tightening our dates."),
    ]
    for kind, head, blurb in sections:
        items = sorted(rep.of(kind), key=lambda f: -f.diff_years)
        if not items:
            continue
        lines += [f"## {head}", "", blurb, "",
                  "| Item | Field | Ours | Wikidata | Gap (yr) | Item |", "|---|---|---|---|---:|---|"]
        for f in items:
            lines.append(f"| {f.what} `{f.id}`: {f.title} | {f.field} | {f.ours} | {f.theirs} "
                         f"| {f.diff_years:g} | {link(f.qid)} {f.note} |")
        lines.append("")
    off = rep.of("off_topic") + rep.of("undated")
    if off:
        lines += ["## No comparable dates", "",
                  "The cited article is about something other than the record (a person, a",
                  "place or a broader topic). These records need an article about the event",
                  "itself, both for checking and for computed importance (FR-P12).", "",
                  "| Item | Wikidata | Why |", "|---|---|---|"]
        for f in sorted(off, key=lambda f: f.id):
            lines.append(f"| {f.what} `{f.id}`: {f.title} | {link(f.qid)} | {f.note} |")
        lines.append("")
    return "\n".join(lines)

