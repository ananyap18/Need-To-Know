/**
 * `POST /api/admin/explain`: asks the API why someone can or can't see a document, as the user.
 * The API decides who is an admin (the group `search-admins`, checked by the database); this
 * route only forwards the two names, so the browser can't add anything else (no `view_as`).
 */
import { type Config } from "./config";
import { freshAccess, problem, signedIn, signedOut } from "./forward";
import { type Fetch } from "./oidc";

const API_TIMEOUT_MS = 15_000;
export const MAX_USER = 64;
export const MAX_DOCUMENT = 200;

export type Principal = { name: string; kind: "user" | "group"; via: string[] };

export type Explanation = {
  user: string;
  document: string;
  allowed: boolean;
  reason: string;
  shared_with: string[];
  matches: Principal[];
  acts_as: Principal[];
};

type Asked = { user: string; document: string };

async function askedOf(request: Request): Promise<Asked | null> {
  try {
    const body = (await request.json()) as { user?: unknown; document?: unknown } | null;
    const user = typeof body?.user === "string" ? body.user.trim() : "";
    const document = typeof body?.document === "string" ? body.document.trim() : "";
    if (!user || user.length > MAX_USER || !document || document.length > MAX_DOCUMENT) return null;
    return { user, document };
  } catch {
    return null;
  }
}

const json = (data: unknown, cookies: string[]) => {
  const headers = new Headers({ "content-type": "application/json", "cache-control": "no-store" });
  for (const cookie of cookies) headers.append("set-cookie", cookie);
  return new Response(JSON.stringify(data), { status: 200, headers });
};

export async function explain(request: Request, c: Config, f: Fetch = fetch): Promise<Response> {
  const session = signedIn(request, c);
  if (session instanceof Response) return session;
  const asked = await askedOf(request);
  if (asked === null) return problem(400, "input");
  const fresh = await freshAccess(session, c, f);
  if (fresh instanceof Response) return fresh;

  let upstream: Response;
  try {
    upstream = await f(`${c.apiUrl}/admin/explain`, {
      method: "POST",
      headers: { authorization: `Bearer ${fresh.access}`, "content-type": "application/json" },
      body: JSON.stringify({ user: asked.user, document: asked.document }),
      signal: AbortSignal.any([request.signal, AbortSignal.timeout(API_TIMEOUT_MS)]),
      cache: "no-store",
    });
  } catch {
    return problem(503, "unavailable", fresh.cookies);
  }
  if (upstream.status === 401) return signedOut(c);
  if (upstream.status === 403) return problem(403, "admins-only", fresh.cookies);
  if (upstream.status === 404) return problem(404, "unknown", fresh.cookies);
  if (upstream.status === 422) return problem(400, "input", fresh.cookies);
  if (!upstream.ok) return problem(503, "unavailable", fresh.cookies);
  try {
    return json((await upstream.json()) as Explanation, fresh.cookies);
  } catch {
    return problem(503, "unavailable", fresh.cookies);
  }
}
