/** Just enough cookie handling for the sign-in flow: read, set (always HttpOnly) and clear. */

export function parseCookies(header: string | null): Record<string, string> {
  const out: Record<string, string> = {};
  for (const part of (header ?? "").split(";")) {
    const at = part.indexOf("=");
    if (at < 1) continue;
    const name = part.slice(0, at).trim();
    if (!(name in out)) out[name] = part.slice(at + 1).trim();
  }
  return out;
}

type Options = { path: string; secure: boolean; maxAge: number };

export function setCookie(name: string, value: string, o: Options): string {
  return (
    `${name}=${value}; Path=${o.path}; Max-Age=${o.maxAge}; HttpOnly; SameSite=Lax` +
    (o.secure ? "; Secure" : "")
  );
}

export function clearCookie(name: string, path: string, secure: boolean): string {
  return setCookie(name, "", { path, secure, maxAge: 0 });
}

export const SESSION_COOKIE = "ntk_session";
export const LOGIN_COOKIE = "ntk_login";
