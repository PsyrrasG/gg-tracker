/**
 * Table lines shared by every table on the site. Group borders (thicker, darker) stay
 * in each table and replace COL_LINE on the cells that start or end a group: never put
 * both on one cell, since the two border widths would fight over the same edge.
 */

/** A light line between columns: on every cell and header except a row's first. */
export const COL_LINE = "border-l border-l-slate-200";

/** Between the Results and Goals sub-groups: darker than COL_LINE, thinner than a group's. */
export const SUBGROUP_LINE = "border-l border-l-slate-400";

/** The line under a header row: the group row (Overall, Home…) and the column names. */
export const HEAD_LINE = "border-b border-b-slate-300";
