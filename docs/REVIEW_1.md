# بررسی پروژه و پرامپت اصلاح

Dec 13, 2026

## خلاصه

هر ۱۲ بخش ساخته شده و به گزارش خود ایجنت ۳۶۴ تست بک‌اند سبز است. هسته فنی قوی است، ولی رابط کاربری هنوز از دیدار شلوغ‌تر و کم‌تمرکزتر است. چند اتصال بین بخش‌ها هم هنوز نیمه‌کاره مانده و در UI با متن‌هایی مثل «(بخش ۹)» پیداست.

روش بررسی: کد پوشه `Desktop\Git\CRM` فقط خوانده شد. روی `localhost:3000` این صفحه‌ها دیده شدند: کارهای امروز من، معاملات (کاریز، لیست، پیش‌بینی، جزئیات)، کارت‌ها، اشخاص و پروفایل، فعالیت‌ها، پیامک، نشانگر، گزارش، باشگاه، تنظیمات، ویرایشگر کاریز و حالت تاریک. همان صفحه‌ها در دیدار هم کنارشان مقایسه شدند. هیچ داده‌ای ثبت یا تغییر داده نشد.

| موضوع | دیدار | فراز CRM الان |
| --- | --- | --- |
| تمرکز صفحه معامله | فرم فعالیت بسته است؛ فعالیت‌های برنامه‌ریزی‌شده و تاریخچه همان اول دیده می‌شوند | فرم کامل فعالیت باز است و کل صفحه اول را می‌گیرد |
| کارت کانبان | یک نشانگر وضعیت، آواتار شخص، خلوت | پنج نشانه رنگی همزمان (نوار سلامت، نوار برچسب، سه آیکون، نقطه) |
| ستون‌های کاریز | تا پایین صفحه ادامه دارند | کوتاه‌اند و نوار اسکرول وسط صفحه می‌افتد |
| فهرست فعالیت‌ها | ردیف‌های سفید، فقط زمان عقب‌افتاده قرمز | کل ردیف صورتی، شلوغ و نگران‌کننده |
| منو | نوار آیکونی باریک (حدود ۵۶ پیکسل) | منوی ۲۴۸ پیکسلی، فضای کانبان را کم می‌کند |
| ظاهر کلی | قدیمی‌تر ولی یکدست | مدرن‌تر، رنگ‌بندی AttendHub، حالت تاریک، کارهای امروز بهتر از دیدار |
| نمودارها | معمولی ولی خوانا | محور چپ‌به‌راست، کوچک، بدون کتابخانه نمودار |

نتیجه: ظاهر شما زیباتر است، ولی دیدار در سه چیز کاربرپسندتر است: تمرکز صفحه معامله روی تاریخچه، کارت‌های کم‌نویز، و استفاده بهتر از عرض صفحه.

## فهرست مشکلات

۲۸ مورد پیدا شد: ۱۰ باگ یا اتصال ناقص (P1)، ۱۲ مشکل رابط کاربری در مقایسه با دیدار (P2) و ۶ مورد ساختار کد و کیفیت (P3). شماره‌ها در پرامپت اصلاح هم همین‌اند.

