import { describe, expect, it } from "vitest";
import { ask, askAgent } from "./ask";
import { sessionCookie } from "./auth";
import { SESSION_COOKIE } from "./cookies";
import { refreshTokens, usernameOf } from "./oidc";
import { body, fakeAccessToken, setCookies, sse, stubFetch, testConfig, tokenResponse } from "./testing";

const c = testConfig();
const STREAM = 'event: answer\ndata: {"text": "25 days"}\n\nevent: done\ndata: {"found": true}\n\n';

const sessionHeader = (refresh = "refresh-1", user = "bob") =>
  sessionCookie(c, { refresh, user }, 1800).split(";")[0] ?? "";

const post = (payload: unknown, headers: Record<string, string> = {}) =>
  new Request(`${c.appUrl}/api/ask`, {
    method: "POST",
    headers: { origin: c.appUrl, cookie: sessionHeader(), "content-type": "application/json", ...headers },
    body: typeof payload === "string" ? payload : JSON.stringify(payload),
  });

const works = () =>
  stubFetch({
    "/token": () => tokenResponse({ access_token: fakeAccessToken("bob") }),
    "/ask": () => sse(STREAM),
  });

describe("ask", () => {
  it("asks the API as the user and streams the reply back", async () => {
    const stub = works();
    const response = await ask(post({ question: "How many PTO days?" }), c, stub.fetch);

    expect(response.status).toBe(200);
    expect(response.headers.get("content-type")).toBe("text/event-stream");
    expect(response.headers.get("cache-control")).toBe("no-store");
    expect(await response.text()).toBe(STREAM);
    const [refresh, api] = stub.calls;
    expect(body(refresh?.init ?? {}).get("refresh_token")).toBe("refresh-1");
    const headers = api?.init.headers as Record<string, string>;
    expect(headers.authorization).toBe(`Bearer ${fakeAccessToken("bob")}`);
    expect(api?.init.body).toBe(JSON.stringify({ question: "How many PTO days?" }));
  });

  it("never sends the browser a token", async () => {
    const response = await ask(post({ question: "hi" }), c, works().fetch);
    const everything = JSON.stringify([...response.headers]) + (await response.text());
    expect(everything).not.toContain(fakeAccessToken("bob"));
    expect(everything).not.toContain("refresh-1");
  });

  it("forwards only the question, trimmed", async () => {
    const stub = works();
    await ask(post({ question: "  hello  ", user: "alice", as: "alice", role: "admin" }), c, stub.fetch);
    expect(stub.calls[1]?.init.body).toBe(JSON.stringify({ question: "hello" }));
  });

  it("refuses a request from another site before doing anything", async () => {
    for (const origin of ["http://evil.test", undefined]) {
      const stub = works();
      const headers: Record<string, string> = origin ? { origin } : {};
      const request = post({ question: "hi" }, headers);
      if (!origin) request.headers.delete("origin");
      expect((await ask(request, c, stub.fetch)).status).toBe(403);
      expect(stub.calls).toHaveLength(0);
    }
  });

  it.each([
    ["no cookie", { cookie: "" }],
    ["a forged cookie", { cookie: `${SESSION_COOKIE}=forged` }],
    ["a login cookie", { cookie: "ntk_login=x" }],
  ])("asks nobody with %s", async (_, headers) => {
    const stub = works();
    const response = await ask(post({ question: "hi" }, headers), c, stub.fetch);
    expect(response.status).toBe(401);
    expect(stub.calls).toHaveLength(0);
  });

  it.each([
    ["empty", { question: "" }],
    ["blank", { question: "   " }],
    ["too long", { question: "x".repeat(2001) }],
    ["not text", { question: 42 }],
    ["missing", {}],
    ["not JSON", "{oops"],
    ["null", "null"],
  ])("refuses a question that is %s", async (_, payload) => {
    const stub = works();
    expect((await ask(post(payload), c, stub.fetch)).status).toBe(400);
    expect(stub.calls).toHaveLength(0);
  });

  it("signs the user out when Keycloak no longer accepts the session", async () => {
    const stub = stubFetch({ "/token": () => new Response("{}", { status: 400 }), "/ask": () => sse(STREAM) });
    const response = await ask(post({ question: "hi" }), c, stub.fetch);
    expect(response.status).toBe(401);
    expect(setCookies(response)[SESSION_COOKIE]).toBe("");
    expect(stub.calls.some((call) => call.url.includes("/ask"))).toBe(false);
  });

  it("signs the user out when the API refuses the token", async () => {
    const stub = stubFetch({ "/token": () => tokenResponse(), "/ask": () => sse("", 401) });
    const response = await ask(post({ question: "hi" }), c, stub.fetch);
    expect(response.status).toBe(401);
    expect(setCookies(response)[SESSION_COOKIE]).toBe("");
  });

  it.each([500, 503, 422])("answers a plain 503 when the API says %i", async (status) => {
    const stub = stubFetch({ "/token": () => tokenResponse(), "/ask": () => sse("secret detail", status) });
    const response = await ask(post({ question: "hi" }), c, stub.fetch);
    expect(response.status).toBe(503);
    expect(await response.text()).toBe('{"error":"unavailable"}');
  });

  it("answers a plain 503 when Keycloak or the API cannot be reached", async () => {
    const down = stubFetch({ "/token": () => Promise.reject(new Error("down")) as never });
    expect((await ask(post({ question: "hi" }), c, down.fetch)).status).toBe(503);
    const noApi = stubFetch({ "/token": () => tokenResponse() });
    expect((await ask(post({ question: "hi" }), c, noApi.fetch)).status).toBe(503);
  });

  it("keeps the session cookie current when Keycloak rotates the refresh token", async () => {
    const stub = stubFetch({
      "/token": () => tokenResponse({ refresh_token: "refresh-2" }),
      "/ask": () => sse(STREAM),
    });
    const response = await ask(post({ question: "hi" }), c, stub.fetch);
    expect(setCookies(response)[SESSION_COOKIE]).toBeTruthy();
    const failed = stubFetch({
      "/token": () => tokenResponse({ refresh_token: "refresh-2" }),
      "/ask": () => sse("", 500),
    });
    const unavailable = await ask(post({ question: "hi" }), c, failed.fetch);
    expect(unavailable.status).toBe(503);
    expect(setCookies(unavailable)[SESSION_COOKIE]).toBeTruthy(); // even when the API fails
    const unchanged = await ask(post({ question: "hi" }), c, works().fetch);
    expect(setCookies(unchanged)[SESSION_COOKIE]).toBeUndefined();
  });
});

