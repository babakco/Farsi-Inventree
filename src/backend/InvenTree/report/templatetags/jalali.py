"""
Jalali (Shamsi / Persian calendar) template filters — LADtelecom fa patch.

Usage inside report / label templates:

    {% load jalali %}
    {{ now|jalali }}                 -> 1404/08/27
    {{ now|jalali_datetime }}        -> 1404/08/27 14:32
    {{ now|jalali_datetime_s }}      -> 1404/08/27 14:32:05
    {{ instance.created|jalali }}
    {{ instance.target_date|jalali }}

Requires the `jdatetime` package (installed in the server venv).
"""
import datetime

import jdatetime
from django import template

register = template.Library()


def _to_jdatetime(value):
    """Convert a date/datetime to a jdatetime object (or None)."""
    if isinstance(value, jdatetime.datetime) or isinstance(value, jdatetime.date):
        return value
    if isinstance(value, datetime.datetime):
        return jdatetime.datetime.fromgregorian(datetime=value)
    if isinstance(value, datetime.date):
        return jdatetime.date.fromgregorian(date=value)
    return None


@register.filter
def jalali(value):
    """Format a date/datetime as 'YYYY/MM/DD' on the Jalali calendar."""
    j = _to_jdatetime(value)
    if j is None:
        return value
    return f'{j.year}/{j.month:02d}/{j.day:02d}'


@register.filter
def jalali_datetime(value):
    """Format as Jalali 'YYYY/MM/DD HH:MM'."""
    j = _to_jdatetime(value)
    if j is None:
        return value
    if isinstance(value, datetime.datetime):
        return f'{j.year}/{j.month:02d}/{j.day:02d} {value.hour:02d}:{value.minute:02d}'
    return jalali(value)


@register.filter
def jalali_datetime_s(value):
    """Format as Jalali 'YYYY/MM/DD HH:MM:SS'."""
    j = _to_jdatetime(value)
    if j is None:
        return value
    if isinstance(value, datetime.datetime):
        return f'{j.year}/{j.month:02d}/{j.day:02d} {value:%H:%M:%S}'
    return jalali(value)
