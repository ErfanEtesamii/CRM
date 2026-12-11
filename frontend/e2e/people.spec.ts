import { test, expect, type Page } from "@playwright/test";
import * as fs from "fs";
import * as path from "path";
import * as os from "os";

// Part 2 click-through on the seeded demo data: list + filter, profile, duplicate warning,
// merge from the duplicates queue, import wizard with dry run, export.
async function login(page: Page) {
  await page.goto("/login");
  await page.getByLabel("ایمیل").fill("owner@farazhonar.com");
  await page.getByLabel("رمز عبور").fill(process.env.E2E_OWNER_PASSWORD || "ChangeMe!2026");
  await page.getByRole("button", { name: "ورود" }).click();
  await expect(page.getByRole("navigation", { name: "منوی اصلی" })).toBeVisible();
}

test("people list, profile and duplicate warning", async ({ page }) => {
  await login(page);
  await page.getByRole("navigation", { name: "منوی اصلی" }).getByRole("link", { name: "اشخاص و شرکت‌ها", exact: true }).click();
  await expect(page.getByRole("link", { name: "زهرا موسوی" })).toBeVisible();
  await page.getByLabel("جستجو در فهرست").fill("۰۹۱۳۹۸۷۶۵۴۳");
  await expect(page.getByRole("link", { name: "زهرا موسوی" })).toBeVisible();
  await expect(page.getByRole("link", { name: "علی رضایی" })).toHaveCount(0);
  await page.getByRole("link", { name: "زهرا موسوی" }).click();
  await expect(page.getByRole("heading", { name: /زهرا موسوی/ })).toBeVisible();
  await expect(page.getByText("بانک ملت - اداره کل اصفهان")).toBeVisible();
  await expect(page.getByLabel("پیگیری دوره‌ای", { exact: true })).toHaveValue("monthly");
  await page.screenshot({ path: "/tmp/pw-out/profile.png", fullPage: true });

  await page.goto("/people");
  await page.getByRole("button", { name: "شخص جدید" }).click();
  await page.getByLabel("نام", { exact: true }).fill("تست");
  await page.getByLabel("شماره", { exact: true }).fill("09139876543");
  await expect(page.getByRole("status").filter({ hasText: "ممکن است تکراری باشد" })).toContainText("زهرا موسوی");
  await page.getByRole("button", { name: "ذخیره" }).click();
  await expect(page.getByRole("alert").filter({ hasText: "قبلاً برای شخص دیگری ثبت شده" })).toBeVisible();
  await page.screenshot({ path: "/tmp/pw-out/duplicate.png", fullPage: true });
});

test("duplicates queue -> merge", async ({ page }) => {
  await login(page);
  await page.goto("/settings/duplicates");
  const row = page.getByRole("row").filter({ hasText: "احمدی" }).first();
  await expect(row).toBeVisible();
  await row.getByRole("button", { name: "ادغام" }).click();
  await expect(page.getByRole("heading", { name: "ادغام اشخاص" })).toBeVisible();
  await page.screenshot({ path: "/tmp/pw-out/merge.png", fullPage: true });
  page.once("dialog", (d) => d.accept());
  await page.getByRole("button", { name: "ادغام", exact: true }).click();
  await expect(page.getByRole("heading", { name: /احمدی|احمدي/ })).toBeVisible();
  await expect(page.getByText("09901234567").or(page.getByText("۰۹۹۰۱۲۳۴۵۶۷"))).toBeVisible();
});

test("import wizard with dry run, then export", async ({ page }) => {
  await login(page);
  const csv = path.join(os.tmpdir(), `people-${Date.now()}.csv`);
  const n = String(Date.now()).slice(-7);
  fs.writeFileSync(csv, `نام و نام خانوادگی,موبایل,شهر\nمشتری نمایشگاه,0912${n},اصفهان\nبد,123,\n`);
  await page.goto("/settings/import");
  await page.getByLabel("فایل ورود اطلاعات").setInputFiles(csv);
  await expect(page.getByLabel("فیلد ستون موبایل")).toHaveValue("mobile");
  await page.getByRole("button", { name: "۳. اجرای آزمایشی" }).click();
  await expect(page.getByText("جدید: ۱").first()).toBeVisible();
  await expect(page.getByText("خطا: ۱").first()).toBeVisible();
  await page.screenshot({ path: "/tmp/pw-out/import.png", fullPage: true });
  await page.getByRole("button", { name: "۴. ورود نهایی" }).click();
  await expect(page.getByText("انجام شد").first()).toBeVisible();
  await expect(page.getByRole("button", { name: "دانلود فایل خطاها" })).toBeVisible();

  await page.goto("/settings/export");
  await page.getByRole("button", { name: "ساخت فایل" }).click();
  await expect(page.getByRole("button", { name: "دانلود" }).first()).toBeVisible();
  const dl = page.waitForEvent("download");
  await page.getByRole("button", { name: "دانلود" }).first().click();
  expect((await dl).suggestedFilename()).toContain(".xlsx");
});
