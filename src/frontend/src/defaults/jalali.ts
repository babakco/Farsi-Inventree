/*
 * Jalali (Persian / Shamsi) calendar helpers — LADtelecom fa patch.
 * Uses jalaali-js for accurate conversion between Gregorian and Jalali.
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
 * Format a Date as a Jalali string: "1404/08/27" (+ " HH:mm[:ss]")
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
 * Parse a Jalali string "1404/08/27" into a Gregorian Date (midnight).
 * Returns null if the string is not a valid Jalali date.
 */
export function fromJalaliString(value: string): Date | null {
  const m = (value ?? '').trim().match(/^(\d{4})[/](\d{1,2})[/](\d{1,2})$/);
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
 * Format a Date with the Intl Persian calendar (fa-IR, Latin digits).
 * Used for read-only display of dates.
 */
export function formatJalaliIntl(date: Date, withTime: boolean = false, withSeconds: boolean = false): string {
  if (!date || Number.isNaN(date.getTime())) {
    return '';
  }
  const datePart = new Intl.DateTimeFormat('fa-IR-u-ca-persian-nu-latn', {
    year: 'numeric',
    month: '2-digit',
    day: '2-digit'
  }).format(date);
  if (!withTime) {
    return datePart;
  }
  let time = `${pad(date.getHours())}:${pad(date.getMinutes())}`;
  if (withSeconds) {
    time += `:${pad(date.getSeconds())}`;
  }
  return `${datePart} ${time}`;
}
