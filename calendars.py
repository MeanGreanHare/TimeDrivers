# SPDX-License-Identifier: GPL-3.0-or-later
"""TimeDrivers: calendar systems.

Each calendar turns a Gregorian date into (year, month, day, day of year).
Gregorian, Julian, Islamic (tabular), Persian (arithmetic), Hebrew, Coptic,
Ethiopian, Buddhist, Minguo and Japanese era need nothing extra. A few more
need a Python package in Blender's own Python (install it there, then restart
Blender):

    Chinese (lunisolar)  -> lunardate
    Indian National, Bahá'í, French Republican -> convertdate

A calendar whose package is missing is reported by `missing()` and the Time
mapping falls back to the Gregorian date meanwhile."""

import importlib

# id, label, description, package the calendar needs ("" for none)
CALENDARS = (
    ("GREGORIAN", "Gregorian", "The usual calendar", ""),
    ("JULIAN", "Julian", "The calendar before the Gregorian reform", ""),
    ("ISLAMIC", "Islamic (Hijri, tabular)",
     "The arithmetic civil Hijri calendar. It can differ by a day from the "
     "moon-sighting or Umm al-Qura calendars", ""),
    ("PERSIAN", "Persian (Solar Hijri)",
     "The Iranian calendar, by the 2820-year arithmetic rule", ""),
    ("HEBREW", "Hebrew",
     "The Jewish calendar. Months are numbered from Nisan (1); Tishri is 7",
     ""),
    ("COPTIC", "Coptic", "Twelve 30-day months and a short 13th", ""),
    ("ETHIOPIAN", "Ethiopian", "Twelve 30-day months and a short 13th", ""),
    ("BUDDHIST", "Buddhist Era (Thai)", "Gregorian dates, year + 543", ""),
    ("MINGUO", "Minguo (Republic of China)",
     "Gregorian dates, year - 1911", ""),
    ("JAPANESE", "Japanese Era",
     "Gregorian dates with the year of the current era (Reiwa, Heisei ...)",
     ""),
    ("CHINESE", "Chinese (lunisolar)",
     "Needs the Python package 'lunardate'", "lunardate"),
    ("INDIAN", "Indian National (Saka)",
     "Needs the Python package 'convertdate'", "convertdate"),
    ("BAHAI", "Bahá'í", "Needs the Python package 'convertdate'",
     "convertdate"),
    ("FRENCH", "French Republican",
     "Needs the Python package 'convertdate'", "convertdate"),
)
_PACKAGE = {c[0]: c[3] for c in CALENDARS}

MONTHS = {
    "ISLAMIC": ("Muharram", "Safar", "Rabi' al-awwal", "Rabi' al-thani",
                "Jumada al-awwal", "Jumada al-thani", "Rajab", "Sha'ban",
                "Ramadan", "Shawwal", "Dhu al-Qi'dah", "Dhu al-Hijjah"),
    "PERSIAN": ("Farvardin", "Ordibehesht", "Khordad", "Tir", "Mordad",
                "Shahrivar", "Mehr", "Aban", "Azar", "Dey", "Bahman",
                "Esfand"),
    "HEBREW": ("Nisan", "Iyar", "Sivan", "Tammuz", "Av", "Elul", "Tishri",
               "Heshvan", "Kislev", "Tevet", "Shevat", "Adar",
               "Adar II"),
    "COPTIC": ("Thout", "Paopi", "Hathor", "Koiak", "Tobi", "Meshir",
               "Paremhat", "Paremoude", "Pashons", "Paoni", "Epip", "Mesori",
               "Pi Kogi Enavot"),
    "ETHIOPIAN": ("Meskerem", "Tikimt", "Hidar", "Tahsas", "Tir", "Yekatit",
                  "Megabit", "Miazia", "Genbot", "Sene", "Hamle", "Nehase",
                  "Pagume"),
}


class CalendarMissing(Exception):
    """The Python package a calendar needs is not installed."""


def missing(cal):
    """"" when the calendar can be used, else what to install."""
    pkg = _PACKAGE.get(cal, "")
    if not pkg:
        return ""
    try:
        importlib.import_module(pkg)
    except ImportError:
        return ("Install the Python package '%s' into Blender's Python "
                "(then restart Blender) to use this calendar" % pkg)
    return ""


