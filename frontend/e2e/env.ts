/** Settings shared by the Playwright config, global setup and tests. */
import nextEnv from "@next/env"; // CommonJS: no named exports when loaded as an ES module
import { resolve } from "node:path";
import { fileURLToPath } from "node:url";

export const FRONTEND = resolve(fileURLToPath(new URL(".", import.meta.url)), "..");
export const BACKEND = resolve(FRONTEND, "..", "backend");

/** The e2e servers run beside your dev servers (3000, 8000); Keycloak accepts 3100 (realm-base.json). */
export const APP_URL = "http://localhost:3100";
export const API_URL = "http://localhost:8001";

/** A sample of the matrix's personas: HR, an engineering manager, the search admin, a contractor. */
export const PERSONAS = ["alice", "bob", "lucia", "quinn"] as const;
export type Persona = (typeof PERSONAS)[number];
export const VIEW_AS = "alice,bob";

/** The repo-root `.env` (Keycloak's admin login and URL), loaded the way the web app loads it. */
export function loadRootEnv(): void {
  nextEnv.loadEnvConfig(resolve(FRONTEND, ".."), false, { info: () => {}, error: console.error }, true);
}

/** Where global setup leaves each persona's throwaway password: this process tree's memory only. */
export const passwordVar = (persona: Persona) => `NTK_E2E_PASSWORD_${persona.toUpperCase()}`;
export const MATRIX_VAR = "NTK_E2E_MATRIX";
