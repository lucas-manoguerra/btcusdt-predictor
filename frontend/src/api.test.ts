import { afterEach, describe, expect, it, vi } from "vitest";
import { api, formatBytes, formatDate } from "./api";

afterEach(() => vi.unstubAllGlobals());

describe("api client", () => {
  it("returns decoded JSON for successful responses", async () => {
    vi.stubGlobal("fetch", vi.fn().mockResolvedValue(new Response(JSON.stringify({ status: "ok" }))));
    await expect(api<{ status: string }>("/health")).resolves.toEqual({ status: "ok" });
    expect(fetch).toHaveBeenCalledWith("/api/health", undefined);
  });

  it("throws a useful error for failed responses", async () => {
    vi.stubGlobal("fetch", vi.fn().mockResolvedValue(new Response("database unavailable", { status: 503 })));
    await expect(api("/health")).rejects.toThrow("database unavailable");
  });
});

describe("formatters", () => {
  it("formats file sizes in MB and GB", () => {
    expect(formatBytes(5 * 1024 ** 2)).toBe("5.00 MB");
    expect(formatBytes(2 * 1024 ** 3)).toBe("2.00 GB");
  });

  it("handles missing timestamps and formats valid timestamps", () => {
    expect(formatDate(null)).toBe("Sin datos");
    expect(formatDate("2026-12-09T12:00:00Z")).not.toBe("Sin datos");
  });
});
