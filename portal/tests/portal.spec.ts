import { expect, test } from "@playwright/test";

test("Developer does not see Generate Invoice button on Billing", async ({ page }) => {
  await page.goto("/login");
  await page.getByLabel("Email").fill("ananya.sharma@globalsystem.local");
  await page.getByLabel("Password").fill("Demo@1234");
  await page.getByRole("button", { name: "Sign in" }).click();

  await expect(page).toHaveURL(/\/dashboard$/);
  await page.getByRole("link", { name: "Billing" }).click();
  await expect(page).toHaveURL(/\/billing$/);

  await expect(page.getByText("orders processed").first()).toBeVisible();
  await expect(page.getByRole("button", { name: "Generate Invoice" })).toHaveCount(0);
});

test("Finance sees Generate Invoice and Dashboard counts match /dashboard/summary", async ({
  page,
}) => {
  const summaryPromise = page.waitForResponse(
    (resp) => resp.url().endsWith("/dashboard/summary") && resp.status() === 200,
  );

  await page.goto("/login");
  await page.getByLabel("Email").fill("neha.deshmukh@globalsystem.local");
  await page.getByLabel("Password").fill("Demo@1234");
  await page.getByRole("button", { name: "Sign in" }).click();

  await expect(page).toHaveURL(/\/dashboard$/);
  const summaryResp = await summaryPromise;
  const summary = (await summaryResp.json()) as {
    active_clients: number;
    active_projects: number;
    draft_requirements_count: number;
    unpaid_invoices_count: number;
  };

  await expect(page.getByTestId("active-clients")).toContainText(
    String(summary.active_clients),
  );
  await expect(page.getByTestId("active-projects")).toContainText(
    String(summary.active_projects),
  );
  await expect(page.getByTestId("draft-requirements")).toContainText(
    String(summary.draft_requirements_count),
  );
  await expect(page.getByTestId("unpaid-invoices")).toContainText(
    String(summary.unpaid_invoices_count),
  );

  await page.getByRole("link", { name: "Billing" }).click();
  await expect(page).toHaveURL(/\/billing$/);
  await expect(page.getByRole("button", { name: "Generate Invoice" })).toBeVisible();
});
