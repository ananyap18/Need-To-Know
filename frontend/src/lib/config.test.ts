import { describe, expect, it } from "vitest";
import { ConfigError, readConfig } from "./config";
import { SECRET } from "./testing";

const env = {
  KEYCLOAK_URL: "http://kc.test/",
  KEYCLOAK_REALM: "acme",
  KEYCLOAK_CLIENT_ID: "needtoknow",
  KEYCLOAK_CLIENT_SECRET: "the-client-secret",
  SESSION_SECRET: SECRET,
};

describe("readConfig", () => {
  it("fills defaults and trims trailing slashes", () => {
    const c = readConfig(env);
    expect(c.keycloakUrl).toBe("http://kc.test");
    expect(c.apiUrl).toBe("http://localhost:8000");
    expect(c.appUrl).toBe("http://localhost:3000");
  });

  it("names what is missing, never a value", () => {
    expect(() => readConfig({ ...env, KEYCLOAK_CLIENT_SECRET: "", SESSION_SECRET: undefined })).toThrow(
      "Missing settings in .env: KEYCLOAK_CLIENT_SECRET, SESSION_SECRET",
    );
  });

  it("refuses a weak session secret without echoing it", () => {
    const weak = "short-secret-value";
    try {
      readConfig({ ...env, SESSION_SECRET: weak });
      expect.unreachable();
    } catch (error) {
      expect(error).toBeInstanceOf(ConfigError);
      expect(String((error as Error).message)).not.toContain(weak);
    }
  });
});

describe("view-as personas", () => {
  it("is off by default", () => {
    expect(readConfig(env).viewAs).toEqual([]);
  });

  it("reads a comma separated list, ignoring spaces and blanks", () => {
    expect(readConfig({ ...env, NTK_DEMO_VIEW_AS: " alice, bob ,," }).viewAs).toEqual(["alice", "bob"]);
  });
});
