/*
 * JalaliDateInput — LADtelecom fa patch.
 *
 * A drop-in replacement for Mantine's DateInput / DateTimePicker which
 * displays, types, and selects dates on the Jalali (Persian / Shamsi) calendar.
 * The underlying form value stays a standard JS Date (Gregorian), so the
 * API contract is unchanged. Supports both controlled and uncontrolled modes.
 */
import {
  Box,
  Button,
  Group,
  NativeSelect,
  Popover,
  Stack,
  Text,
  TextInput,
  UnstyledButton
} from '@mantine/core';
import {
  jalaaliMonthLength,
  toGregorian,
  toJalaali
} from 'jalaali-js';
import { forwardRef, useCallback, useEffect, useMemo, useState } from 'react';

import {
  JALALI_MONTHS,
  JALALI_WEEKDAYS,
  fromJalaliDateTimeString,
  toJalaliString
} from '../../../defaults/jalali';

interface JalaliDateInputProps {
  value?: Date | null;
  onChange: (value: Date | null) => void;
  clearable?: boolean;
  placeholder?: string;
  error?: string | null;
  label?: string;
  description?: string;
  leftSection?: React.ReactNode;
  withTime?: boolean;
  withSeconds?: boolean;
  required?: boolean;
  disabled?: boolean;
  withinPortal?: boolean;
  id?: string;
  radius?: string;
  'aria-label'?: string;
}

const pad = (n: number): string => String(n).padStart(2, '0');

function formatTimePart(d: Date, withSeconds: boolean): string {
  return withSeconds
    ? `${pad(d.getHours())}:${pad(d.getMinutes())}:${pad(d.getSeconds())}`
    : `${pad(d.getHours())}:${pad(d.getMinutes())}`;
}