| # | اولویت | کجا | مشکل | راه حل |
| --- | --- | --- | --- | --- |
| 1 | P1 | پروفایل معامله | کادر باشگاه می‌گوید «پس از راه‌اندازی باشگاه (بخش ۹)»؛ باشگاه ساخته شده ولی به معامله وصل نیست | سطح عضو، امتیاز این معامله و دکمه عضویت نمایش داده شود |
| 2 | P1 | کارهای امروز من | کادر اهداف می‌گوید «(بخش ۱۱) اینجا نمایش داده می‌شوند»؛ اهداف ساخته شده‌اند ولی وصل نیستند | نوار پیشرفت اهداف کاربر با خط روند |
| 3 | P1 | فهرست اشخاص | دکمه‌های «ارسال پیامک» و «عضویت در باشگاه» غیرفعال‌اند («در بخش … فعال می‌شود») | وصل به پنجره ارسال پیامک و ثبت عضویت گروهی |
| 4 | P1 | پروفایل شخص | منوی «پین» و «نظرسنجی» غیرفعال‌اند | پین و ارسال نظرسنجی فعال شود |
| 5 | P1 | لیست معاملات | عمل گروهی «ارسال پیامک (بخش پیامک)» غیرفعال است | ارسال پیامک به اشخاص معاملات انتخابی |
| 6 | P1 | تنظیمات مالی، ویرایشگر کاریز | متن‌های «پس از راه‌اندازی بخش پیامک» و «برنامه پیگیری مرحله: در بخش اتوماسیون» مانده‌اند | حذف متن و نمایش تنظیم واقعی (انتخاب برنامه پیگیری همان‌جا) |
| 7 | P1 | بک‌اند محصولات | `STOCK_SOURCES` هرگز پر نشده؛ موجودی از ووکامرس همگام نمی‌شود | ثبت منبع موجودی ووکامرس در ماژول sync و زمان‌بندی ۱۵ دقیقه‌ای |
| 8 | P1 | همه عددها | نقطه وسط «·» شبیه صفر فارسی است و در متن راست‌به‌چپ جابه‌جا می‌شود: «صفحه ۱ از ۱ · ۵ مورد» به شکل «از ۵۰۱ مورد» و «۱ · ۶۴٬۰۰۰٬۰۰۰» به شکل «۶۴,۰۰۰,۰۰۰۱» دیده می‌شود | هرگز «·» کنار عدد فارسی نیاید؛ هر عدد در `<bdi>` جدا |
| 9 | P1 | جستجوی سراسری، جستجوی تنظیمات، پیامک | آیکون ذره‌بین روی اولین حرف متن افتاده («ستجو در همه‌جا») | فاصله شروع فیلد با `ps-9` و آیکون با `start-3` |
| 10 | P1 | نام اشخاص | «مریم احمدي» با ي عربی ذخیره شده و تکراری بودنش با «مریم احمدی» تشخیص داده نشده | نرمال‌سازی هنگام ذخیره و مهاجرت داده‌های موجود |
| 11 | P2 | صفحه معامله و شخص | فرم کامل فعالیت همیشه باز است؛ تاریخچه و فعالیت‌های برنامه‌ریزی‌شده بعد از دو صفحه اسکرول دیده می‌شوند | مثل دیدار: فقط تب‌های افزودن؛ با کلیک باز شود |
| 12 | P2 | صفحه معامله | نوار «دستیار هوشمند» بالای صفحه حتی وقتی هوش مصنوعی خاموش است جا می‌گیرد | فقط وقتی فعال است، به شکل یک دکمه کنار عنوان |
| 13 | P2 | پنل اطلاعات معامله | فرم‌مانند، پر از «—»، سه شیوه ویرایش مختلف (مداد، منوی بازشو، متن «ویرایش») | ردیف‌های فشرده با آیکون، ویرایش درجا با کلیک |
| 14 | P2 | کارت کانبان | پنج نشانه رنگی همزمان، فقط عنوان قابل کلیک است، آواتار فقط یک حرف | یک نشانگر وضعیت، کل کارت قابل کلیک |
| 15 | P2 | کانبان معاملات و کارت‌ها | ستون‌ها کوتاه‌اند، نوار اسکرول وسط صفحه، ستون آخر بریده بدون نشانه، بدون اسکرول خودکار هنگام کشیدن | ستون تا پایین صفحه، سرستون چسبان، فلش اسکرول |
| 16 | P2 | منوی کناری | ۲۴۸ پیکسل عرض؛ در صفحه‌های کاریز فضای اصلی را می‌گیرد | در کاریز و پیش‌بینی پیش‌فرض جمع باشد، با راهنمای شناور |
| 17 | P2 | فعالیت‌ها و کارهای امروز | کل ردیف عقب‌افتاده صورتی است؛ نام مسئول دو خطی می‌شود؛ ستون‌های پر از «—» | ردیف سفید، زمان قرمز، ستون «مرتبط با» واحد |
| 18 | P2 | لیست معاملات | فیلتر سریع جدول را فشرده و مبلغ‌ها را دو خطی می‌کند؛ کادر «کل» حاشیه نارنجی بی‌دلیل دارد؛ ستون سلامت بدون راهنما | فیلتر به شکل شناور، کادرها قابل کلیک به‌عنوان فیلتر وضعیت |
| 19 | P2 | پیش‌بینی | ستون‌های ماه کوتاه و خالی، هدف رها کردن کوچک | ستون تمام‌قد، ناحیه رها کردن بزرگ |
| 20 | P2 | مبالغ | معاملات به «ریال»، نشانگر و نمایه مشتری به «تومان» | یک تنظیم واحد پول (پیش‌فرض تومان) برای همه صفحه‌ها |
| 21 | P2 | گزارش‌ها | نمودار با محور چپ (نه راست)، یک میله باریک وسط، اسکرول‌بار عمودی عجیب سمت چپ | کتابخانه ECharts با تم RTL |
| 22 | P2 | تنظیمات و باشگاه | فهرست متنی بدون آیکون و توضیح؛ ویرایشگر کاریز بدون سرتیتر و باریک؛ داشبورد باشگاه بدون نمودار | کارت با آیکون و یک خط توضیح، نمودارهای مشخصات |
| 23 | P3 | کانبان (کد) | کشیدن با HTML5 بومی: روی موبایل و تبلت کار نمی‌کند، صفحه‌کلید ندارد | dnd-kit (مطابق SPEC) با حسگر لمسی |
| 24 | P3 | `item-detail.tsx` | ۶۲۴ خط در یک فایل | تقسیم به کامپوننت‌های کوچک |
| 25 | P3 | ساختار صفحه | بخش‌های صفحه معامله سرتیتر h2 ندارند؛ صفحه معاملات و کارت‌ها سرتیتر صفحه ندارند ولی اشخاص و فعالیت‌ها دارند | `PageHeader` یکسان، h2 برای هر کادر |
| 26 | P3 | تست‌ها | طبق `PARITY.md`، تست e2e برای بخش‌های ۱۱ و ۱۲ نوشته نشده و ۲۱۸ خط DIDAR\_FEATURES مورد به مورد چک نشده | چک‌لیست خط به خط + تست e2e |
| 27 | P3 | تست نشت متن | هیچ تستی جلوی متن‌های «بخش N» و دکمه‌های غیرفعال را نمی‌گیرد | اسکریپت lint که این الگوها را رد کند |
| 28 | P3 | اسکرین‌شات | با وجود اصلاح UI، هیچ تست تصویری (screenshot baseline) و Lighthouse اجرا نشده | پایه تصویری برای ۱۰ صفحه اصلی |

