/*
 * Jalali (Persian / Shamsi) calendar helpers — LADtelecom fa patch.
 * Uses jalaali-js as the single source of truth for conversion & validation.
 */
import {
  isValidJalaaliDate,
  toGregorian,
  toJalaali
} from 'jalaali-js';

import { useLocalState } from '../states/LocalState';
import { useServerApiState } from '../states/ServerApiState';

// Persian month names
export const JALALI_MONTHS: string[] = [
  'فروردین',
  'اردیبهشت',
  'خرداد',
  'تیر',
  'مرداد',
  'شهریور',
  'مهر',
  'آبان',
  'آذر',
  'دی',
  'بهمن',
  'اسفند'
];

// Short weekday names, Persian week starts on Saturday
export const JALALI_WEEKDAYS: string[] = ['ش', 'ی', 'د', 'س', 'چ', 'پ', 'ج'];

/*
 * Normalize Persian (۰-۹) and Arabic (٠-٩) digits to ASCII 0-9.
 */
export function normalizeDigits(value: string): string {
  return (value ?? '')
    .replace(/[۰-۹]/g, (d) => String(d.charCodeAt(0) - 0x06f0))
    .replace(/[٠-٩]/g, (d) => String(d.charCodeAt(0) - 0x0660));
}

/*
 * Parse a date-only ISO string ("YYYY-MM-DD") in local calendar coordinates
 * (avoiding UTC midnight ±1 day shifts across timezones).
 * Returns null for full ISO datetimes or invalid strings.
 */
export function parseIsoDateLocal(value: unknown): Date | null {
  if (typeof value !== 'string') {
    return null;
  }
  const m = value.trim().match(/^(\d{4})-(\d{2})-(\d{2})$/);
  if (!m) {
    return null;
  }
  const gy = Number(m[1]);
  const gm = Number(m[2]);
  const gd = Number(m[3]);
  const dt = new Date(gy, gm - 1, gd);
  if (
    dt.getFullYear() !== gy ||
    dt.getMonth() !== gm - 1 ||
    dt.getDate() !== gd
  ) {
    return null;
  }
  return dt;
}

/*
 * Returns true when the effective UI locale is Persian (fa),
 * following the same priority as LanguageContext:
 * 1. Locally selected language
 * 2. Server default locale
 * 3. en (fallback)
 */
export function isJalaliLocale(): boolean {
  const userLang = useLocalState.getState().language;
  const serverLang = useServerApiState.getState().server?.default_locale;
  const base = (userLang || serverLang || 'en').split('-')[0];
  return base === 'fa';
}

const pad = (n: number): string => String(n).padStart(2, '0');

/*
 * Format a Date as a Jalali string: "1405/08/27" (+ " HH:mm[:ss]")
 */
export function toJalaliString(
  date: Date,
  withTime: boolean = false,
  withSeconds: boolean = false
): string {
  if (!date || Number.isNaN(date.getTime())) {
    return '';
  }
  const j = toJalaali(date);
  let out = `${j.jy}/${pad(j.jm)}/${pad(j.jd)}`;
  if (withTime) {
    out += ` ${pad(date.getHours())}:${pad(date.getMinutes())}`;
    if (withSeconds) {
      out += `:${pad(date.getSeconds())}`;
    }
  }
  return out;
}

/*
 * Parse a Jalali date string ("1405/08/27", "1405-8-27", "۱۴۰۵/۰۸/۲۷")
 * into a Gregorian local Date (midnight).
 * Returns null if the string is not a valid Jalali date.
 */
export function fromJalaliString(value: string): Date | null {
  const norm = normalizeDigits(value).trim();
  const m = norm.match(/^(\d{4})[/\-](\d{1,2})[/\-](\d{1,2})$/);
  if (!m) {
    return null;
  }
  const jy = Number(m[1]);
  const jm = Number(m[2]);
  const jd = Number(m[3]);
  if (!isValidJalaaliDate(jy, jm, jd)) {
    return null;
  }
  const g = toGregorian(jy, jm, jd);
  return new Date(g.gy, g.gm - 1, g.gd);
}

/*
 * Parse a Jalali date or date+time string ("1405/08/27" or "1405/08/27 14:30[:05]")
 * into a Gregorian local Date.
 */
export function fromJalaliDateTimeString(
  value: string,
  withTime: boolean = false
): Date | null {
  const norm = normalizeDigits(value).trim();
  if (!norm) {
    return null;
  }
  const parts = norm.split(/\s+/);
  const d = fromJalaliString(parts[0] ?? '');
  if (!d) {
    return null;
  }
  if (!withTime || parts.length === 1) {
    return d;
  }
  if (parts.length !== 2) {
    return null;
  }
  const tm = parts[1].match(/^(\d{1,2}):(\d{2})(?::(\d{2}))?$/);
  if (!tm) {
    return null;
  }
  const hh = Number(tm[1]);
  const mm = Number(tm[2]);
  const ss = tm[3] !== undefined ? Number(tm[3]) : 0;
  if (hh < 0 || hh > 23 || mm < 0 || mm > 59 || ss < 0 || ss > 59) {
    return null;
  }
  d.setHours(hh, mm, ss, 0);
  return d;
}

/*
 * Format a Date on the Jalali calendar with Latin digits.
 * Delegates to toJalaliString (jalaali-js) so display and picker share one engine.
 */
export function formatJalaliIntl(
  date: Date,
  withTime: boolean = false,
  withSeconds: boolean = false
): string {
  return toJalaliString(date, withTime, withSeconds);
}
