from histoview.dates import Precision, parse
from histoview.wikidata import convert


def v(time, precision=11, julian=False, **kw):
    return {"time": time, "precision": precision, "julian": julian, **kw}


def test_pre_reform_numerals_are_julian_whatever_the_model():
    # Bosworth: sources say 22 August 1485 (Julian); Wikidata often tags it Gregorian
    for julian in (True, False):
        d = convert(v("+1485-08-22T00:00:00Z", julian=julian))
        assert d.text == "1485-08-22"
        assert d.earliest == parse("1485-08-22").earliest


def test_julian_after_reform_becomes_old_style():
    d = convert(v("+1707-05-01T00:00:00Z", julian=True))
    assert d.text == "1707-05-01 OS"
    assert d.earliest == parse("1707-05-01 OS").earliest
    g = convert(v("+1709-07-08T00:00:00Z"))
    assert g.text == "1709-07-08"


def test_coarser_precisions():
    assert convert(v("+1569-07-00T00:00:00Z", 10)).text == "1569-07"
    assert convert(v("+1569-00-00T00:00:00Z", 9)).text == "1569"
    assert convert(v("+1560-00-00T00:00:00Z", 8)).text == "1560s"
    c = convert(v("+1500-00-00T00:00:00Z", 7))
    assert c.text == "15th century" and c.precision == Precision.century
    assert convert(v("+1450-00-00T00:00:00Z", 7)).text == "15th century"
    assert convert(v("+1500-00-00T00:00:00Z", 6)) is None


def test_qualifiers():
    d = convert(v("+1438-00-00T00:00:00Z", 9, circa=True))
    assert d.text == "c. 1438"
    r = convert(v("+1450-00-00T00:00:00Z", 9,
                  earliest=v("+1438-00-00T00:00:00Z", 9), latest=v("+1471-00-00T00:00:00Z", 9)))
    assert r.text == "1438/1471"
    assert parse(r.text).earliest == r.earliest


def test_bce():
    d = convert(v("-0480-09-20T00:00:00Z"))  # Salamis
    assert d.text == "480-09-20 BCE" and d.precision == Precision.day
    assert convert(v("-0480-00-00T00:00:00Z", 9)).text == "480 BCE"
    assert convert(v("-0500-00-00T00:00:00Z", 7)).text == "5th century BCE"
    c = convert(v("-2334-00-00T00:00:00Z", 9, circa=True))
    assert c.text == "c. 2334 BCE"
    assert parse(c.text).earliest == c.earliest
    assert convert(v("-3000-00-00T00:00:00Z", 6)) is None


def test_xsd_literals():
    from histoview.wdimport import _xsd

    assert _xsd(1300) == '"1300-01-01T00:00:00Z"^^xsd:dateTime'
    assert _xsd(-1) == '"0000-01-01T00:00:00Z"^^xsd:dateTime'  # 1 BCE = year 0
    assert _xsd(-480) == '"-0479-01-01T00:00:00Z"^^xsd:dateTime'
    assert _xsd(1980, end=True) == '"1981-01-01T00:00:00Z"^^xsd:dateTime'
