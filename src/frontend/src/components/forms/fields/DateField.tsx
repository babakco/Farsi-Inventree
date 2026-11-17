import type { ApiFormFieldType } from '@lib/types/Forms';
import { t } from '@lingui/core/macro';
import { DateInput } from '@mantine/dates';
import dayjs from 'dayjs';
import customParseFormat from 'dayjs/plugin/customParseFormat';
import { memo, useCallback, useId, useMemo } from 'react';
import type { FieldValues, UseControllerReturn } from 'react-hook-form';

import { isJalaliLocale } from '../../../defaults/jalali';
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
      // Convert the returned date object to a string
      if (value) {
        value = value.toString();
        value = dayjs(value).format(valueFormat);

        // Strip the time portion from the date input
        value = value.toString().split('T')[0];
      }

      field.onChange(value);
      definition.onValueChange?.(value);
    },
    [field.onChange, definition, valueFormat]
  );

  const dateValue: Date | null = useMemo(() => {
    let dv: Date | null = null;

    if (field.value) {
      dv = dayjs(field.value).toDate();
    }

    // Ensure that the date is valid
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
