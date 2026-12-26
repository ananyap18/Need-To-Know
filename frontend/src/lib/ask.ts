/**
 * `POST /api/ask` and `POST /api/agent`: the browser's only way to the API. They forward the
 * question (and the agent's earlier signed turns) as the user, and stream the reply back.
 */
import { type Config } from "./config";
import { freshAccess, problem, signedIn, signedOut } from "./forward";
import { type Fetch } from "./oidc";

export const MAX_QUESTION = 2000;
/** The agent's limits on earlier turns, as the API sets them. */
export const MAX_HISTORY = 6;
const MAX_TURN_TOKEN = 20_000;
const API_TIMEOUT_MS = 120_000;
const AGENT_TIMEOUT_MS = 300_000; // several model calls

type Body = Record<string, unknown> | null;
type Asked = { question: string; view_as?: string; history?: string[] };

/** The question, and the persona to ask as if the visitor picked one the server allows. */
function askedOf(body: Body, c: Config): Asked | null {
  const question = body?.question;
  if (typeof question !== "string") return null;
  const trimmed = question.trim();
  if (trimmed.length < 1 || trimmed.length > MAX_QUESTION) return null;
  const viewAs = body?.view_as ?? null;
  if (viewAs === null) return { question: trimmed };
  if (typeof viewAs !== "string" || !c.viewAs.includes(viewAs)) return null;
  return { question: trimmed, view_as: viewAs };
}

/** As `askedOf`, plus the signed turns the agent sent earlier (the API checks the signatures). */
function agentAskedOf(body: Body, c: Config): Asked | null {
  const asked = askedOf(body, c);
  if (asked === null) return null;
  const history = body?.history ?? [];
  if (
    !Array.isArray(history) ||
    history.length > MAX_HISTORY ||
    !history.every((t) => typeof t === "string" && t.length > 0 && t.length <= MAX_TURN_TOKEN)
  ) {
    return null;
  }
  return history.length ? { ...asked, history: history as string[] } : asked;
}

async function bodyOf(request: Request): Promise<Body> {
  try {
    const body: unknown = await request.json();
    return typeof body === "object" && body !== null && !Array.isArray(body)
      ? (body as Record<string, unknown>)
      : null;
  } catch {
    return null;
  }
}

export const ask = (request: Request, c: Config, f: Fetch = fetch) =>
  forward(request, c, f, "/ask", askedOf, API_TIMEOUT_MS);

export const askAgent = (request: Request, c: Config, f: Fetch = fetch) =>
  forward(request, c, f, "/agent", agentAskedOf, AGENT_TIMEOUT_MS);

async function forward(
  request: Request,
  c: Config,
  f: Fetch,
  path: string,
  parse: (body: Body, c: Config) => Asked | null,
  timeoutMs: number,
): Promise<Response> {
  const session = signedIn(request, c);
  if (session instanceof Response) return session;
  const asked = parse(await bodyOf(request), c);
  if (asked === null) return problem(400, "question");
  const fresh = await freshAccess(session, c, f);
  if (fresh instanceof Response) return fresh;

  let upstream: Response;
  try {
    upstream = await f(`${c.apiUrl}${path}`, {
      method: "POST",
      headers: {
        authorization: `Bearer ${fresh.access}`,
        "content-type": "application/json",
        accept: "text/event-stream",
      },
      body: JSON.stringify(asked),
      signal: AbortSignal.any([request.signal, AbortSignal.timeout(timeoutMs)]),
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
