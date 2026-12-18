"""The curated dataset must always pass validation and export cleanly."""

from histoview.cli import CACHE, DATA
from histoview.enrich import load_cache
from histoview.export import build
from histoview.load import load
from histoview.validate import validate


def test_curated_data_has_no_errors():
    errors = [i for i in validate(load(DATA)) if i.level == "error"]
    assert not errors, "\n".join(map(str, errors))


def test_export_builds():
    ds = build(load(DATA), load_cache(CACHE))
    assert len(ds.records) >= 150
    ids = {r.id for r in ds.records}
    for t in ds.transitions:
        assert t.record is None or t.record in ids
    # Transitions only touching regions outside the POC (e.g. Muscovy -> Tsardom)
    # are drawn nowhere; that is allowed, but most should land in some lane.
    unplaced = [t.id for t in ds.transitions if not t.regions]
    assert len(unplaced) <= 3, unplaced
