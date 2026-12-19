import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { Last5Chips } from "./cells.tsx";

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
