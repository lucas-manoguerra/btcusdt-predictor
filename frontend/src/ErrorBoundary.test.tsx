import { render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { ErrorBoundary } from "./ErrorBoundary";

function BrokenView(): never {
  throw new Error("chart initialization failed");
}

afterEach(() => vi.restoreAllMocks());

describe("ErrorBoundary", () => {
  it("keeps the application visible and reports the rendering error", () => {
    vi.spyOn(console, "error").mockImplementation(() => undefined);
    render(<ErrorBoundary><BrokenView /></ErrorBoundary>);

    expect(screen.getByRole("alert")).toBeInTheDocument();
    expect(screen.getByText("chart initialization failed")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Reintentar vista" })).toBeInTheDocument();
  });
});
