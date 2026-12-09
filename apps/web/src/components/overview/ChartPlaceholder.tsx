/** Holds the chart's place, at its height, while the chart's code loads. */
export function ChartPlaceholder() {
  return (
    <section
      aria-label="GG % by matchday (loading)"
      aria-busy="true"
      className="flex min-h-72 flex-col rounded-lg border border-slate-200 bg-white p-4"
    >
      <h2 className="text-sm font-semibold text-slate-900">GG % by matchday</h2>
      <p className="mt-3 text-sm text-slate-500">Loading chart…</p>
    </section>
  );
}