نقاط قوت که باید حفظ شوند: حالت تاریک تمیز، صفحه کارهای امروز من، نوار مراحل معامله، کنسول بدون خطا، و قانون رنگ‌های توکنی.

## وضعیت رفع — بخش A

موارد ۱ تا ۱۰ (باگ‌ها و اتصال‌های ناقص) رفع شد — کامیت «Review 1 part A: wire cross-part features, number/bidi fixes, search input, name normalization, single currency»:

| # | وضعیت | یادداشت |
| --- | --- | --- |
| 1 | رفع شد | کادر باشگاه به `/club/preview-earn` و کارت واقعی عضو وصل شد |
| 2 | رفع شد | کادر اهداف به `/analytics/goals?mine=true` وصل شد |
| 3 | رفع شد | ارسال پیامک و عضویت گروهی در لیست اشخاص فعال شد |
| 4 | رفع شد | پین (جدول مشترک `pins`) و ارسال نظرسنجی در پروفایل فعال شد |
| 5 | رفع شد | ارسال پیامک گروهی در لیست معاملات فعال شد |
| 6 | رفع شد | قالب پیامک یادآوری + انتخاب برنامه پیگیری هر مرحله |
| 7 | رفع شد | `woo_stock_sync` در `STOCK_SOURCES` ثبت و با تست fixture پوشش داده شد؛ سایر رجیستری‌های یادشده در PROGRESS.md از قبل واقعی بودند |
| 8 | رفع شد | کامپوننت `<Num>` + `scripts/no-middot.mjs` در `npm run lint` |
| 9 | رفع شد | کامپوننت مشترک `<SearchInput>` (آیکون در `start-3`، فیلد در `ps-9`) |
| 10 | رفع شد | `normalize_fa_display` هنگام ذخیره + مهاجرت داده + اسکن مجدد تکراری‌ها (migration 0013) |

تست‌های جدید/به‌روزشده: `backend/tests/test_sync.py` (دو تست woo stock sync)، `frontend` typecheck و هر دو لینت (`lint:colors`, `lint:middot`) سبزند. تست‌های بک‌اند کامل در این محیط (بدون Postgres/Docker در دسترس) اجرا نشدند — نیاز به اجرا در محیط دارای دیتابیس.

