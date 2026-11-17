/*
 * JalaliDateInput — LADtelecom fa patch.
 *
 * A drop-in replacement for Mantine's DateInput / DateTimePicker which
 * displays and selects dates on the Jalali (Persian / Shamsi) calendar.
 * The underlying form value stays a standard JS Date (Gregorian), so the
 * API contract is unchanged.
 */
import { t } from '@lingui/core/macro';
import {
  Box,
  Button,
  Group,
  Popover,
  Stack,
  Text,
  TextInput,
  UnstyledButton
} from '@mantine/core';
import jalaali from 'jalaali-js';
import { forwardRef, useCallback, useMemo, useState } from 'react';

import {
  JALALI_MONTHS,
  JALALI_WEEKDAYS,
  fromJalaliString,
  toJalaliString
} from '../../defaults/jalali';

interface JalaliDateInputProps {
  value: Date | null;
  onChange: (value: Date | null) => void;
  clearable?: boolean;
  placeholder?: string;
  error?: string | null;
  label?: string;
  description?: string;
  leftSection?: React.ReactNode;
  withTime?: boolean;
  withSeconds?: boolean;
  id?: string;
  radius?: string;
  'aria-label'?: string;
}

const pad = (n: number): string => String(n).padStart(2, '0');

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
      id,
      radius,
      'aria-label': ariaLabel
    } = props;

    const [opened, setOpened] = useState(false);

    // View state: Jalali year / month being browsed
    const initialView = useMemo(() => {
      const base = value ?? new Date();
      const j = jalaali.toJalaali(base);
      return { jy: j.jy, jm: j.jm };
    }, []);
    const [view, setView] = useState(initialView);

    const [timeText, setTimeText] = useState<string>(() =>
      value
        ? withSeconds
          ? `${pad(value.getHours())}:${pad(value.getMinutes())}:${pad(value.getSeconds())}`
          : `${pad(value.getHours())}:${pad(value.getMinutes())}`
        : ''
    );

    const display = value ? toJalaliString(value, withTime, withSeconds) : '';

    // Apply the currently browsed day as selection
    const selectDay = useCallback(
      (jd: number) => {
        const g = jalaali.toGregorian(view.jy, view.jm, jd);
        const base = new Date(g.gy, g.gm - 1, g.gd);
        if (withTime && value) {
          base.setHours(value.getHours(), value.getMinutes(), value.getSeconds(), 0);
        } else if (withTime && timeText) {
          const parts = timeText.split(':').map((x) => Number(x));
          base.setHours(parts[0] ?? 0, parts[1] ?? 0, parts[2] ?? 0, 0);
        }
        onChange(base);
        setOpened(false);
      },
      [view, onChange, withTime, value, timeText]
    );

    const goToday = useCallback(() => {
      const now = new Date();
      const j = jalaali.toJalaali(now);
      setView({ jy: j.jy, jm: j.jm });
      onChange(now);
      setOpened(false);
    }, [onChange]);

    const clearAll = useCallback(() => {
      onChange(null);
      setOpened(false);
    }, [onChange]);

    // Selected / today markers in Jalali coordinates
    const selectedJ = useMemo(() => (value ? jalaali.toJalaali(value) : null), [value]);
    const todayJ = useMemo(() => jalaali.toJalaali(new Date()), []);

    // Build the day grid
    const cells = useMemo(() => {
      const daysInMonth = jalaali.jalaaliMonthLength(view.jy, view.jm);
      const g = jalaali.toGregorian(view.jy, view.jm, 1);
      const firstWeekday = (new Date(g.gy, g.gm - 1, g.gd).getDay() + 1) % 7; // Saturday = 0
      const cells: (number | null)[] = [];
      for (let i = 0; i < firstWeekday; i++) {
        cells.push(null);
      }
      for (let d = 1; d <= daysInMonth; d++) {
        cells.push(d);
      }
      return cells;
    }, [view]);

    const onTimeChange = useCallback(
      (text: string) => {
        setTimeText(text);
        const parts = text.split(':').map((x) => Number(x));
        if (parts.length >= 2 && Number.isFinite(parts[0]) && Number.isFinite(parts[1])) {
          const base = value ? new Date(value) : new Date();
          base.setHours(parts[0], parts[1], parts[2] ?? 0, 0);
          onChange(base);
        }
      },
      [value, onChange]
    );

    return (
      <Popover
        opened={opened}
        onChange={setOpened}
        position='bottom'
        shadow='md'
        withinPortal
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
            placeholder={placeholder}
            value={display}
            readOnly
            onClick={() => setOpened((o) => !o)}
            rightSection={
              clearable && value ? (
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
            styles={{ input: { cursor: 'pointer' } }}
          />
        </Popover.Target>
        <Popover.Dropdown>
          <Stack gap='xs' miw={260}>
            {/* Header: month + year with navigation */}
            <Group justify='space-between' wrap='nowrap'>
              <Group gap={4} wrap='nowrap'>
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
              </Group>
              <Text size='sm' fw={600}>
                {JALALI_MONTHS[view.jm - 1]} {view.jy}
              </Text>
              <Group gap={4} wrap='nowrap'>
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
            </Group>

            {/* Weekday header */}
            <Group justify='space-between' gap={0} wrap='nowrap'>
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
              <Group justify='flex-start' gap={0} wrap='nowrap'>
                {cells.slice(0, 7).map((d, i) => (
                  <Box key={`c-${i}`} w={32} ta='center'>
                    <Text size='sm' c={d ? undefined : 'transparent'}>
                      {d ?? '.'}
                    </Text>
                  </Box>
                ))}
              </Group>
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
                              border: isToday && !isSelected ? `1px solid ${theme.colors[theme.primaryColor][5]}` : undefined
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
                    {t`Clear`}
                  </Button>
                )}
                <Button size='xs' variant='light' onClick={goToday}>
                  {t`Today`}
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
