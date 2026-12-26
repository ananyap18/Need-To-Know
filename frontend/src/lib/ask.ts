/** `POST /api/ask`: the browser's only way to the API. It forwards the question as the user. */
import { type Config } from "./config";
import { freshAccess, problem, signedIn, signedOut } from "./forward";
import { type Fetch } from "./oidc";

export const MAX_QUESTION = 2000;
const API_TIMEOUT_MS = 120_000;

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
  const session = signedIn(request, c);
  if (session instanceof Response) return session;
  const asked = await askedOf(request, c);
  if (asked === null) return problem(400, "question");
  const fresh = await freshAccess(session, c, f);
  if (fresh instanceof Response) return fresh;

  let upstream: Response;
  try {
    upstream = await f(`${c.apiUrl}/ask`, {
      method: "POST",
      headers: {
        authorization: `Bearer ${fresh.access}`,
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
    return problem(503, "unavailable", fresh.cookies);
  }
  if (upstream.status === 401) return signedOut(c);
  if (!upstream.ok || upstream.body === null) return problem(503, "unavailable", fresh.cookies);

  const headers = new Headers({
    "content-type": "text/event-stream",
    "cache-control": "no-store",
    "x-accel-buffering": "no",
  });
  for (const cookie of fresh.cookies) headers.append("set-cookie", cookie);
  return new Response(upstream.body, { status: 200, headers });
}