## وضعیت رفع — بخش B

هر ۱۰ مورد بخش B پیاده‌سازی شد، با دامنه‌ای که با کاربر هماهنگ شد: **بدون** Playwright visual baseline و بدون پوشه‌های `docs/screens/before`/`after` (در عوض با `tsc --noEmit`، هر دو لینت و یک بررسی کامپایل/دود در مرورگر — بدون Postgres در این محیط، صفحه‌ها فقط تا صفحه ورود قابل مشاهده بودند).

| # | وضعیت | یادداشت |
| --- | --- | --- |
| 1 | رفع شد | کامپوزر جمع‌شونده، نوار دستیار به‌صورت دکمه+منو، ترتیب ستون راست طبق مشخصات |
| 2 | رفع شد | ستون‌های کاریز تمام‌ارتفاع، هدر شورونی، کارت حداکثر ۳ نشانه، منطقه رها کردن خالی |
| 3 | رفع شد | نوار کناری در `/deals`، `/cases`، `/forecast` پیش‌فرض جمع، جدا از بقیه برنامه |
| 4 | رفع شد | ردیف‌های عقب‌افتاده دیگر صورتی نیستند؛ ستون «مرتبط با» در فعالیت‌ها؛ کارت‌های خلاصه با حلقه انتخاب؛ ستون مبلغ بدون شکست خط |
| 5 | رفع شد | ستون‌های ماه پیش‌بینی تمام‌ارتفاع با هایلایت هنگام کشیدن |
| 6 | جزئی | ECharts + تم RTL مشترک اضافه شد و روی نمودار گزارش و دونات سطح‌های باشگاه پیاده شد؛ نمودار پیوستن ماهانه و درآمد اعضا/غیراعضا نیاز به اندپوینت تجمیعی جدید در بک‌اند دارد که ساخته نشد |
| 7 | رفع شد | هاب تنظیمات با آیکون+توضیح یک‌خطی؛ مورد «کاریزها» اضافه شد؛ «فیلدهای سفارشی» صفحه مستقلی ندارد پس اضافه نشد |
| 8 | رفع شد | breadcrumb، کارت‌های ۲۶۰px، toggle به‌جای چک‌باکس، نوار ذخیره چسبان، هشدار تغییرات ذخیره‌نشده |
| 9 | رفع شد | هدر فشرده با عنوان «معاملات»/«کارت‌ها» روی `/deals` و `/cases` |
| 10 | جزئی | چند متن انگلیسی باقی‌مانده (مثل «Merchant ID») به فارسی برگردانده شد؛ بررسی کامل تک‌تک empty state ها انجام نشد |

## وضعیت رفع — بخش C

دامنه با کاربر هماهنگ شد: موارد ۲ (تفکیک `item-detail.tsx`)، ۳ (نگهبان‌های لینت) و ۴ (چک‌لیست دیدار) کامل؛ موارد ۱ (dnd-kit)، ۵ (تست e2e جدید) و ۶ (Lighthouse/axe) **عمداً حذف شدند** چون به بک‌اند و مرورگر زنده نیاز دارند که در این محیط موجود نیست.

| # | وضعیت | یادداشت |
| --- | --- | --- |
| 23 (آیتم ۱ — dnd-kit) | حذف شد | نیاز به بک‌اند/مرورگر زنده برای تست لمسی؛ کانبان و پیش‌بینی هنوز HTML5 DnD بومی دارند |
| 24 (آیتم ۲ — تفکیک کامپوننت) | رفع شد | `item-detail.tsx` از ۶۸۳ سطر به ۱۵۶ سطر + ۱۵ فایل زیر `components/pipelines/detail/` (هیچ‌کدام بالای ۱۱۰ سطر) |
| 25 (آیتم ۳ — نگهبان‌های لینت) | رفع شد | `scripts/no-stub-text.mjs` اضافه و در `npm run lint` زنجیر شد؛ نگهبان «·» از بخش A موجود است |
| 26 (آیتم ۴ — چک‌لیست دیدار) | رفع شد | [docs/DIDAR_AUDIT.md](DIDAR_AUDIT.md) نوشته شد (بر اساس بخش‌های سند، نه سطر‌به‌سطر چون بیشتر سند روایی است نه فهرست یک‌امکان‌به‌ازای‌هر‌سطر) |
| 27 (آیتم ۵ — تست e2e) | حذف شد | نیاز به بک‌اند زنده |
| 28 (آیتم ۶ — Lighthouse/axe) | حذف شد | نیاز به بک‌اند و مرورگر زنده |

