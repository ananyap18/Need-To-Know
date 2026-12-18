/** Settings the server side of the app reads from the environment (the repo's `.env`). */

export type Config = {
  keycloakUrl: string;
  realm: string;
  clientId: string;
  clientSecret: string;
  sessionSecret: string;
  apiUrl: string;
  appUrl: string;
  /** Acme demo only: usernames a signed-in visitor may ask as. Empty turns "view as" off. */
  viewAs: string[];
};

/** A setting is missing or malformed. The message names settings, never their values. */
export class ConfigError extends Error {}

const REQUIRED = [
  "KEYCLOAK_URL",
  "KEYCLOAK_REALM",
  "KEYCLOAK_CLIENT_ID",
  "KEYCLOAK_CLIENT_SECRET",
  "SESSION_SECRET",
] as const;

type Env = Record<string, string | undefined>;

const trimSlash = (url: string) => url.replace(/\/+$/, "");

export function readConfig(env: Env = process.env): Config {
  const missing = REQUIRED.filter((name) => !env[name]);
  if (missing.length > 0) {
    throw new ConfigError(`Missing settings in .env: ${missing.join(", ")}`);
  }
  const get = (name: string) => env[name] ?? "";
  const sessionSecret = get("SESSION_SECRET");
  if (!/^[0-9a-f]{64,}$/i.test(sessionSecret)) {
    throw new ConfigError("SESSION_SECRET must be at least 64 hex characters (openssl rand -hex 32)");
  }
  return {
    keycloakUrl: trimSlash(get("KEYCLOAK_URL")),
    realm: get("KEYCLOAK_REALM"),
    clientId: get("KEYCLOAK_CLIENT_ID"),
    clientSecret: get("KEYCLOAK_CLIENT_SECRET"),
    sessionSecret,
    apiUrl: trimSlash(env.NTK_API_URL || "http://localhost:8000"),
    appUrl: trimSlash(env.APP_URL || "http://localhost:3000"),
    viewAs: (env.NTK_DEMO_VIEW_AS ?? "")
      .split(",")
      .map((name) => name.trim())
      .filter(Boolean),
  };
}

export const isSecure = (config: Config) => config.appUrl.startsWith("https://");
