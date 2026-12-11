"""Jalali calendar and business-day utilities (SPEC 2.4).

All storage is UTC; these helpers translate Tehran-local Jalali concepts (month, week
starting Saturday, holidays) into UTC boundaries for queries.
"""
from datetime import date, datetime, time, timedelta, timezone
from zoneinfo import ZoneInfo

import jdatetime

TEHRAN = ZoneInfo("Asia/Tehran")
MONTHS = ["فروردین", "اردیبهشت", "خرداد", "تیر", "مرداد", "شهریور",
          "مهر", "آبان", "آذر", "دی", "بهمن", "اسفند"]
WEEKDAYS = ["شنبه", "یکشنبه", "دوشنبه", "سه‌شنبه", "چهارشنبه", "پنجشنبه", "جمعه"]
FA_DIGITS = str.maketrans("0123456789", "۰۱۲۳۴۵۶۷۸۹")


def fa_digits(s) -> str:
    return str(s).translate(FA_DIGITS)


def to_jalali(d: date) -> jdatetime.date:
    return jdatetime.date.fromgregorian(date=d)


def from_jalali(y: int, m: int, d: int) -> date:
    return jdatetime.date(y, m, d).togregorian()


def tehran_today(now: datetime | None = None) -> date:
    now = now or datetime.now(timezone.utc)
    return now.astimezone(TEHRAN).date()


def month_length(jy: int, jm: int) -> int:
    if jm <= 6:
        return 31
    if jm <= 11:
        return 30
    return 30 if jdatetime.date(jy, 1, 1).isleap() else 29


def month_bounds(d: date) -> tuple[date, date]:
    """First and last Gregorian dates of the Jalali month containing d."""
    j = to_jalali(d)
    return from_jalali(j.year, j.month, 1), from_jalali(j.year, j.month, month_length(j.year, j.month))


def add_jalali_months(d: date, n: int) -> date:
    j = to_jalali(d)
    total = j.year * 12 + (j.month - 1) + n
    y, m = divmod(total, 12)
    m += 1
    return from_jalali(y, m, min(j.day, month_length(y, m)))


def week_start(d: date) -> date:
    """Saturday on or before d (Python: Monday=0 ... Saturday=5)."""
    return d - timedelta(days=(d.weekday() - 5) % 7)


def local_day_start_utc(d: date) -> datetime:
    return datetime.combine(d, time.min, tzinfo=TEHRAN).astimezone(timezone.utc)


def local_range_utc(start: date, end_inclusive: date) -> tuple[datetime, datetime]:
    """[start 00:00 Tehran, day after end 00:00 Tehran) in UTC."""
    return local_day_start_utc(start), local_day_start_utc(end_inclusive + timedelta(days=1))


def format_jalali_date(d: date, persian_digits: bool = True) -> str:
    j = to_jalali(d)
    s = f"{j.year:04d}/{j.month:02d}/{j.day:02d}"
    return fa_digits(s) if persian_digits else s


def format_jalali_datetime(dt: datetime, persian_digits: bool = True) -> str:
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    local = dt.astimezone(TEHRAN)
    s = f"{format_jalali_date(local.date(), False)} {local:%H:%M}"
    return fa_digits(s) if persian_digits else s


def month_name(d: date) -> str:
    j = to_jalali(d)
    return f"{MONTHS[j.month - 1]} {fa_digits(j.year)}"


def days_ago(dt: datetime, now: datetime | None = None) -> str:
    now = now or datetime.now(timezone.utc)
    sec = (now - dt).total_seconds()
    if sec < 60:
        return "همین الان"
    if sec < 3600:
        return f"{fa_digits(int(sec // 60))} دقیقه پیش"
    if sec < 86400:
        return f"{fa_digits(int(sec // 3600))} ساعت پیش"
    days = int(sec // 86400)
    if days == 1:
        return "دیروز"
    if days < 30:
        return f"{fa_digits(days)} روز پیش"
    if days < 365:
        return f"{fa_digits(days // 30)} ماه پیش"
    return f"{fa_digits(days // 365)} سال پیش"


def is_business_day(d: date, holidays: set[date]) -> bool:
    return d.weekday() != 4 and d not in holidays   # Friday == 4


def add_business_days(d: date, n: int, holidays: set[date] | None = None) -> date:
    holidays = holidays or set()
    step = 1 if n >= 0 else -1
    left = abs(n)
    cur = d
    while left:
        cur += timedelta(days=step)
        if is_business_day(cur, holidays):
            left -= 1
    return cur