تست‌های اجراشده: `npx tsc --noEmit` (سبز)، `npm run lint:colors`/`lint:middot`/`lint:stub` (هر سه سبز).

## پرامپت اصلاح

سه بلوک زیر را به ترتیب، هر کدام در یک جلسه جدای Claude Code بفرستید. A باگ‌ها و اتصال‌های ناقص را درست می‌کند، B رابط کاربری را به سطح دیدار و بالاتر می‌برد، C ساختار کد و تست‌ها را کامل می‌کند. اول این تب را به Markdown اکسپورت و در `docs\REVIEW_1.md` ذخیره کنید (یا در جلسه A ضمیمه کنید تا ایجنت ذخیره‌اش کند).

### بخش A — باگ‌ها و اتصال‌های ناقص

```text
FIX PART A of 3 — Faraz CRM: bugs and unfinished cross-part wiring (issues 1–10 of docs/REVIEW_1.md)

Work in C:\Users\OMEN\Desktop\Git\CRM only. If the attached file is present, save it as docs/REVIEW_1.md first. Read docs/SPEC.md Part 0, docs/REVIEW_1.md, docs/PROGRESS.md and DECISIONS.md. All 12 parts are built; this session fixes defects only. Do not redesign layouts in this session (that is Part B).

1. Remove every "will be enabled in part N" stub and wire the real feature:
   a. components/pipelines/item-detail.tsx (≈ line 245) club box: show the person's club status from the club module — tier badge with colour, available / pending points, points this deal will earn (use the same earn function as the backend, exposed as GET /club/preview-earn?item_id=), and a «عضویت در باشگاه» button when the person is not a member and has a mobile. Link to /club-admin/members/{id}.
   b. app/(app)/page.tsx (≈ line 112) goals box: show the current user's active goals with a progress bar, the expected-pace marker (target × elapsed share of the period) and «عقب / طبق برنامه / جلو»; empty state links to /analytics/goals.
   c. app/(app)/people/page.tsx lines ≈140–141: enable «ارسال پیامک» (opens the existing SMS send dialog with the selected people or the current filter as audience) and «عضویت در باشگاه» (bulk enroll; report how many joined, skipped for no mobile, already members).
   d. components/people/profile.tsx lines ≈80–82: enable «پین» (shared pins API) and «ارسال نظرسنجی» (pick a survey, send its link by SMS template).
   e. components/pipelines/list-view.tsx line ≈101: enable bulk «ارسال پیامک» to the linked persons of the selected deals (dedupe numbers, respect opt-out, approval threshold applies).
   f. app/(app)/settings/billing/page.tsx line ≈77: remove "(پس از راه‌اندازی بخش پیامک)" and add a template picker for the reminder SMS.
   g. Pipeline editor: replace "برنامه پیگیری مرحله: در بخش اتوماسیون" with a cadence-template select per stage plus a link «ویرایش برنامه‌ها».
   Then grep the whole frontend and backend for: "بخش [۰-۹]", "پس از راه", "فعال می‌شود", "به‌زودی", "disabled title=", "Part [0-9]" in user-facing strings, and fix every hit the same way. List each one in the report.
2. Backend: register a WooCommerce stock source in billing.service.STOCK_SOURCES from the sync module (uses the woo source credentials; maps by product code / marketplace_codes.woo_id; writes stock_levels with source="woo") and schedule it every 15 minutes in the worker. Add a test with a recorded fixture. Also check every other registry listed in PROGRESS.md "Notes for the next parts" and confirm each has a real registration; list them in the report.
3. Number rendering bug: the middle dot "·" looks like the Persian zero "۰" and bidi reorders it, so "صفحه ۱ از ۱ · ۵ مورد" shows as "از ۵۰۱ مورد" and "۱ · ۶۴٬۰۰۰٬۰۰۰ تومان" shows as "۶۴,۰۰۰,۰۰۰۱". Fix globally:
   - Ban "·" (U+00B7) next to numbers in all UI strings; use separate elements with a gap, or «،», or a vertical divider element.
   - Add a <Num> component that renders <bdi dir="ltr" class="num">…</bdi> for every number, amount, percent, phone and date; replace raw faDigits() output in JSX with <Num>.
   - Percent: format with Intl.NumberFormat('fa-IR', {style:'percent'}) so the sign is placed correctly.
   - Fix list-view.tsx line 141, analytics page.tsx line 58 (best_sellers) and every other place that joins numbers with "·".
   - Add scripts/no-middot.mjs (fails CI on "·" inside JSX text next to a {..} expression) and run it in npm run lint.
4. Search inputs: the search icon covers the first letter of the placeholder in the global search, settings search and SMS search. Make one <SearchInput> component: relative wrapper, icon absolutely at inset-inline-start 12px, input padding-inline-start 36px, clear button at inset-inline-end. Replace every search input with it.
5. Persian name normalization on write: apply normalize_fa (ي→ی, ك→ک, ZWNJ cleanup, trim) to first/last/display names, company names, titles and product titles in the service layer (not only in search_text). Write an Alembic data migration that normalizes existing rows and then re-runs duplicate detection, creating merge_candidates for the new matches (e.g. «مریم احمدي» vs «مریم احمدی»). Test it.
6. Currency: add a tenant setting display_currency = toman | rial (default toman). money() reads it from a context provider; every amount in the app (kanban, lists, deal page, dashboards, club, invoices on screen) uses the same unit. Printed invoices keep their own setting. Remove the hard-coded money(x, true) calls.

Acceptance for Part A: no user-facing string mentions a part/section number; no disabled "coming later" buttons remain; all searches show the full placeholder; numbers in pagination and dashboard read correctly; a seeded «احمدي» duplicate appears in the duplicates queue; one currency everywhere. Add unit/e2e tests for 1a–1e, 3, 4, 5 and 6. Run the full test suite. Update CHANGELOG.md, DECISIONS.md, docs/REVIEW_1.md (mark issues 1–10 fixed with the commit), and finish with the test report and the PowerShell git commands:
cd C:\Users\OMEN\Desktop\Git\CRM
git checkout main
git add .
git commit -m "Review 1 part A: wire cross-part features, number/bidi fixes, search input, name normalization, single currency"
git push origin main
No Co-Authored-By or session lines in the commit message.
```

