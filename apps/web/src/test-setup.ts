import { cleanup, configure } from "@testing-library/react";
import { afterEach, vi } from "vitest";

// findBy*/waitFor wait up to 5 s instead of 1 s. Page tests load JSON and lazy chunks,
// and with every file running in parallel a first render can take over a second on a
// busy machine. A real failure still fails, just later.
configure({ asyncUtilTimeout: 5000 });

// Vitest runs without globals, so Testing Library can't register its own cleanup.
afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
  vi.unstubAllEnvs();
});
