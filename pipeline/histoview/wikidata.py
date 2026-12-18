"""Wikidata access: SPARQL queries, entity fetches with a compact cache, and
conversion of Wikidata time values into our fuzzy dates.

Wikidata (CC0) is used two ways:
  * cross-checking the curated data (crosscheck.py)
  * importing candidate events for review (wdimport.py)

Time values are read from the entity JSON, not from SPARQL: the JSON keeps the
calendar model (Julian or Gregorian) and the precision exactly as entered,
while SPARQL normalises everything to Gregorian.
"""

from __future__ import annotations

import json
import math
import time
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass
from pathlib import Path

from .dates import (
    GREGORIAN_START_JDN,
    Precision,
    gregorian_to_jdn,
    jdn_to_civil,
    jdn_to_julian,
    julian_to_jdn,
    parse,
    year_end,
    year_start,
)

API = "https://www.wikidata.org/w/api.php"
SPARQL = "https://query.wikidata.org/sparql"
from .sources import USER_AGENT

HEADERS = {"User-Agent": USER_AGENT}
PAUSE = 1.0
MAX_WAIT = 120  # seconds; longer rate-limit waits abort instead

JULIAN = "http://www.wikidata.org/entity/Q1985786"
CIRCA = "Q5727902"

# Properties kept in the compact cache
DATE_PROPS = ("P585", "P580", "P582", "P571", "P576", "P569", "P570")
ITEM_PROPS = ("P31", "P361", "P17", "P710", "P276")


# --- HTTP -----------------------------------------------------------------------


def _request(url: str, params: dict[str, str], *, accept: str | None = None,
             retries: int = 6, timeout: int = 120) -> dict:
    headers = dict(HEADERS)
    if accept:
        headers["Accept"] = accept
    req = urllib.request.Request(url + "?" + urllib.parse.urlencode(params), headers=headers)
    delay = 5.0
    for attempt in range(retries):
        try:
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                return json.loads(resp.read())
        except urllib.error.HTTPError as e:
            if e.code not in (429, 500, 502, 503, 504) or attempt == retries - 1:
                raise
            wait = float(e.headers.get("Retry-After") or delay)
            if wait > MAX_WAIT:
                raise SystemExit(
                    f"Wikidata asks us to wait {wait:.0f}s (HTTP {e.code}); try again later"
                ) from e
            print(f"  HTTP {e.code}; waiting {wait:.0f}s", flush=True)
            time.sleep(wait)
            delay *= 2
    raise RuntimeError("unreachable")


SPARQL_CACHE = Path(__file__).resolve().parents[2] / "data" / "cache" / "sparql"
SPARQL_TTL = 7 * 24 * 3600  # seconds


def sparql(query: str, *, cache: bool = True) -> list[dict[str, str]]:
    """Run a SPARQL query; return rows as {var: value}, entity URIs shortened to QIDs.
    Results are cached on disk for a week (data/cache/sparql/, not committed), so
    reruns do not count against the query service's rate limit."""
    import hashlib

    key = SPARQL_CACHE / (hashlib.sha256(query.encode()).hexdigest()[:20] + ".json")
    if cache and key.exists() and time.time() - key.stat().st_mtime < SPARQL_TTL:
        return json.loads(key.read_text(encoding="utf-8"))
    data = _request(SPARQL, {"query": query, "format": "json"},
                    accept="application/sparql-results+json")
    rows = []
    for b in data["results"]["bindings"]:
        row = {}
        for k, v in b.items():
            val = v["value"]
            if v["type"] == "uri" and val.startswith("http://www.wikidata.org/entity/"):
                val = val.rsplit("/", 1)[1]
            row[k] = val
        rows.append(row)
    if cache:
        SPARQL_CACHE.mkdir(parents=True, exist_ok=True)
        key.write_text(json.dumps(rows), encoding="utf-8")
    time.sleep(PAUSE)
    return rows


# --- compact entity cache ------------------------------------------------------


def load_cache(path: Path) -> dict[str, dict]:
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}


def save_cache(cache: dict[str, dict], path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(dict(sorted(cache.items())), ensure_ascii=False, indent=0, sort_keys=True) + "\n",
        encoding="utf-8",
    )


