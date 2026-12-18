import { connection } from "next/server";
import { Suspense } from "react";

import { fetchHealth, type HealthResult } from "@/lib/health";

const MESSAGES: Record<HealthResult["kind"], string> = {
  ok: "API and database are up.",
  degraded: "API is up, but the database is not ready.",
  unreachable: "API is unreachable.",
};

async function ApiStatus() {
  await connection(); // render per request, never at build time
  const health = await fetchHealth(process.env.API_URL ?? "http://localhost:8000");
  return (
    <p role="status" data-health={health.kind}>
      {MESSAGES[health.kind]}
      {health.kind === "ok" ? ` pgvector ${health.pgvector}.` : null}
    </p>
  );
}

export default function Home() {
  return (
    <main>
      <h1>Structa</h1>
      <p>AI copilot for data migration.</p>
      <Suspense fallback={<p role="status">Checking API…</p>}>
        <ApiStatus />
      </Suspense>
    </main>
  );
}
