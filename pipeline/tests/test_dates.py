import pytest
from histoview.dates import (
    Precision,
    gregorian_to_jdn,
    jdn_to_civil,
    jdn_to_gregorian,
    jdn_to_julian,
    julian_to_jdn,
    parse,
)


def test_known_jdns():
    assert gregorian_to_jdn(2000, 1, 1) == 2451545
    assert gregorian_to_jdn(1582, 10, 15) == 2299161
    assert julian_to_jdn(1582, 10, 4) == 2299160
    assert julian_to_jdn(-4712, 1, 1) == 0  # JDN epoch, 4713 BCE


@pytest.mark.parametrize("j", [0, 1000, 500000, 1721057, 1721058, 2299160, 2299161, 2460000])
def test_roundtrip(j):
    assert gregorian_to_jdn(*jdn_to_gregorian(j)) == j
    assert julian_to_jdn(*jdn_to_julian(j)) == j


def test_day_julian_before_cutover():
    d = parse("1410-07-15")  # Grunwald, Julian
    assert d.precision == Precision.day
    assert d.earliest == d.latest == julian_to_jdn(1410, 7, 15)
    assert jdn_to_civil(d.earliest) == (1410, 7, 15)
    assert d.text == "15 July 1410"


def test_old_style():
    d = parse("1649-01-30 OS")
    assert d.earliest == julian_to_jdn(1649, 1, 30)
    assert gregorian_to_jdn(1649, 2, 9) == d.earliest
    assert d.text == "30 January 1649 (O.S.)"


def test_year_and_bce():
    d = parse("450 BCE")
    assert d.text == "450 BCE"
    assert jdn_to_civil(d.earliest) == (-449, 1, 1)
    assert jdn_to_civil(d.latest) == (-449, 12, 31)
    assert parse("1 BCE").latest + 1 == parse("1").earliest  # no year 0


def test_month_decade_century():
    assert parse("1569-07").latest - parse("1569-07").earliest == 30
    d = parse("1450s")
    assert jdn_to_civil(d.earliest)[0] == 1450 and jdn_to_civil(d.latest)[0] == 1459
    c = parse("14th century")
    assert jdn_to_civil(c.earliest)[0] == 1300 and jdn_to_civil(c.latest)[0] == 1399
    e = parse("early 14th century")
    assert jdn_to_civil(e.latest)[0] == 1332
    late = parse("late 14th century")
    assert jdn_to_civil(late.earliest)[0] == 1366
    b = parse("5th century BCE")
    assert jdn_to_civil(b.earliest)[0] == -499 and jdn_to_civil(b.latest)[0] == -400


def test_circa_and_range():
    c = parse("c. 1450")
    assert c.precision == Precision.circa and c.text == "c. 1450"
    assert jdn_to_civil(c.earliest)[0] == 1440 and jdn_to_civil(c.latest)[0] == 1460
    r = parse("1438/1471")
    assert jdn_to_civil(r.earliest)[0] == 1438 and jdn_to_civil(r.latest)[0] == 1471
    assert parse("c. 3400 BCE").text == "c. 3400 BCE"


@pytest.mark.parametrize("bad", ["", "1410-13-01", "1410-02-30", "0", "soon", "1582-10-10x"])
def test_bad(bad):
    with pytest.raises(ValueError):
        parse(bad)


def test_old_style_days_in_gap_and_julian_leap_days():
    assert parse("1582-10-26 OS").earliest == parse("1582-11-05").earliest
    assert parse("1700-02-29 OS").earliest == parse("1700-03-11").earliest
