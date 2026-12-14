import { expect, test } from "@playwright/test";

const API_URL =
  (globalThis as { process?: { env?: Record<string, string | undefined> } }).process
    ?.env?.API_URL ?? "http://127.0.0.1:8000";

const ROLES: Array<{
  role: "Admin" | "PM" | "Developer" | "Finance";
  email: string;
}> = [
  { role: "Admin", email: "aarav.mehta@globalsystem.local" },
  { role: "PM", email: "priya.nair@globalsystem.local" },
  { role: "Developer", email: "ananya.sharma@globalsystem.local" },
  { role: "Finance", email: "neha.deshmukh@globalsystem.local" },
];

test("Wrong credentials show visible error and stay on /login", async ({ page }) => {
  await page.goto("/login");
  await page.getByLabel("Email").fill("aarav.mehta@globalsystem.local");
  await page.getByLabel("Password").fill("WrongPassword!");
  await page.getByRole("button", { name: "Sign in" }).click();
  await expect(page.getByRole("alert")).toBeVisible();
  await expect(page).toHaveURL(/\/login$/);
});

test("401 from API call redirects to /login", async ({ page }) => {
  await page.goto("/login");
  await page.getByLabel("Email").fill("aarav.mehta@globalsystem.local");
  await page.getByLabel("Password").fill("Demo@1234");
  await page.getByRole("button", { name: "Sign in" }).click();
  await expect(page).toHaveURL(/\/dashboard$/);

  await page.route("**/clients", (route) =>
    route.fulfill({
      status: 401,
      contentType: "application/json",
      body: JSON.stringify({ detail: "Token expired" }),
    }),
  );
  await page.getByRole("link", { name: "Clients & Systems" }).click();
  await expect(page).toHaveURL(/\/login$/);
});

for (const { role, email } of ROLES) {
  test(`${role} sees exact API data and only role-allowed UI actions across all pages`, async ({
    page,
    request,
  }) => {
    const loginRes = await request.post(`${API_URL}/auth/login`, {
      data: { email, password: "Demo@1234" },
    });
    expect(loginRes.status()).toBe(200);
    const token = (await loginRes.json()).access_token as string;
    const headers = { Authorization: `Bearer ${token}` };

    const [summaryApi, clientsApi, projectsApi, invoicesApi] = await Promise.all([
      request.get(`${API_URL}/dashboard/summary`, { headers }).then((r) => r.json()),
      request.get(`${API_URL}/clients`, { headers }).then((r) => r.json()),
      request.get(`${API_URL}/projects`, { headers }).then((r) => r.json()),
      request.get(`${API_URL}/invoices`, { headers }).then((r) => r.json()),
    ]);

    await page.goto("/login");
    await page.getByLabel("Email").fill(email);
    await page.getByLabel("Password").fill("Demo@1234");
    await page.getByRole("button", { name: "Sign in" }).click();
    await expect(page).toHaveURL(/\/dashboard$/);

    // Dashboard counts match /dashboard/summary
    await expect(page.getByTestId("active-clients")).toContainText(
      String(summaryApi.active_clients),
    );
    await expect(page.getByTestId("active-projects")).toContainText(
      String(summaryApi.active_projects),
    );
    await expect(page.getByTestId("draft-requirements")).toContainText(
      String(summaryApi.draft_requirements_count),
    );
    await expect(page.getByTestId("unpaid-invoices")).toContainText(
      String(summaryApi.unpaid_invoices_count),
    );

    // Clients & Systems
    await page.getByRole("link", { name: "Clients & Systems" }).click();
    await expect(page).toHaveURL(/\/clients$/);
    if (clientsApi.length > 0) {
      await expect(page.getByText(clientsApi[0].name).first()).toBeVisible();
    }
    const canManageClients = role === "Admin" || role === "PM";
    await expect(page.getByRole("button", { name: "Add Client" })).toHaveCount(
      canManageClients ? 1 : 0,
    );

    // Projects & Requirements
    await page.getByRole("link", { name: "Projects & Requirements" }).click();
    await expect(page).toHaveURL(/\/projects$/);
    if (projectsApi.length > 0) {
      await expect(page.getByText(projectsApi[0].name).first()).toBeVisible();
    }
    const canApproveReqs = role === "Admin" || role === "PM";
    if (!canApproveReqs) {
      await expect(page.getByRole("button", { name: "Approve", exact: true })).toHaveCount(0);
    }

    // Billing
    await page.getByRole("link", { name: "Billing" }).click();
    await expect(page).toHaveURL(/\/billing$/);
    if (invoicesApi.length > 0) {
      await expect(page.getByText(invoicesApi[0].period_start).first()).toBeVisible();
    }
    const canManageBilling = role === "Finance" || role === "Admin";
    await expect(page.getByRole("button", { name: "Generate Invoice" })).toHaveCount(
      canManageBilling ? 1 : 0,
    );

    // AI Help
    await page.getByRole("link", { name: "AI Help" }).click();
    await expect(page).toHaveURL(/\/ai-help$/);
    const canPropose = role === "Admin" || role === "PM" || role === "Developer";
    await expect(page.getByRole("button", { name: "Propose Requirement" })).toHaveCount(
      canPropose ? 1 : 0,
    );

    // Audit Log link visible only to Admin
    await expect(page.getByRole("link", { name: "Audit Log" })).toHaveCount(
      role === "Admin" ? 1 : 0,
    );
  });
}
