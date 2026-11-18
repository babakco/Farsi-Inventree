import type { ApiFormFieldType } from '@lib/types/Forms';
import { t } from '@lingui/core/macro';
import { DateTimePicker } from '@mantine/dates';
import dayjs from 'dayjs';
import customParseFormat from 'dayjs/plugin/customParseFormat';
import { memo, useCallback, useId, useMemo } from 'react';
import type { FieldValues, UseControllerReturn } from 'react-hook-form';

import { isJalaliLocale } from '../../defaults/jalali';
import JalaliDateInput from './fields/JalaliDateInput';

dayjs.extend(customParseFormat);

function DateTimeField({
  controller,
  definition
}: Readonly<{
  controller: UseControllerReturn<FieldValues, any>;
  definition: ApiFormFieldType;
}>) {
  const fieldId = useId();

  const {
    field,
    fieldState: { error }
  } = controller;

  const valueFormat = 'YYYY-MM-DD HH:mm:ss';

  const onChange = useCallback(
    (value: any) => {
      let formatted: string | null = null;
      if (value instanceof Date && !Number.isNaN(value.getTime())) {
        formatted = dayjs(value).format(valueFormat);
      } else if (typeof value === 'string' && value.trim()) {
        formatted = dayjs(value).format(valueFormat);
      }

      field.onChange(formatted);
      definition.onValueChange?.(formatted);
    },
    [field.onChange, definition, valueFormat]
  );

  const dateTimeValue: Date | null = useMemo(() => {
    let dv: Date | null = null;

    if (field.value) {
      dv = dayjs(field.value).toDate();
    }

    if (dv instanceof Date && !Number.isNaN(dv.getTime())) {
      return dv;
    } else {
      return null;
    }
  }, [field.value]);

  // LADtelecom fa patch: render a Jalali (Shamsi) calendar for Persian locale
  if (isJalaliLocale()) {
    return (
      <JalaliDateInput
        id={fieldId}
        aria-label={`date-time-field-${field.name}`}
        radius='sm'
        ref={field.ref}
        label={definition.label}
        description={definition.description}
        placeholder={definition.placeholder ?? t`Select date and time`}
        clearable={!definition.required}
        required={definition.required}
        disabled={definition.disabled}
        error={definition.error ?? error?.message}
        value={dateTimeValue}
        onChange={onChange}
        leftSection={definition.icon}
        withTime
        withSeconds
      />
    );
  }

  return (
    <DateTimePicker
      id={fieldId}
      aria-label={`date-time-field-${field.name}`}
      radius='sm'
      ref={field.ref}
      label={definition.label}
      description={definition.description}
      placeholder={definition.placeholder ?? t`Select date and time`}
      clearable={!definition.required}
      error={definition.error ?? error?.message}
      value={dateTimeValue}
      onChange={onChange}
      valueFormat={valueFormat}
      leftSection={definition.icon}
      highlightToday
      withSeconds
    />
  );
}

export default memo(DateTimeField);
