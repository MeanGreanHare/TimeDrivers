# SPDX-License-Identifier: GPL-3.0-or-later
"""TimeDrivers: the clock, calendars, seasons, moon and dial angles.

Pure computation: nothing here writes to Blender. `cfg` is a scene's
TimeDrivers settings (or anything with the same attributes), `var` one of
its variables."""

import calendar as _pycal
import datetime
import math

from . import calendars

UTC = datetime.timezone.utc

# The order of the first lists below matches BlendJoy 0.31-0.33 and BlendJoy
# Time, so the enum numbers in their files can be read back.
TIME_FIELDS = (
    ("YEAR", "Year", "The year, such as 2026"),
    ("MONTH", "Month", "1 to 12"),
    ("DAY", "Day", "Day of the month, 1 to 31"),
    ("HOUR", "Hour", "0 to 23 (1 to 12 with the 12 hour clock)"),
    ("MINUTE", "Minute", "0 to 59"),
    ("SECOND", "Second", "0 to 59"),
    ("WEEK", "Week of Year", "ISO week number, 1 to 53"),
    ("DAY_OF_YEAR", "Day of Year", "1 to 366"),
    ("MINUTE_OF_DAY", "Minute of Day", "0 to 1439, counted from midnight"),
    ("DAY_OF_WEEK", "Day of Week",
     "1 to 7, counted from the first day of the week you choose"),
    ("SEASON", "Season", "1 Spring, 2 Summer, 3 Autumn, 4 Winter"),
    ("MOON_PHASE", "Moon Phase",
     "0 is a new moon, 0.5 a full moon, back to 1 at the next new moon"),
    ("MOON_STAGE", "Moon Stage",
     "1 New, 2 Waxing Crescent, 3 First Quarter, 4 Waxing Gibbous, 5 Full, "
     "6 Waning Gibbous, 7 Last Quarter, 8 Waning Crescent"),
    ("MOON_LIT", "Moon Lit", "How much of the moon is lit, 0 to 1"),
    ("AM_PM", "AM / PM", "0 before noon (AM), 1 from noon (PM)"),
    ("FRAME", "Frame",
     "The frame within the second, 0 up to the frame rate less 1 (the "
     "Frame Rate in Output Format: 0 to 23 at 24 fps)"),
    ("MILLISECOND", "Millisecond",
     "Thousandths of a second, 0 to 999 within the second"),
)
LABELS = {k: n for k, n, _d in TIME_FIELDS}

# How each field turns as a dial: (steps in one turn, what one turn is).
# Hour on a 12 hour dial: 12 steps, 30 degrees an hour; minutes and seconds
# 60 steps, 6 degrees each.
DIALS = {
    "YEAR": (None, "One turn per year, about 1 degree a day"),
    "MONTH": (12, "12 months a turn, 30 degrees a month"),
    "DAY": (31, "A 31-day date wheel, about 11.6 degrees a day"),
    "HOUR": (12, "12 hours a turn, 30 degrees an hour (24 hours: 15)"),
    "MINUTE": (60, "60 minutes a turn, 6 degrees a minute"),
    "SECOND": (60, "60 seconds a turn, 6 degrees a second"),
    "WEEK": (None, "One turn per year of weeks (52 or 53)"),
    "DAY_OF_YEAR": (None, "One turn per year, about 1 degree a day"),
    "MINUTE_OF_DAY": (1440, "One turn per day, 0.25 degrees a minute"),
    "DAY_OF_WEEK": (7, "7 days a turn, about 51.4 degrees a day"),
    "SEASON": (4, "4 seasons a turn, 90 degrees a season"),
    "MOON_PHASE": (1, "One turn per lunar month (new moon at 0)"),
    "MOON_STAGE": (8, "8 stages a turn, 45 degrees a stage"),
    "MOON_LIT": (None, "0 (dark) to 180 degrees (full)"),
    "AM_PM": (2, "Half a turn: 0 for AM, 180 for PM"),
    "FRAME": (None, "One turn a second, 360 / frame rate degrees a frame "
                    "(15 at 24 fps)"),
    "MILLISECOND": (1000, "One turn a second, 0.36 degrees a millisecond"),
}
HAND_NAMES = {"HOUR": "Hour Hand", "MINUTE": "Minute Hand",
              "SECOND": "Second Hand"}

