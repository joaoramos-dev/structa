export type HealthResult =
  | { kind: "ok"; pgvector: string }
  | { kind: "degraded"; database: "ok" | "unavailable" }
  | { kind: "unreachable" };

type FetchImpl = (input: string, init?: RequestInit) => Promise<Response>;

type HealthBody = {
  status: "ok" | "degraded";
  database: "ok" | "unavailable";
  pgvector: string | null;
};

function isHealthBody(value: unknown): value is HealthBody {
  if (typeof value !== "object" || value === null) return false;
  const v = value as Record<string, unknown>;
  return (
    (v.status === "ok" || v.status === "degraded") &&
    (v.database === "ok" || v.database === "unavailable") &&
    (typeof v.pgvector === "string" || v.pgvector === null)
  );
}

/** Ask the API for its health. Never throws: failures become `unreachable`. */
export async function fetchHealth(
  apiUrl: string,
  fetchImpl: FetchImpl = fetch,
): Promise<HealthResult> {
  const url = `${apiUrl.replace(/\/+$/, "")}/health`;
  try {
    const response = await fetchImpl(url, {
      cache: "no-store",
      signal: AbortSignal.timeout(3000),
    });
    const body: unknown = await response.json();
    if (!isHealthBody(body)) return { kind: "unreachable" };
    if (body.status === "ok" && body.pgvector !== null) {
      return { kind: "ok", pgvector: body.pgvector };
    }
    return { kind: "degraded", database: body.database };
  } catch {
    return { kind: "unreachable" };
  }
}