describe("oidc helpers", () => {
  it("reads the username from an access token", () => {
    expect(usernameOf(fakeAccessToken("alice"))).toBe("alice");
  });

  it.each(["", "x", "a.b.c", "a.e30.c", `a.${Buffer.from('{"preferred_username":7}').toString("base64url")}.c`])(
    "finds no username in %j",
    (token) => {
      expect(usernameOf(token)).toBeNull();
    },
  );

  it("treats a token response without a refresh token as an error", async () => {
    const stub = stubFetch({ "/token": () => tokenResponse({ refresh_token: undefined }) });
    await expect(refreshTokens(c, "r", stub.fetch)).rejects.toThrow();
  });
});

describe("view as", () => {
  const demo = testConfig({ viewAs: ["alice", "bob"] });

  it("forwards a persona the server lists", async () => {
    const stub = works();
    const response = await ask(post({ question: "hi", view_as: "alice" }), demo, stub.fetch);
    expect(response.status).toBe(200);
    expect(stub.calls[1]?.init.body).toBe(JSON.stringify({ question: "hi", view_as: "alice" }));
  });

  it.each(["grace", "Alice", "alice,bob", "", 7, ["alice"], {}])("refuses %j", async (view_as) => {
    const stub = works();
    const response = await ask(post({ question: "hi", view_as }), demo, stub.fetch);
    expect(response.status).toBe(400);
    expect(stub.calls).toHaveLength(0);
  });

  it("refuses every persona when the demo lists none", async () => {
    const stub = works();
    expect((await ask(post({ question: "hi", view_as: "alice" }), c, stub.fetch)).status).toBe(400);
    expect(stub.calls).toHaveLength(0);
  });

  it("asks as the visitor when no persona is picked", async () => {
    const stub = works();
    await ask(post({ question: "hi", view_as: null }), demo, stub.fetch);
    expect(stub.calls[1]?.init.body).toBe(JSON.stringify({ question: "hi" }));
  });
});