_OFFSETS = (-720, -660, -600, -570, -540, -480, -420, -360, -300, -240,
            -210, -180, -120, -60, 0, 60, 120, 180, 210, 240, 270, 300, 330,
            345, 360, 390, 420, 480, 525, 540, 570, 600, 630, 660, 720, 765,
            780, 840)


# Common abbreviations for each offset (several places share an offset, and
# some abbreviations mean different things in different places).
_ABBR = {
    -720: "IDLW", -660: "SST", -600: "HST", -570: "Marquesas",
    -540: "AKST, HDT", -480: "PST, AKDT", -420: "MST, PDT",
    -360: "CST, MDT", -300: "EST, CDT, COT", -240: "AST, EDT",
    -210: "NST", -180: "ART, BRT, ADT", -120: "FNT, GST", -60: "AZOT, EGT",
    0: "UTC, GMT, WET", 60: "CET, WAT, BST, IST",
    120: "EET, CEST, CAT, SAST", 180: "MSK, EAT, EEST, TRT", 210: "IRST",
    240: "GST, AZT, SAMT", 270: "AFT", 300: "PKT, UZT", 330: "IST (India)",
    345: "NPT (Nepal)", 360: "BST (Bangladesh), BTT", 390: "MMT",
    420: "ICT, WIB", 480: "CST (China), AWST, HKT, SGT, PHT",
    525: "ACWST", 540: "JST, KST", 570: "ACST", 600: "AEST, ChST",
    630: "ACDT, LHST", 660: "AEDT, SBT", 720: "NZST, FJT",
    765: "CHAST", 780: "NZDT, TOT", 840: "LINT"}


