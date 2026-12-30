import { test, expect, type Page } from "@playwright/test";

// Part 4 e2e path (SPEC 5.2/5.3): My day, create an activity linked to a deal, complete it with a result,
// answer the «plan the next activity» prompt, list tabs, calendar drag to reschedule, note on a deal.
async function login(page: Page) {
  await page.goto("/login");
  await page.getByLabel("ایمیل").fill("owner@farazhonar.com");
  await page.getByLabel("رمز عبور").fill(process.env.E2E_OWNER_PASSWORD || "ChangeMe!2026");
  await page.getByRole("button", { name: "ورود" }).click();
  await expect(page.getByRole("navigation", { name: "منوی اصلی" })).toBeVisible();
}

/** A fresh deal (no activities) through the API, so the test does not depend on earlier runs. */
async function freshDeal(page: Page, title: string) {
  const r = await page.evaluate(async (t) => {
    const h = { Authorization: `Bearer ${localStorage.getItem("crm.access")}`, "Content-Type": "application/json" };
    const pl = await (await fetch("/api/v1/pipelines?kind=deal", { headers: h })).json();
    const p = pl.items.find((x: any) => x.name === "تیم فروش");
    const res = await fetch("/api/v1/items", { method: "POST", headers: h, body: JSON.stringify({ kind: "deal", title: t, pipeline_id: p.id }) });
    return res.status;
  }, title);
  expect(r).toBe(201);
}

test("my day: add an activity for a deal, complete it, plan the next one", async ({ page }) => {
  const n = Date.now() % 100000;
  const title = `تماس آزمایشی ${n}`;
  const dealTitle = `پروژه گالری ${n}`;
  await login(page);
  await freshDeal(page, dealTitle);
  await page.goto("/today");
  await expect(page.getByRole("heading", { name: "کارهای امروز من" })).toBeVisible();
  await page.getByTestId("myday-tab-today").click();
  await expect(page.getByTestId("myday-today")).toBeVisible();
  await page.getByRole("button", { name: "افزودن فعالیت" }).click();
  const form = page.getByRole("form", { name: "فرم فعالیت" });
  await form.getByRole("radio", { name: "تماس جدید" }).click();
  await form.getByLabel("عنوان فعالیت").fill(title);
  await form.getByLabel("ساعت مشخص نیست").check();
  await form.getByLabel("این فعالیت نیاز به توضیح دارد").check();
  await form.getByLabel("معامله").fill(dealTitle);
  await form.getByRole("button", { name: new RegExp(dealTitle) }).click();
  await expect(form.getByText(`معامله: ${dealTitle}`)).toBeVisible();
  await page.screenshot({ path: "/tmp/pw-out/activity-form.png", fullPage: true });
  await form.getByRole("button", { name: "ثبت فعالیت" }).click();
  const line = page.getByTestId("activity-line").filter({ hasText: title });
  await expect(line).toBeVisible();
  await page.screenshot({ path: "/tmp/pw-out/my-day.png", fullPage: true });

  // completing needs a result; then the deal has no next activity -> prompt
  await line.getByRole("checkbox", { name: `انجام ${title}` }).click();
  const dlg = page.getByRole("dialog", { name: `انجام «${title}»` });
  await dlg.getByRole("radio", { name: "پاسخ داد" }).click();
  await dlg.getByLabel("نتیجه").fill("مشتری علاقه‌مند است، کاتالوگ بفرستیم");
  await dlg.getByRole("button", { name: "ثبت انجام" }).click();
  const prompt = page.getByRole("dialog", { name: "فعالیت بعدی را برنامه‌ریزی کنید" });
  await expect(prompt.getByText(dealTitle)).toBeVisible();
  await prompt.getByRole("button", { name: "برنامه‌ریزی" }).click();
  const next = page.getByRole("form", { name: "فرم فعالیت" });
  await expect(next.getByText(`معامله: ${dealTitle}`)).toBeVisible();
  await next.getByRole("radio", { name: "ارسال کاتالوگ" }).click();
  await next.getByRole("button", { name: "روز بعد" }).first().click();
  await next.getByRole("button", { name: "ثبت فعالیت" }).click();
  await expect(page.getByText("ذخیره شد")).toBeVisible();

  // the deal page shows the done activity in the timeline and the planned one; add a note
  await page.goto("/deals");
  await page.getByRole("navigation", { name: "منوی اصلی" }).getByRole("button", { name: "بیشتر" }).click();
  await page.getByRole("dialog", { name: "بیشتر" }).getByRole("link", { name: "امروز", exact: true }).click();
  await page.getByRole("navigation", { name: "بخش‌های امروز" }).getByRole("link", { name: "فعالیت‌ها" }).click();
  await page.getByRole("tab", { name: "فردا" }).click();
  const row = page.getByTestId("activity-row").filter({ hasText: "ارسال کاتالوگ" }).filter({ hasText: dealTitle });
  await expect(row.first()).toBeVisible();
  await row.first().getByRole("link", { name: dealTitle }).click();
  await expect(page.getByTestId("timeline-activity").filter({ hasText: title })).toBeVisible();
  await expect(page.getByTestId("planned-title")).toContainText("۱");
  await page.getByRole("tab", { name: "افزودن یادداشت" }).click();
  await page.getByLabel("متن یادداشت").fill("مشتری گالری را برای نمایشگاه بهار تجهیز می‌کند #نمایشگاه");
  await page.getByRole("button", { name: "ثبت یادداشت" }).click();
  await expect(page.getByTestId("timeline-note").filter({ hasText: "نمایشگاه بهار" })).toBeVisible();
  await page.screenshot({ path: "/tmp/pw-out/deal-timeline.png", fullPage: true });
});

