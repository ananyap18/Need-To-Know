/** `POST /api/ask`: the browser's only way to the API. It forwards the question as the user. */
import { type Config } from "./config";
import { clearedSessionCookie, sameOrigin, sessionCookie, sessionFromCookie } from "./auth";
import { refreshTokens, type Fetch } from "./oidc";

export const MAX_QUESTION = 2000;
const API_TIMEOUT_MS = 120_000;

const problem = (status: number, error: string, cookies: string[] = []) => {
  const headers = new Headers({ "content-type": "application/json", "cache-control": "no-store" });
  for (const cookie of cookies) headers.append("set-cookie", cookie);
  return new Response(JSON.stringify({ error }), { status, headers });
};

async function questionOf(request: Request): Promise<string | null> {
  try {
    const body: unknown = await request.json();
    const question = (body as { question?: unknown } | null)?.question;
    if (typeof question !== "string") return null;
    const trimmed = question.trim();
    return trimmed.length >= 1 && trimmed.length <= MAX_QUESTION ? trimmed : null;
  } catch {
    return null;
  }
}

export async function ask(request: Request, c: Config, f: Fetch = fetch): Promise<Response> {
  if (!sameOrigin(request, c)) return problem(403, "forbidden");
  const session = sessionFromCookie(request.headers.get("cookie"), c);
  if (!session) return problem(401, "signin");
  const question = await questionOf(request);
  if (question === null) return problem(400, "question");

  // A fresh access token for every question: Keycloak decides, right now, if this session lives.
  let tokens;
  try {
    tokens = await refreshTokens(c, session.refresh, f);
  } catch {
    return problem(503, "unavailable");
  }
  if (tokens === "rejected") return problem(401, "signin", [clearedSessionCookie(c)]);

  let upstream: Response;
  try {
    upstream = await f(`${c.apiUrl}/ask`, {
      method: "POST",
      headers: {
        authorization: `Bearer ${tokens.access}`,
        "content-type": "application/json",
        accept: "text/event-stream",
      },
      body: JSON.stringify({ question }),
      signal: AbortSignal.any([request.signal, AbortSignal.timeout(API_TIMEOUT_MS)]),
      cache: "no-store",
    });
  } catch {
    return problem(503, "unavailable");
  }
  if (upstream.status === 401) return problem(401, "signin", [clearedSessionCookie(c)]);
  if (!upstream.ok || upstream.body === null) return problem(503, "unavailable");

  const headers = new Headers({
    "content-type": "text/event-stream",
    "cache-control": "no-store",
    "x-accel-buffering": "no",
  });
  if (tokens.refresh !== session.refresh) {
    headers.append(
      "set-cookie",
      sessionCookie(c, { refresh: tokens.refresh, user: session.user }, tokens.refreshExpiresIn),
    );
  }
  return new Response(upstream.body, { status: 200, headers });
}
