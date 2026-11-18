"""
Jalali (Shamsi / Persian calendar) template filters — LADtelecom fa patch.

Usage inside report / label templates:

    {% load jalali %}
    {{ now|jalali }}                 -> 1405/08/27
    {{ now|jalali_datetime }}        -> 1405/08/27 14:32
    {{ now|jalali_datetime_s }}      -> 1405/08/27 14:32:05
    {{ instance.created|jalali }}
    {{ instance.target_date|jalali }}

Converts timezone-aware UTC datetimes to the active local timezone (Asia/Tehran)
before converting to Jalali, and accepts ISO date/datetime strings gracefully.
"""
import datetime

import jdatetime
from django import template
from django.utils import timezone
from django.utils.dateparse import parse_date, parse_datetime

register = template.Library()


def _normalize_temporal(value):
    """Parse ISO strings and localize aware datetimes to active timezone."""
    if isinstance(value, str):
        s = value.strip()
        if not s:
            return None
        dt = parse_datetime(s)
        if dt is not None:
            value = dt
        else:
            d = parse_date(s)
            if d is not None:
                return d
            return None
    if isinstance(value, datetime.datetime):
        if timezone.is_aware(value):
            return timezone.localtime(value)
        return value
    return value


def _to_jdatetime(value):
    """Convert a date/datetime/ISO string to (jdatetime_obj, is_dt, local_dt)."""
    if isinstance(value, jdatetime.datetime):
        return value, True, value
    if isinstance(value, jdatetime.date):
        return value, False, value
    norm = _normalize_temporal(value)
    if isinstance(norm, datetime.datetime):
        return jdatetime.datetime.fromgregorian(datetime=norm), True, norm
    if isinstance(norm, datetime.date):
        return jdatetime.date.fromgregorian(date=norm), False, norm
    return None, False, None


@register.filter
def jalali(value):
    """Format a date/datetime as 'YYYY/MM/DD' on the Jalali calendar."""
    j, _, _ = _to_jdatetime(value)
    if j is None:
        return value
    return f'{j.year}/{j.month:02d}/{j.day:02d}'


@register.filter
def jalali_datetime(value):
    """Format as Jalali 'YYYY/MM/DD HH:MM' in local timezone."""
    j, is_dt, local_dt = _to_jdatetime(value)
    if j is None:
        return value
    if is_dt:
        return f'{j.year}/{j.month:02d}/{j.day:02d} {local_dt.hour:02d}:{local_dt.minute:02d}'
    return f'{j.year}/{j.month:02d}/{j.day:02d}'


@register.filter
def jalali_datetime_s(value):
    """Format as Jalali 'YYYY/MM/DD HH:MM:SS' in local timezone."""
    j, is_dt, local_dt = _to_jdatetime(value)
    if j is None:
        return value
    if is_dt:
        return f'{j.year}/{j.month:02d}/{j.day:02d} {local_dt:%H:%M:%S}'
    return f'{j.year}/{j.month:02d}/{j.day:02d}'
