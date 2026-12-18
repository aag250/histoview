"""Command line: histoview {validate,enrich,export,schema,build}."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from .enrich import enrich, load_cache
from .export import build, write, write_schema
from .load import load
from .validate import validate

ROOT = Path(__file__).resolve().parents[2]
DATA = ROOT / "data"
CACHE = DATA / "cache" / "wikipedia.json"
OUT = ROOT / "viewer" / "static" / "data" / "dataset.json"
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
    args = ap.parse_args(argv)

    if args.cmd == "validate":
        return 0 if _validate(args.quiet_warnings) else 1
    if args.cmd == "enrich":
        enrich(load(DATA), CACHE, refresh=args.refresh)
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
        write(build(load(DATA), load_cache(CACHE)), out)
        print(f"wrote {out.relative_to(ROOT) if out.is_relative_to(ROOT) else out}")
        return 0
    return 2


if __name__ == "__main__":
    sys.exit(main())
