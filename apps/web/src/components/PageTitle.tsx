/** The site name, last in every document title. */
export const SITE_NAME = "gg-tracker";

/** "Arsenal · Premier League · gg-tracker": the parts, most specific first. */
export function pageTitle(...parts: string[]): string {
  return [...parts, SITE_NAME].join(" · ");
}

/**
 * Set the document title for the page that renders it. React 19 hoists <title> into
 * <head> and restores nothing on unmount, so every route renders one.
 */
export function PageTitle({ parts }: { parts: string[] }) {
  return <title>{pageTitle(...parts)}</title>;
}
