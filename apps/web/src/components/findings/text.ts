/**
 * Plain-text pieces of the findings page, derived from findings.json so the copy can't
 * drift from the numbers: chart rows, screen-reader summaries and takeaways.
 *
 * Honesty rule (CLAUDE.md): nothing here may suggest a team is "due". A difference is
 * described as a past pattern, never as a prediction.
 */
import { ratePct } from "../../format.ts";
import type {
  FindingsFile,
  RateInterval,
  RuleFinding,
  RuleSeason,
  TeamRateTable,
} from "../../types/generated.ts";

/** One bar: a rate (0–1) with its Wilson 95 % interval. */
export type Row = {
  label: string;
  rate: number | null;
  interval: RateInterval | null;
  hits: number;
  n: number;
};

export function tableRows(table: TeamRateTable): Row[] {
  return table.buckets.map((b) => ({
    label: b.label,
    rate: b.rate,
    interval: b.interval,
    hits: b.hits,
    n: b.n,
  }));
}

/** Short labels for the three rules, in the file's order. */
export const RULE_LABELS: Record<RuleFinding["id"], string> = {
  baseline: "Every match",
  season_averages: "Season averages",
  after_a_blank: "After a blank",
};

export function ruleRows(rules: readonly RuleFinding[]): Row[] {
  return rules.map((r) => ({
    label: RULE_LABELS[r.id],
    rate: r.overall.rate,
    interval: r.overall.interval,
    hits: r.overall.hits,
    n: r.overall.selected,
  }));
}

export function overlaps(a: RateInterval, b: RateInterval): boolean {
  return a.low <= b.high && b.low <= a.high;
}

const count = (n: number) => n.toLocaleString("en-GB");

/** "79.7% (74.3–84.2%), 200 of 251". */
export function rowDetail(row: Row): string {
  if (row.rate === null || row.interval === null) return "no observations";
  return `${ratePct(row.rate)}% (95% interval ${ratePct(row.interval.low)}–${ratePct(
    row.interval.high,
  )}%), ${count(row.hits)} of ${count(row.n)}`;
}

/** How the page talks about one team-rate table. */
export type TableWording = {
  /** "teams scored" */
  subject: string;
  /** "after scoring in their last match" (the 0 bucket) */
  afterNone: string;
  /** ["blank", "blanks"]: "after 1 blank", "after 2+ blanks" */
  streakNoun: readonly [string, string];
  /** Why "less often" isn't surprising, if there's an obvious reason. */
  lessReason?: string;
};

/**
 * One or two sentences on what the table shows, compared with the 0 bucket:
 * "no sign" when every other bucket's interval overlaps it, otherwise the direction of
 * each difference, always as a past pattern.
 */
export function takeaway(table: TeamRateTable, wording: TableWording): string {
  const [first, ...rest] = tableRows(table);
  if (!first?.interval || first.rate === null) return "Not enough data yet.";
  const ref = first.interval;
  const others = rest.filter((r) => r.interval !== null && r.rate !== null);
  const differ = others.filter((r) => r.interval && !overlaps(r.interval, ref));
  const [one, many] = wording.streakNoun;
  const after = (r: Row) => `after ${r.label} ${r.label === "1" ? one : many}`;
  const list = others.map((r) => `${ratePct(r.rate)}% ${after(r)}`).join(", ");
  const base = `${wording.subject} ${ratePct(first.rate)}% of the time ${wording.afterNone}`;
  if (differ.length === 0) {
    return `No sign that a streak changes the chance: ${base}, and ${list}. The 95% intervals overlap.`;
  }
  const parts = differ.map((r) => {
    const more = (r.rate ?? 0) > (first.rate ?? 0);
    const direction = more ? "more" : "less";
    const reason = !more && wording.lessReason ? ` (${wording.lessReason})` : "";
    const note = more
      ? "That is a past pattern, not a sign that anything is owed."
      : `That is the opposite of "due"${reason}.`;
    return `${capitalise(after(r))}, ${wording.subject} ${direction} often: ${ratePct(r.rate)}% against ${ratePct(first.rate)}%. ${note}`;
  });
  const same = others.filter((r) => !differ.includes(r));
  const rest2 = same.length
    ? ` ${capitalise(same.map(after).join(" and "))} made no clear difference.`
    : "";
  return `${parts.join(" ")}${rest2}`;
}

function capitalise(text: string): string {
  return `${text.charAt(0).toUpperCase()}${text.slice(1)}`;
}

/** The screen-reader label for a bar chart of rows. */
export function barSummary(title: string, rows: readonly Row[], reference?: number): string {
  const bars = rows.map((r) => `${r.label}: ${rowDetail(r)}`).join("; ");
  const ref = reference === undefined ? "" : ` Overall: ${ratePct(reference)}%.`;
  const end = /[.?!]$/.test(title) ? "" : ".";
  return `${title}${end} ${bars}.${ref}`;
}

/** Seasons in which a rule's GG rate was above that season's baseline. */
export function seasonsAbove(rule: RuleFinding): { above: number; total: number } {
  const seasons = rule.by_season.filter(
    (s): s is RuleSeason & { rate: number; baseline_rate: number } =>
      s.rate !== null && s.baseline_rate !== null,
  );
  return {
    above: seasons.filter((s) => s.rate > s.baseline_rate).length,
    total: seasons.length,
  };
}

/** The season-by-season chart's summary: the span and how often each rule beat the baseline. */
export function seasonSummary(rules: readonly RuleFinding[], seasons: readonly string[]): string {
  const span = seasons.length ? `${seasons[0]} to ${seasons.at(-1)}` : "no seasons";
  const lines = rules
    .filter((r) => r.id !== "baseline")
    .map((r) => {
      const { above, total } = seasonsAbove(r);
      return `${RULE_LABELS[r.id]} was above the baseline in ${above} of ${total} seasons`;
    });
  return `GG rate by season, ${span}: ${lines.join("; ")}.`;
}

/** Whether a row is clearly above the reference (higher, intervals don't overlap). */
function clearlyAbove(row: Row, ref: Row): boolean {
  return (
    row.rate !== null &&
    ref.rate !== null &&
    row.interval !== null &&
    ref.interval !== null &&
    row.rate > ref.rate &&
    !overlaps(row.interval, ref.interval)
  );
}

/**
 * The page's headline, from the data: did anything point the "due" way (a streak bucket
 * clearly above its 0 bucket, or the after-a-blank rule clearly above the baseline)? And
 * did season averages clearly beat the baseline?
 */
export function verdict(findings: FindingsFile): { due: boolean; averages: boolean } {
  const tables = Object.values(findings.team_rates);
  const dueInTables = tables.some((t) => {
    const [first, ...rest] = tableRows(t);
    return first !== undefined && rest.some((r) => clearlyAbove(r, first));
  });
  const rows = new Map(findings.rules.map((r) => [r.id, ruleRows([r])[0]]));
  const baseline = rows.get("baseline");
  const blank = rows.get("after_a_blank");
  const averages = rows.get("season_averages");
  return {
    due: dueInTables || (!!blank && !!baseline && clearlyAbove(blank, baseline)),
    averages: !!averages && !!baseline && clearlyAbove(averages, baseline),
  };
}
