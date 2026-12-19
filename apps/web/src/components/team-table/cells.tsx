import { MISSING } from "../../format.ts";
import type { Outcome, Run } from "../../types/generated.ts";

const OUTCOME_STYLE: Record<Outcome, string> = {
  GG: "bg-emerald-100 text-emerald-900 ring-emerald-300",
  NG: "bg-slate-200 text-slate-800 ring-slate-300",
};

/**
 * The current run as a pill: "GG 3". The text carries the meaning, not just the colour.
 * `compact` trims the padding for dense tables (the fixtures page).
 */
export function RunPill({ run, compact = false }: { run: Run | null; compact?: boolean }) {
  if (run === null) return <span>{MISSING}</span>;
  const size = compact ? "px-1.5 text-[11px] leading-4" : "px-2 py-0.5 text-xs";
  return (
    <span
      className={`inline-block whitespace-nowrap rounded-full font-semibold ring-1 ${size} ${OUTCOME_STYLE[run.kind]}`}
    >
      {run.kind} {run.length}
    </span>
  );
}

/** One match's outcome as a chip: the text carries the meaning, not just the colour. */
export function OutcomeChip({ outcome }: { outcome: Outcome }) {
  return (
    <span
      className={`inline-block rounded px-1.5 text-xs leading-5 font-semibold ring-1 ${OUTCOME_STYLE[outcome]}`}
    >
      {outcome}
    </span>
  );
}

/**
 * The last outcomes as small chips, in the order given: newest first (the default, as
 * the data stores them) or oldest first. The label says which, so the order is never
 * conveyed by position alone.
 */
export function Last5Chips({
  outcomes,
  order = "newest-first",
  compact = false,
}: {
  outcomes: Outcome[];
  order?: "newest-first" | "oldest-first";
  /** Narrower chips for dense tables (the fixtures page). */
  compact?: boolean;
}) {
  if (outcomes.length === 0) return <span>{MISSING}</span>;
  const which = order === "newest-first" ? "newest first" : "oldest first";
  return (
    <ol
      className={`flex ${compact ? "gap-px" : "gap-0.5"}`}
      aria-label={`Last ${outcomes.length}, ${which}: ${outcomes.join(", ")}`}
    >
      {outcomes.map((outcome, i) => (
        <li
          // Position is the identity here: the order is fixed for each list.
          // biome-ignore lint/suspicious/noArrayIndexKey: fixed-order list
          key={i}
          aria-hidden="true"
          className={`rounded text-[10px] leading-4 font-semibold ring-1 ${compact ? "px-0.5" : "px-1"} ${OUTCOME_STYLE[outcome]}`}
        >
          {outcome}
        </li>
      ))}
    </ol>
  );
}

/**
 * A count of matches in a row without scoring (or conceding). Counts of 1 or more are
 * highlighted so they're easy to find. They describe what happened, not what's next.
 */
export function StreakValue({ value }: { value: number }) {
  if (value < 1) return <span className="text-slate-500">{value}</span>;
  return (
    <span
      data-highlight="true"
      className="inline-block min-w-6 rounded bg-amber-100 px-1 font-semibold text-amber-900"
    >
      {value}
    </span>
  );
}
