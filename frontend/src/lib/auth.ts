/**
 * Sign-in, sign-out and the session. The browser only ever holds two sealed, HttpOnly cookies:
 * the login state (ten minutes) and the session. The session holds Keycloak's refresh token;
 * access tokens are fetched per request on the server and never reach the browser.
 */
import { timingSafeEqual } from "node:crypto";
import { isSecure, type Config } from "./config";
import { LOGIN_COOKIE, SESSION_COOKIE, clearCookie, parseCookies, setCookie } from "./cookies";
import {
  authorizeUrl,
  endSession,
  exchangeCode,
  pkcePair,
  randomToken,
  usernameOf,
  type Fetch,
} from "./oidc";
import { seal, unseal } from "./session";

export const SESSION_MAX_SECONDS = 8 * 60 * 60;
const LOGIN_SECONDS = 10 * 60;
const AUTH_PATH = "/api/auth";

export type Session = { refresh: string; user: string };

function asSession(value: unknown): Session | null {
  if (typeof value !== "object" || value === null) return null;
  const { refresh, user } = value as Record<string, unknown>;
  return typeof refresh === "string" && typeof user === "string" ? { refresh, user } : null;
}

export function sessionFromCookie(cookieHeader: string | null, c: Config, now?: number): Session | null {
  const sealed = parseCookies(cookieHeader)[SESSION_COOKIE];
  return sealed ? asSession(unseal(sealed, c.sessionSecret, "session", now)) : null;
}

export function sessionCookie(c: Config, session: Session, refreshExpiresIn: number): string {
  const ttl = Math.max(1, Math.min(refreshExpiresIn, SESSION_MAX_SECONDS));
  return setCookie(SESSION_COOKIE, seal(session, c.sessionSecret, "session", ttl), {
    path: "/",
    secure: isSecure(c),
    maxAge: ttl,
  });
}

export const clearedSessionCookie = (c: Config) => clearCookie(SESSION_COOKIE, "/", isSecure(c));

/** State-changing requests must come from this app's own pages (a second CSRF defence). */
export function sameOrigin(request: Request, c: Config): boolean {
  return request.headers.get("origin") === new URL(c.appUrl).origin;
}

function redirect(to: string, cookies: string[], status = 302): Response {
  const headers = new Headers({ location: to, "cache-control": "no-store" });
  for (const cookie of cookies) headers.append("set-cookie", cookie);
  return new Response(null, { status, headers });
}

export function login(_request: Request, c: Config): Response {
  const state = randomToken();
  const { verifier, challenge } = pkcePair();
  const cookie = setCookie(LOGIN_COOKIE, seal({ state, verifier }, c.sessionSecret, "login", LOGIN_SECONDS), {
    path: AUTH_PATH,
    secure: isSecure(c),
    maxAge: LOGIN_SECONDS,
  });
  return redirect(authorizeUrl(c, state, challenge), [cookie]);
}

function sameText(a: string, b: string): boolean {
  const x = Buffer.from(a);
  const y = Buffer.from(b);
  return x.length === y.length && timingSafeEqual(x, y);
}

export async function callback(request: Request, c: Config, f: Fetch = fetch): Promise<Response> {
  const failed = redirect(`${c.appUrl}/?error=signin`, [clearCookie(LOGIN_COOKIE, AUTH_PATH, isSecure(c))]);
  const params = new URL(request.url).searchParams;
  const code = params.get("code");
  const state = params.get("state");
  const sealed = parseCookies(request.headers.get("cookie"))[LOGIN_COOKIE];
  const login = sealed ? unseal(sealed, c.sessionSecret, "login") : null;
  if (!code || !state || typeof login !== "object" || login === null) return failed;
  const expected = login as { state?: unknown; verifier?: unknown };
  if (
    typeof expected.state !== "string" ||
    typeof expected.verifier !== "string" ||
    !sameText(state, expected.state)
  ) {
    return failed;
  }
  try {
    const tokens = await exchangeCode(c, code, expected.verifier, f);
    const user = usernameOf(tokens.access);
    if (!user) return failed;
    return redirect(`${c.appUrl}/`, [
      sessionCookie(c, { refresh: tokens.refresh, user }, tokens.refreshExpiresIn),
      clearCookie(LOGIN_COOKIE, AUTH_PATH, isSecure(c)),
    ]);
  } catch {
    return failed;
  }
}

export async function logout(request: Request, c: Config, f: Fetch = fetch): Promise<Response> {
  if (!sameOrigin(request, c)) return new Response("Forbidden", { status: 403 });
  const session = sessionFromCookie(request.headers.get("cookie"), c);
  if (session) {
    try {
      await endSession(c, session.refresh, f);
    } catch {
      // The cookie is cleared below either way; Keycloak's own timeout ends the session.
    }
  }
  return redirect(`${c.appUrl}/`, [clearedSessionCookie(c)], 303);
}
