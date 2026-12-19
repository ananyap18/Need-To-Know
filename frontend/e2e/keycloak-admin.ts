/**
 * The few Keycloak admin calls the e2e tests need: give an Acme user a password, take it away.
 * Uses the bootstrap admin from `.env`; never prints a token or a password.
 */
type Credential = { id: string; type: string };

export class KeycloakAdmin {
  private constructor(
    private readonly base: string,
    private readonly realm: string,
    private readonly token: string,
  ) {}

  static async signIn(env: NodeJS.ProcessEnv = process.env): Promise<KeycloakAdmin> {
    const base = (env.KEYCLOAK_URL || "http://localhost:8080").replace(/\/+$/, "");
    const username = env.KC_BOOTSTRAP_ADMIN_USERNAME;
    const password = env.KC_BOOTSTRAP_ADMIN_PASSWORD;
    if (!username || !password) throw new Error("KC_BOOTSTRAP_ADMIN_USERNAME/PASSWORD missing from .env");
    const response = await fetch(`${base}/realms/master/protocol/openid-connect/token`, {
      method: "POST",
      body: new URLSearchParams({ grant_type: "password", client_id: "admin-cli", username, password }),
    });
    if (!response.ok) throw new Error(`Keycloak refused the admin login (${response.status})`);
    const { access_token } = (await response.json()) as { access_token: string };
    return new KeycloakAdmin(base, env.KEYCLOAK_REALM || "acme", access_token);
  }

  private async call(path: string, init: RequestInit = {}): Promise<Response> {
    const response = await fetch(`${this.base}/admin/realms/${this.realm}${path}`, {
      ...init,
      headers: { authorization: `Bearer ${this.token}`, "content-type": "application/json" },
    });
    if (!response.ok) throw new Error(`Keycloak admin ${init.method ?? "GET"} ${path.split("/")[1]} failed (${response.status})`);
    return response;
  }

  private async userId(username: string): Promise<string> {
    const query = new URLSearchParams({ username, exact: "true" });
    const users = (await (await this.call(`/users?${query}`)).json()) as { id: string }[];
    const user = users[0];
    if (!user) throw new Error(`No Acme user named ${username} in Keycloak (re-import the realm?)`);
    return user.id;
  }

  async setPassword(username: string, password: string): Promise<void> {
    const id = await this.userId(username);
    await this.call(`/users/${id}/reset-password`, {
      method: "PUT",
      body: JSON.stringify({ type: "password", value: password, temporary: false }),
    });
  }

  async removePassword(username: string): Promise<void> {
    const id = await this.userId(username);
    const credentials = (await (await this.call(`/users/${id}/credentials`)).json()) as Credential[];
    for (const c of credentials.filter((c) => c.type === "password")) {
      await this.call(`/users/${id}/credentials/${c.id}`, { method: "DELETE" });
    }
  }
}
