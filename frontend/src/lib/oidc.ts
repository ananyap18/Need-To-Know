/** The OpenID Connect calls to Keycloak: authorization code flow with PKCE, from the server. */
import { createHash, randomBytes } from "node:crypto";
import type { Config } from "./config";

export type Fetch = typeof fetch;

export type Tokens = { access: string; refresh: string; refreshExpiresIn: number };

const endpoint = (c: Config, name: string) =>
  `${c.keycloakUrl}/realms/${c.realm}/protocol/openid-connect/${name}`;

/**
 * How long a token request (sign-in code, refresh) may take. Long, because the hosted Keycloak
 * sleeps on a free plan: right after a wake, at 0.1 CPU, exchanging a code took over 10 s, and
 * a 10 s limit turned the first sign-in after every wake into "Sign-in didn't work".
 */
export const TOKEN_TIMEOUT_MS = 45_000;

export const callbackUrl = (c: Config) => `${c.appUrl}/api/auth/callback`;

export const randomToken = () => randomBytes(32).toString("base64url");

export function pkcePair(): { verifier: string; challenge: string } {
  const verifier = randomToken();
  return { verifier, challenge: createHash("sha256").update(verifier).digest("base64url") };
}

export function authorizeUrl(c: Config, state: string, challenge: string): string {
  const query = new URLSearchParams({
    response_type: "code",
    client_id: c.clientId,
    redirect_uri: callbackUrl(c),
    scope: "openid",
    state,
    code_challenge: challenge,
    code_challenge_method: "S256",
  });
  return `${endpoint(c, "auth")}?${query}`;
}

async function tokenRequest(c: Config, form: Record<string, string>, f: Fetch): Promise<Response> {
  return f(endpoint(c, "token"), {
    method: "POST",
    headers: { "content-type": "application/x-www-form-urlencoded" },
    body: new URLSearchParams({ client_id: c.clientId, client_secret: c.clientSecret, ...form }),
    signal: AbortSignal.timeout(TOKEN_TIMEOUT_MS),
    cache: "no-store",
  });
}

async function readTokens(response: Response): Promise<Tokens> {
  const body: unknown = await response.json();
  const t = body as Record<string, unknown>;
  if (
    typeof t.access_token !== "string" ||
    typeof t.refresh_token !== "string" ||
    typeof t.refresh_expires_in !== "number"
  ) {
    throw new Error("Keycloak sent an unexpected token response");
  }
  return { access: t.access_token, refresh: t.refresh_token, refreshExpiresIn: t.refresh_expires_in };
}

export async function exchangeCode(
  c: Config,
  code: string,
  verifier: string,
  f: Fetch = fetch,
): Promise<Tokens> {
  const response = await tokenRequest(
    c,
    { grant_type: "authorization_code", code, code_verifier: verifier, redirect_uri: callbackUrl(c) },
    f,
  );
  if (!response.ok) throw new Error(`Keycloak refused the sign-in code (${response.status})`);
  return readTokens(response);
}

/**
 * Fresh tokens for a signed-in user. "rejected" means Keycloak no longer accepts this session
 * (signed out, disabled, expired): the person must sign in again. Other failures throw.
 */
export async function refreshTokens(
  c: Config,
  refresh: string,
  f: Fetch = fetch,
): Promise<Tokens | "rejected"> {
  const response = await tokenRequest(c, { grant_type: "refresh_token", refresh_token: refresh }, f);
  if (response.status === 400 || response.status === 401) return "rejected";
  if (!response.ok) throw new Error(`Keycloak could not refresh the session (${response.status})`);
  return readTokens(response);
}

/** Ends the Keycloak session behind a refresh token. Best effort: callers ignore failure. */
export async function endSession(c: Config, refresh: string, f: Fetch = fetch): Promise<void> {
  await f(endpoint(c, "logout"), {
    method: "POST",
    headers: { "content-type": "application/x-www-form-urlencoded" },
    body: new URLSearchParams({
      client_id: c.clientId,
      client_secret: c.clientSecret,
      refresh_token: refresh,
    }),
    signal: AbortSignal.timeout(10_000),
    cache: "no-store",
  });
}

/** The username in an access token, for display only. The API verifies the token itself. */
export function usernameOf(accessToken: string): string | null {
  try {
    const payload = accessToken.split(".")[1];
    if (!payload) return null;
    const claims: unknown = JSON.parse(Buffer.from(payload, "base64url").toString("utf8"));
    const name = (claims as Record<string, unknown>).preferred_username;
    return typeof name === "string" && name.length > 0 ? name : null;
  } catch {
    return null;
  }
}
