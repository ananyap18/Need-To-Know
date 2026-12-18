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

type Asked = { question: string; viewAs: string | null };

/** The question, and the persona to ask as if the visitor picked one the server allows. */
async function askedOf(request: Request, c: Config): Promise<Asked | null> {
  try {
    const body = (await request.json()) as { question?: unknown; view_as?: unknown } | null;
    const question = body?.question;
    if (typeof question !== "string") return null;
    const trimmed = question.trim();
    if (trimmed.length < 1 || trimmed.length > MAX_QUESTION) return null;
    const viewAs = body?.view_as ?? null;
    if (viewAs === null) return { question: trimmed, viewAs: null };
    if (typeof viewAs !== "string" || !c.viewAs.includes(viewAs)) return null;
    return { question: trimmed, viewAs };
  } catch {
    return null;
  }
}

export async function ask(request: Request, c: Config, f: Fetch = fetch): Promise<Response> {
  if (!sameOrigin(request, c)) return problem(403, "forbidden");
  const session = sessionFromCookie(request.headers.get("cookie"), c);
  if (!session) return problem(401, "signin");
  const asked = await askedOf(request, c);
  if (asked === null) return problem(400, "question");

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
      body: JSON.stringify(
        asked.viewAs === null
          ? { question: asked.question }
          : { question: asked.question, view_as: asked.viewAs },
      ),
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
