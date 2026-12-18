"""Command line: histoview {validate,enrich,export,schema,build}."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from .enrich import enrich, load_cache
from .export import build, write_schema, write_tiled
from .load import load
from .validate import validate

ROOT = Path(__file__).resolve().parents[2]
DATA = ROOT / "data"
CACHE = DATA / "cache" / "wikipedia.json"
WD_CACHE = DATA / "cache" / "wikidata.json"
REPORTS = ROOT / "reports"
OUT = ROOT / "viewer" / "static" / "data"
SCHEMA = ROOT / "schema" / "dataset.schema.json"


def _validate(quiet_warnings: bool = False) -> bool:
    b = load(DATA)
    issues = validate(b)
    errors = [i for i in issues if i.level == "error"]
    warnings = [i for i in issues if i.level == "warning"]
    for i in errors + ([] if quiet_warnings else warnings):
        print(i)
    print(
        f"{len(b.records)} records, {len(b.polities)} polities, {len(b.control)} control rows, "
        f"{len(b.transitions)} transitions, {len(b.regions)} regions — "
        f"{len(errors)} errors, {len(warnings)} warnings"
    )
    return not errors


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="histoview")
    sub = ap.add_subparsers(dest="cmd", required=True)
    v = sub.add_parser("validate", help="check data/ against the validation suite")
    v.add_argument("-q", "--quiet-warnings", action="store_true")
    e = sub.add_parser("enrich", help="fetch Wikipedia/Wikidata info for wp: sources")
    e.add_argument("--refresh", action="store_true", help="ignore the cache")
    x = sub.add_parser("export", help="write the viewer dataset")
    x.add_argument("--out", type=Path, default=OUT)
    sub.add_parser("schema", help="write the JSON Schema of the dataset contract")
    sub.add_parser("build", help="validate + schema + export")
    sub.add_parser("regions", help="regenerate data/regions.yaml from Natural Earth")
    sub.add_parser("overlay", help="derive control rows from Cliopatria for every region")
    sub.add_parser("wd-check", help="cross-check curated dates against Wikidata")
    wi = sub.add_parser("wd-import", help="import candidate events from Wikidata for review")
    wi.add_argument("--min-sitelinks", type=int, default=3,
                    help="skip items with fewer language Wikipedias (default 3)")
    wi.add_argument("--located-only", action="store_true",
                    help="skip the per-polity participant queries")
    args = ap.parse_args(argv)

    if args.cmd == "validate":
        return 0 if _validate(args.quiet_warnings) else 1
    if args.cmd == "enrich":
        enrich(load(DATA), CACHE, refresh=args.refresh)
        return 0
    if args.cmd == "regions":
        from .geo import write_regions

        print(f"wrote {write_regions()} regions")
        return 0
    if args.cmd == "overlay":
        from .overlay import run as run_overlay

        for k, v in run_overlay().items():
            print(f"  {k:14} {v}")
        return 0
    if args.cmd == "wd-check":
        from . import crosscheck, wikidata

        wd = wikidata.load_cache(WD_CACHE)
        rep = crosscheck.check(load(DATA), load_cache(CACHE), wd, WD_CACHE)
        REPORTS.mkdir(exist_ok=True)
        out = REPORTS / "wikidata-crosscheck.md"
        out.write_text(crosscheck.to_markdown(rep), encoding="utf-8")
        for k in crosscheck.KINDS:
            print(f"{k:10} {len(rep.of(k))}")
        print(f"wrote {out.relative_to(ROOT)}")
        return 0
    if args.cmd == "wd-import":
        from . import wdimport, wikidata

        b = load(DATA)
        b.records = [r for r in b.records if r.status == "curated"]
        stats = wdimport.run(
            b, load_cache(CACHE), wikidata.load_cache(WD_CACHE), WD_CACHE,
            DATA / "imported" / "wikidata.yaml", DATA / "imported" / "rejected.txt",
            min_sitelinks=args.min_sitelinks, participants=not args.located_only,
        )
        for k, v in sorted(stats.items()):
            print(f"  {k:34} {v}")
        return 0
    if args.cmd == "schema":
        write_schema(SCHEMA)
        print(f"wrote {SCHEMA.relative_to(ROOT)}")
        return 0
    if args.cmd in ("export", "build"):
        if not _validate(quiet_warnings=True):
            print("validation failed; not exporting", file=sys.stderr)
            return 1
        if args.cmd == "build":
            write_schema(SCHEMA)
        out = getattr(args, "out", OUT)
        from .wikidata import load_cache as load_wd

        stats = write_tiled(build(load(DATA), load_cache(CACHE), load_wd(WD_CACHE)), out)
        where = out.relative_to(ROOT) if out.is_relative_to(ROOT) else out
        print(f"wrote {where}/index.json, {stats['tiles']} tiles, search.json "
              f"({stats['records']} records)")
        return 0
    return 2


if __name__ == "__main__":
    sys.exit(main())
