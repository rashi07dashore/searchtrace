import { render } from "@testing-library/react";
import { vi } from "vitest";

export interface Call {
  method: string;
  path: string;
  body: unknown;
}

type Reply = unknown | ((call: Call) => unknown);

/** Answer API calls from ``routes``, keyed by "METHOD /path" without the query string. */
export function stubApi(routes: Record<string, Reply>): Call[] {
  const calls: Call[] = [];
  vi.stubGlobal(
    "fetch",
    vi.fn(async (input: string, init?: RequestInit) => {
      const path = input.replace("/api/v1", "");
      const method = init?.method ?? "GET";
      const call = { method, path, body: init?.body ? JSON.parse(String(init.body)) : undefined };
      calls.push(call);
      const reply = routes[`${method} ${path.split("?")[0]}`];
      if (reply === undefined) return failure(404, `No stub for ${method} ${path}`);
      const value = typeof reply === "function" ? reply(call) : reply;
      return value instanceof Response ? value : Response.json(value);
    }),
  );
  return calls;
}

export function failure(status: number, message: string): Response {
  return Response.json({ error: { code: "x", message, details: null } }, { status });
}

export { render };
