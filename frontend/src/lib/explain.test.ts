import { describe, expect, it } from "vitest";
import { sessionCookie } from "./auth";
import { SESSION_COOKIE } from "./cookies";
import { explain, type Explanation } from "./explain";
import { body, fakeAccessToken, setCookies, stubFetch, testConfig, tokenResponse } from "./testing";

const c = testConfig();

const EXPLANATION: Explanation = {
  user: "bob",
  document: "hr-hiring-plan",
  allowed: false,
  reason: "bob is not on the access list (leadership, people), directly or through a group",
  shared_with: ["leadership", "people"],
  matches: [],
  acts_as: [{ name: "bob", kind: "user", via: ["bob"] }],
};

const post = (payload: unknown, headers: Record<string, string> = {}) =>
  new Request(`${c.appUrl}/api/admin/explain`, {
    method: "POST",
    headers: {
      origin: c.appUrl,
      cookie: sessionCookie(c, { refresh: "refresh-1", user: "lucia" }, 1800).split(";")[0] ?? "",
      "content-type": "application/json",
      ...headers,
    },
    body: JSON.stringify(payload),
  });

const api = (response: () => Response, token = tokenResponse({ access_token: fakeAccessToken("lucia") })) =>
  stubFetch({ "/token": () => token, "/admin/explain": response });

const ok = () => Response.json(EXPLANATION);
const status = (code: number) => () => Response.json({ detail: "x" }, { status: code });

describe("explain", () => {
  it("asks the API as the signed-in user and returns its explanation", async () => {
    const stub = api(ok);
    const response = await explain(post({ user: " bob ", document: "hr-hiring-plan" }), c, stub.fetch);

    expect(response.status).toBe(200);
    expect(response.headers.get("cache-control")).toBe("no-store");
    expect(await response.json()).toEqual(EXPLANATION);
    const [refresh, call] = stub.calls;
    expect(body(refresh?.init ?? {}).get("refresh_token")).toBe("refresh-1");
    expect(call?.url).toBe(`${c.apiUrl}/admin/explain`);
    expect((call?.init.headers as Record<string, string>).authorization).toBe(
      `Bearer ${fakeAccessToken("lucia")}`,
    );
  });

  it("forwards only the two names, never a persona or anything else", async () => {
    const stub = api(ok);
    await explain(post({ user: "bob", document: "d", view_as: "lucia", role: "admin" }), c, stub.fetch);
    expect(stub.calls[1]?.init.body).toBe(JSON.stringify({ user: "bob", document: "d" }));
  });

  it("never sends the browser a token", async () => {
    const response = await explain(post({ user: "bob", document: "d" }), c, api(ok).fetch);
    const everything = JSON.stringify([...response.headers]) + (await response.text());
    expect(everything).not.toContain(fakeAccessToken("lucia"));
    expect(everything).not.toContain("refresh-1");
  });

  it("refuses other sites, signed-out visitors and bad input without calling the API", async () => {
    const cases: [Request, number][] = [
      [post({ user: "bob", document: "d" }, { origin: "http://evil.test" }), 403],
      [post({ user: "bob", document: "d" }, { cookie: "" }), 401],
      [post({ user: "", document: "d" }), 400],
      [post({ user: "bob" }), 400],
      [post({ user: "b".repeat(65), document: "d" }), 400],
      [post({ user: 7, document: "d" }), 400],
    ];
    for (const [request, code] of cases) {
      const stub = api(ok);
      expect((await explain(request, c, stub.fetch)).status).toBe(code);
      expect(stub.calls).toEqual([]);
    }
  });

  it.each([
    [403, 403, "admins-only"],
    [404, 404, "unknown"],
    [422, 400, "input"],
    [500, 503, "unavailable"],
  ])("turns the API's %i into %i %s", async (from, to, error) => {
    const response = await explain(post({ user: "bob", document: "d" }), c, api(status(from)).fetch);
    expect(response.status).toBe(to);
    expect(await response.json()).toEqual({ error });
  });

  it("signs the user out when Keycloak or the API no longer accepts them", async () => {
    const rejected = new Response(JSON.stringify({ error: "invalid_grant" }), { status: 400 });
    for (const stub of [api(ok, rejected), api(status(401))]) {
      const response = await explain(post({ user: "bob", document: "d" }), c, stub.fetch);
      expect(response.status).toBe(401);
      expect(setCookies(response)).toHaveProperty(SESSION_COOKIE, "");
    }
  });

  it("keeps the session cookie current when Keycloak rotates the refresh token", async () => {
    const stub = api(ok, tokenResponse({ refresh_token: "refresh-2" }));
    const response = await explain(post({ user: "bob", document: "d" }), c, stub.fetch);
    expect(Object.keys(setCookies(response))).toContain(SESSION_COOKIE);
  });
});