def _compact(ent: dict) -> dict:
    claims = ent.get("claims", {})

    def item_values(p: str) -> list[str]:
        out = []
        for c in claims.get(p, []):
            if c.get("rank") == "deprecated":
                continue
            v = c["mainsnak"].get("datavalue", {}).get("value")
            if isinstance(v, dict) and "id" in v:
                out.append(v["id"])
        return out

    def time_values(p: str) -> list[dict]:
        out = []
        for c in claims.get(p, []):
            if c.get("rank") == "deprecated":
                continue
            v = c["mainsnak"].get("datavalue", {}).get("value")
            if not isinstance(v, dict) or "time" not in v:
                continue
            q = c.get("qualifiers", {})
            t = {"time": v["time"], "precision": v["precision"],
                 "julian": v.get("calendarmodel") == JULIAN}
            for qp, key in (("P1319", "earliest"), ("P1326", "latest")):
                for qq in q.get(qp, []):
                    qv = qq.get("datavalue", {}).get("value")
                    if isinstance(qv, dict) and "time" in qv:
                        t[key] = {"time": qv["time"], "precision": qv["precision"],
                                  "julian": qv.get("calendarmodel") == JULIAN}
            for qq in q.get("P1480", []):
                if qq.get("datavalue", {}).get("value", {}).get("id") == CIRCA:
                    t["circa"] = True
            if c.get("rank") == "preferred":
                t["preferred"] = True
            out.append(t)
        return out

    coords = None
    for c in claims.get("P625", []):
        v = c["mainsnak"].get("datavalue", {}).get("value")
        if isinstance(v, dict) and "latitude" in v:
            coords = [round(v["latitude"], 4), round(v["longitude"], 4)]
            break

    sl = ent.get("sitelinks", {})
    out = {
        "label": ent.get("labels", {}).get("en", {}).get("value"),
        "description": ent.get("descriptions", {}).get("en", {}).get("value"),
        "enwiki": sl.get("enwiki", {}).get("title"),
        "sitelinks": sum(1 for k in sl if k.endswith("wiki") and k not in (
            "commonswiki", "specieswiki", "metawiki", "wikidatawiki", "sourceswiki",
            "mediawikiwiki", "outreachwiki", "wikimaniawiki")),
        "coords": coords,
    }
    for p in ITEM_PROPS:
        if vals := item_values(p):
            out[p] = vals
    for p in DATE_PROPS:
        if vals := time_values(p):
            out[p] = vals
    return out


