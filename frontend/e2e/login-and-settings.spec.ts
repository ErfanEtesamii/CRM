// Part 1 main path: log in as owner, see users, change a role permission, see it in the audit log.
import { expect, test } from "@playwright/test";

const EMAIL = process.env.E2E_EMAIL || "owner@farazhonar.com";
const PASSWORD = process.env.E2E_PASSWORD || "ChangeMe!2026";

test("owner logs in, manages a role, and sees the change in the audit log", async ({ page }) => {
  await page.goto("/login");
  await expect(page.locator("html")).toHaveAttribute("dir", "rtl");
  await page.getByLabel("ایمیل").fill(EMAIL);
  await page.getByLabel("رمز عبور").fill(PASSWORD);
  await page.getByRole("button", { name: "ورود" }).click();
  await expect(page.getByRole("navigation", { name: "منوی اصلی" })).toBeVisible();

  await page.getByRole("navigation", { name: "منوی اصلی" }).getByRole("link", { name: "تنظیمات", exact: true }).click();
  await page.getByRole("link", { name: /^کاربران/ }).first().click();
  await expect(page.getByRole("heading", { name: "جواد ترک ترابی" })).toBeVisible();

  await page.getByRole("navigation", { name: "بخش‌های تنظیمات" }).getByRole("link", { name: "دسترسی عملیاتی", exact: true }).click();
  await page.getByRole("button", { name: "کاربر", exact: true }).click();
  await page.getByText("دیدن گزارش‌ها").click();
  await page.getByRole("button", { name: "ذخیره" }).click();
  await expect(page.getByText("ذخیره شد")).toBeVisible();

  await page.getByRole("navigation", { name: "بخش‌های تنظیمات" }).getByRole("button", { name: "امنیت و سوابق" }).click();
  await page.getByRole("navigation", { name: "بخش‌های تنظیمات" }).getByRole("link", { name: "سوابق", exact: true }).click();
  await expect(page.getByText("دسترسی‌های نقش «کاربر» را تغییر داد").first()).toBeVisible();
});

test("wrong password shows a Persian error", async ({ page }) => {
  await page.goto("/login");
  await page.getByLabel("ایمیل").fill(`nobody-${Date.now()}@farazhonar.com`);
  await page.getByLabel("رمز عبور").fill("wrong-password");
  await page.getByRole("button", { name: "ورود" }).click();
  await expect(page.getByText("ایمیل یا رمز عبور نادرست است")).toBeVisible();
});
