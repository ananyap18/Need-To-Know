import { describe, expect, it, vi } from "vitest";
import { callback, login, logout, sessionFromCookie } from "./auth";
import { LOGIN_COOKIE, SESSION_COOKIE } from "./cookies";
import { TOKEN_TIMEOUT_MS } from "./oidc";
import { seal } from "./session";
import {
  SECRET,
  body,
  cookieHeader,
  fakeAccessToken,
  setCookies,
  stubFetch,
  testConfig,
  tokenResponse,
} from "./testing";

const c = testConfig();

/** Starts a sign-in: the Keycloak URL we are sent to, and the login cookie we hold. */
function startLogin() {
  const response = login(new Request(`${c.appUrl}/api/auth/login`), c);
  const to = new URL(response.headers.get("location") ?? "");
  return { response, to, cookies: setCookies(response) };
}

const callbackRequest = (query: string, cookies: Record<string, string>) =>
  new Request(`${c.appUrl}/api/auth/callback?${query}`, { headers: { cookie: cookieHeader(cookies) } });

describe("login", () => {
  it("sends the browser to Keycloak with state, PKCE and no secret", () => {
    const { response, to } = startLogin();
    expect(response.status).toBe(302);
    expect(to.origin + to.pathname).toBe("http://kc.test/realms/acme/protocol/openid-connect/auth");
    expect(to.searchParams.get("code_challenge_method")).toBe("S256");
    expect(to.searchParams.get("redirect_uri")).toBe("http://app.test/api/auth/callback");
    expect(to.searchParams.get("state")?.length).toBeGreaterThan(20);
    expect(to.toString()).not.toContain(c.clientSecret);
  });

  it("keeps the state in an HttpOnly cookie that does not show it", () => {
    const { response, to, cookies } = startLogin();
    const header = response.headers.getSetCookie()[0] ?? "";
    expect(header).toContain("HttpOnly");
    expect(header).toContain("SameSite=Lax");
    expect(cookies[LOGIN_COOKIE]).not.toContain(to.searchParams.get("state") ?? "unreachable");
  });

  it("marks cookies Secure on an https app", () => {
    const secure = testConfig({ appUrl: "https://app.test" });
    const response = login(new Request("https://app.test/api/auth/login"), secure);
    expect(response.headers.getSetCookie()[0]).toContain("Secure");
  });
});

