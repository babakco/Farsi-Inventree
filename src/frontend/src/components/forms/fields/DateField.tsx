import type { ApiFormFieldType } from '@lib/types/Forms';
import { t } from '@lingui/core/macro';
import { DateInput } from '@mantine/dates';
import dayjs from 'dayjs';
import customParseFormat from 'dayjs/plugin/customParseFormat';
import { memo, useCallback, useId, useMemo } from 'react';
import type { FieldValues, UseControllerReturn } from 'react-hook-form';

import { isJalaliLocale, parseIsoDateLocal } from '../../../defaults/jalali';
import JalaliDateInput from './JalaliDateInput';

dayjs.extend(customParseFormat);

function DateField({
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

  const valueFormat = 'YYYY-MM-DD';

  const onChange = useCallback(
    (value: any) => {
      let formatted: string | null = null;
      if (value instanceof Date && !Number.isNaN(value.getTime())) {
        formatted = dayjs(value).format(valueFormat);
      } else if (typeof value === 'string' && value.trim()) {
        formatted = dayjs(value).format(valueFormat).split('T')[0];
      }

      field.onChange(formatted);
      definition.onValueChange?.(formatted);
    },
    [field.onChange, definition, valueFormat]
  );

  const dateValue: Date | null = useMemo(() => {
    let dv: Date | null = null;

    if (field.value) {
      dv = parseIsoDateLocal(field.value) ?? dayjs(field.value).toDate();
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
        aria-label={`date-field-${field.name}`}
        radius='sm'
        ref={field.ref}
        error={definition.error ?? error?.message}
        value={dateValue}
        clearable={!definition.required}
        required={definition.required}
        disabled={definition.disabled}
        onChange={onChange}
        label={definition.label}
        description={definition.description}
        placeholder={definition.placeholder ?? t`Select date`}
        leftSection={definition.icon}
      />
    );
  }

  return (
    <DateInput
      id={fieldId}
      aria-label={`date-field-${field.name}`}
      radius='sm'
      ref={field.ref}
      type={undefined}
      error={definition.error ?? error?.message}
      value={dateValue}
      clearable={!definition.required}
      onChange={onChange}
      valueFormat={valueFormat}
      label={definition.label}
      description={definition.description}
      placeholder={definition.placeholder ?? t`Select date`}
      leftSection={definition.icon}
      highlightToday
    />
  );
}

export default memo(DateField);
