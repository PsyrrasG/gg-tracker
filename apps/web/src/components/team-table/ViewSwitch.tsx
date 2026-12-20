import { type TableView, VIEWS } from "./view.ts";

/** Buttons that show every column group of the team table, or only one. */
export function ViewSwitch({
  view,
  onChange,
}: {
  view: TableView;
  onChange: (view: TableView) => void;
}) {
  return (
    <fieldset className="flex flex-wrap items-center gap-1 text-sm">
      <legend className="sr-only">Column groups to show</legend>
      {VIEWS.map(({ id, label }) => (
        <button
          key={id}
          type="button"
          aria-pressed={view === id}
          onClick={() => onChange(id)}
          className={`rounded-md border px-3 py-1.5 font-medium focus-visible:outline-2 focus-visible:outline-sky-600 ${
            view === id
              ? "border-sky-700 bg-sky-700 text-white"
              : "border-slate-200 bg-white text-slate-700 hover:bg-slate-200"
          }`}
        >
          {label}
        </button>
      ))}
    </fieldset>
  );
}
