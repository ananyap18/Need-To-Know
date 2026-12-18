import { describe, expect, it } from "vitest";
import { seal, unseal } from "./session";
import { SECRET } from "./testing";

const NOW = 1_800_000_000_000;

describe("seal and unseal", () => {
  it("round-trips a value", () => {
    const token = seal({ a: 1 }, SECRET, "session", 60, NOW);
    expect(unseal(token, SECRET, "session", NOW + 1000)).toEqual({ a: 1 });
  });

  it("hides the value", () => {
    expect(seal({ refresh: "visible-refresh-token" }, SECRET, "session", 60)).not.toContain("visible");
  });

  it("opens only for the purpose it was sealed for", () => {
    const token = seal({ a: 1 }, SECRET, "login", 60, NOW);
    expect(unseal(token, SECRET, "session", NOW)).toBeNull();
  });

  it("refuses the wrong secret", () => {
    const token = seal({ a: 1 }, SECRET, "session", 60, NOW);
    expect(unseal(token, "cd".repeat(32), "session", NOW)).toBeNull();
  });

  it("refuses an expired value", () => {
    const token = seal({ a: 1 }, SECRET, "session", 60, NOW);
    expect(unseal(token, SECRET, "session", NOW + 61_000)).toBeNull();
  });

  it("refuses any single changed byte", () => {
    const raw = Buffer.from(seal({ a: 1 }, SECRET, "session", 60, NOW), "base64url");
    for (let i = 0; i < raw.length; i++) {
      const changed = Buffer.from(raw);
      changed[i] = (changed[i] ?? 0) ^ 1;
      expect(unseal(changed.toString("base64url"), SECRET, "session", NOW)).toBeNull();
    }
  });

  it.each(["", "x", "not base64 !!", "a".repeat(10), "a".repeat(200)])("refuses junk %#", (junk) => {
    expect(unseal(junk, SECRET, "session", NOW)).toBeNull();
  });
});
