import { ConfigError, readConfig, type Config } from "./config";

/** Runs a route with the app's settings; a missing setting is a plain 503 naming only the setting. */
export async function withConfig(run: (c: Config) => Response | Promise<Response>): Promise<Response> {
  let config: Config;
  try {
    config = readConfig();
  } catch (error) {
    const message = error instanceof ConfigError ? error.message : "Settings could not be read";
    console.error(message);
    return new Response("Sign-in isn't set up on this server.", { status: 503 });
  }
  return run(config);
}
