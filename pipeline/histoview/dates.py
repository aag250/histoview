"""Fuzzy historical dates (FR-D1, FR-D2, FR-E3).

Dates are stored as integer Julian Day Numbers (JDN): a continuous day count
that works across BCE/CE with no year 0. Every date carries a precision and an
earliest/latest bound.

Calendar convention for parsing and display:
  * Day-precision dates before 1582-10-15 are read as Julian calendar dates
    (how most sources print them); later ones as Gregorian.
  * A trailing "OS" (Old Style) forces the Julian calendar, e.g. England before
    1752: "1649-01-30 OS".
  The same rule is used to turn a JDN back into text, so values round-trip.
  Keeping the original calendar as metadata is FR-D3 (Phase 3).

Accepted input (case-insensitive):
  1410-07-15     day            1569-07     month        1569      year
  1450s          decade         14th century             early/mid/late 14th century
  c. 1450        circa (+-10y)  1438/1471   uncertain between two years
  450 BCE, 5th century BCE, c. 3400 BCE
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from enum import StrEnum

GREGORIAN_START_JDN = 2299161  # 1582-10-15 Gregorian


class Precision(StrEnum):
    day = "day"
    month = "month"
    year = "year"
    decade = "decade"
    century = "century"
    circa = "circa"


# --- calendar arithmetic (astronomical years: 1 BCE = 0, 2 BCE = -1) ---------


def gregorian_to_jdn(y: int, m: int, d: int) -> int:
    a = (14 - m) // 12
    yy = y + 4800 - a
    mm = m + 12 * a - 3
    return d + (153 * mm + 2) // 5 + 365 * yy + yy // 4 - yy // 100 + yy // 400 - 32045


def julian_to_jdn(y: int, m: int, d: int) -> int:
    a = (14 - m) // 12
    yy = y + 4800 - a
    mm = m + 12 * a - 3
    return d + (153 * mm + 2) // 5 + 365 * yy + yy // 4 - 32083


def jdn_to_gregorian(j: int) -> tuple[int, int, int]:
    a = j + 32044
    b = (4 * a + 3) // 146097
    c = a - 146097 * b // 4
    d = (4 * c + 3) // 1461
    e = c - 1461 * d // 4
    m = (5 * e + 2) // 153
    return 100 * b + d - 4800 + m // 10, m + 3 - 12 * (m // 10), e - (153 * m + 2) // 5 + 1


def jdn_to_julian(j: int) -> tuple[int, int, int]:
    c = j + 32082
    d = (4 * c + 3) // 1461
    e = c - 1461 * d // 4
    m = (5 * e + 2) // 153
    return d - 4800 + m // 10, m + 3 - 12 * (m // 10), e - (153 * m + 2) // 5 + 1


def civil_to_jdn(y: int, m: int, d: int, *, old_style: bool = False) -> int:
    """Convert a calendar date using the convention in the module docstring."""
    if old_style:
        return julian_to_jdn(y, m, d)
    g = gregorian_to_jdn(y, m, d)
    return g if g >= GREGORIAN_START_JDN else julian_to_jdn(y, m, d)


def jdn_to_civil(j: int) -> tuple[int, int, int]:
    return jdn_to_gregorian(j) if j >= GREGORIAN_START_JDN else jdn_to_julian(j)


def _days_in_month(y: int, m: int, old_style: bool = False) -> int:
    """Length of the month in the civil calendar, or in the Julian one for O.S.
    dates (October 1582 has 21 civil days but 31 Julian ones)."""
    ny, nm = (y + 1, 1) if m == 12 else (y, m + 1)
    if old_style:
        return julian_to_jdn(ny, nm, 1) - julian_to_jdn(y, m, 1)
    return civil_to_jdn(ny, nm, 1) - civil_to_jdn(y, m, 1)


def year_start(y: int) -> int:
    return civil_to_jdn(y, 1, 1)


def year_end(y: int) -> int:
    return civil_to_jdn(y + 1, 1, 1) - 1


def historical_to_astronomical(year: int, bce: bool) -> int:
    if year <= 0:
        raise ValueError("there is no year 0 or negative year; use BCE")
    return 1 - year if bce else year


def format_year(astro_year: int) -> str:
    return f"{1 - astro_year} BCE" if astro_year <= 0 else str(astro_year)


# --- fuzzy dates -------------------------------------------------------------


@dataclass(frozen=True)
class FuzzyDate:
    earliest: int  # JDN, inclusive
    latest: int  # JDN, inclusive
    precision: Precision
    text: str  # normalized human-readable form

    @property
    def mid(self) -> int:
        return (self.earliest + self.latest) // 2


MONTHS = [
    "January", "February", "March", "April", "May", "June", "July",
    "August", "September", "October", "November", "December",
]

CIRCA_YEARS = 10

_RE_DAY = re.compile(r"^(\d{1,4})-(\d{2})-(\d{2})(\s+os)?$")
_RE_MONTH = re.compile(r"^(\d{1,4})-(\d{2})(\s+os)?$")
_RE_YEAR = re.compile(r"^(\d{1,4})$")
_RE_DECADE = re.compile(r"^(\d{1,3}0)s$")
_RE_CENTURY = re.compile(r"^(?:(early|mid|late)\s+)?(\d{1,2})(?:st|nd|rd|th)\s+century$")
_RE_RANGE = re.compile(r"^(\d{1,4})\s*/\s*(\d{1,4})$")
_RE_CIRCA = re.compile(r"^(?:c\.|ca\.|circa)\s*(.+)$")
_RE_ERA = re.compile(r"^(.*?)\s*(bce|bc|ce|ad)$")


def _ordinal(n: int) -> str:
    suffix = "th" if 10 <= n % 100 <= 20 else {1: "st", 2: "nd", 3: "rd"}.get(n % 10, "th")
    return f"{n}{suffix}"


def parse(text: str | int) -> FuzzyDate:
    """Parse a human date string into a FuzzyDate. Raises ValueError."""
    raw = str(text).strip()
    s = raw.lower()
    if not s:
        raise ValueError("empty date")

    circa = False
    if m := _RE_CIRCA.match(s):
        circa = True
        s = m.group(1).strip()

    bce = False
    if m := _RE_ERA.match(s):
        s, era = m.group(1).strip(), m.group(2)
        bce = era in ("bce", "bc")
    era_suffix = " BCE" if bce else ""

    def astro(y: int) -> int:
        return historical_to_astronomical(y, bce)

    result: FuzzyDate | None = None

    if m := _RE_DAY.match(s):
        y, mo, d = astro(int(m.group(1))), int(m.group(2)), int(m.group(3))
        if not (1 <= mo <= 12 and 1 <= d <= _days_in_month(y, mo, bool(m.group(4)))):
            raise ValueError(f"invalid day in {raw!r}")
        j = civil_to_jdn(y, mo, d, old_style=bool(m.group(4)))
        os_note = " (O.S.)" if m.group(4) else ""
        result = FuzzyDate(
            j, j, Precision.day, f"{d} {MONTHS[mo - 1]} {format_year(y)}{os_note}"
        )
    elif m := _RE_MONTH.match(s):
        y, mo = astro(int(m.group(1))), int(m.group(2))
        if not 1 <= mo <= 12:
            raise ValueError(f"invalid month in {raw!r}")
        old = bool(m.group(3))
        start = civil_to_jdn(y, mo, 1, old_style=old)
        result = FuzzyDate(
            start,
            start + _days_in_month(y, mo) - 1,
            Precision.month,
            f"{MONTHS[mo - 1]} {format_year(y)}",
        )
    elif m := _RE_YEAR.match(s):
        y = astro(int(m.group(1)))
        result = FuzzyDate(year_start(y), year_end(y), Precision.year, format_year(y))
    elif m := _RE_DECADE.match(s):
        if bce:
            raise ValueError("BCE decades are not supported; use a year range")
        y0 = int(m.group(1))
        result = FuzzyDate(year_start(y0), year_end(y0 + 9), Precision.decade, f"{y0}s")
    elif m := _RE_CENTURY.match(s):
        part, n = m.group(1), int(m.group(2))
        if n < 1:
            raise ValueError(f"invalid century in {raw!r}")
        # Common usage: the 14th century is 1300-1399; the 5th century BCE is 500-401 BCE.
        if bce:
            first, last = astro(n * 100), astro(n * 100 - 99)
        else:
            first, last = (n - 1) * 100, (n - 1) * 100 + 99
            if n == 1:
                first = 1
        span = last - first + 1
        if part == "early":
            last = first + span // 3 - 1
        elif part == "mid":
            first, last = first + span // 3, first + 2 * span // 3 - 1
        elif part == "late":
            first = first + 2 * span // 3
        label = f"{part + ' ' if part else ''}{_ordinal(n)} century{era_suffix}"
        result = FuzzyDate(year_start(first), year_end(last), Precision.century, label)
    elif m := _RE_RANGE.match(s):
        a, b = astro(int(m.group(1))), astro(int(m.group(2)))
        a, b = min(a, b), max(a, b)
        result = FuzzyDate(
            year_start(a),
            year_end(b),
            Precision.circa,
            f"{format_year(a)}–{format_year(b)}",
        )

    if result is None:
        raise ValueError(f"unrecognized date {raw!r}")

    if circa:
        y0 = jdn_to_civil(result.earliest)[0]
        y1 = jdn_to_civil(result.latest)[0]
        result = FuzzyDate(
            year_start(y0 - CIRCA_YEARS),
            year_end(y1 + CIRCA_YEARS),
            Precision.circa,
            f"c. {result.text}",
        )
    return result


def jdn_to_decimal_year(j: float) -> float:
    """Approximate astronomical decimal year, for axes and map filtering (T6)."""
    return (j - 1721058) / 365.2425  # JDN 1721058 ~ 1 Jan, year 0 (1 BCE)