test("activities list tabs and calendar drag to reschedule", async ({ page }) => {
  await login(page);
  await page.getByRole("navigation", { name: "منوی اصلی" }).getByRole("button", { name: "بیشتر" }).click();
  await page.getByRole("dialog", { name: "بیشتر" }).getByRole("link", { name: "امروز", exact: true }).click();
  await page.getByRole("navigation", { name: "بخش‌های امروز" }).getByRole("link", { name: "فعالیت‌ها" }).click();
  await page.getByLabel("دامنه").selectOption("all");
  await page.getByRole("tab", { name: /تاریخ گذشته/ }).click();
  await expect(page.getByTestId("activity-row").filter({ hasText: "پیگیری پیش‌فاکتور فولاد" })).toBeVisible();
  await page.screenshot({ path: "/tmp/pw-out/activities-list.png", fullPage: true });
  await page.getByRole("tab", { name: "تقویم" }).click();
  await expect(page.getByTestId("calendar-title")).toBeVisible();
  const item = page.getByTestId("cal-item").filter({ hasText: "هماهنگی بسته‌بندی باسلام" });
  await expect(item).toBeVisible();
  const id = await item.getAttribute("data-id");
  // drop it on 16:00 of the same day column
  const fromDate = await page.evaluate((i) => {
    const el = document.querySelector(`[data-testid=cal-item][data-id="${i}"]`)!;
    return el.parentElement!.querySelector("[data-testid=cal-slot]")!.getAttribute("data-date");
  }, id);
  const slot = page.locator(`[data-testid=cal-slot][data-date="${fromDate}"][data-hour="16"]`);
  await slot.scrollIntoViewIfNeeded(); // both ends on screen, so the page does not scroll in the middle of the drag
  await item.dragTo(slot);
  await expect(page.getByTestId("cal-item").filter({ hasText: "۱۶:۰۰ هماهنگی بسته‌بندی باسلام" })).toBeVisible();
  await page.screenshot({ path: "/tmp/pw-out/calendar-week.png", fullPage: true });
  await page.getByLabel("نمای تقویم").selectOption("month");
  await expect(page.getByTestId("cal-day").first()).toBeVisible();
  await page.screenshot({ path: "/tmp/pw-out/calendar-month.png", fullPage: true });
});
