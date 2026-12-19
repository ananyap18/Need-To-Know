/** For server components: who is signed in, from the sealed session cookie. */
import { cookies } from "next/headers";
import { sessionFromCookie } from "./auth";
import { ConfigError, readConfig, type Config } from "./config";
import { SESSION_COOKIE } from "./cookies";

export type Visitor =
  | { config: Config; user: string | null; setupProblem: false }
  | { config: null; user: null; setupProblem: true };

export async function currentVisitor(): Promise<Visitor> {
  let config: Config;
  try {
    config = readConfig();
  } catch (error) {
    if (error instanceof ConfigError) return { config: null, user: null, setupProblem: true };
    throw error;
  }
  const sealed = (await cookies()).get(SESSION_COOKIE)?.value;
  const user = sealed ? (sessionFromCookie(`${SESSION_COOKIE}=${sealed}`, config)?.user ?? null) : null;
  return { config, user, setupProblem: false };
}
