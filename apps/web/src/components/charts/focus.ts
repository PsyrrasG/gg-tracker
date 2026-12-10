/**
 * Classes for a Recharts chart's wrapper: a sky-blue ring when the chart's SVG has
 * keyboard focus, matching the tables. (No outline-none: Tailwind's outline-2 reads its
 * style from a variable that outline-none would set to none.)
 */
export const CHART_FOCUS =
  "[&_.recharts-surface:focus-visible]:rounded-sm [&_.recharts-surface:focus-visible]:outline-2 [&_.recharts-surface:focus-visible]:outline-offset-2 [&_.recharts-surface:focus-visible]:outline-sky-600";
