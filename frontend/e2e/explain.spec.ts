/** "Why can X see Y?": answers for the search admin, one refusal for everyone else. */
import { expect, signIn, test } from "./fixtures";

const explain = async (page: import("@playwright/test").Page) => {
  await page.goto("/admin/explain?user=bob&doc=hr-hiring-plan");
  await page.getByRole("button", { name: "Explain" }).click();
};

test("lucia sees why bob can't see the hiring plan", async ({ page }) => {
  await signIn(page, "lucia");
  await explain(page);
  const result = page.getByRole("region", { name: "Explanation" });
  await expect(result).toContainText("can't see it");
  await expect(result).toContainText("leadership, people");
  await expect(result).toContainText("bob → platform → engineering");
});

for (const persona of ["bob", "alice", "quinn"] as const) {
  test(`${persona} is refused, whatever they ask`, async ({ page }) => {
    await signIn(page, persona);
    await explain(page);
    const result = page.getByRole("region", { name: "Explanation" }); // Next adds its own alert
    await expect(result.getByRole("alert")).toHaveText(
      "Only search admins can see why someone can or can't see a document.",
    );
  });
}
