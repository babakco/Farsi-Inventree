import { createTheme } from '@mantine/core';
import { themeToVars } from '@mantine/vanilla-extract';

export const theme = createTheme({
  // Persian font (fa localization patch)
  fontFamily: "'Vazirmatn', 'Segoe UI', Tahoma, sans-serif",
  headings: { fontFamily: "'Vazirmatn', 'Segoe UI', Tahoma, sans-serif" }
});
export const vars = themeToVars(theme);
