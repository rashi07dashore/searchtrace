import { afterEach, expect, test, vi } from "vitest";
import { GET, POST } from "@/app/api/[...path]/route";

const upstream = vi.fn();
afterEach(() => upstream.mockReset());

function call(host: string, init?: RequestInit) {
  vi.stubGlobal("fetch", upstream);
  const request = new Request("http://localhost:3000/api/v1/sessions?q=a", init);
  request.headers.set("host", host);
  return request;
}

test("forwards the path, query, body and origin", async () => {
  upstream.mockResolvedValue(Response.json({ ok: true }, { status: 201 }));
  const headers = { origin: "https://evil.example", cookie: "private=1" };
  const response = await POST(call("localhost:3000", { method: "POST", body: "{}", headers }));
  expect(response.status).toBe(201);
  const [url, init] = upstream.mock.calls[0];
  expect(url).toBe("http://127.0.0.1:8000/api/v1/sessions?q=a");
  expect(init.headers.get("origin")).toBe("https://evil.example");
  expect(init.headers.get("cookie")).toBeNull();
});

test("refuses unknown hosts and explains a stopped API", async () => {
  expect((await GET(call("evil.example"))).status).toBe(400);
  expect(upstream).not.toHaveBeenCalled();
  upstream.mockRejectedValue(new TypeError("fetch failed"));
  const response = await GET(call("127.0.0.1:3000"));
  expect(response.status).toBe(502);
  expect((await response.json()).error.message).toContain("searchtrace-api serve");
});
