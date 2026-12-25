/**
 * Passes browser requests on to the SearchTrace API, so the browser needs only one origin.
 * The API checks the forwarded Origin header; the Host header is checked here.
 */

const DEFAULT_API = "http://127.0.0.1:8000";

function allowedHosts(): string[] {
  const configured = process.env.SEARCHTRACE_ALLOWED_HOSTS || "localhost,127.0.0.1";
  return configured.split(",").map((host) => host.trim());
}

function failure(status: number, code: string, message: string): Response {
  return Response.json({ error: { code, message, details: null } }, { status });
}

async function forward(request: Request): Promise<Response> {
  const url = new URL(request.url);
  const host = (request.headers.get("host") ?? "").replace(/:\d+$/, "");
  if (!allowedHosts().includes(host)) {
    return failure(400, "forbidden_host", "This host name is not allowed.");
  }
  const headers = new Headers();
  for (const name of ["content-type", "origin"]) {
    const value = request.headers.get(name);
    if (value) headers.set(name, value);
  }
  try {
    const response = await fetch(
      (process.env.SEARCHTRACE_API_URL || DEFAULT_API) + url.pathname + url.search,
      {
        method: request.method,
        headers,
        body: request.method === "GET" ? undefined : await request.arrayBuffer(),
        cache: "no-store",
      },
    );
    return new Response(response.body, {
      status: response.status,
      headers: {
        "content-type": response.headers.get("content-type") ?? "application/json",
        "cache-control": "no-store",
      },
    });
  } catch {
    return failure(
      502,
      "api_unavailable",
      "The SearchTrace API is not running. Start it with: uv run searchtrace-api serve",
    );
  }
}

export { forward as GET, forward as POST };