describe("callback", () => {
  it("signs the user in and keeps tokens out of the browser", async () => {
    const { to, cookies } = startLogin();
    const state = to.searchParams.get("state") ?? "";
    const keycloak = stubFetch({ "/token": () => tokenResponse({ access_token: fakeAccessToken("bob") }) });

    const response = await callback(callbackRequest(`code=abc&state=${state}`, cookies), c, keycloak.fetch);

    expect(response.status).toBe(302);
    expect(response.headers.get("location")).toBe("http://app.test/");
    const form = body(keycloak.calls[0]?.init ?? {});
    expect(form.get("grant_type")).toBe("authorization_code");
    expect(form.get("code")).toBe("abc");
    expect(form.get("code_verifier")?.length).toBeGreaterThan(20);
    const set = setCookies(response);
    expect(set[SESSION_COOKIE]).not.toContain("refresh-1");
    expect(set[LOGIN_COOKIE]).toBe("");
    expect(response.headers.getSetCookie().find((h) => h.startsWith(SESSION_COOKIE))).toContain("HttpOnly");
    expect(sessionFromCookie(cookieHeader(set), c)).toEqual({ refresh: "refresh-1", user: "bob" });
  });

  const rejected = (response: Response) => {
    expect(response.headers.get("location")).toBe("http://app.test/?error=signin");
    expect(setCookies(response)[SESSION_COOKIE]).toBeUndefined();
  };

  it("refuses a state that is not the one we started with", async () => {
    const { cookies } = startLogin();
    const keycloak = stubFetch({ "/token": () => tokenResponse() });
    rejected(await callback(callbackRequest("code=abc&state=forged", cookies), c, keycloak.fetch));
    expect(keycloak.calls).toHaveLength(0);
  });

  it("refuses a callback with no login cookie, or one for another purpose", async () => {
    const { to } = startLogin();
    const state = to.searchParams.get("state") ?? "";
    const keycloak = stubFetch({ "/token": () => tokenResponse() });
    rejected(await callback(callbackRequest(`code=abc&state=${state}`, {}), c, keycloak.fetch));
    const wrong = { [LOGIN_COOKIE]: seal({ state, verifier: "v" }, SECRET, "session", 60) };
    rejected(await callback(callbackRequest(`code=abc&state=${state}`, wrong), c, keycloak.fetch));
    expect(keycloak.calls).toHaveLength(0);
  });

  it("refuses an error from Keycloak or a missing code", async () => {
    const { to, cookies } = startLogin();
    const state = to.searchParams.get("state") ?? "";
    rejected(await callback(callbackRequest(`error=access_denied&state=${state}`, cookies), c));
  });

  it("gives a just-woken Keycloak time to exchange the code", async () => {
    const { to, cookies } = startLogin();
    const state = to.searchParams.get("state") ?? "";
    const keycloak = stubFetch({ "/token": () => tokenResponse({ access_token: fakeAccessToken("bob") }) });
    const timeout = vi.spyOn(AbortSignal, "timeout");
    try {
      const response = await callback(callbackRequest(`code=abc&state=${state}`, cookies), c, keycloak.fetch);
      expect(response.headers.get("location")).toBe("http://app.test/");
      expect(timeout).toHaveBeenCalledWith(TOKEN_TIMEOUT_MS);
      expect(TOKEN_TIMEOUT_MS).toBeGreaterThanOrEqual(30_000); // a wake at 0.1 CPU took over 10 s
    } finally {
      timeout.mockRestore();
    }
  });

  it("fails plainly when Keycloak refuses the code", async () => {
    const { to, cookies } = startLogin();
    const state = to.searchParams.get("state") ?? "";
    const keycloak = stubFetch({ "/token": () => new Response("{}", { status: 400 }) });
    rejected(await callback(callbackRequest(`code=abc&state=${state}`, cookies), c, keycloak.fetch));
  });
});

describe("logout", () => {
  const signedIn = async () => {
    const { to, cookies } = startLogin();
    const state = to.searchParams.get("state") ?? "";
    const keycloak = stubFetch({ "/token": () => tokenResponse() });
    const done = await callback(callbackRequest(`code=abc&state=${state}`, cookies), c, keycloak.fetch);
    return cookieHeader(setCookies(done));
  };

  it("ends the Keycloak session and clears the cookie", async () => {
    const cookie = await signedIn();
    const keycloak = stubFetch({ "/logout": () => new Response(null, { status: 204 }) });
    const response = await logout(
      new Request(`${c.appUrl}/api/auth/logout`, { method: "POST", headers: { cookie, origin: c.appUrl } }),
      c,
      keycloak.fetch,
    );
    expect(response.status).toBe(303);
    expect(setCookies(response)[SESSION_COOKIE]).toBe("");
    expect(body(keycloak.calls[0]?.init ?? {}).get("refresh_token")).toBe("refresh-1");
  });

  it.each<Record<string, string>>([{}, { origin: "http://evil.test" }])(
    "refuses a request from elsewhere %#",
    async (headers) => {
    const cookie = await signedIn();
    const keycloak = stubFetch({});
    const response = await logout(
      new Request(`${c.appUrl}/api/auth/logout`, { method: "POST", headers: { cookie, ...headers } }),
      c,
      keycloak.fetch,
    );
    expect(response.status).toBe(403);
    expect(keycloak.calls).toHaveLength(0);
    },
  );

  it("still signs out when Keycloak is down", async () => {
    const cookie = await signedIn();
    const keycloak = stubFetch({ "/logout": () => Promise.reject(new Error("down")) as never });
    const response = await logout(
      new Request(`${c.appUrl}/api/auth/logout`, { method: "POST", headers: { cookie, origin: c.appUrl } }),
      c,
      keycloak.fetch,
    );
    expect(setCookies(response)[SESSION_COOKIE]).toBe("");
  });
});