export const JalaliDateInput = forwardRef<HTMLInputElement, JalaliDateInputProps>(
  function JalaliDateInput(props, ref) {
    const {
      value,
      onChange,
      clearable = false,
      placeholder,
      error,
      label,
      description,
      leftSection,
      withTime = false,
      withSeconds = false,
      required = false,
      disabled = false,
      withinPortal = true,
      id,
      radius,
      'aria-label': ariaLabel
    } = props;

    const [opened, setOpened] = useState(false);
    const [internalValue, setInternalValue] = useState<Date | null>(value ?? null);
    const activeValue = value !== undefined ? value : internalValue;

    const commitValue = useCallback(
      (next: Date | null) => {
        if (value === undefined) {
          setInternalValue(next);
        }
        onChange(next);
      },
      [value, onChange]
    );

    const [view, setView] = useState<{ jy: number; jm: number }>(() => {
      const base = activeValue ?? new Date();
      const j = toJalaali(base);
      return { jy: j.jy, jm: j.jm };
    });

    const [timeText, setTimeText] = useState<string>(() =>
      activeValue ? formatTimePart(activeValue, withSeconds) : ''
    );

    const [inputText, setInputText] = useState<string>(() =>
      activeValue ? toJalaliString(activeValue, withTime, withSeconds) : ''
    );

    // Keep view, timeText, and inputText synchronized when external value changes
    useEffect(() => {
      if (activeValue && !Number.isNaN(activeValue.getTime())) {
        const j = toJalaali(activeValue);
        setView({ jy: j.jy, jm: j.jm });
        setTimeText(formatTimePart(activeValue, withSeconds));
        setInputText(toJalaliString(activeValue, withTime, withSeconds));
      } else {
        setTimeText('');
        setInputText('');
      }
    }, [activeValue, withTime, withSeconds]);

    const selectDay = useCallback(
      (jd: number) => {
        const g = toGregorian(view.jy, view.jm, jd);
        const base = new Date(g.gy, g.gm - 1, g.gd);
        if (withTime && activeValue) {
          base.setHours(
            activeValue.getHours(),
            activeValue.getMinutes(),
            activeValue.getSeconds(),
            0
          );
        } else if (withTime && timeText) {
          const parts = timeText.split(':').map((x) => Number(x));
          base.setHours(parts[0] ?? 0, parts[1] ?? 0, parts[2] ?? 0, 0);
        }
        commitValue(base);
        setOpened(false);
      },
      [view, commitValue, withTime, activeValue, timeText]
    );

    const goToday = useCallback(() => {
      const now = new Date();
      const j = toJalaali(now);
      setView({ jy: j.jy, jm: j.jm });
      commitValue(now);
      setOpened(false);
    }, [commitValue]);

    const clearAll = useCallback(() => {
      commitValue(null);
      setInputText('');
      setTimeText('');
      setOpened(false);
    }, [commitValue]);

    const selectedJ = useMemo(
      () => (activeValue ? toJalaali(activeValue) : null),
      [activeValue]
    );
    const todayJ = useMemo(() => toJalaali(new Date()), []);

    const cells = useMemo(() => {
      const daysInMonth = jalaaliMonthLength(view.jy, view.jm);
      const g = toGregorian(view.jy, view.jm, 1);
      const firstWeekday = (new Date(g.gy, g.gm - 1, g.gd).getDay() + 1) % 7; // Saturday = 0
      const arr: (number | null)[] = [];
      for (let i = 0; i < firstWeekday; i++) {
        arr.push(null);
      }
      for (let d = 1; d <= daysInMonth; d++) {
        arr.push(d);
      }
      return arr;
    }, [view]);

    const monthOptions = useMemo(
      () =>
        JALALI_MONTHS.map((m, idx) => ({
          value: String(idx + 1),
          label: m
        })),
      []
    );

    const yearOptions = useMemo(() => {
      const baseY = todayJ.jy;
      const minY = Math.min(baseY - 15, view.jy - 5);
      const maxY = Math.max(baseY + 10, view.jy + 5);
      const opts: string[] = [];
      for (let y = minY; y <= maxY; y++) {
        opts.push(String(y));
      }
      return opts;
    }, [todayJ.jy, view.jy]);

    const onTextChange = useCallback(
      (raw: string) => {
        setInputText(raw);
        const trimmed = raw.trim();
        if (!trimmed) {
          if (clearable) {
            commitValue(null);
          }
          return;
        }
        const parsed = fromJalaliDateTimeString(trimmed, withTime);
        if (parsed) {
          const j = toJalaali(parsed);
          setView({ jy: j.jy, jm: j.jm });
          if (withTime) {
            setTimeText(formatTimePart(parsed, withSeconds));
          }
          commitValue(parsed);
        }
      },
      [clearable, commitValue, withTime, withSeconds]
    );

    const onTextBlur = useCallback(() => {
      if (activeValue && !Number.isNaN(activeValue.getTime())) {
        setInputText(toJalaliString(activeValue, withTime, withSeconds));
      } else {
        setInputText('');
      }
    }, [activeValue, withTime, withSeconds]);

    const onTimeChange = useCallback(
      (text: string) => {
        setTimeText(text);
        const m = text.trim().match(/^(\d{1,2}):(\d{2})(?::(\d{2}))?$/);
        if (m) {
          const hh = Number(m[1]);
          const mm = Number(m[2]);
          const ss = m[3] !== undefined ? Number(m[3]) : 0;
          if (hh >= 0 && hh <= 23 && mm >= 0 && mm <= 59 && ss >= 0 && ss <= 59) {
            const base = activeValue ? new Date(activeValue) : new Date();
            base.setHours(hh, mm, ss, 0);
            commitValue(base);
          }
        }
      },
      [activeValue, commitValue]
    );

    return (
      <Popover
        opened={opened && !disabled}
        onChange={setOpened}
        position='bottom-start'
        shadow='md'
        withinPortal={withinPortal}
        zIndex={1000}
      >
        <Popover.Target>
          <TextInput
            id={id}
            aria-label={ariaLabel}
            radius={radius}
            ref={ref}
            error={error}
            label={label}
            description={description}
            placeholder={
              placeholder ??
              (withTime ? '1405/08/27 14:30' : '1405/08/27')
            }
            value={inputText}
            required={required}
            withAsterisk={required}
            disabled={disabled}
            dir='ltr'
            onChange={(e) => onTextChange(e.currentTarget.value)}
            onBlur={onTextBlur}
            onClick={() => {
              if (!disabled) {
                setOpened(true);
              }
            }}
            rightSection={
              clearable && activeValue && !disabled ? (
                <Text
                  size='sm'
                  c='dimmed'
                  style={{ cursor: 'pointer', paddingRight: 6 }}
                  onClick={(e) => {
                    e.stopPropagation();
                    clearAll();
                  }}
                >
                  ✕
                </Text>
              ) : undefined
            }
            leftSection={leftSection}
            styles={{
              input: {
                textAlign: 'right',
                unicodeBidi: 'plaintext',
                cursor: disabled ? 'not-allowed' : 'text'
              }
            }}
          />
        </Popover.Target>
        <Popover.Dropdown>
          <Stack gap='xs' miw={260}>
            {/* Header: quick month/year selector + prev/next month arrows */}
            <Group justify='space-between' gap={4} wrap='nowrap'>
              <UnstyledButton
                onClick={() =>
                  setView((v) =>
                    v.jm === 1 ? { jy: v.jy - 1, jm: 12 } : { ...v, jm: v.jm - 1 }
                  )
                }
                fz='lg'
                px={6}
                aria-label='previous-month'
              >
                ›
              </UnstyledButton>
              <Group gap={4} wrap='nowrap'>
                <NativeSelect
                  size='xs'
                  aria-label='jalali-month-select'
                  value={String(view.jm)}
                  data={monthOptions}
                  onChange={(e) =>
                    setView((v) => ({ ...v, jm: Number(e.currentTarget.value) }))
                  }
                />
                <NativeSelect
                  size='xs'
                  aria-label='jalali-year-select'
                  value={String(view.jy)}
                  data={yearOptions}
                  onChange={(e) =>
                    setView((v) => ({ ...v, jy: Number(e.currentTarget.value) }))
                  }
                />
              </Group>
              <UnstyledButton
                onClick={() =>
                  setView((v) =>
                    v.jm === 12 ? { jy: v.jy + 1, jm: 1 } : { ...v, jm: v.jm + 1 }
                  )
                }
                fz='lg'
                px={6}
                aria-label='next-month'
              >
                ‹
              </UnstyledButton>
            </Group>

            {/* Weekday header — Saturday first, aligned with day grid */}
            <Group justify='flex-start' gap={0} wrap='nowrap'>
              {JALALI_WEEKDAYS.map((w) => (
                <Box key={w} w={32} ta='center'>
                  <Text size='xs' c='dimmed'>
                    {w}
                  </Text>
                </Box>
              ))}
            </Group>

            {/* Day grid */}
            <Box>
              {Array.from({ length: Math.ceil(cells.length / 7) }, (_, row) => (
                <Group key={`r-${row}`} justify='flex-start' gap={0} wrap='nowrap'>
                  {cells.slice(row * 7, row * 7 + 7).map((d, i) => {
                    const isSelected =
                      !!selectedJ &&
                      d === selectedJ.jd &&
                      view.jm === selectedJ.jm &&
                      view.jy === selectedJ.jy;
                    const isToday =
                      d === todayJ.jd && view.jm === todayJ.jm && view.jy === todayJ.jy;
                    return (
                      <Box key={`r-${row}-c-${i}`} w={32} ta='center'>
                        {d ? (
                          <UnstyledButton
                            w={28}
                            h={28}
                            onClick={() => selectDay(d)}
                            style={(theme) => ({
                              borderRadius: 6,
                              textAlign: 'center',
                              lineHeight: '28px',
                              fontSize: 13,
                              backgroundColor: isSelected
                                ? theme.colors[theme.primaryColor][6]
                                : 'transparent',
                              color: isSelected
                                ? theme.white
                                : isToday
                                  ? theme.colors[theme.primaryColor][7]
                                  : undefined,
                              fontWeight: isToday || isSelected ? 700 : undefined,
                              border:
                                isToday && !isSelected
                                  ? `1px solid ${theme.colors[theme.primaryColor][5]}`
                                  : undefined
                            })}
                          >
                            {d}
                          </UnstyledButton>
                        ) : (
                          <Text size='sm' c='transparent'>
                            .
                          </Text>
                        )}
                      </Box>
                    );
                  })}
                </Group>
              ))}
            </Box>

            {/* Footer: time + actions */}
            <Group justify='space-between' wrap='nowrap'>
              {withTime ? (
                <TextInput
                  size='xs'
                  dir='ltr'
                  w={withSeconds ? 110 : 80}
                  value={timeText}
                  onChange={(e) => onTimeChange(e.currentTarget.value)}
                  placeholder={withSeconds ? 'HH:MM:SS' : 'HH:MM'}
                  aria-label='time-input'
                />
              ) : (
                <span />
              )}
              <Group gap='xs' wrap='nowrap'>
                {clearable && (
                  <Button size='xs' variant='subtle' color='red' onClick={clearAll}>
                    پاک کردن
                  </Button>
                )}
                <Button size='xs' variant='light' onClick={goToday}>
                  امروز
                </Button>
              </Group>
            </Group>
          </Stack>
        </Popover.Dropdown>
      </Popover>
    );
  }
);

export default JalaliDateInput;
