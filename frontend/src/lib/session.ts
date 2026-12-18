/**
 * Seals small JSON values into cookie-safe strings (AES-256-GCM). A sealed value can't be read
 * or changed without SESSION_SECRET, expires on its own, and only opens for the purpose it was
 * sealed for, so a login-state cookie can never pass as a session.
 */
import { createCipheriv, createDecipheriv, hkdfSync, randomBytes } from "node:crypto";

export type Purpose = "session" | "login";

const IV_BYTES = 12;
const TAG_BYTES = 16;

function keyFor(secret: string, purpose: Purpose): Buffer {
  return Buffer.from(hkdfSync("sha256", secret, "ntk-cookie-salt", `ntk-${purpose}-v1`, 32));
}

export function seal(
  value: unknown,
  secret: string,
  purpose: Purpose,
  ttlSeconds: number,
  now: number = Date.now(),
): string {
  const body = JSON.stringify({ v: value, exp: Math.floor(now / 1000) + ttlSeconds });
  const iv = randomBytes(IV_BYTES);
  const cipher = createCipheriv("aes-256-gcm", keyFor(secret, purpose), iv);
  cipher.setAAD(Buffer.from(purpose));
  const sealed = Buffer.concat([cipher.update(body, "utf8"), cipher.final()]);
  return Buffer.concat([iv, cipher.getAuthTag(), sealed]).toString("base64url");
}

/** The sealed value, or null when it is forged, damaged, expired or meant for something else. */
export function unseal(
  token: string,
  secret: string,
  purpose: Purpose,
  now: number = Date.now(),
): unknown {
  try {
    const raw = Buffer.from(token, "base64url");
    if (raw.length <= IV_BYTES + TAG_BYTES) return null;
    const decipher = createDecipheriv(
      "aes-256-gcm",
      keyFor(secret, purpose),
      raw.subarray(0, IV_BYTES),
    );
    decipher.setAAD(Buffer.from(purpose));
    decipher.setAuthTag(raw.subarray(IV_BYTES, IV_BYTES + TAG_BYTES));
    const body = Buffer.concat([
      decipher.update(raw.subarray(IV_BYTES + TAG_BYTES)),
      decipher.final(),
    ]).toString("utf8");
    const parsed: unknown = JSON.parse(body);
    if (typeof parsed !== "object" || parsed === null) return null;
    const { v, exp } = parsed as { v?: unknown; exp?: unknown };
    if (typeof exp !== "number" || exp * 1000 <= now) return null;
    return v ?? null;
  } catch {
    return null;
  }
}
