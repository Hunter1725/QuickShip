import { expect, test, type Page } from "@playwright/test";

const customerId = "11111111-1111-4111-8111-111111111111";
const productId = "00000000-0000-4000-8000-000000000001";

async function signIn(page: Page) {
  await page.goto("/");
  await page.getByRole("button", { name: "Sign in" }).click();
  await page.getByRole("textbox", { name: /username|email/i }).fill("quickship-operator");
  await page.getByRole("textbox", { name: "Password" }).fill(process.env.QUICKSHIP_DEMO_PASSWORD || "");
  await page.getByRole("button", { name: /sign in/i }).click();
  await expect(page.getByRole("button", { name: "Sign out" })).toBeVisible({ timeout: 30_000 });
  const apiCheck = await page.evaluate(async () => {
    const userKey = Object.keys(sessionStorage).find((key) => key.startsWith("oidc.user:"));
    if (!userKey) return { status: 0, detail: "OIDC user was not stored in session storage" };
    const user = JSON.parse(sessionStorage.getItem(userKey) || "{}") as {
      access_token?: string;
    };
    if (!user.access_token) return { status: 0, detail: "OIDC access token is missing" };
    const parts = user.access_token.split(".");
    const header = parts.length === 3 ? JSON.parse(atob(parts[0])) : {};
    const claims = parts.length === 3 ? JSON.parse(atob(parts[1])) : {};
    const response = await fetch("/api/v1/orders?limit=1", {
      headers: { Authorization: `Bearer ${user.access_token}` },
    });
    return {
      status: response.status,
      detail: await response.text(),
      issuer: claims.iss,
      audience: claims.aud,
      algorithm: header.alg,
      keyId: header.kid,
      issuedAt: claims.iat,
      expiresAt: claims.exp,
      browserTime: Math.floor(Date.now() / 1000),
      hasSubject: typeof claims.sub === "string" && claims.sub.length > 0,
      claimNames: Object.keys(claims).sort(),
      scopes: claims.scope,
      roles: claims.realm_access?.roles,
    };
  });
  expect(apiCheck.status, JSON.stringify(apiCheck)).toBe(200);
}

async function createAndPopulateDraft(page: Page) {
  await signIn(page);
  await page.getByRole("link", { name: "Create order" }).first().click();
  await expect(page.getByRole("heading", { name: "Create an order" })).toBeVisible();
  await page.getByRole("textbox", { name: "Customer ID" }).fill(customerId);
  await page.getByRole("button", { name: "Create draft" }).click();
  await expect(page.getByRole("heading", { name: /QS-/ })).toBeVisible();
  await page.getByRole("textbox", { name: "Product ID" }).fill(productId);
  await page.getByRole("spinbutton", { name: "Quantity" }).fill("2");
  await page.getByRole("button", { name: "Add item" }).click();
  await expect(page.getByText("Demo Widget")).toBeVisible();
}

async function selectScenario(page: Page, label: string) {
  await page.getByRole("combobox", { name: "Development scenario" }).click();
  await page.getByRole("option", { name: label }).click();
  await page.getByRole("button", { name: "Apply scenario" }).click();
  await expect(page.getByText(`Scenario armed: ${label}.`)).toBeVisible();
}

test("happy browser flow creates and tracks a confirmed order", async ({ page }) => {
  await createAndPopulateDraft(page);
  await page.getByRole("button", { name: "Submit order" }).click();

  await expect(page.getByText("Fulfillment confirmed")).toBeVisible({ timeout: 45_000 });
  await expect(page.getByText("Shipment Created", { exact: true })).toBeVisible();
  await expect(page.getByLabel("Status: Authorized")).toBeVisible();
  await expect(
    page.getByRole("list", { name: "Order processing timeline" }).getByText("Confirmed", {
      exact: true,
    }),
  ).toBeVisible();
});

test("payment rejection is shown in the timeline with its explanation", async ({ page }) => {
  await createAndPopulateDraft(page);
  await selectScenario(page, "Payment rejection");
  await page.getByRole("button", { name: "Submit order" }).click();

  await expect(page.getByText("This order was cancelled.")).toBeVisible({ timeout: 45_000 });
  await expect(page.getByText("Payment Rejected", { exact: true })).toBeVisible();
  await expect(page.getByLabel("Status: Rejected")).toBeVisible();
});

test("inventory failure displays the refund compensation", async ({ page }) => {
  await createAndPopulateDraft(page);
  await selectScenario(page, "Inventory reservation failure");
  await page.getByRole("button", { name: "Submit order" }).click();

  await expect(page.getByText("This order was cancelled.")).toBeVisible({ timeout: 45_000 });
  await expect(page.getByText("Inventory Reservation Failed", { exact: true })).toBeVisible();
  await expect(page.getByText("Payment Refunded", { exact: true })).toBeVisible();
  await expect(page.getByLabel("Status: Refunded")).toBeVisible();
});