def fetch_entities(qids: list[str], cache: dict[str, dict], cache_path: Path | None = None,
                   *, refresh: bool = False) -> dict[str, dict]:
    """Fetch entities not yet cached (50 per request); return {qid: compact}."""
    todo = sorted({q for q in qids if refresh or q not in cache})
    for i in range(0, len(todo), 50):
        chunk = todo[i : i + 50]
        data = _request(API, {
            "action": "wbgetentities", "ids": "|".join(chunk), "format": "json",
            "props": "labels|descriptions|claims|sitelinks", "languages": "en",
        })
        for qid, ent in data.get("entities", {}).items():
            if "missing" in ent:
                cache[qid] = {"missing": True}
            else:
                # follow redirects: store under the id we asked for
                cache[qid] = _compact(ent)
        print(f"  entities {min(i + 50, len(todo))}/{len(todo)}", flush=True)
        if cache_path and (i // 50) % 10 == 9:
            save_cache(cache, cache_path)
        time.sleep(PAUSE)
    if cache_path and todo:
        save_cache(cache, cache_path)
    return {q: cache[q] for q in qids if q in cache}


# --- time values ------------------------------------------------------------------


@dataclass(frozen=True)
class WdDate:
    earliest: int
    latest: int
    precision: Precision
    text: str  # in our YAML date syntax, parseable by dates.parse


def _ymd(t: str) -> tuple[int, int, int]:
    sign = -1 if t.startswith("-") else 1
    y, m, d = t.lstrip("+-").split("T")[0].split("-")
    return sign * int(y), int(m), int(d)


def convert(v: dict) -> WdDate | None:
    """Wikidata time value (as stored by _compact) -> WdDate, or None if too vague
    (millennium or coarser). Wikidata BCE years are negative with no year 0."""
    y, m, d = _ymd(v["time"])
    p = v["precision"]
    if y < 0:
        out = _convert_bce(-y, m, d, p)
        if out is None:
            return None
    elif y == 0:
        return None
    elif p >= 11:
        if (y, m, d) < (1582, 10, 15):
            # Before the Gregorian reform the numerals are read as Julian whatever the
            # calendar model says: on Wikidata most such dates are tagged Gregorian but
            # copy the Julian dates the sources give (in the cross-check, every pre-1582
            # "calendar" difference had numerals identical to ours).
            j = julian_to_jdn(y, m, d)
        else:
            j = julian_to_jdn(y, m, d) if v.get("julian") else gregorian_to_jdn(y, m, d)
        # our convention: plain dates before 1582-10-15 are Julian; later ones Gregorian
        if j < GREGORIAN_START_JDN:
            jy, jm, jd = jdn_to_julian(j)
            text = f"{jy:04d}-{jm:02d}-{jd:02d}"
        elif v.get("julian"):
            text = f"{y:04d}-{m:02d}-{d:02d} OS"
        else:
            text = f"{y:04d}-{m:02d}-{d:02d}"
        out = WdDate(j, j, Precision.day, text)
    elif p == 10:
        f = parse(f"{y:04d}-{m:02d}")
        out = WdDate(f.earliest, f.latest, Precision.month, f"{y:04d}-{m:02d}")
    elif p == 9:
        out = WdDate(year_start(y), year_end(y), Precision.year, str(y))
    elif p == 8:
        y0 = y // 10 * 10
        out = WdDate(year_start(y0), year_end(y0 + 9), Precision.decade, f"{y0}s")
    elif p == 7:
        c = (y - 1) // 100  # 1401..1500 -> 14 -> 15th century
        n = c + 1
        suffix = "th" if 10 <= n % 100 <= 20 else {1: "st", 2: "nd", 3: "rd"}.get(n % 10, "th")
        out = WdDate(year_start(c * 100 + 1), year_end(c * 100 + 100), Precision.century,
                     f"{n}{suffix} century")
    else:
        return None

    lo, hi = v.get("earliest"), v.get("latest")
    if lo or hi:
        a = convert(lo) if lo else None
        b = convert(hi) if hi else None
        e = a.earliest if a else out.earliest
        l_ = b.latest if b else out.latest
        ya, yb = _year_of(e), _year_of(l_)
        if ya != yb and (ya > 0) == (yb > 0):
            text = f"{ya}/{yb}" if ya > 0 else f"{1 - ya}/{1 - yb} BCE"
            f = parse(text)
            return WdDate(min(f.earliest, out.earliest), max(f.latest, out.latest),
                          Precision.year, text)
    if v.get("circa"):
        yy = _year_of((out.earliest + out.latest) // 2)
        text = f"c. {yy}" if yy > 0 else f"c. {1 - yy} BCE"
        f = parse(text)
        return WdDate(f.earliest, f.latest, Precision.circa, text)
    return out


def _convert_bce(y: int, m: int, d: int, p: int) -> WdDate | None:
    """y is the BCE year (480 = 480 BCE)."""
    if p >= 11:
        text = f"{y}-{m:02d}-{d:02d} BCE"
    elif p == 10:
        text = f"{y}-{m:02d} BCE"
    elif p == 9:
        text = f"{y} BCE"
    elif p == 8:
        y0 = (y + 9) // 10 * 10  # 480s BCE = 489..480
        text = f"{y0 + 9}/{y0} BCE" if y0 else f"{y} BCE"
    elif p == 7:
        n = (y - 1) // 100 + 1
        suffix = "th" if 10 <= n % 100 <= 20 else {1: "st", 2: "nd", 3: "rd"}.get(n % 10, "th")
        text = f"{n}{suffix} century BCE"
    else:
        return None
    try:
        f = parse(text)
    except ValueError:
        return None
    return WdDate(f.earliest, f.latest, f.precision, text)


def _year_of(j: int) -> int:
    return jdn_to_civil(j)[0]


def best(values: list[dict] | None) -> WdDate | None:
    """The preferred (or first) convertible value of a date property."""
    if not values:
        return None
    ordered = sorted(values, key=lambda v: not v.get("preferred"))
    for v in ordered:
        if (d := convert(v)) is not None:
            return d
    return None


def interval(ent: dict, *, polity: bool = False) -> tuple[WdDate | None, WdDate | None, str]:
    """(start, end, props used) for an entity, or (None, None, '') if undated.
    Events: point in time, else start/end time. Polities: inception/dissolved,
    else start/end time."""
    if not polity and (p := best(ent.get("P585"))):
        return p, p, "P585"
    s, e = best(ent.get("P580")), best(ent.get("P582"))
    if s or e:
        return s, e, "P580/P582"
    s, e = best(ent.get("P571")), best(ent.get("P576"))
    if s or e:
        return s, e, "P571/P576"
    return None, None, ""


def sitelinks_importance(n: int, max_links: int) -> int | None:
    if not n or max_links <= 0:
        return None
    return min(100, round(100 * math.log1p(n) / math.log1p(max_links)))
