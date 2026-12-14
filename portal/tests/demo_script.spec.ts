import { expect, test, type Page } from "@playwright/test";

const API_URL =
  (globalThis as { process?: { env?: Record<string, string | undefined> } }).process
    ?.env?.API_URL ?? "http://127.0.0.1:8000";

async function loginAs(page: Page, email: string) {
  await page.goto("/login");
  await page.getByLabel("Email").fill(email);
  await page.getByLabel("Password").fill("Demo@1234");
  await page.getByRole("button", { name: "Sign in" }).click();
  await expect(page).toHaveURL(/\/dashboard$/);
}

test("Full Demo Script end-to-end flow", async ({ page, request }) => {
  // 1. Finance generates an invoice
  await loginAs(page, "neha.deshmukh@globalsystem.local");
  await page.getByRole("link", { name: "Billing" }).click();
  await expect(page).toHaveURL(/\/billing$/);
  await page.locator("section").nth(1).locator("li").first().waitFor();
  const initialInvoicesCount = await page.locator("section").nth(1).locator("li").count();
  await page.getByRole("button", { name: "Generate Invoice" }).click();
  await expect(page.locator("section").nth(1).locator("li")).toHaveCount(
    initialInvoicesCount + 1,
  );
  await page.getByRole("button", { name: "Log out" }).click();
  await expect(page).toHaveURL(/\/login$/);

  // 2. Developer is denied a Finance action (UI hidden + backend 403)
  await loginAs(page, "ananya.sharma@globalsystem.local");
  await page.getByRole("link", { name: "Billing" }).click();
  await expect(page).toHaveURL(/\/billing$/);
  await expect(page.getByRole("button", { name: "Generate Invoice" })).toHaveCount(0);

  const devLoginRes = await request.post(`${API_URL}/auth/login`, {
    data: { email: "ananya.sharma@globalsystem.local", password: "Demo@1234" },
  });
  const devToken = (await devLoginRes.json()).access_token as string;
  const subsRes = await request.get(`${API_URL}/subscriptions`, {
    headers: { Authorization: `Bearer ${devToken}` },
  });
  const firstSubId = ((await subsRes.json()) as Array<{ id: number }>)[0].id;

  const deniedInvoiceRes = await request.post(`${API_URL}/invoices/generate`, {
    headers: { Authorization: `Bearer ${devToken}` },
    data: { subscription_id: firstSubId, period_start: "2026-12-01", period_end: "2026-12-31" },
  });
  expect(deniedInvoiceRes.status()).toBe(403);

  // 3. Project stage skip is rejected (400)
  const pmLoginRes = await request.post(`${API_URL}/auth/login`, {
    data: { email: "priya.nair@globalsystem.local", password: "Demo@1234" },
  });
  const pmToken = (await pmLoginRes.json()).access_token as string;
  const projectsRes = await request.get(`${API_URL}/projects`, {
    headers: { Authorization: `Bearer ${pmToken}` },
  });
  const firstProjectId = ((await projectsRes.json()) as Array<{ id: number }>)[0].id;
  const skipStageRes = await request.patch(`${API_URL}/projects/${firstProjectId}/stage`, {
    headers: { Authorization: `Bearer ${pmToken}` },
    data: { stage: "released" },
  });
  expect(skipStageRes.status()).toBe(400);

  // 4. Billing Analyst answers a question on AI Help
  await page.getByRole("link", { name: "AI Help" }).click();
  await expect(page).toHaveURL(/\/ai-help$/);
  await page.getByLabel("Billing question").fill("Why did Prudent's invoice go up?");
  await page.getByRole("button", { name: "Ask Analyst" }).click();
  await expect(page.getByTestId("billing-chat-log")).toContainText("6,050");

  // 5. Requirements proposal goes through draft -> approval
  await page
    .getByLabel("Requirement prompt")
    .fill("Automatically reconcile monthly GST invoices");
  await page.getByRole("button", { name: "Propose Requirement" }).click();
  await expect(page.getByText("Automated GST Reconciliation").first()).toBeVisible();
  await expect(page.getByRole("button", { name: "Approve Proposal" })).toHaveCount(0);
  await page.getByRole("button", { name: "Log out" }).click();

  await loginAs(page, "priya.nair@globalsystem.local");
  await page.getByRole("link", { name: "AI Help" }).click();
  await expect(page).toHaveURL(/\/ai-help$/);
  await page.getByRole("button", { name: "Approve Proposal" }).first().click();
  await expect(page.getByText("[approved]").first()).toBeVisible();

  await page.getByRole("link", { name: "Projects & Requirements" }).click();
  await expect(page).toHaveURL(/\/projects$/);
  await expect(page.getByText("Automated GST Reconciliation").first()).toBeVisible();

  // 6. Audit log shows the actions (Admin view)
  await page.getByRole("button", { name: "Log out" }).click();
  await loginAs(page, "aarav.mehta@globalsystem.local");
  await page.getByRole("link", { name: "Audit Log" }).click();
  await expect(page).toHaveURL(/\/audit-logs$/);
  await expect(page.getByText("invoice_generated").first()).toBeVisible();
  await expect(page.getByText("requirement_approval_approved").first()).toBeVisible();
});
