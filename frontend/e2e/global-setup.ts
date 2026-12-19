/**
 * Before the run: give each sampled persona a random password (D-042) and read the matrix's
 * expected answers. After it: remove the passwords again. Passwords live only in this process
 * tree's environment; nothing is written to disk or printed.
 */
import { execFileSync } from "node:child_process";
import { randomBytes } from "node:crypto";
import { BACKEND, MATRIX_VAR, PERSONAS, loadRootEnv, passwordVar } from "./env";
import { KeycloakAdmin } from "./keycloak-admin";

async function removePasswords(): Promise<void> {
  const admin = await KeycloakAdmin.signIn(); // a new login: the first token is short-lived
  for (const persona of PERSONAS) await admin.removePassword(persona);
}

export default async function globalSetup(): Promise<() => Promise<void>> {
  loadRootEnv();
  const matrixArgs = PERSONAS.flatMap((p) => ["--as", p]);
  process.env[MATRIX_VAR] = execFileSync("uv", ["run", "ntk", "acl", "matrix", ...matrixArgs], {
    cwd: BACKEND,
    encoding: "utf8",
  });

  const admin = await KeycloakAdmin.signIn();
  try {
    for (const persona of PERSONAS) {
      const password = randomBytes(24).toString("base64url");
      await admin.setPassword(persona, password);
      process.env[passwordVar(persona)] = password;
    }
  } catch (error) {
    await removePasswords();
    throw error;
  }
  return removePasswords;
}
