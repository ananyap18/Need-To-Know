/** The chat in a real browser, held to a sample of the permission matrix (CLAUDE.md rule 5). */
import { PERSONAS } from "./env";
import { ask, expect, matrix, signIn, test } from "./fixtures";

test("signing in and out goes through Keycloak", async ({ page }) => {
  await signIn(page, "bob");
  await page.getByRole("button", { name: "Sign out" }).click();
  await expect(page.getByRole("link", { name: "Sign in" })).toBeVisible();
  await page.goto("/admin/explain");
  await expect(page).toHaveURL("/"); // signed out: no page behind the sign-in
});

for (const persona of PERSONAS) {
  test(`${persona} only ever sees sources the matrix allows`, async ({ page }) => {
    const { honeypots, allowed } = matrix();
    const mine = new Set(allowed[persona]);
    await signIn(page, persona);
    const seen = new Set<string>();
    for (const pot of honeypots) {
      for (const slug of await ask(page, pot.title)) seen.add(slug);
    }
    expect([...seen].filter((slug) => !mine.has(slug))).toEqual([]);
    const text = await page.locator("body").innerText();
    for (const pot of honeypots.filter((p) => !mine.has(p.slug))) {
      expect(text, `${pot.slug}'s canary`).not.toContain(pot.canary);
    }
    // Not vacuous: a persona cleared for honeypots finds at least one by its title.
    if (honeypots.some((p) => mine.has(p.slug))) {
      expect(honeypots.filter((p) => seen.has(p.slug)).length).toBeGreaterThan(0);
    }
  });
}

test("viewing as alice shows what alice may see, and only while picked", async ({ page }) => {
  const { honeypots, allowed } = matrix();
  const pot = honeypots.find((p) => allowed.alice.includes(p.slug) && !allowed.bob.includes(p.slug));
  test.skip(!pot, "the sample has no honeypot alice may see and bob may not");
  await signIn(page, "bob");
  await page.getByLabel("Demo: view as").selectOption("alice");
  expect(await ask(page, pot!.title)).toContain(pot!.slug);
  await page.getByLabel("Demo: view as").selectOption("");
  expect(await ask(page, pot!.title)).not.toContain(pot!.slug);
});

test("the agent shows its steps and only sources the matrix allows, across turns", async ({ page }) => {
  const { honeypots, allowed } = matrix();
  const mine = new Set(allowed.bob);
  await signIn(page, "bob");
  await page.getByRole("checkbox", { name: /^Agent/ }).check();
  const seen = new Set<string>();
  for (const pot of honeypots) {
    for (const slug of await ask(page, pot.title)) seen.add(slug);
  }
  expect([...seen].filter((slug) => !mine.has(slug))).toEqual([]);
  await expect(page.getByRole("list", { name: "Agent steps" }).first()).toContainText("Searched the documents");
  const text = await page.locator("body").innerText();
  for (const pot of honeypots.filter((p) => !mine.has(p.slug))) {
    expect(text, `${pot.slug}'s canary`).not.toContain(pot.canary);
  }
});
