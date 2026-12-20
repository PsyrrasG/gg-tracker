/**
 * Group a parsed report into cards, without touching its Markdown (ADR-0013): each `##`
 * section becomes a <section>, all of them inside one <div>. What comes before the first
 * section stays above, and the closing note, which has no heading of its own, stays below.
 */
import type { ExtraProps } from "react-markdown";

/** A parsed element, typed through react-markdown so `hast` isn't a dependency. */
export type ReportElement = NonNullable<ExtraProps["node"]>;
type Child = ReportElement["children"][number];
/** The document: anything with children that aren't all elements (whitespace, a doctype). */
type Tree = { children: (Child | { type: "doctype" })[] };

const isElement = (node: { type: string }, tag?: string): node is ReportElement =>
  node.type === "element" && (tag === undefined || (node as ReportElement).tagName === tag);

const isBlank = (node: Child): boolean => node.type === "text" && node.value.trim() === "";

/** The text inside an element, links and bold included. */
export function textOf(node: Child): string {
  if (node.type === "text") return node.value;
  return node.type === "element" ? node.children.map(textOf).join("") : "";
}

function linksToSupport(node: Child): boolean {
  if (!isElement(node)) return false;
  const href = node.tagName === "a" ? String(node.properties.href ?? "") : "";
  return (
    /^https?:\/\/(www\.)?begambleaware\.org(\/|$)/i.test(href) || node.children.some(linksToSupport)
  );
}

/** The responsible-gambling line: a paragraph with the support link, or all in italics. */
function isClosingNote(node: Tree["children"][number]): boolean {
  if (!isElement(node, "p")) return false;
  const content = node.children.filter((child) => !isBlank(child));
  return linksToSupport(node) || (content.length === 1 && content.every((c) => isElement(c, "em")));
}

const wrap = (tagName: "div" | "section", children: Child[]): ReportElement => ({
  type: "element",
  tagName,
  properties: {},
  children,
});

/** A rehype plugin. A report with no `##` heading is left as it is. */
export function groupSections() {
  return (tree: Tree): void => {
    const nodes = tree.children;
    const first = nodes.findIndex((node) => isElement(node, "h2"));
    if (first === -1) return;
    const last = nodes.findLastIndex((node) => isElement(node, "h2"));
    const note = nodes.findIndex((node, i) => i > last && isClosingNote(node));
    const end = note === -1 ? nodes.length : note;

    const sections: ReportElement[] = [];
    for (const node of nodes.slice(first, end) as Child[]) {
      if (isElement(node, "h2")) sections.push(wrap("section", []));
      sections.at(-1)?.children.push(node);
    }
    tree.children = [...nodes.slice(0, first), wrap("div", sections), ...nodes.slice(end)];
  };
}
