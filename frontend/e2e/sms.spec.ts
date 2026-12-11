import { test, expect, type Page } from "@playwright/test";

// Part 6 click-through on seeded data: inbox + thread, send dialog preview, batch review (edit name, remove,
// send all), settings (line test, Didar template conversion, inbound rule, threshold). No real SMS is sent:
// the seeded lines are switched off and the worker is not running here.
async function login(page: Page) {
  await page.goto("/login");
  await page.getByLabel("ایمیل").fill("owner@farazhonar.com");
  await page.getByLabel("رمز عبور").fill(process.env.E2E_OWNER_PASSWORD || "ChangeMe!2026");
  await page.getByRole("button", { name: "ورود" }).click();
  await expect(page.getByRole("navigation", { name: "منوی اصلی" })).toBeVisible();
}

test("inbox shows the conversation and the send dialog previews parts", async ({ page }) => {
  await login(page);
  await page.goto("/sms");
  await expect(page.getByTestId("sms-row").first()).toContainText("آینه نقره‌کوب");
  await page.getByTestId("sms-row").first().click();
  await expect(page.getByRole("region", { name: "گفتگو" })).toContainText("همکاران ما به‌زودی تماس می‌گیرند");
  await page.getByRole("button", { name: "پیامک جدید" }).click();
  await page.getByLabel("شماره‌های آزاد").fill("09121234567");
  await page.getByLabel("متن پیامک", { exact: true }).fill("سلام {{person.first_name}} عزیز");
  await expect(page.getByTestId("sms-preview")).toContainText("۱ گیرنده");
  await page.screenshot({ path: "/tmp/pw-out/sms-dialog.png" });
});

test("batch review: edit a name, remove a row, send all", async ({ page }) => {
  await login(page);
  await page.goto("/sms");
  await page.getByTestId("folder-batches").click();
  await page.getByTestId("batch-row").first().click();
  await expect(page.getByTestId("batch-msg").first()).toBeVisible();
  const before = await page.getByTestId("batch-msg").count();
  expect(before).toBeGreaterThanOrEqual(2);
  const nameBox = page.getByTestId("batch-msg").first().locator("input");
  await nameBox.fill("مشتری گرامی");
  await nameBox.blur();
  await expect(page.getByTestId("batch-msg").first()).toContainText("مشتری گرامی عزیز");
  await page.getByTestId("batch-msg").last().getByRole("button", { name: /حذف/ }).click();
  await expect.poll(async () => page.getByTestId("batch-msg").count()).toBe(before - 1);
  await page.screenshot({ path: "/tmp/pw-out/sms-batch.png", fullPage: true });
  await page.getByTestId("send-all").click();
  await expect(page.getByText("در حال ارسال").first()).toBeVisible();
  await expect(page.getByTestId("batch-progress")).toContainText("در صف");
});

test("settings: lines, Didar template conversion, inbound rule, threshold", async ({ page }) => {
  await login(page);
  await page.goto("/settings/sms");
  await expect(page.getByTestId("sms-line").first()).toBeVisible();
  await page.getByRole("tab", { name: "پیامک‌های آماده" }).click();
  await page.getByLabel("عنوان پیامک آماده").fill("آزمون دیدار");
  await page.getByLabel("متن پیامک آماده").fill("[*contact.FirstName*] عزیز سلام");
  await page.getByRole("button", { name: "افزودن", exact: true }).click();
  await expect(page.getByText("{{person.first_name}} عزیز سلام").first()).toBeVisible();
  await page.getByRole("tab", { name: "قوانین پیامک ورودی" }).click();
  await expect(page.getByTestId("sms-rule").first()).toBeVisible();
  const rules = await page.getByTestId("sms-rule").count();
  await page.getByLabel("عنوان قانون").fill("قانون آزمون");
  await page.getByLabel("متن شرط").fill("تخفیف");
  await page.getByLabel("افزودن عمل").selectOption("club_join");
  await page.getByRole("button", { name: "ذخیره‌ی قانون" }).click();
  await expect(page.getByTestId("sms-rule")).toHaveCount(rules + 1);
  await page.getByRole("tab", { name: "قوانین ارسال انبوه" }).click();
  await page.getByLabel("سقف تأیید").fill("25");
  await page.getByRole("button", { name: "ذخیره", exact: true }).click();
  await expect(page.getByRole("status")).toContainText("ذخیره شد");
});
