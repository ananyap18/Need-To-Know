/** What every route that calls the API as the user does first: same site, signed in, fresh token. */
import { type Config } from "./config";
import { clearedSessionCookie, sameOrigin, sessionCookie, sessionFromCookie, type Session } from "./auth";
import { refreshTokens, type Fetch } from "./oidc";

/** A JSON error the page understands: `{ error }`, never cached, with any cookies to set. */
export const problem = (status: number, error: string, cookies: string[] = []) => {
  const headers = new Headers({ "content-type": "application/json", "cache-control": "no-store" });
  for (const cookie of cookies) headers.append("set-cookie", cookie);
  return new Response(JSON.stringify({ error }), { status, headers });
};

/** The session of a same-site request, or the response that refuses it. */
export function signedIn(request: Request, c: Config): Session | Response {
  if (!sameOrigin(request, c)) return problem(403, "forbidden");
  return sessionFromCookie(request.headers.get("cookie"), c) ?? problem(401, "signin");
}

export type Fresh = { access: string; cookies: string[] };

/**
 * A fresh access token for this request: Keycloak decides, right now, if the session lives.
 * `cookies` holds the new session cookie when Keycloak rotated the refresh token.
 */
export async function freshAccess(session: Session, c: Config, f: Fetch): Promise<Fresh | Response> {
  let tokens;
  try {
    tokens = await refreshTokens(c, session.refresh, f);
  } catch {
    return problem(503, "unavailable");
  }
  if (tokens === "rejected") return problem(401, "signin", [clearedSessionCookie(c)]);
  const cookies =
    tokens.refresh === session.refresh
      ? []
      : [sessionCookie(c, { refresh: tokens.refresh, user: session.user }, tokens.refreshExpiresIn)];
  return { access: tokens.access, cookies };
}

/** The API refused the token: the session is over. */
export const signedOut = (c: Config) => problem(401, "signin", [clearedSessionCookie(c)]);
