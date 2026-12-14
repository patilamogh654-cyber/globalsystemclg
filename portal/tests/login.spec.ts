import { expect, test } from "@playwright/test";

test("Admin login succeeds to Dashboard and wrong password shows error on Login", async ({
  page,
}) => {
  await page.goto("/login");

  // Wrong password shows error and stays on Login
  await page.getByLabel("Email").fill("aarav.mehta@globalsystem.local");
  await page.getByLabel("Password").fill("WrongPassword123");
  await page.getByRole("button", { name: "Sign in" }).click();

  await expect(page.getByRole("alert")).toBeVisible();
  await expect(page).toHaveURL(/\/login$/);

  // Seeded Admin credentials succeed and land on Dashboard
  await page.getByLabel("Password").fill("Demo@1234");
  await page.getByRole("button", { name: "Sign in" }).click();

  await expect(page).toHaveURL(/\/dashboard$/);
  await expect(page.getByRole("heading", { name: "Dashboard" })).toBeVisible();
});
