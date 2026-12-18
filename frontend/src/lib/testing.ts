/** Shared test builders: one config, one fake token, one fake Keycloak and API. */
import type { Config } from "./config";
import type { Fetch } from "./oidc";

export const SECRET = "ab".repeat(32);

export const testConfig = (over: Partial<Config> = {}): Config => ({
  keycloakUrl: "http://kc.test",
  realm: "acme",
  clientId: "needtoknow",
  clientSecret: "client-secret-for-tests",
  sessionSecret: SECRET,
  apiUrl: "http://api.test",
  appUrl: "http://app.test",
  viewAs: [],
  ...over,
});

/** An unsigned token shaped like Keycloak's; the app only reads the username from it. */
export const fakeAccessToken = (user = "bob") =>
  `h.${Buffer.from(JSON.stringify({ preferred_username: user })).toString("base64url")}.s`;

export type Call = { url: string; init: RequestInit };

export type Stub = { fetch: Fetch; calls: Call[] };

/** A fetch that answers by URL path; every call is recorded. Unknown paths fail loudly. */
export function stubFetch(routes: Record<string, (init: RequestInit) => Response>): Stub {
  const calls: Call[] = [];
  const stub: Fetch = async (input, init = {}) => {
    const url = String(input);
    calls.push({ url, init });
    const route = Object.entries(routes).find(([path]) => url.includes(path));
    if (!route) throw new Error(`unexpected request to ${url}`);
    return route[1](init);
  };
  return { fetch: stub, calls };
}

export const tokenResponse = (over: Record<string, unknown> = {}) =>
  new Response(
    JSON.stringify({
      access_token: fakeAccessToken(),
      refresh_token: "refresh-1",
      refresh_expires_in: 1800,
      ...over,
    }),
    { status: 200, headers: { "content-type": "application/json" } },
  );

export const sse = (body: string, status = 200) =>
  new Response(body, { status, headers: { "content-type": "text/event-stream" } });

export const body = (init: RequestInit): URLSearchParams => new URLSearchParams(String(init.body));

/** The `name=value` pair of every Set-Cookie header on a response, by cookie name. */
export function setCookies(response: Response): Record<string, string> {
  const out: Record<string, string> = {};
  for (const line of response.headers.getSetCookie()) {
    const [pair = ""] = line.split(";");
    const at = pair.indexOf("=");
    out[pair.slice(0, at)] = pair.slice(at + 1);
  }
  return out;
}

export const cookieHeader = (cookies: Record<string, string>) =>
  Object.entries(cookies)
    .map(([k, v]) => `${k}=${v}`)
    .join("; ");