describe("agent", () => {
  const demo = testConfig({ viewAs: ["alice"] });
  const agentPost = (payload: unknown) =>
    new Request(`${c.appUrl}/api/agent`, {
      method: "POST",
      headers: { origin: c.appUrl, cookie: sessionHeader(), "content-type": "application/json" },
      body: JSON.stringify(payload),
    });
  const agentWorks = () =>
    stubFetch({
      "/token": () => tokenResponse({ access_token: fakeAccessToken("bob") }),
      "/agent": () => sse(STREAM),
    });

  it("forwards the question and the signed turns as the user", async () => {
    const stub = agentWorks();
    const response = await askAgent(
      agentPost({ question: " and next year? ", history: ["t1.mac", "t2.mac"], extra: 1 }),
      c,
      stub.fetch,
    );
    expect(response.status).toBe(200);
    expect(await response.text()).toBe(STREAM);
    const api = stub.calls[1];
    expect(api?.url).toBe(`${c.apiUrl}/agent`);
    expect((api?.init.headers as Record<string, string>).authorization).toBe(`Bearer ${fakeAccessToken("bob")}`);
    expect(api?.init.body).toBe(JSON.stringify({ question: "and next year?", history: ["t1.mac", "t2.mac"] }));
  });

  it("forwards a listed persona, and no empty history", async () => {
    const stub = agentWorks();
    await askAgent(agentPost({ question: "hi", view_as: "alice", history: [] }), demo, stub.fetch);
    expect(stub.calls[1]?.init.body).toBe(JSON.stringify({ question: "hi", view_as: "alice" }));
  });

  it.each([
    ["not a list", "t1.mac"],
    ["too many turns", Array(7).fill("t.mac")],
    ["a turn that isn't text", [7]],
    ["an empty turn", [""]],
    ["a huge turn", ["x".repeat(20_001)]],
  ])("refuses history that is %s", async (_, history) => {
    const stub = agentWorks();
    expect((await askAgent(agentPost({ question: "hi", history }), c, stub.fetch)).status).toBe(400);
    expect(stub.calls).toHaveLength(0);
  });

  it("refuses an unlisted persona and a bad question", async () => {
    for (const payload of [{ question: "hi", view_as: "grace" }, { question: "" }]) {
      const stub = agentWorks();
      expect((await askAgent(agentPost(payload), demo, stub.fetch)).status).toBe(400);
      expect(stub.calls).toHaveLength(0);
    }
  });

  it("signs the user out when the API refuses the token, and hides API errors", async () => {
    const out = stubFetch({ "/token": () => tokenResponse(), "/agent": () => sse("", 401) });
    expect((await askAgent(agentPost({ question: "hi" }), c, out.fetch)).status).toBe(401);
    const failed = stubFetch({ "/token": () => tokenResponse(), "/agent": () => sse("detail", 500) });
    const response = await askAgent(agentPost({ question: "hi" }), c, failed.fetch);
    expect(response.status).toBe(503);
    expect(await response.text()).toBe('{"error":"unavailable"}');
  });
});