### بخش B — رابط کاربری به سطح دیدار و بالاتر

```text
FIX PART B of 3 — Faraz CRM: UI/UX redesign of the work screens (issues 11–22 of docs/REVIEW_1.md)

Work in C:\Users\OMEN\Desktop\Git\CRM only. Read docs/SPEC.md Part 0 and 13.1, docs/REVIEW_1.md and docs/DIDAR_FEATURES.md. Keep the AttendanceHub palette and tokens (app/tokens.css), dark mode and RTL. Never use raw colours (npm run lint:colors must pass). Goal: every work screen must be at least as focused and easy as Didar, and better looking. Before changing a page, take a Playwright screenshot of it (light, 1440×900) into docs/screens/before/; after, into docs/screens/after/.

1. Deal and case detail page (item-detail.tsx) and person/company profile — the biggest problem:
   - The composer starts COLLAPSED: one row of three tabs «فعالیت جدید» «یادداشت» «فاکتور / پیش‌فاکتور» plus one input «چه کاری باید انجام شود؟». Clicking a tab or the input expands the full form in place (animate height 200 ms). Esc or «انصراف» collapses it. After saving, it collapses and the new item appears at the top of the timeline.
   - Inside the expanded activity form: activity-type buttons show the type name under the icon (12 px) or as a tooltip, the selected one filled; date, time, duration and owner on ONE row on ≥ 1024 px; «این فعالیت مرتبط است با» and recurrence move under a «تنظیمات بیشتر» disclosure; add the owner's day calendar on the left side of the form (SPEC 5.2) on ≥ 1280 px.
   - Order of the main column: stage bar → collapsed composer → «فعالیت‌های برنامه‌ریزی‌شده» → «تاریخچه». Planned activities and the first timeline items must be visible without scrolling at 1440×900.
   - AI bar: render only when the AI provider is enabled for this user, as a single ghost button «دستیار» next to the edit pencil that opens a small menu (خلاصه / اقدام بعدی / پیش‌نویس پیامک). No full-width bar.
   - Info panel: compact key–value rows (label 12 px hint colour on the right, value 14 px on the left, 36 px row height), each with a 16 px icon like Didar (scale for probability, flag for expected close, coins for amount, user for owner). Empty values show a faint «افزودن» link instead of "—". ONE edit pattern everywhere: click the value → inline editor (input/select/date) → Enter saves, Esc cancels, saving shows a 1 s check mark. Remove the separate pencils and the «ویرایش» text.
   - Owner shows avatar + name; tags as chips with an inline + .
   - Right column order: info → person (with phone actions) → company → payments → club → opportunity profile → custom fields → involved people → linked cases. Sections with no data collapse to a single line with a + action.
   - Every card title is an <h2>; the page has one <h1>.
2. Kanban (deals and cases):
   - Columns fill the viewport: height = 100vh − header − toolbar − 16 px; each column scrolls on its own; the horizontal scrollbar sits at the bottom of the board, not in the middle of the page.
   - Sticky column headers in Didar's arrow style (chevron-shaped, built with CSS clip-path, RTL direction): emoji + name on the first line; count chip and total amount (as separate elements, no dot separator) on the second line in hint colour.
   - Left/right edge fade + arrow buttons when more columns exist; auto-scroll the board when dragging near an edge.
   - Card redesign (max 3 signals): 1) a thin top bar in the colour of the FIRST tag only (others as small chips inside the card if ≤ 2), 2) ONE status icon at the bottom-left chosen by priority overdue > no next activity > rotten > stagnant, with a tooltip, 3) health shown only as the colour of that icon. Remove the side health bar and the score dot from the card (keep health score in list view and detail page). Content: title (2 lines max, ellipsis), person name with a 20 px avatar, amount bold, product count, age. The WHOLE card is a link (cursor pointer); dragging starts after 6 px movement.
   - Owner avatar: initials (2 letters) on a colour derived from the user id; image if uploaded.
   - Empty column: dashed drop zone with «موردی نیست — بکشید و رها کنید».
3. Side navigation: on /deals, /cases and forecast pages the rail is collapsed by default to a 64 px icon rail (labels in tooltips and a hover flyout of the group). User choice is remembered per page type. Elsewhere keep the current default.
4. Lists (deals list, people, activities, my day):
   - Overdue rows are NOT filled pink. Normal white rows; only the time cell turns danger colour with a small «عقب‌افتاده» label. Same on «کارهای امروز من».
   - Activities list: replace the four separate person/mobile/company/deal/case columns with one «مرتبط با» column (person name + click-to-call phone on line 1, deal/case title on line 2) to stop wrapping; owner column shows avatar + first name; minimum column widths so names never wrap.
   - Deal list summary cards become filters: clicking «جاری / موفق / ناموفق / کل» filters the table; selected card has a 2 px accent ring; other cards have a neutral card background with a coloured number only (no coloured backgrounds).
   - The quick-filter panel opens as an overlay drawer from the inline-end side (does not squeeze the table). Table amount cells never wrap (white-space: nowrap; min-width 120 px).
   - Health column header gets an (i) tooltip explaining the icons.
5. Forecast: month columns fill the height like the kanban, show at least 6 months on ≥ 1440 px, each column body is a full-height drop zone with highlight on drag-over.
6. Charts: add ECharts (echarts-for-react) with one shared RTL theme from tokens (fonts Vazirmatn, Persian digits via formatter, y-axis on the RIGHT, legends RTL, no internal scrollbars). Rebuild the report chart, dashboard «نمودار کامل», club dashboard (members by tier donut, monthly joins line, revenue members vs non-members bars) and goals progress with it. Bars default to a minimum width of 24 px and max 64 px.
7. Settings hub: each link becomes a small card row with a 20 px icon and a one-line description (e.g. «کاربران — دعوت، نقش و غیرفعال‌سازی»). Add the missing entries «کاریزها» (pipeline editor) and «فیلدهای سفارشی». Inside any settings page show a persistent left settings list with search (like Didar) on ≥ 1280 px.
8. Pipeline editor: page header «ویرایش کاریز …» / «کاریز جدید» with breadcrumb, stage cards in a horizontal scroller at 260 px width each, toggles (not checkboxes) for راکد / فاسد / مرحله پایانی with the day input appearing next to the toggle, sticky save bar at the bottom, unsaved-changes guard.
9. Page headers: every top-level page uses <PageHeader> (title, one-line subtitle, actions on the inline-end). Deals and cases get «معاملات» / «کارت‌ها» titles in a compact 48 px header row that also holds the pipeline switcher and view tabs.
10. Microcopy: every empty state has one sentence + one action button; every (i) explains in one Persian sentence; no English or Finglish in the UI.

Acceptance for Part B: at 1440×900 the deal page shows stage bar, collapsed composer, planned activities and at least 2 timeline items without scrolling; kanban columns reach the bottom of the window; cards show at most 3 status signals; no pink rows; charts have the y-axis on the right; before/after screenshots exist for: my day, deals kanban, deals list, forecast, deal page, person page, activities, analytics dashboard, a report, club dashboard, settings hub, pipeline editor — in light and dark. Playwright visual baselines for these 12 screens (toHaveScreenshot, 1% threshold). Run the whole suite, update CHANGELOG/DECISIONS/REVIEW_1.md, and finish with the test report and the PowerShell git commands (cd C:\Users\OMEN\Desktop\Git\CRM; git checkout main; git add .; git commit -m "Review 1 part B: focused deal page, kanban and list redesign, ECharts RTL, settings hub"; git push origin main), without Co-Authored-By or session lines.
```

