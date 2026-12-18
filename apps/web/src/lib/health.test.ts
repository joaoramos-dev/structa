import { describe, expect, it, vi } from "vitest";

import { fetchHealth } from "./health";

function jsonResponse(status: number, body: unknown): Response {
  return new Response(JSON.stringify(body), {
    status,
    headers: { "content-type": "application/json" },
  });
}

describe("fetchHealth", () => {
  it("returns ok with the pgvector version when the API is healthy", async () => {
    const fetchImpl = vi.fn(async () =>
      jsonResponse(200, { status: "ok", database: "ok", pgvector: "0.8.1" }),
    );

    const result = await fetchHealth("http://api:8000", fetchImpl);

    expect(fetchImpl).toHaveBeenCalledWith("http://api:8000/health", expect.anything());
    expect(result).toEqual({ kind: "ok", pgvector: "0.8.1" });
  });

  it("returns degraded when the API answers 503", async () => {
    const fetchImpl = vi.fn(async () =>
      jsonResponse(503, { status: "degraded", database: "unavailable", pgvector: null }),
    );

    expect(await fetchHealth("http://api:8000", fetchImpl)).toEqual({
      kind: "degraded",
      database: "unavailable",
    });
  });

  it("returns unreachable when the request fails", async () => {
    const fetchImpl = vi.fn(async () => {
      throw new TypeError("fetch failed");
    });

    expect(await fetchHealth("http://api:8000", fetchImpl)).toEqual({ kind: "unreachable" });
  });

  it("returns unreachable when the body is not the expected shape", async () => {
    const fetchImpl = vi.fn(async () => jsonResponse(200, { hello: "world" }));

    expect(await fetchHealth("http://api:8000", fetchImpl)).toEqual({ kind: "unreachable" });
  });

  it("tolerates a trailing slash in the base URL", async () => {
    const fetchImpl = vi.fn(async () =>
      jsonResponse(200, { status: "ok", database: "ok", pgvector: "0.8.1" }),
    );

    await fetchHealth("http://api:8000/", fetchImpl);

    expect(fetchImpl).toHaveBeenCalledWith("http://api:8000/health", expect.anything());
  });
});
