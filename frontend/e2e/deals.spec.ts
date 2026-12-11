import { test, expect, type Page } from "@playwright/test";

// Part 3 e2e path (SPEC 4.8): create a deal from quick-add, drag it through three stages, mark it won.
async function login(page: Page) {
  await page.goto("/login");
  await page.getByLabel("ایمیل").fill("owner@farazhonar.com");
  await page.getByLabel("رمز عبور").fill(process.env.E2E_OWNER_PASSWORD || "ChangeMe!2026");
  await page.getByRole("button", { name: "ورود" }).click();
  await expect(page.getByRole("navigation", { name: "منوی اصلی" })).toBeVisible();
}

const column = (page: Page, name: string) => page.locator(`[data-testid=stage-column][data-stage="${name}"]`);

async function choosePipeline(page: Page, name: string) {
  await page.getByRole("button", { expanded: false }).filter({ hasText: /سفارشات|تیم فروش|باشگاه|گارانتی|کاتالوگ|سرنخ|تسویه|پشتیبانی/ }).first().click();
  await page.getByRole("option", { name, exact: true }).click();
}

test("quick-add a deal, drag it through three stages, mark it won", async ({ page }) => {
  const title = `سفارش آزمایشی ${Date.now() % 100000}`;
  await login(page);
  await page.getByRole("navigation", { name: "منوی اصلی" }).getByRole("link", { name: "معاملات", exact: true }).click();
  await choosePipeline(page, "تیم فروش");
  await expect(column(page, "سرنخ واجد شرایط")).toBeVisible();
  await page.getByRole("button", { name: "+ افزودن سریع معامله" }).click();
  const form = page.getByRole("form", { name: "افزودن سریع معامله" });
  await form.getByLabel("عنوان").fill(title);
  await form.getByLabel("شخص").fill("نرگس");
  await form.getByRole("button", { name: /نرگس طاهری/ }).click();
  await form.getByLabel("مبلغ").fill("۴۵۰۰۰۰۰۰");
  await form.getByRole("button", { name: "ذخیره" }).click();
  const card = () => page.locator("[data-testid=item-card]", { hasText: title });
  await expect(column(page, "سرنخ واجد شرایط").locator("[data-testid=item-card]", { hasText: title })).toBeVisible();
  await page.screenshot({ path: "/tmp/pw-out/kanban.png", fullPage: true });

  for (const stage of ["تماس اولیه", "ارسال پیش‌فاکتور", "مذاکره"]) {
    await card().dragTo(column(page, stage));
    await expect(column(page, stage).locator("[data-testid=item-card]", { hasText: title })).toBeVisible();
  }
  // a reload proves the moves were saved, not only optimistic
  await page.reload();
  await expect(column(page, "مذاکره").locator("[data-testid=item-card]", { hasText: title })).toBeVisible();

  await card().getByRole("link", { name: title }).click();
  await expect(page.getByRole("heading", { name: new RegExp(title) })).toBeVisible();
  await expect(page.getByRole("navigation", { name: "مراحل" }).locator("[aria-current=step]")).toHaveText(/مذاکره/);
  await page.getByRole("button", { name: "موفق شد", exact: true }).click();
  await expect(page.getByRole("heading", { name: new RegExp(title) }).getByText("موفق")).toBeVisible();
  await page.getByRole("tab", { name: "سابقه" }).click();
  await expect(page.getByText(/مرحله را از «ارسال پیش‌فاکتور» به «مذاکره» تغییر داد/)).toBeVisible();
  await page.screenshot({ path: "/tmp/pw-out/deal.png", fullPage: true });

  // won deals leave the kanban but stay in the list with the status filter
  await page.goto("/deals?view=list");
  await page.getByRole("button", { name: /^موفق/ }).click();
  await expect(page.getByRole("link", { name: title })).toBeVisible();
  await page.screenshot({ path: "/tmp/pw-out/deals-list.png", fullPage: true });
});

test("forecast view and pipeline editor", async ({ page }) => {
  await login(page);
  await page.goto("/deals?view=forecast");
  await choosePipeline(page, "تیم فروش");
  await expect(page.locator("[data-testid=forecast-month]").first()).toBeVisible();
  await expect(page.getByRole("complementary", { name: "بدون تاریخ احتمالی بستن" })).toBeVisible();
  await page.screenshot({ path: "/tmp/pw-out/forecast.png", fullPage: true });
  await page.goto("/cases");
  await choosePipeline(page, "سرنخ تازه");
  await expect(column(page, "سرنخ اولیه")).toBeVisible();
  await page.goto("/pipelines/edit?kind=case");
  await page.getByLabel("نام کاریز").fill(`پشتیبانی آزمایشی ${Date.now() % 100000}`);
  await page.getByLabel("عنوان مرحله").first().fill("درخواست جدید");
  await page.getByRole("button", { name: "افزودن مرحله" }).first().click();
  await page.getByLabel("عنوان مرحله").nth(1).fill("حل شد");
  await page.screenshot({ path: "/tmp/pw-out/editor.png", fullPage: true });
  await page.getByRole("button", { name: "ذخیره" }).click();
  await expect(column(page, "درخواست جدید")).toBeVisible();
  await expect(column(page, "حل شد")).toBeVisible();
});
