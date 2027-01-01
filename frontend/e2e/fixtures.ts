/** Signing in through the real Keycloak page, asking in the chat, and the matrix's answers. */
import { test as base, expect, type Page } from "@playwright/test";
import { MATRIX_VAR, passwordVar, type Persona } from "./env";

export { expect };

export type Honeypot = { slug: string; title: string; canary: string };
export type Matrix = { honeypots: Honeypot[]; allowed: Record<Persona, string[]> };

export const matrix = (): Matrix => JSON.parse(process.env[MATRIX_VAR] ?? "null") as Matrix;

export async function signIn(page: Page, persona: Persona): Promise<void> {
  const password = process.env[passwordVar(persona)];
  if (!password) throw new Error(`no throwaway password for ${persona}: global setup didn't run`);
  await page.goto("/");
  await page.getByRole("link", { name: "Sign in" }).click();
  await page.locator("#username").fill(persona);
  await page.locator("#password").fill(password);
  await page.locator("#kc-login").click();
  await expect(page.getByText("Signed in as")).toContainText(persona);
}

/** Asks in the chat and waits for the whole answer; returns the slugs in the sources panel.
 * Ticking "Agent" first makes the same call go to the agent. */
export async function ask(page: Page, question: string): Promise<string[]> {
  const agent = await page.getByRole("checkbox", { name: /^Agent/ }).isChecked();
  const done = page.waitForResponse((r) => r.url().endsWith(agent ? "/api/agent" : "/api/ask"));
  await page.locator("#question").fill(question);
  await page.getByRole("button", { name: "Ask", exact: true }).click();
  await (await done).finished();
  await expect(page.locator(".animate-pulse")).toHaveCount(0);
  return page.locator("aside[aria-label=Sources] li").evaluateAll((items) =>
    items.map((li) => li.getAttribute("data-slug") ?? ""),
  );
}

export const test = base;
