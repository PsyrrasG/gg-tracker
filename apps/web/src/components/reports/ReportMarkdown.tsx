import type { ReactNode } from "react";
import Markdown, { type Components, defaultUrlTransform } from "react-markdown";
import { Link } from "react-router";

/** The live site; links into it become in-app links. */
export const SITE_URL = "https://psyrrasg.github.io/gg-tracker/";

/**
 * The only elements a report may produce. Anything else (images, tables, code blocks,
 * headings below h2) is unwrapped to its text. Raw HTML is never rendered: `skipHtml`
 * drops it, and react-markdown doesn't parse it into elements in the first place.
 */
export const ALLOWED_ELEMENTS = ["h1", "h2", "p", "ul", "ol", "li", "strong", "em", "a", "br"];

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
  h1: ({ children }) => <h1 className="text-3xl font-semibold">{children}</h1>,
  h2: ({ children }) => <h2 className="mt-8 text-xl font-semibold">{children}</h2>,
  p: ({ children }) => <p className="mt-4 text-slate-800">{children}</p>,
  ul: ({ children }) => (
    <ul className="mt-3 list-disc space-y-2 pl-6 text-slate-800">{children}</ul>
  ),
  ol: ({ children }) => (
    <ol className="mt-3 list-decimal space-y-2 pl-6 text-slate-800">{children}</ol>
  ),
  a: ({ href, children }) => <ReportLink href={href}>{children}</ReportLink>,
};

/** A weekly report's Markdown, rendered safely: a fixed set of elements, no raw HTML. */
export function ReportMarkdown({ markdown }: { markdown: string }) {
  return (
    <Markdown
      skipHtml
      allowedElements={ALLOWED_ELEMENTS}
      unwrapDisallowed
      urlTransform={safeUrl}
      components={components}
    >
      {markdown}
    </Markdown>
  );
}

export default ReportMarkdown;
