import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { Last5Chips, Last5Heading, last5Direction } from "./cells.tsx";

describe("Last5Chips", () => {
  it("labels the list newest first by default, as the data stores it", () => {
    render(<Last5Chips outcomes={["GG", "NG", "NG"]} />);
    const list = screen.getByRole("list");
    expect(list.getAttribute("aria-label")).toBe("Last 3, newest first: GG, NG, NG");
    expect(Array.from(list.children).map((li) => li.textContent)).toEqual(["GG", "NG", "NG"]);
  });

  it("says oldest first when given that order, and shows chips as given", () => {
    render(<Last5Chips outcomes={["NG", "NG", "GG"]} order="oldest-first" />);
    const list = screen.getByRole("list");
    expect(list.getAttribute("aria-label")).toBe("Last 3, oldest first: NG, NG, GG");
    expect(Array.from(list.children).map((li) => li.textContent)).toEqual(["NG", "NG", "GG"]);
  });

  it("shows – with no results", () => {
    render(<Last5Chips outcomes={[]} />);
    expect(screen.getByText("–")).toBeTruthy();
  });
});

describe("Last5Heading", () => {
  it("points the arrow at the newest result", () => {
    expect(last5Direction("newest-first")).toBe("New ← Old");
    expect(last5Direction("oldest-first")).toBe("Old → New");
  });

  it("hides the arrow from screen readers and says the order in words", () => {
    const { container } = render(<Last5Heading label="Last 5" order="oldest-first" />);
    expect(container.querySelector('[aria-hidden="true"]')?.textContent).toBe("Old → New");
    expect(container.querySelector(".sr-only")?.textContent).toBe(", oldest first");
  });
});
