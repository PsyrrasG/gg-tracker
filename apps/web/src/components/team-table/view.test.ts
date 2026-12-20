import { describe, expect, it } from "vitest";
import { parseView, VIEWS, viewToSearch } from "./view.ts";

describe("the table view in the URL", () => {
  it("round-trips every view, keeping other params", () => {
    for (const { id } of VIEWS) {
      const search = viewToSearch(id, new URLSearchParams("sort=team&dir=asc&view=home"));
      expect(parseView(search)).toBe(id);
      expect(search.get("sort")).toBe("team");
      expect(search.has("view")).toBe(id !== "all");
    }
  });

  it.each(["", "view=all", "view=bogus"])("shows every group for %j", (query) => {
    expect(parseView(new URLSearchParams(query))).toBe("all");
  });
});
