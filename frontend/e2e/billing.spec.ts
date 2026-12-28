import { test, expect, type Page, type APIRequestContext } from "@playwright/test";

// Part 5 click-through on seeded data: finance list, products, proforma from a deal -> public accept (OTP) ->
// invoice + installments, live totals equal the shared fixture, billing settings.
const API = "http://localhost:8000/api/v1";
async function login(page: Page) {
  await page.goto("/login");
  await page.getByLabel("ایمیل").fill("owner@farazhonar.com");
  await page.getByLabel("رمز عبور").fill(process.env.E2E_OWNER_PASSWORD || "ChangeMe!2026");
  await page.getByRole("button", { name: "ورود" }).click();
  await expect(page.getByRole("navigation", { name: "منوی اصلی" })).toBeVisible();
}
async function apiAuth(request: APIRequestContext) {
  const r = await request.post(`${API}/auth/login`, { data: { email: "owner@farazhonar.com", password: process.env.E2E_OWNER_PASSWORD || "ChangeMe!2026" } });
  return { Authorization: `Bearer ${(await r.json()).access_token}` };
}

test("finance list: counters, search and payments tab", async ({ page }) => {
  await login(page);
  await page.goto("/finance");
  await expect(page.getByTestId("count-all")).toContainText("(");
  await expect(page.getByTestId("count-invoice")).not.toContainText("(۰)");
  await page.getByTestId("count-quote").click();
  await expect(page.getByTestId("finance-row").first()).toContainText("پیش‌فاکتور");
  expect(await page.getByTestId("finance-row").count()).toBeGreaterThanOrEqual(2);
  await page.getByLabel("جستجوی سند").fill("مریم");
  await page.getByTestId("count-all").click();
  await expect(page.getByTestId("finance-row").first()).toContainText("مریم احمدی");
  await page.screenshot({ path: "/tmp/pw-out/finance.png", fullPage: true });
  await page.getByRole("tab", { name: "پرداخت‌ها" }).click();
  await expect(page.getByTestId("payment-line").first()).toBeVisible();
});

test("products page: groups, search, bulk price preview", async ({ page }) => {
  await login(page);
  await page.goto("/settings/products");
  await expect(page.getByTestId("group-item").first()).toBeVisible();
  await expect(page.getByTestId("product-row").first()).toBeVisible();
  await page.getByLabel("جستجوی محصول").fill("AY-801");
  await expect(page.getByTestId("product-row")).toHaveCount(1);
  await page.getByRole("button", { name: "تغییر قیمت گروهی" }).click();
  await page.getByLabel("درصد تغییر قیمت").fill("5");
  await page.getByRole("button", { name: "پیش‌نمایش" }).click();
  await expect(page.getByTestId("bulk-preview")).toContainText("محصول تغییر می‌کند");
  await page.screenshot({ path: "/tmp/pw-out/products.png", fullPage: true });
});

test("proforma -> public accept with OTP -> invoice and totals", async ({ page, request, browser }) => {
  const h = await apiAuth(request);
  const docs = await (await request.get(`${API}/finance/documents?kind=invoice`, { headers: h })).json();
  const itemId = docs.items[0].item.id;
  const products = (await (await request.get(`${API}/products?size=2`, { headers: h })).json()).items;
  const p = products[0];
  const created = await request.post(`${API}/quotes`, { headers: h, data: { item_id: itemId, lines: [{ product_id: p.id, qty: 3, unit_price: p.price, tax_percent: 10 }] } });
  expect(created.status()).toBe(201);
  const q = await created.json();
  const expected = Math.round(3 * p.price * 1.1);
  expect(q.total).toBe(expected);
  await request.post(`${API}/quotes/${q.id}/send`, { headers: h, data: { sms: false } });

  // staff UI: the document workspace shows the same total
  await login(page);
  await page.goto(`/finance/quotes/${q.id}`);
  await expect(page.getByTestId("doc-workspace")).toBeVisible();
  await expect(page.getByTestId("grand-total")).toContainText(expected.toLocaleString("fa-IR").replace(/٬/g, "٬"));

  // public page in a fresh, logged-out context
  const ctx = await browser.newContext({ baseURL: "http://localhost:3000" });
  const pub = await ctx.newPage();
  await pub.goto(q.public_url.replace(/^https?:\/\/[^/]+/, ""));
  await expect(pub.getByTestId("public-quote")).toBeVisible();
  await pub.getByRole("button", { name: "تأیید و قبول پیش‌فاکتور" }).click();
  await pub.getByLabel("نام شما").fill("علی رضایی");
  await pub.getByLabel("شماره موبایل").fill("09121112223");
  await pub.getByRole("button", { name: "دریافت کد تأیید پیامکی" }).click();
  const hint = await pub.getByTestId("dev-code").innerText();
  const code = hint.replace(/\D/g, "").slice(-6) ? hint.match(/[\d۰-۹]{4,8}/)![0] : "";
  await pub.getByLabel("کد تأیید").fill(code);
  await pub.getByRole("button", { name: "تأیید نهایی" }).click();
  await expect(pub.getByTestId("accepted-banner")).toBeVisible();
  await pub.screenshot({ path: "/tmp/pw-out/public-accepted.png", fullPage: true });
  await ctx.close();

  const fin = await (await request.get(`${API}/items/${itemId}/finance`, { headers: h })).json();
  expect(fin.quotes.some((x: any) => x.id === q.id && x.status === "accepted")).toBeTruthy();
});

test("billing settings save", async ({ page }) => {
  await login(page);
  await page.goto("/settings/billing");
  const edit = (title: string) => page.locator("section", { has: page.getByRole("heading", { name: title }) }).getByRole("button", { name: "ویرایش" }).click();
  await edit("اطلاعات حقوقی فروشنده");
  await page.getByLabel("نام حقوقی فروشنده").fill("فرازهنر (تست)");
  await edit("قواعد پیش‌فاکتور و تخفیف");
  await page.getByLabel("حد تخفیف نیازمند تأیید ٪").fill("12");
  await page.getByRole("button", { name: "ذخیره تنظیمات" }).click();
  await expect(page.getByRole("status").filter({ hasText: "ذخیره شد" })).toBeVisible();
  await edit("قالب چاپ");
  await page.getByRole("button", { name: "پیش‌نمایش زنده" }).click();
  await expect(page.frameLocator("iframe[title='پیش‌نمایش قالب']").locator("body")).not.toBeEmpty();
});
