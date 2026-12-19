import type { ReactNode } from "react";
import type { League } from "../types/generated.ts";

/**
 * A competition's icon: a national flag for a domestic league, or a generic trophy for
 * a cup (none yet). Never a competition's official logo; those are trademarks.
 */
export type IconSpec = { kind: "flag"; flag: Flag } | { kind: "trophy" };

export type Flag = "eng" | "esp" | "ita" | "ger";

/** The one place that says which icon each competition gets. */
export const COMPETITION_ICONS: Record<League, IconSpec> = {
  E0: { kind: "flag", flag: "eng" },
  SP1: { kind: "flag", flag: "esp" },
  I1: { kind: "flag", flag: "ita" },
  D1: { kind: "flag", flag: "ger" },
};

// Simplified national flags, drawn on a 16×12 box (public domain designs; Spain's
// civil flag, without the coat of arms, which wouldn't show at this size anyway).
const FLAGS: Record<Flag, ReactNode> = {
  eng: (
    <>
      <rect width="16" height="12" fill="#ffffff" />
      <rect x="6.5" width="3" height="12" fill="#ce1124" />
      <rect y="4.5" width="16" height="3" fill="#ce1124" />
    </>
  ),
  esp: (
    <>
      <rect width="16" height="12" fill="#aa151b" />
      <rect y="3" width="16" height="6" fill="#f1bf00" />
    </>
  ),
  ita: (
    <>
      <rect width="16" height="12" fill="#ffffff" />
      <rect width="5.34" height="12" fill="#009246" />
      <rect x="10.66" width="5.34" height="12" fill="#ce2b37" />
    </>
  ),
  ger: (
    <>
      <rect width="16" height="12" fill="#000000" />
      <rect y="4" width="16" height="4" fill="#dd0000" />
      <rect y="8" width="16" height="4" fill="#ffce00" />
    </>
  ),
};

/** A generic cup outline, in the text colour. */
const TROPHY = (
  <path
    d="M5 1.5h6v3a3 3 0 0 1-6 0zM5 2.5H3a2 2 0 0 0 2 2.5M11 2.5h2a2 2 0 0 1-2 2.5M8 7.5v2M5.5 10.5h5"
    fill="none"
    stroke="currentColor"
    strokeWidth="1.2"
    strokeLinecap="round"
    strokeLinejoin="round"
  />
);

/** Small (16×12) beside tab and link text, large (24×18) beside a page heading. */
const SIZE = { sm: { width: 16, height: 12 }, lg: { width: 24, height: 18 } } as const;

type Size = keyof typeof SIZE;

/** Decorative: hidden from assistive tech, the league's name stays as text beside it. */
export function CompetitionIcon({ spec, size = "sm" }: { spec: IconSpec; size?: Size }) {
  return (
    <svg
      viewBox="0 0 16 12"
      {...SIZE[size]}
      aria-hidden="true"
      focusable="false"
      data-icon={spec.kind === "flag" ? spec.flag : "trophy"}
      className="inline-block shrink-0 rounded-[1px]"
    >
      {spec.kind === "flag" ? (
        <>
          {FLAGS[spec.flag]}
          {/* A thin outline so white parts (England, Italy) show on a white page. */}
          <rect
            x="0.25"
            y="0.25"
            width="15.5"
            height="11.5"
            fill="none"
            stroke="#94a3b8"
            strokeWidth="0.5"
          />
        </>
      ) : (
        TROPHY
      )}
    </svg>
  );
}

/** The league's icon. */
export function LeagueIcon({ code, size = "sm" }: { code: League; size?: Size }) {
  return <CompetitionIcon spec={COMPETITION_ICONS[code]} size={size} />;
}

/** The icon then the name, as one inline unit (tabs, headings, links). */
export function LeagueLabel({ code, name }: { code: League; name: string }) {
  return (
    <span className="inline-flex items-center gap-1.5">
      <LeagueIcon code={code} />
      {name}
    </span>
  );
}