def _zone_label(mins):
    base = "UTC" if mins == 0 else "UTC%s%02d:%02d" % (
        "+" if mins > 0 else "-", abs(mins) // 60, abs(mins) % 60)
    abbr = _ABBR.get(mins)
    return "%s  %s" % (base, abbr) if abbr and mins else (
        "UTC  UTC, GMT, WET" if mins == 0 else base)


ZONES = (("LOCAL", "This Computer's Time Zone",
          "Use the time zone the computer is set to (it includes daylight "
          "saving by itself)"),) + tuple(
    ("M%d" % o, _zone_label(o), "%s from UTC" % _zone_label(o))
    for o in _OFFSETS)
ZONE_DEFAULT = "M0"

DAYS = (("SUN", "Sunday", 6), ("MON", "Monday", 0), ("TUE", "Tuesday", 1),
        ("WED", "Wednesday", 2), ("THU", "Thursday", 3),
        ("FRI", "Friday", 4), ("SAT", "Saturday", 5))
_DAY_INDEX = {d[0]: d[2] for d in DAYS}
SEASONS = ("Spring", "Summer", "Autumn", "Winter")
MOON_STAGES = ("New Moon", "Waxing Crescent", "First Quarter",
               "Waxing Gibbous", "Full Moon", "Waning Gibbous",
               "Last Quarter", "Waning Crescent")
SYNODIC = 29.530588853
_NEW_MOON = datetime.datetime(2000, 1, 6, 18, 14, tzinfo=UTC)

DISPLAYS = (
    ("VALUE", "Value", "The number (or the angle, in degrees)"),
    ("FULL", "Full Date and Time",
     "The whole date and time, such as 2026-12-10 21:45:30"),
    ("CUSTOM", "Custom Format",
     "A format of your own: %Y year, %m month, %d day, %H hour, %M minute, "
     "%S second, %j day of year, %I 12-hour, %p AM/PM, %A weekday, "
     "%B month name, %K season, %L moon stage, %Q frame, %N milliseconds"),
)
FULL_FORMAT = "%Y-%m-%d %H:%M:%S"
FULL_FORMAT_12 = "%Y-%m-%d %I:%M:%S %p"


# ---- the moment ------------------------------------------------------------

def zone_minutes(cfg):
    """Minutes from UTC, or None for the computer's own zone."""
    z = cfg.time_zone
    if getattr(cfg, "time_system_zone", False) or z == "LOCAL":
        return None
    try:
        base = int(z[1:])
    except ValueError:
        base = 0
    return base + (60 if cfg.time_dst else 0)


def var_view(var, cfg, local, utc):
    """(local, utc) as this variable sees them: its own Time Zone (when it
    is not the scene's) and its Minute Offset. The zone is fixed (no daylight
    saving: use the Minute Offset for that)."""
    z = getattr(var, "var_zone", "SCENE")
    extra = int(getattr(var, "offset_minutes", 0))
    if z == "SCENE" and not extra:
        return local, utc
    try:
        utc2 = utc + datetime.timedelta(minutes=extra)
        if z == "SCENE":
            return local + datetime.timedelta(minutes=extra), utc2
        if z == "LOCAL":
            return utc2.astimezone().replace(tzinfo=None), utc2
        return (utc2 + datetime.timedelta(minutes=int(z[1:]))).replace(
            tzinfo=None), utc2
    except (OverflowError, ValueError, OSError):
        return local, utc


def scene_time(cfg, scene):
    """The Scene Time (naive, local): the time set for frame 1, moved on by
    the timeline and the frame rate."""
    y, mo, d = int(cfg.tscene_year), int(cfg.tscene_month), int(cfg.tscene_day)
    base = None
    while base is None and d >= 1:              # 31 February: the last day
        try:
            base = datetime.datetime(max(1, min(9999, y)), mo, d,
                                     int(cfg.tscene_hour),
                                     int(cfg.tscene_minute),
                                     int(cfg.tscene_second))
        except ValueError:
            d -= 1
    base = base or datetime.datetime(2000, 1, 1)
    try:
        rend = scene.render
        step = float(rend.fps_base) / max(1.0, float(rend.fps))
        fr = float(scene.frame_current) + float(
            getattr(scene, "frame_subframe", 0.0))
    except Exception:  # noqa: BLE001
        step, fr = 1.0 / 24.0, 1.0
    try:
        return base + datetime.timedelta(
            seconds=(fr - 1.0) * step * rate(cfg))
    except OverflowError:
        return base


def rate(cfg):
    """How fast time runs: Speed, negative when running backwards."""
    r = float(getattr(cfg, "time_speed", 1.0))
    return -r if getattr(cfg, "time_backwards", False) else r


def _anchor(cfg):
    """(shown, real, rate): the computer clock was showing `shown` (Unix
    seconds) at real time `real` and has run at `rate` since. None: the
    clock shows the real time."""
    try:
        a = cfg.get("td_anchor")
        if a is not None and len(a) == 3:
            return float(a[0]), float(a[1]), float(a[2])
    except (AttributeError, TypeError):
        pass
    return None


def clock_now(cfg, now_utc):
    """The computer clock at the chosen speed and direction."""
    a = _anchor(cfg)
    if a is None:
        return now_utc
    shown = a[0] + (now_utc.timestamp() - a[1]) * a[2]
    try:
        return datetime.datetime.fromtimestamp(shown, UTC)
    except (OverflowError, ValueError, OSError):
        return datetime.datetime(9999 if shown > 0 else 1, 1, 1, tzinfo=UTC)


def set_anchor(cfg, now_utc=None, to_now=False):
    """Speed or direction changed: carry on from the time shown now (or,
    `to_now`, go back to the real time)."""
    now = now_utc or datetime.datetime.now(UTC)
    r = rate(cfg)
    if to_now:
        if r == 1.0:
            if "td_anchor" in cfg:
                del cfg["td_anchor"]
            return
        shown = now.timestamp()
    else:
        shown = clock_now(cfg, now).timestamp()
        if _anchor(cfg) is None and r == 1.0:
            return
    cfg["td_anchor"] = [shown, now.timestamp(), r]


def _shift(t, minutes):
    if not minutes:
        return t
    try:
        return t + datetime.timedelta(minutes=minutes)
    except OverflowError:
        return t


def moment(cfg, scene, extra_minutes=0.0, now_utc=None):
    """(local, utc): the local time shown (naive) and the same moment in
    UTC (for the moon). `extra_minutes` is added to the Time Offset."""
    off = zone_minutes(cfg)
    shift = float(cfg.time_offset) + float(extra_minutes)
    if cfg.time_source == "SCENE":
        local = _shift(scene_time(cfg, scene), shift)
        try:
            if off is None:                     # naive: read as local time
                utc = local.astimezone().astimezone(UTC)
            else:
                utc = (local - datetime.timedelta(minutes=off)).replace(
                    tzinfo=UTC)
        except (OverflowError, ValueError, OSError):
            utc = local.replace(tzinfo=UTC)
        return local, utc
    utc = _shift(clock_now(cfg, now_utc or datetime.datetime.now(UTC)),
                 shift)
    try:
        if off is None:
            local = utc.astimezone().replace(tzinfo=None)
        else:
            local = (utc + datetime.timedelta(minutes=off)).replace(
                tzinfo=None)
    except (OverflowError, ValueError, OSError):
        local = utc.replace(tzinfo=None)
    return local, utc


# ---- values ----------------------------------------------------------------

def moon_fraction(utc):
    """0 to 1 through the lunar month (0 new, 0.5 full). From the mean
    synodic month: right to about half a day."""
    days = (utc - _NEW_MOON).total_seconds() / 86400.0
    return (days % SYNODIC) / SYNODIC


def moon_stage(frac):
    return int(frac * 8 + 0.5) % 8 + 1


def season(t, hemisphere="NORTH", mode="METEOROLOGICAL"):
    """1 Spring, 2 Summer, 3 Autumn, 4 Winter."""
    if mode == "ASTRONOMICAL":
        md = (t.month, t.day)
        if (3, 20) <= md < (6, 21):
            s = 1
        elif (6, 21) <= md < (9, 22):
            s = 2
        elif (9, 22) <= md < (12, 21):
            s = 3
        else:
            s = 4
    else:
        s = {3: 1, 4: 1, 5: 1, 6: 2, 7: 2, 8: 2, 9: 3, 10: 3, 11: 3}.get(
            t.month, 4)
    return s if hemisphere != "SOUTH" else (s + 1) % 4 + 1


def calendar_date(cfg, t):
    """(year, month, day, day of year) in the chosen calendar (Gregorian
    while the calendar's package is missing)."""
    try:
        return calendars.convert(cfg.time_calendar, t.year, t.month, t.day)
    except calendars.CalendarMissing:
        return calendars.convert("GREGORIAN", t.year, t.month, t.day)


def frame_rate(scene):
    """The Frame Rate set in Output Format (29.97 for NTSC)."""
    try:
        return max(1e-3, float(scene.render.fps)
                   / max(1e-6, float(scene.render.fps_base)))
    except Exception:  # noqa: BLE001
        return 24.0


def _frames_in(t, fps):
    """Frames into the second. Rounded to 1/10000 of a frame: times are
    kept to the microsecond, and 1/24 of a second is not a whole number of
    microseconds (frame 2 would come out as 1.99999)."""
    return round(t.microsecond / 1e6 * fps, 4)


def frame_in_second(t, fps):
    """0 up to the frame rate less 1: the frame within the second."""
    return min(int(math.ceil(fps)) - 1, int(_frames_in(t, fps)))


def millisecond(t):
    return int(round(t.microsecond / 1000.0, 3))


def values(cfg, local, utc, fps=24.0):
    """{field: number} for every field. "_fps" carries the frame rate."""
    t = local
    y, mo, d, doy = calendar_date(cfg, t)
    greg = cfg.time_calendar == "GREGORIAN"
    first = _DAY_INDEX.get(cfg.time_first_day, 6)
    frac = moon_fraction(utc)
    hour = t.hour
    if cfg.time_12h:
        hour = hour % 12 or 12
    return {"YEAR": y, "MONTH": mo, "DAY": d, "HOUR": hour,
            "MINUTE": t.minute, "SECOND": t.second,
            "WEEK": t.isocalendar()[1] if greg else (doy - 1) // 7 + 1,
            "DAY_OF_YEAR": doy, "MINUTE_OF_DAY": t.hour * 60 + t.minute,
            "DAY_OF_WEEK": (t.weekday() - first) % 7 + 1,
            "SEASON": season(t, cfg.time_hemisphere, cfg.time_season_mode),
            "MOON_PHASE": round(frac, 6), "MOON_STAGE": moon_stage(frac),
            "MOON_LIT": round((1.0 - math.cos(2.0 * math.pi * frac)) * 0.5, 6),
            "AM_PM": 1 if t.hour >= 12 else 0,
            "FRAME": frame_in_second(t, fps),
            "MILLISECOND": millisecond(t), "_fps": fps}


def _days_in_year(cfg, t, y, doy):
    if cfg.time_calendar == "GREGORIAN" or cfg.time_calendar in (
            "BUDDHIST", "MINGUO", "JAPANESE"):
        return 366 if _pycal.isleap(t.year) else 365
    return max(365, doy)


def _days_in_month(cfg, t, d):
    if cfg.time_calendar in ("GREGORIAN", "BUDDHIST", "MINGUO", "JAPANESE"):
        return _pycal.monthrange(t.year, t.month)[1]
    return max(30, d)


_SEASON_STARTS = {"METEOROLOGICAL": ((3, 1), (6, 1), (9, 1), (12, 1)),
                  "ASTRONOMICAL": ((3, 20), (6, 21), (9, 22), (12, 21))}


def season_progress(t, mode):
    """(fraction through the current season, the season's length in
    seconds)."""
    starts = _SEASON_STARTS.get(mode, _SEASON_STARTS["METEOROLOGICAL"])
    marks = []
    for y in (t.year - 1, t.year, t.year + 1):
        for mo, d in starts:
            try:
                marks.append(datetime.datetime(y, mo, d))
            except ValueError:
                pass
    begin = max(m for m in marks if m <= t)
    end = min(m for m in marks if m > t)
    length = (end - begin).total_seconds()
    return (t - begin).total_seconds() / length, length


def dial(var, cfg, t, utc, vals):
    """Where `var` is on its dial, moving continuously: (position, steps in
    one turn, seconds one step lasts (None: not tied to time), shift). The
    marks are at whole positions; `shift` moves the moment a step is taken
    (0.5 for the moon stage, whose stages are centred on the marks)."""
    f = var.field
    sec = t.second + t.microsecond / 1e6
    day_frac = (t.hour * 3600 + t.minute * 60 + sec) / 86400.0
    if f == "SECOND":
        return sec, 60, 1.0, 0.0
    if f == "MINUTE":
        return t.minute + sec / 60.0, 60, 60.0, 0.0
    if f == "HOUR":
        n = 24 if var.dial_hours == "24" else 12
        return t.hour % n + (t.minute * 60 + sec) / 3600.0, n, 3600.0, 0.0
    if f == "MINUTE_OF_DAY":
        return t.hour * 60 + t.minute + sec / 60.0, 1440, 60.0, 0.0
    if f == "DAY":
        return vals["DAY"] - 1 + day_frac, 31, 86400.0, 0.0
    if f == "DAY_OF_WEEK":
        return vals["DAY_OF_WEEK"] - 1 + day_frac, 7, 86400.0, 0.0
    if f in ("DAY_OF_YEAR", "YEAR"):
        n = _days_in_year(cfg, t, vals["YEAR"], vals["DAY_OF_YEAR"])
        return vals["DAY_OF_YEAR"] - 1 + day_frac, n, 86400.0, 0.0
    if f == "WEEK":
        if cfg.time_calendar == "GREGORIAN":
            n = datetime.date(t.isocalendar()[0], 12, 28).isocalendar()[1]
            into = ((t.isoweekday() - 1) + day_frac) / 7.0
        else:
            n = 53
            into = ((vals["DAY_OF_YEAR"] - 1) % 7 + day_frac) / 7.0
        return vals["WEEK"] - 1 + into, n, 604800.0, 0.0
    if f == "MONTH":
        dim = _days_in_month(cfg, t, vals["DAY"])
        return (vals["MONTH"] - 1 + (vals["DAY"] - 1 + day_frac) / dim, 12,
                dim * 86400.0, 0.0)
    if f == "SEASON":
        frac, length = season_progress(t, cfg.time_season_mode)
        return vals["SEASON"] - 1 + frac, 4, length, 0.0
    if f == "MOON_PHASE":
        return moon_fraction(utc), 1, SYNODIC * 86400.0, 0.0
    if f == "MOON_STAGE":
        return moon_fraction(utc) * 8.0, 8, SYNODIC * 10800.0, 0.5
    if f == "MOON_LIT":
        return vals["MOON_LIT"], 2, None, 0.0
    if f == "AM_PM":
        return (vals["AM_PM"] + ((t.hour % 12) * 3600 + t.minute * 60 + sec)
                / 43200.0, 2, 43200.0, 0.0)
    if f == "FRAME":
        fps = vals.get("_fps", 24.0)
        return _frames_in(t, fps), fps, 1.0 / fps, 0.0
    if f == "MILLISECOND":
        return round(t.microsecond / 1000.0, 3), 1000, 0.001, 0.0
    return 0.0, 1, None, 0.0


# ---- movement --------------------------------------------------------------

MOTIONS = (
    ("CONSTANT", "Constant",
     "The hand glides all the time (the hour hand is at 15 degrees at half "
     "past twelve)"),
    ("INSTANT", "Instant",
     "The hand jumps from mark to mark, like a ticking second hand"),
    ("SMOOTH", "Smooth",
     "The hand moves to each new mark over a short time, eased (with "
     "overshoot, spring or bounce if you like)"),
)
EASINGS = (
    ("LINEAR", "Linear", "Even speed all the way"),
    ("EASE_IN", "Ease In", "Starts slowly, arrives fast"),
    ("EASE_OUT", "Ease Out", "Starts fast, slows into the mark"),
    ("EASE_IN_OUT", "Ease In and Out", "Slow at both ends"),
    ("OVERSHOOT", "Overshoot",
     "Goes past the mark once and comes back to it"),
    ("SPRING", "Spring",
     "Swings past the mark and wobbles back and forth as it settles"),
    ("BOUNCE", "Bounce", "Hits the mark and bounces back off it, like a "
                         "hand striking a stop"),
)

_back_cache = {}


def _back_c(peak):
    """The back-ease constant that overshoots by `peak` (0.1 = 10% of a
    step). Peak of 1 + (c+1)x^3 + cx^2 at x = -2c / (3(c+1))."""
    peak = round(max(0.0, min(2.0, peak)), 4)
    c = _back_cache.get(peak)
    if c is None:
        lo, hi = 0.0, 50.0
        for _i in range(60):
            mid = (lo + hi) * 0.5
            x = -2.0 * mid / (3.0 * (mid + 1.0))
            if (mid + 1.0) * x ** 3 + mid * x * x < peak:
                lo = mid
            else:
                hi = mid
        c = _back_cache[peak] = (lo + hi) * 0.5
    return c


_spring_cache = {}


def _spring(u, k, w):
    """A damped swing that ends exactly on the mark at u = 1."""
    return 1.0 - math.exp(-k * u) * math.cos(w * u) * (1.0 - u ** 4)


def _spring_k(overshoot, w):
    """The damping that makes the first swing pass the mark by
    `overshoot` (a share of the step)."""
    o = round(max(1e-4, min(0.95, overshoot)), 4)
    key = (o, round(w, 4))
    k = _spring_cache.get(key)
    if k is None:
        lo, hi = 0.0, 200.0
        for _i in range(50):
            mid = (lo + hi) * 0.5
            peak = max(_spring(i / 400.0, mid, w) for i in range(401)) - 1.0
            if peak > o:
                lo = mid            # too lively: damp more
            else:
                hi = mid
        k = _spring_cache[key] = (lo + hi) * 0.5
    return k


def ease(kind, u, overshoot=0.15, wobbles=2):
    """0 at u = 0 to 1 at u = 1."""
    u = max(0.0, min(1.0, u))
    if kind == "LINEAR":
        return u
    if kind == "EASE_IN":
        return u * u * u
    if kind == "EASE_OUT":
        return 1.0 - (1.0 - u) ** 3
    if kind == "EASE_IN_OUT":
        return 4.0 * u ** 3 if u < 0.5 else 1.0 - (-2.0 * u + 2.0) ** 3 / 2.0
    if kind == "OVERSHOOT":
        c = _back_c(overshoot)
        x = u - 1.0
        return 1.0 + (c + 1.0) * x ** 3 + c * x * x
    if kind == "SPRING":
        w = 2.0 * math.pi * max(0.5, float(wobbles))
        k = _spring_k(overshoot, w)
        return _spring(u, k, w)
    if kind == "BOUNCE":
        n1, d1 = 7.5625, 2.75
        if u < 1.0 / d1:
            return n1 * u * u
        if u < 2.0 / d1:
            u -= 1.5 / d1
            return n1 * u * u + 0.75
        if u < 2.5 / d1:
            u -= 2.25 / d1
            return n1 * u * u + 0.9375
        u -= 2.625 / d1
        return n1 * u * u + 0.984375
    return u


def move(var, pos, step_seconds, shift, rate=1.0):
    """The position the hand is shown at, by its movement mode. Worked out
    from the time alone (no history), so it is the same in the viewport,
    while paused and in a render. `rate` is the time speed (negative: time
    runs backwards): Move Time stays in real seconds, and a backwards hand
    eases the way it is going."""
    mode = var.motion
    if mode == "CONSTANT":
        return pos
    if mode == "SMOOTH" and rate < 0.0:
        # mirrored, one mark down: the hand leaves the mark when the time
        # passes it going back, and eases to the mark below
        return -_move(var, -pos, step_seconds, -shift, -rate) \
            - 1.0 / max(1, int(var.ticks))
    return _move(var, pos, step_seconds, shift, rate)


def _move(var, pos, step_seconds, shift, rate):
    q = 1.0 / max(1, int(var.ticks))
    k = math.floor(pos / q + shift + 1e-9)
    mark = k * q
    if var.motion != "SMOOTH" or not step_seconds:
        return mark
    step_len = q * step_seconds                 # clock seconds between marks
    d = min(float(var.smooth_time) * abs(rate), step_len)
    if d <= 0.0:
        return mark
    since = (pos - (k - shift) * q) * step_seconds
    if since >= d:
        return mark
    return mark - q + q * ease(var.easing, since / d, var.overshoot,
                               var.wobbles)


def angle(var, cfg, local, utc, vals):
    """The dial angle of `var`, in degrees. A 12 hour dial moves 30 degrees
    an hour, minutes and seconds 6 degrees each; the movement mode decides
    how the hand gets from mark to mark."""
    pos, n, step_seconds, shift = dial(var, cfg, local, utc, vals)
    deg = move(var, pos, step_seconds, shift, rate(cfg)) / n * 360.0
    if var.reverse:
        deg = -deg
    return deg + float(var.angle_offset)


def number(var, cfg, local, utc, vals):
    """What `var` outputs: its value, or its dial angle in degrees."""
    if var.output == "ANGLE":
        return angle(var, cfg, local, utc, vals)
    return float(vals.get(var.field, 0))


# ---- text ------------------------------------------------------------------

def _format(cfg, t, fmt, utc, fps=24.0):
    """strftime, but %Y %y %m %d %B %b use the chosen calendar, %K is the
    season and %L the moon stage."""
    y, mo, d, _doy = calendar_date(cfg, t)
    cal = cfg.time_calendar
    out, i = [], 0
    while i < len(fmt):
        c = fmt[i]
        if c != "%" or i + 1 >= len(fmt):
            out.append(c)
            i += 1
            continue
        k = fmt[i + 1]
        i += 2
        if k == "Y":
            out.append(str(y))
        elif k == "y":
            out.append("%02d" % (y % 100))
        elif k == "m":
            out.append("%02d" % mo)
        elif k == "d":
            out.append("%02d" % d)
        elif k in "Bb" and calendars.month_name(cal, mo):
            nm = calendars.month_name(cal, mo)
            out.append(nm if k == "B" else nm[:3])
        elif k in "Bb" and cal != "GREGORIAN":
            out.append(str(mo))
        elif k == "K":
            out.append(SEASONS[season(t, cfg.time_hemisphere,
                                      cfg.time_season_mode) - 1])
        elif k == "L":
            out.append(MOON_STAGES[moon_stage(moon_fraction(utc)) - 1])
        elif k == "Q":
            out.append("%02d" % frame_in_second(t, fps))
        elif k == "N":
            out.append("%03d" % millisecond(t))
        elif k == "%":
            out.append("%")
        else:
            out.append(t.strftime("%" + k))
    return "".join(out)


def display_text(var, cfg, local, utc, num, fps=24.0):
    """What a text object (or a BlendJoy node) shows for `var`."""
    if var.display == "VALUE":
        if var.output == "ANGLE":
            return "%.1f°" % num
        return "%g" % num
    fmt = var.time_format if var.display == "CUSTOM" else (
        FULL_FORMAT_12 if cfg.time_12h else FULL_FORMAT)
    try:
        return _format(cfg, local, fmt or FULL_FORMAT, utc, fps)
    except (ValueError, OverflowError):
        return "?"
