import { type ReactNode, useMemo } from "react";
import Markdown, { type Components, defaultUrlTransform } from "react-markdown";
import { Link } from "react-router";
import { isLeague } from "../../data/loader.ts";
import type { LeagueRef } from "../../types/generated.ts";
import { LeagueIcon } from "../LeagueIcon.tsx";
import { groupSections, textOf } from "./sections.ts";

/** The live site; links into it become in-app links. */
export const SITE_URL = "https://psyrrasg.github.io/gg-tracker/";

/**
 * The only elements a report may produce. Anything else (images, tables, code blocks,
 * headings below h2) is unwrapped to its text. Raw HTML is never rendered: `skipHtml`
 * drops it, and react-markdown doesn't parse it into elements in the first place.
 */
export const ALLOWED_ELEMENTS = ["h1", "h2", "p", "ul", "ol", "li", "strong", "em", "a", "br"];

/**
 * The wrappers `groupSections` adds around the sections. Markdown can't produce them:
 * they'd have to be raw HTML, which is dropped.
 */
const LAYOUT_ELEMENTS = ["div", "section"];

/** Only http(s) links survive; everything else (javascript:, data:, mailto:) is removed. */
export function safeUrl(url: string): string {
  const cleaned = defaultUrlTransform(url);
  return /^https?:\/\//i.test(cleaned) ? cleaned : "";
}

function ReportLink({ href, children }: { href?: string | undefined; children?: ReactNode }) {
  if (!href) return <span>{children}</span>;
  if (href.startsWith(`${SITE_URL}#/`)) {
    return (
      <Link to={href.slice(`${SITE_URL}#`.length)} className="underline">
        {children}
      </Link>
    );
  }
  return (
    <a href={href} className="underline" rel="noopener noreferrer nofollow">
      {children}
    </a>
  );
}

const components: Components = {
  h1: ({ children }) => <h1 className="max-w-3xl text-3xl font-semibold">{children}</h1>,
  div: ({ children }) => <div className="mt-6 grid gap-4 lg:grid-cols-2">{children}</div>,
  section: ({ children }) => (
    <section className="min-w-0 rounded-lg border border-slate-200 bg-white p-4">
      {children}
    </section>
  ),
  p: ({ children }) => <p className="mt-4 max-w-3xl text-slate-800">{children}</p>,
  ul: ({ children }) => (
    <ul className="mt-3 max-w-3xl list-disc space-y-2 pl-6 text-slate-800">{children}</ul>
  ),
  ol: ({ children }) => (
    <ol className="mt-3 max-w-3xl list-decimal space-y-2 pl-6 text-slate-800">{children}</ol>
  ),
  a: ({ href, children }) => <ReportLink href={href}>{children}</ReportLink>,
};

type LeagueName = Pick<LeagueRef, "code" | "name">;

/** A section's heading, with the flag when it's a league's name (as index.json has it). */
function sectionHeading(leagues: readonly LeagueName[]): NonNullable<Components["h2"]> {
  return ({ node, children }) => {
    const name = node ? textOf(node).trim() : "";
    const code = leagues.find((league) => league.name === name)?.code;
    return (
      <h2 className="flex items-center gap-2 text-xl font-semibold">
        {isLeague(code) && <LeagueIcon code={code} size="lg" />}
        <span>{children}</span>
      </h2>
    );
  };
}

const NO_LEAGUES: readonly LeagueName[] = [];

/**
 * A weekly report's Markdown, rendered safely: a fixed set of elements, no raw HTML. Each
 * `##` section is a card, two to a row on wide screens.
 */
export function ReportMarkdown({
  markdown,
  leagues = NO_LEAGUES,
}: {
  markdown: string;
  /** index.json's leagues, for the flags; without them the cards have none. */
  leagues?: readonly LeagueName[];
}) {
  const withHeading = useMemo(() => ({ ...components, h2: sectionHeading(leagues) }), [leagues]);
  return (
    <Markdown
      skipHtml
      rehypePlugins={[groupSections]}
      allowedElements={[...ALLOWED_ELEMENTS, ...LAYOUT_ELEMENTS]}
      unwrapDisallowed
      urlTransform={safeUrl}
      components={withHeading}
    >
      {markdown}
    </Markdown>
  );
}

export default ReportMarkdown;
