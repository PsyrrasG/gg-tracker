import { useLayoutEffect } from "react";

/** The site name, last in every document title. */
export const SITE_NAME = "gg-tracker";

/**
 * The description pages without their own use. Kept equal to index.html's static
 * <meta name="description"> (a test checks), which is what crawlers that don't run JS see.
 */
export const DEFAULT_DESCRIPTION =
  "GG/NG and goals statistics for the Premier League, La Liga, Serie A and Bundesliga. Descriptive statistics, not betting advice.";

/** "Arsenal · Premier League · gg-tracker": the parts, most specific first. */
export function pageTitle(...parts: string[]): string {
  return [...parts, SITE_NAME].join(" · ");
}

/** Set the page's <meta name="description">, adding the tag if the document has none. */
export function setMetaDescription(content: string, doc: Document = document): void {
  let meta = doc.head.querySelector<HTMLMetaElement>('meta[name="description"]');
  if (meta === null) {
    meta = doc.createElement("meta");
    meta.name = "description";
    doc.head.append(meta);
  }
  meta.content = content;
}

/**
 * Set the document title and description for the page that renders it. React 19 hoists
 * <title> into <head> and restores nothing on unmount, so every route renders one. The
 * description updates index.html's single tag in place (a hoisted <meta> would add a
 * second one), falling back to the site default so no page keeps another's.
 */
export function PageTitle({ parts, description }: { parts: string[]; description?: string }) {
  const content = description ?? DEFAULT_DESCRIPTION;
  // Layout effect: the tag changes in the same commit as the page, never a frame later.
  useLayoutEffect(() => {
    setMetaDescription(content);
  }, [content]);
  return <title>{pageTitle(...parts)}</title>;
}
