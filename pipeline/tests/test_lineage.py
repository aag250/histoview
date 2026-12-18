from histoview.lineage import flows_for
from histoview.models import TransitionIn


def t(participants, flows=()):
    return TransitionIn.model_validate({
        "id": "x", "type": "partition", "date": "1795", "title": "x",
        "participants": participants, "flows": list(flows),
    })


def pairs(tr):
    return sorted((f.source, f.target) for f in flows_for(tr))


def test_partition_follows_regions():
    tr = t([
        {"polity": "plc", "side": "out", "role": "ends"},
        {"polity": "poland", "side": "out", "role": "ends", "regions": ["pl"]},
        {"polity": "gdl", "side": "out", "role": "ends", "regions": ["lt", "by"]},
        {"polity": "russia", "side": "in", "role": "gains", "regions": ["lt", "by"]},
        {"polity": "prussia", "side": "in", "role": "gains", "regions": ["pl", "lt"]},
        {"polity": "austria", "side": "in", "role": "gains", "regions": ["pl"]},
    ])
    assert pairs(tr) == [
        ("gdl", "prussia"), ("gdl", "russia"),
        ("plc", "austria"), ("plc", "prussia"), ("plc", "russia"),
        ("poland", "austria"), ("poland", "prussia"),
    ]
    assert all(not f.partial for f in flows_for(tr))


def test_union_into_continuing_polity():
    tr = t([
        {"polity": "castile", "side": "in", "role": "ends", "regions": ["es"]},
        {"polity": "aragon", "side": "in", "role": "ends", "regions": ["es"]},
        {"polity": "spain", "side": "in", "role": "continues", "regions": ["es"]},
    ])
    assert pairs(tr) == [("aragon", "spain"), ("castile", "spain")]


def test_personal_union_has_no_flows():
    tr = t([
        {"polity": "poland", "side": "in", "role": "continues"},
        {"polity": "lithuania", "side": "in", "role": "continues"},
    ])
    assert pairs(tr) == []


def test_cession_is_partial_and_split_branches():
    tr = t([
        {"polity": "peru", "side": "out", "role": "cedes", "regions": ["bo"]},
        {"polity": "plata", "side": "in", "role": "new", "regions": ["bo"]},
    ])
    (f,) = flows_for(tr)
    assert (f.source, f.target, f.partial) == ("peru", "plata", True)


def test_explicit_flows_win():
    tr = t(
        [
            {"polity": "a", "side": "out", "role": "ends"},
            {"polity": "b", "side": "in", "role": "new"},
            {"polity": "c", "side": "in", "role": "new"},
        ],
        [{"from": "a", "to": "c", "share": 0.7}],
    )
    (f,) = flows_for(tr)
    assert (f.target, f.share, f.inferred) == ("c", 0.7, False)