def jdn(y, m, d):
    """Julian day number of a Gregorian date."""
    a = (14 - m) // 12
    yy = y + 4800 - a
    mm = m + 12 * a - 3
    return (d + (153 * mm + 2) // 5 + 365 * yy + yy // 4 - yy // 100
            + yy // 400 - 32045)


def _gregorian_doy(y, m, d):
    return jdn(y, m, d) - jdn(y, 1, 1) + 1


# ---- Julian
def _julian_jdn(y, m, d):
    a = (14 - m) // 12
    yy = y + 4800 - a
    mm = m + 12 * a - 3
    return d + (153 * mm + 2) // 5 + 365 * yy + yy // 4 - 32083


def jdn_to_julian(n):
    c = n + 32082
    d = (4 * c + 3) // 1461
    e = c - (1461 * d) // 4
    m = (5 * e + 2) // 153
    day = e - (153 * m + 2) // 5 + 1
    month = m + 3 - 12 * (m // 10)
    year = d - 4800 + m // 10
    return year, month, day


# ---- Islamic (tabular)
def jdn_to_islamic(n):
    l = n - 1948440 + 10632
    k = (l - 1) // 10631
    l = l - 10631 * k + 354
    j = (((10985 - l) // 5316) * ((50 * l) // 17719)
         + (l // 5670) * ((43 * l) // 15238))
    l = (l - ((30 - j) // 15) * ((17719 * j) // 50)
         - (j // 16) * ((15238 * j) // 43) + 29)
    month = (24 * l) // 709
    day = l - (709 * month) // 24
    year = 30 * k + j - 30
    return year, month, day


# ---- Persian (2820-year arithmetic rule)
def persian_to_jdn(y, m, d):
    epbase = y - 474 if y >= 0 else y - 473
    epyear = 474 + epbase % 2820
    return (d + (31 * (m - 1) if m <= 7 else 30 * (m - 1) + 6)
            + (epyear * 682 - 110) // 2816 + (epyear - 1) * 365
            + (epbase // 2820) * 1029983 + 1948320)


def jdn_to_persian(n):
    depoch = n - persian_to_jdn(475, 1, 1)
    cycle, cyear = divmod(depoch, 1029983)
    if cyear == 1029982:
        ycycle = 2820
    else:
        aux1, aux2 = divmod(cyear, 366)
        ycycle = (2134 * aux1 + 2816 * aux2 + 2815) // 1028522 + aux1 + 1
    year = ycycle + 2820 * cycle + 474
    if year <= 0:
        year -= 1
    yday = n - persian_to_jdn(year, 1, 1) + 1
    month = -(-yday // 31) if yday <= 186 else -(-(yday - 6) // 30)
    day = n - persian_to_jdn(year, month, 1) + 1
    return year, month, day


# ---- Hebrew
_HEB_EPOCH = 347996


def _heb_leap(y):
    return (y * 7 + 1) % 19 < 7


def _heb_months(y):
    return 13 if _heb_leap(y) else 12


def _heb_delay1(y):
    months = (235 * y - 234) // 19
    parts = 12084 + 13753 * months
    day = months * 29 + parts // 25920
    if (3 * (day + 1)) % 7 < 3:
        day += 1
    return day


def _heb_delay2(y):
    last, present, nxt = _heb_delay1(y - 1), _heb_delay1(y), _heb_delay1(y + 1)
    if nxt - present == 356:
        return 2
    if present - last == 382:
        return 1
    return 0


def _heb_year_days(y):
    return hebrew_to_jdn(y + 1, 7, 1) - hebrew_to_jdn(y, 7, 1)


def _heb_month_days(y, m):
    if m in (2, 4, 6, 10, 13):
        return 29
    if m == 12 and not _heb_leap(y):
        return 29
    if m == 8 and _heb_year_days(y) % 10 != 5:
        return 29
    if m == 9 and _heb_year_days(y) % 10 == 3:
        return 29
    return 30


def hebrew_to_jdn(y, m, d):
    months = _heb_months(y)
    jd = _HEB_EPOCH + _heb_delay1(y) + _heb_delay2(y) + d + 1
    if m < 7:
        for mon in range(7, months + 1):
            jd += _heb_month_days(y, mon)
        for mon in range(1, m):
            jd += _heb_month_days(y, mon)
    else:
        for mon in range(7, m):
            jd += _heb_month_days(y, mon)
    return jd


def jdn_to_hebrew(n):
    count = ((n - _HEB_EPOCH) * 98496) // 35975351
    year = count - 1
    while n >= hebrew_to_jdn(year + 1, 7, 1):
        year += 1
    first = 7 if n < hebrew_to_jdn(year, 1, 1) else 1
    month = first
    while n > hebrew_to_jdn(year, month, _heb_month_days(year, month)):
        month += 1
    day = n - hebrew_to_jdn(year, month, 1) + 1
    return year, month, day


# ---- Coptic and Ethiopian (the Alexandrian calendars)
_COPTIC_EPOCH = 1825030
_ETHIOPIAN_EPOCH = 1724221


def _alexandrian(n, epoch):
    k = n - epoch
    year = (4 * k + 1463) // 1461
    doy0 = k - (365 * (year - 1) + year // 4)
    return year, doy0 // 30 + 1, doy0 % 30 + 1


def jdn_to_coptic(n):
    return _alexandrian(n, _COPTIC_EPOCH)


def jdn_to_ethiopian(n):
    return _alexandrian(n, _ETHIOPIAN_EPOCH)


# ---- Japanese eras
_ERAS = ((2019, 5, 1, 2018, "Reiwa"), (1989, 1, 8, 1988, "Heisei"),
         (1926, 12, 25, 1925, "Showa"), (1912, 7, 30, 1911, "Taisho"),
         (1868, 10, 23, 1867, "Meiji"))


def japanese_era(y, m, d):
    """(era year, era name) of a Gregorian date."""
    for ey, em, ed, off, name in _ERAS:
        if (y, m, d) >= (ey, em, ed):
            return y - off, name
    return y, "Gregorian"


def convert(cal, y, m, d):
    """(year, month, day, day of year) of the Gregorian date y-m-d in
    calendar `cal`. Raises CalendarMissing if a needed package is not
    installed."""
    n = jdn(y, m, d)
    if cal == "JULIAN":
        jy, jm, jd = jdn_to_julian(n)
        return jy, jm, jd, n - _julian_jdn(jy, 1, 1) + 1
    if cal == "ISLAMIC":
        iy, im, idd = jdn_to_islamic(n)
        return iy, im, idd, (59 * (im - 1) + 1) // 2 + idd
    if cal == "PERSIAN":
        py, pm, pd = jdn_to_persian(n)
        return py, pm, pd, n - persian_to_jdn(py, 1, 1) + 1
    if cal == "HEBREW":
        hy, hm, hd = jdn_to_hebrew(n)
        return hy, hm, hd, n - hebrew_to_jdn(hy, 7, 1) + 1
    if cal in ("COPTIC", "ETHIOPIAN"):
        ay, am, ad = (jdn_to_coptic if cal == "COPTIC"
                      else jdn_to_ethiopian)(n)
        return ay, am, ad, (am - 1) * 30 + ad
    if cal == "BUDDHIST":
        return y + 543, m, d, _gregorian_doy(y, m, d)
    if cal == "MINGUO":
        return y - 1911, m, d, _gregorian_doy(y, m, d)
    if cal == "JAPANESE":
        return japanese_era(y, m, d)[0], m, d, _gregorian_doy(y, m, d)
    if cal == "CHINESE":
        try:
            from lunardate import LunarDate
        except ImportError:
            raise CalendarMissing("lunardate")
        ld = LunarDate.fromSolarDate(y, m, d)
        return ld.year, ld.month, ld.day, ((ld.month - 1) * 295) // 10 + ld.day
    if cal in ("INDIAN", "BAHAI", "FRENCH"):
        try:
            mod = importlib.import_module("convertdate." + {
                "INDIAN": "indian_civil", "BAHAI": "bahai",
                "FRENCH": "french_republican"}[cal])
        except ImportError:
            raise CalendarMissing("convertdate")
        cy, cm, cd = mod.from_gregorian(y, m, d)
        return cy, cm, cd, n - int(mod.to_jd(cy, 1, 1) + 0.5) + 1 \
            if hasattr(mod, "to_jd") else cm * 30 + cd
    return y, m, d, _gregorian_doy(y, m, d)


def month_name(cal, month):
    """The name of a month in the calendar, or None (use strftime)."""
    names = MONTHS.get(cal)
    if names and 1 <= month <= len(names):
        return names[month - 1]
    return None
