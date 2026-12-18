"""Wikipedia/Wikidata enrichment.

For every ``wp:`` source reference, fetch from the public APIs:
  * whether the article exists (and where it redirects)
  * its Wikidata item id (QID)
  * a short lead extract, shown in the viewer as a summary
  * the number of language Wikipedias with an article (sitelinks), a first
    popularity signal for importance_computed (FR-P12)

Results are cached in data/cache/wikipedia.json (committed) so builds are
reproducible and offline. The cache is saved after every batch, so an
interrupted run resumes where it stopped.
"""

from __future__ import annotations

import json
import re
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

from .load import Bundle
from .sources import is_wikipedia, wp_title

WP_API = "https://en.wikipedia.org/w/api.php"
WD_API = "https://www.wikidata.org/w/api.php"
HEADERS = {"User-Agent": "histoview-poc/0.1 (personal research prototype)"}
PAUSE = 1.0  # seconds between requests
NON_LANGUAGE_WIKIS = {
    "commonswiki", "specieswiki", "metawiki", "wikidatawiki", "mediawikiwiki",
    "sourceswiki", "wikimaniawiki", "outreachwiki", "incubatorwiki", "wikifunctionswiki",
}
_LANG_WIKI = re.compile(r"^[a-z_]+wiki$")


def _get(url: str, params: dict[str, str], retries: int = 5) -> dict:
    req = urllib.request.Request(url + "?" + urllib.parse.urlencode(params), headers=HEADERS)
    delay = 5.0
    for attempt in range(retries):
        try:
            with urllib.request.urlopen(req, timeout=30) as resp:
                return json.loads(resp.read())
        except urllib.error.HTTPError as e:
            if e.code not in (429, 503) or attempt == retries - 1:
                raise
            wait = float(e.headers.get("Retry-After") or delay)
            print(f"  HTTP {e.code}; waiting {wait:.0f}s")
            time.sleep(wait)
            delay *= 2
    raise RuntimeError("unreachable")


def all_wp_titles(b: Bundle) -> list[str]:
    refs: set[str] = set()
    for group in (b.records, b.polities, b.control, b.transitions, b.continuity):
        for item in group:
            refs.update(r for r in item.sources if is_wikipedia(r))
    return sorted(wp_title(r) for r in refs)


def load_cache(path: Path) -> dict[str, dict]:
    if path.exists():
        return json.loads(path.read_text(encoding="utf-8"))
    return {}


def _save(cache: dict[str, dict], path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(dict(sorted(cache.items())), ensure_ascii=False, indent=1) + "\n",
        encoding="utf-8",
    )


def _chunks(xs: list[str], n: int):
    for i in range(0, len(xs), n):
        yield xs[i : i + n]


def enrich(b: Bundle, cache_path: Path, *, refresh: bool = False) -> dict[str, dict]:
    cache = {} if refresh else load_cache(cache_path)
    todo = [t for t in all_wp_titles(b) if t not in cache]
    if todo:
        print(f"fetching {len(todo)} Wikipedia articles…")
    for batch in _chunks(todo, 20):  # exintro extracts are limited to 20 per request
        q = _get(WP_API, {
            "action": "query", "format": "json", "formatversion": "2",
            "titles": "|".join(batch), "redirects": "1",
            "prop": "pageprops|extracts", "ppprop": "wikibase_item",
            "exintro": "1", "explaintext": "1", "exsentences": "3", "exlimit": "20",
        })["query"]
        # map requested title -> final title through normalization and redirects
        final = {t: t for t in batch}
        for step in ("normalized", "redirects"):
            for m in q.get(step, []):
                for k, v in final.items():
                    if v == m["from"]:
                        final[k] = m["to"]
        pages = {p["title"]: p for p in q.get("pages", [])}
        for t in batch:
            p = pages.get(final[t], {})
            cache[t] = {
                "title": final[t],
                "missing": bool(p.get("missing", False)) or not p,
                "qid": p.get("pageprops", {}).get("wikibase_item"),
                "extract": (p.get("extract") or "").strip() or None,
                "sitelinks": None,
            }
        _save(cache, cache_path)
        time.sleep(PAUSE)

    need = sorted({v["qid"] for v in cache.values() if v["qid"] and v["sitelinks"] is None})
    if need:
        print(f"fetching sitelink counts for {len(need)} Wikidata items…")
    for batch in _chunks(need, 50):
        data = _get(WD_API, {
            "action": "wbgetentities", "format": "json",
            "ids": "|".join(batch), "props": "sitelinks",
        })
        counts = {
            qid: sum(1 for k in ent.get("sitelinks", {})
                     if _LANG_WIKI.match(k) and k not in NON_LANGUAGE_WIKIS)
            for qid, ent in data.get("entities", {}).items()
        }
        for v in cache.values():
            if v["qid"] in counts:
                v["sitelinks"] = counts[v["qid"]]
        _save(cache, cache_path)
        time.sleep(PAUSE)

    missing = sorted(t for t, v in cache.items() if v["missing"])
    for t in missing:
        print(f"MISSING  wp:{t.replace(' ', '_')}")
    print(f"{len(cache)} articles cached, {len(missing)} missing")
    return cache