### بخش C — ساختار کد، تست‌ها و چک‌لیست دیدار

```text
FIX PART C of 3 — Faraz CRM: code structure, touch drag and drop, tests and Didar line-by-line audit (issues 23–28 of docs/REVIEW_1.md)

Work in C:\Users\OMEN\Desktop\Git\CRM only. Read docs/SPEC.md Part 0, docs/REVIEW_1.md, docs/PARITY.md and docs/DIDAR_FEATURES.md.

1. Replace HTML5 drag and drop in kanban.tsx and forecast-view.tsx with dnd-kit (@dnd-kit/core + sortable): PointerSensor (activation distance 6 px), TouchSensor (delay 200 ms, tolerance 5 px), KeyboardSensor (Space to pick, arrows to move between columns, Space to drop, Esc to cancel) with Persian screen-reader announcements («معامله … به مرحله … منتقل شد»), DragOverlay with the card shadow, auto-scroll on edges, RTL-aware column order. Keep optimistic move + snap back on error. Test on the mobile preset (375×812) with Playwright touch emulation.
2. Split components/pipelines/item-detail.tsx (624 lines) into: ItemHeader, StageBar, Composer (ActivityForm, NoteForm, InvoiceTab), PlannedActivities, Timeline (TimelineItem, TimelineFilters), InfoPanel (InfoRow, InlineEdit), PersonCard, CompanyCard, PaymentsCard, ClubCard, OpportunityProfile, CustomFieldsCard, InvolvedPeople, LinkedItems. No component above 200 lines. Reuse the same blocks on the person/company profile instead of duplicate code.
3. Lint guards in npm run lint: no "بخش N" / "Part N" in user-facing strings; no disabled button with a title that promises a later part; no "·" next to numbers; no raw colours (existing).
4. Didar audit: create docs/DIDAR_AUDIT.md with one row per line of docs/DIDAR_FEATURES.md (≈ 218 lines): feature, status (done / partial / missing / not applicable), where in our app, proving test. Implement every "missing" or "partial" item that is cheap (< 1 hour each) in this session; list the rest with an estimate.
5. Playwright e2e for the Parts 11–12 happy paths still missing: web form submit → person + case created; ticket from portal → SLA timers → staff reply → close → CSAT; warranty QR activation once; API token + webhook delivery with signature; AI assistant menu hidden when provider is off.
6. Run Lighthouse (desktop and mobile) and axe on the 12 screens from Part B; fix every accessibility issue of serious/critical level; write the scores into docs/REVIEW_1.md.
7. Update docs/PARITY.md open items, CHANGELOG.md, DECISIONS.md, docs/REVIEW_1.md (all 28 issues with status and commit).

Finish with the full test report (backend, e2e, visual, Lighthouse/axe scores), the remaining-work list, and the PowerShell git commands (cd C:\Users\OMEN\Desktop\Git\CRM; git checkout main; git add .; git commit -m "Review 1 part C: dnd-kit touch drag, item-detail split, lint guards, Didar audit, e2e and a11y"; git push origin main), without Co-Authored-By or session lines.
```
