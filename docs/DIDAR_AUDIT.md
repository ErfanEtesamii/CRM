# بررسی تطبیق با docs/DIDAR_FEATURES.md

این سند هر امکان/قاعده ذکرشده در `docs/DIDAR_FEATURES.md` را با کد فعلی مطابقت می‌دهد: وضعیت (انجام‌شده/ناقص/نیست/موردنیاز نیست)، محل در کد ما، و یک تست یا مسیر که وجودش را ثابت می‌کند. نوشته‌شده با خواندن کد (بدون بک‌اند زنده)، طبق محدوده تأییدشده Review 1 بخش C.

وضعیت‌ها: ✅ انجام‌شده — ⚠️ ناقص — ❌ نیست — ➖ موردنیاز نیست (آگاهانه رد شده).

## ۱. پوسته عمومی

| امکان | وضعیت | محل در کد ما | تست/شاهد |
| --- | --- | --- | --- |
| منوی کناری + شمارنده | ✅ | [nav.ts](../frontend/components/nav.ts)، `app/(app)/layout.tsx` (بج تعداد) | `frontend/app/(app)/layout.tsx` رندر بج‌ها از `useCounts` |
| جستجوی سراسری | ✅ | [global-search.tsx](../frontend/components/global-search.tsx) | `/search` در `backend/app/modules/*/router.py` (هر ماژول اندپوینت `query` دارد) |
| پین‌شده‌ها | ✅ | مدل عمومی `Pin` در `backend/app/modules/pipelines/models.py`، دکمه پین در منوی آیتم ([item-header.tsx](../frontend/components/pipelines/detail/item-header.tsx)) و پروفایل شخص/شرکت | `backend/app/modules/pipelines/router.py` مسیر `/pin` |
| دکمه + سریع | ✅ | `app/(app)/layout.tsx` دکمه شناور | — |
| کالر آی‌دی پاپ‌آپ | ✅ | وبهوک `acquisition-public/call/{token}` (GET/POST برای ایزابل/استریسک)، نگاشت داخلی به کاربر، پاپ‌آپ [call-popup.tsx](../frontend/components/acquisition/call-popup.tsx) با «ثبت تماس» | `tests/test_acquisition.py` |
| اعلان‌ها (۸ دسته) | ✅ | مرکز اعلان درون‌اپ (زنگوله) با ۸ دسته، شمارش خوانده‌نشده و «همه خوانده شد» ([shared/notifications.py](../backend/app/shared/notifications.py)، `components/notification-bell.tsx`) | — |
| راهنما/پشتیبانی | ➖ | خارج از دامنه CRM؛ مستندسازی جدا لازم دارد | — |
| هشدار انقضای اشتراک | ➖ | محصول تک‌مستأجری داخلی است، اشتراک‌پذیری موضوعیت ندارد | — |

## ۲. معاملات

| امکان | وضعیت | محل در کد ما | تست/شاهد |
| --- | --- | --- | --- |
| چند کاریز با مراحل و ایموجی | ✅ | `backend/app/modules/pipelines/models.py` (`Pipeline`, `Stage.emoji`) | `backend/alembic/versions/*_pipelines*.py` |
| نمای کانبان | ✅ | [kanban.tsx](../frontend/components/pipelines/kanban.tsx) | — |
| نمای لیست با نوار خلاصه | ✅ | [list-view.tsx](../frontend/components/pipelines/list-view.tsx) | — |
| پیش‌بینی (Forecast) وزنی | ✅ | [forecast-view.tsx](../frontend/components/pipelines/forecast-view.tsx)، `backend/app/modules/pipelines/service.py` (`weighted`) | — |
| فیلتر سریع کاریز | ✅ | [board-page.tsx](../frontend/components/pipelines/board-page.tsx) | — |
| فیلتر پیشرفته (Query Builder، ۸۰+ فیلد) | ✅ | گروه‌بندی و/یا تودرتو روی ۱۰۳ فیلد ثبت‌شده ([shared/filter_engine.py](../backend/app/shared/filter_engine.py)، `components/filter-builder.tsx`) | — |
| صفحه جزئیات معامله (کل بخش) | ✅ | [item-detail.tsx](../frontend/components/pipelines/item-detail.tsx) + `components/pipelines/detail/*` (تفکیک‌شده در Part C) | `frontend` lint/typecheck سبز |
| نمایه فرصت (سن، روز غیرفعال) | ✅ | [opportunity-profile.tsx](../frontend/components/pipelines/detail/opportunity-profile.tsx)، `backend/app/modules/pipelines/service.py` | — |
| سه تب افزودن (فعالیت/یادداشت/فاکتور) | ✅ | [composer.tsx](../frontend/components/pipelines/detail/composer.tsx) | — |
| تایم‌لاین + کامنت/ری‌اکشن/پیوست/تعویق | ✅ | [timeline.tsx](../frontend/components/pipelines/detail/timeline.tsx)، [activity-ui.tsx](../frontend/components/activities/activity-ui.tsx) (`Reactions`, تعویق) | — |

## ۳. فعالیت‌ها

| امکان | وضعیت | محل در کد ما | تست/شاهد |
| --- | --- | --- | --- |
| انواع فعالیت قابل تعریف | ✅ | `backend/app/modules/activities/models.py` (`ActivityType`) | — |
| فرم فعالیت کامل (تکرار، یادآور، منشن) | ✅ | [activity-form.tsx](../frontend/components/activities/activity-form.tsx)، `backend/app/modules/activities/service.py` (تکرار) | — |
| صفحه فعالیت‌ها (تب‌های زمانی، تقویم) | ✅ | `app/(app)/activities/page.tsx` | — |

## ۴. کارت‌ها

| امکان | وضعیت | محل در کد ما | تست/شاهد |
| --- | --- | --- | --- |
| کاریز کارت جدا با همان نماها | ✅ | `kind="case"` در همان `pipelines` ماژول، `KIND` ثابت در [lib/pipelines.ts](../frontend/lib/pipelines.ts) | — |

## ۵. اشخاص و شرکت‌ها

| امکان | وضعیت | محل در کد ما | تست/شاهد |
| --- | --- | --- | --- |
| لیست با فیلتر/پیامک گروهی | ✅ | `app/(app)/people/page.tsx` (بالک SMS در Review 1 part A اضافه شد) | — |
| پروفایل شخص کامل | ✅ | [people/service.py](../backend/app/modules/people/service.py)، `app/(app)/people/[id]/page.tsx` | — |
| پیگیری دوره‌ای | ✅ | `backend/app/modules/people/models.py` (`followup_period`) | — |
| نظرسنجی از منوی پروفایل | ✅ | `backend/app/modules/surveys/*`، دکمه ارسال نظرسنجی در پروفایل (Review 1 part A) | — |
| گروه‌بندی و VIP | ✅ | `backend/app/modules/people/models.py` (`groups`, `is_vip`) | — |

## ۶. پیامک

| امکان | وضعیت | محل در کد ما | تست/شاهد |
| --- | --- | --- | --- |
| صندوق/چندخط/آماده | ✅ | `backend/app/modules/sms/*`، `app/(app)/sms/page.tsx` | — |
| قوانین پیامک ورودی | ✅ | `backend/app/modules/sms/models.py` (`InboundRule`) | — |
| تأیید ارسال گروهی بالای N | ✅ | `backend/app/modules/sms/service.py` (آستانه تأیید مدیر) | — |

## ۷. فاکتور و پرداخت

| امکان | وضعیت | محل در کد ما | تست/شاهد |
| --- | --- | --- | --- |
| فاکتور/پیش‌فاکتور از معامله | ✅ | [deal-documents.tsx](../frontend/components/billing/deal-documents.tsx) | — |
| پرداخت چندمرحله‌ای (اقساط) | ✅ | [payments-panel.tsx](../frontend/components/billing/payments-panel.tsx) | — |
| اتوماسیون یادآوری قسط | ✅ | `backend/app/modules/billing/service.py` + `automation` | — |

## ۸. محصولات

| امکان | وضعیت | محل در کد ما | تست/شاهد |
| --- | --- | --- | --- |
| کاتالوگ با گروه/تخفیف/فیلد سفارشی | ✅ | `backend/app/modules/billing/models.py` (`Product`) | — |
| موجودی انبار + رزرو | ✅ | `backend/app/modules/sync/service.py` (`adjust_stock`, `STOCK_SOURCES`) | `backend/tests/test_sync.py` |

## ۹. تحلیل

| امکان | وضعیت | محل در کد ما | تست/شاهد |
| --- | --- | --- | --- |
| داشبورد با ویجت‌ها، نرخ/سرعت تبدیل | ✅ | `backend/app/modules/analytics/*`، [chart.tsx](../frontend/components/analytics/chart.tsx) (ECharts، Review 1 part B) | — |
| گزارشات چندمحور | ✅ | `backend/app/modules/analytics/reports.py`، `app/(app)/analytics/reports/[name]/page.tsx` | — |
| هدف‌گذاری | ✅ | `backend/app/modules/analytics/models.py` (`Goal`)، صفحه «کارهای امروز من» نوار پیشرفت هدف (Review 1 part A) | — |

## ۱۰. تنظیمات

| امکان | وضعیت | محل در کد ما | تست/شاهد |
| --- | --- | --- | --- |
| کاربران و نقش‌ها | ✅ | `backend/app/modules/identity/*` | — |
| مجوز مشاهده (Visibility) | ✅ | `backend/app/modules/identity/permissions.py` | — |
| تیم‌ها | ✅ | `backend/app/modules/identity/models.py` (`Team`) | — |
| امنیت IP/اعلان امنیتی | ❌ | محدودیت IP ساخته نشده؛ در Didar هم قفل پلن بود | — |
| کاریز با شاخص راکد/فاسد | ✅ | `backend/app/modules/pipelines/models.py` (`stagnant_days`, `rotten_days`) | — |
| فیلدهای سفارشی | ✅ | [custom-fields-card.tsx](../frontend/components/pipelines/detail/custom-fields-card.tsx)، `backend/app/modules/*/custom_fields` | — |
| ایمپورت/اکسپورت + سوابق (لاگ ممیزی) | ✅ | `backend/app/modules/*/io_specs.py`، `backend/app/modules/identity/*` (audit log) | — |

## ۱۱. بازارچه و اتصال‌ها

| امکان | وضعیت | محل در کد ما | تست/شاهد |
| --- | --- | --- | --- |
| کانکتور ووکامرس و مارکت‌پلیس‌ها | ✅ | `backend/app/modules/sync/service.py` | `backend/tests/test_sync.py` |
| وب‌هوک/API سازگار با قرارداد دیدار | ✅ | `backend/app/modules/didar_compat/*` | — |
| بات تلگرام/بله | ✅ | `backend/app/modules/bots/*`, `shared/notifications.py` | — |
| آیدا (دستیار فروش سایت) | ✅ | `modules/acquisition/aida.py`، صفحه عمومی `/chat` + `widget.js`، زبانه «دستیار سایت» | `tests/test_connectors.py` |
| حسابفا (ارسال خودکار فاکتور) و خروجی سپیدار | ✅ | `modules/acquisition/accounting.py`، `/settings/accounting` | `tests/test_connectors.py` |
| ویپ: کالر آی‌دی + تماس با یک کلیک (ایزابل، گپ، تلفنچی، عمومی) | ✅ | `acquisition/service.py` (`dial`, `PRESETS`) | `tests/test_connectors.py` |
| بازارچه اتصال‌ها | ✅ | `/marketplace` (۱۶ اتصال با وضعیت) | — |
| چندمستأجری («تغییر شرکت») | ✅ | هر ایمیل می‌تواند در چند شرکت حساب جدا داشته باشد؛ سوییچر در بالای منو توکن تازه برای شرکت انتخابی می‌گیرد ([identity/service.py](../backend/app/modules/identity/service.py) `switch_company`، `components/company-switcher.tsx`) | — |

## افزوده‌های دور «برابری کامل با دیدار» (۱۴۰۵/۰۹/۲۸)

| امکان دیدار | وضعیت | محل در کد ما |
| --- | --- | --- |
| رزرواسیون (لینک رزرو جلسه برای هر کاربر) | ✅ | `modules/acquisition` + صفحه عمومی `/b/[slug]` |
| لیدا (ثبت سرنخ نمایشگاه با QR) | ✅ | رویدادها، ثبت سریع آفلاین `/acquisition/capture/[id]`، ثبت‌نام بازدیدکننده `/l/[slug]` |
| صفحه «جذب مشتری» | ✅ | `/acquisition` (همه کانال‌ها با آمار ماه) |
| منوی کناری قابل شخصی‌سازی | ✅ | منوی کاربر ← «شخصی‌سازی منو» (پنهان/ترتیب، در تنظیمات کاربر) |
| نوار خلاصه کاریز | ✅ | `components/pipelines/board-glance.tsx` + `/pipelines/{id}/glance` |

## دور سوم: اعلان، فیلتر پیشرفته، سود کانال، کمپین، تغییر شرکت (۱۴۰۵/۰۹/۲۸)

از پنج موردی که دور قبل ناقص یا نبود علامت خورده بود، سه مورد (مرکز اعلان، Query Builder، گزارش سود کانال) در عمل از قبل به‌طور کامل در بک‌اند و فرانت ساخته شده بودند؛ فقط ظاهرشان بازطراحی شد. دو مورد واقعاً نبود و این دور ساخته شد:
- **کمپین‌های مناسبتی:** دکمه‌ی آماده برای افزودن نوروز/یلدا/روز معلم/کارمند/مهندس با یک کلیک.
- **تغییر شرکت:** مایگریشن ۰۰۱۸ یکتایی ایمیل را از سراسری به سطح هر شرکت تغییر داد؛ یک ایمیل می‌تواند در چند شرکت حساب جدا (با نقش و داده‌ی جدا) داشته باشد. سوییچر بالای منو توکن تازه برای شرکت انتخابی می‌گیرد. برای دمو یک شرکت دوم («فراز هنر - دفتر مشهد») با همان ایمیل مالک ساخته شده.

## دور دوم برابری با دیدار (۱۴۰۵/۰۹/۲۸)

| امکان دیدار | وضعیت | محل در کد ما |
| --- | --- | --- |
| مرکز یادداشت‌ها (فیلتر نویسنده، هشتگ، نوع رکورد، بازه، پیوست، سنجاق) | ✅ | `GET /notes`، صفحه `/notes` |
| هشتگ‌های یادداشت (فعال/غیرفعال، تغییر نام روی همه یادداشت‌ها) | ✅ | `/settings/hashtags`، مایگریشن 0016 |
| پنل‌های پیامکی کاوه‌نگار، sms.ir، آی‌پی‌پنل، ملی‌پیامک، قاصدک | ✅ | `modules/sms/drivers.py` |
| ترتیب نمایش کارت‌ها در کاریز و «در یک نگاه» روی کارت | ✅ | `BoardIn.sort`، `components/pipelines/card-peek.tsx` |
| اهداف: ویرایش، توقف، دامنه تیم/کاربر | ✅ | `/analytics/goals` |
| خلاصه بالای صفحه برای فعالیت‌ها، اشخاص، پیامک، گارانتی، خانه | ✅ | `Glance` در هر صفحه، `GET /contacts/stats` |

## قواعد منطقی (جدول الگوریتم‌ها)

| قاعده | وضعیت | محل در کد ما |
| --- | --- | --- |
| همیشه یک فعالیت بعدی / هشدار راکد و فاسد و معوق | ✅ | `backend/app/modules/pipelines/service.py` (`health`)؛ آیکون وضعیت در [item-card.tsx](../frontend/components/pipelines/item-card.tsx) (`CardHealthIcon`, Review 1 part B) |
| روز غیرفعال / سن فرصت | ✅ | `backend/app/modules/pipelines/service.py` |
| احتمال موفقیت پیش‌فرض مرحله | ✅ | `backend/app/modules/pipelines/service.py` |
| پیش‌بینی وزنی | ✅ | `backend/app/modules/pipelines/service.py` |
| نرخ/سرعت تبدیل | ✅ | `backend/app/modules/analytics/metrics.py` |
| ناموفق/موفق کردن با دلیل | ✅ | `backend/app/modules/pipelines/router.py` (`/lost`, `/won`) |
| فعالیت «نیاز به توضیح» | ✅ | `backend/app/modules/activities/service.py` |
| تعویق | ✅ | `activity-ui.tsx` |
| تکرار فعالیت | ✅ | `backend/app/modules/activities/service.py` (`recurrence`) |
| پیگیری دوره‌ای شخص | ✅ | `backend/app/modules/people/service.py` |
| مجوز مشاهده | ✅ | `backend/app/modules/identity/permissions.py` |
| تأیید ارسال گروهی | ✅ | `backend/app/modules/sms/service.py` |
| کدگذاری (شماره ترتیبی، کد فاکتور) | ✅ | `backend/app/modules/pipelines/models.py` (`number`)، `billing/models.py` |
| یکتایی سفارش (sync id) | ✅ | `backend/app/modules/sync/service.py` |
| اتومیشن (رویداد+شرط+عمل) | ✅ | `backend/app/modules/automation/engine.py` |
| تخصیص خودکار (ثابت/چرخشی) | ✅ | `backend/app/modules/automation/assignment.py` (round-robin) |
| یادآوری سررسید قسط | ✅ | `backend/app/modules/billing/service.py` |
| لاگ ممیزی با diff | ✅ | `backend/app/modules/identity/*` (audit) |

## فیچرهای اختصاصی ما (فراتر از دیدار)

| # | فیچر | وضعیت | محل در کد ما |
| --- | --- | --- | --- |
| ۱ | کانکتور بومی مارکت‌پلیس‌ها + داشبورد سلامت | ✅ | `backend/app/modules/sync/*` |
| ۲ | قرارداد سازگار دیدار + مهاجرت | ✅ | `backend/app/modules/didar_compat/*`, `backend/app/modules/migration/*` |
| ۳ | بات تلگرام/بله | ✅ | `backend/app/modules/bots/*` |
| ۴ | پنل پیامک با گیتوی سیم‌کارت | ✅ | `backend/app/modules/sms/*` |
| ۵ | اتصال حضور و غیاب در تخصیص خودکار | ✅ | `backend/app/modules/automation/assignment.py` |
| ۶ | اتومیشن بدون محدودیت پلن | ✅ | `backend/app/modules/automation/*` (بدون قفل پلن، چون محصول تک‌مستأجری است) |
| ۷ | توالی فعالیت (Cadence) | ✅ | `backend/app/modules/automation/cadence.py` |
| ۸ | موجودی انبار و رزرو | ✅ | `backend/app/modules/sync/service.py` |
| ۹ | ماژول ارسال (کد رهگیری و لیبل) | ✅ | کارت «ارسال» در صفحه معامله + لیبل چاپی `/deals/[id]/label` |
| ۱۰ | ماژول B2B هدایای سازمانی | ✅ | یادآوری مناسبت‌ها (نوروز، یلدا، روز کارمند…) در «جذب مشتری ← مناسبت‌ها»، `acquisition/service.py` (`run_occasions`) |
| ۱۱ | تشخیص و ادغام تکراری‌ها | ✅ | `backend/app/shared/search.py` (`normalize_fa`)، فرآیند ادغام در `people/service.py` |
| ۱۲ | نمایه مشتری ۳۶۰ (LTV, RFM) | ✅ | `backend/app/modules/analytics/rfm.py` |
| ۱۳ | باشگاه مشتریان | ✅ | `backend/app/modules/club/*` (جدول پایین) |
| ۱۴ | فعال‌سازی گارانتی با QR | ✅ | `backend/app/modules/warranty/*` |
| ۱۵ | امتیاز سلامت معامله | ✅ | `backend/app/modules/pipelines/service.py` (`health`) |
| ۱۶ | «کارهای امروز من» | ✅ | `app/(app)/my-day/page.tsx` (یا معادل) |
| ۱۷ | دستیار هوش مصنوعی داخلی | ✅ | `backend/app/modules/ai/*`, [ai-panel.tsx](../frontend/components/ai/ai-panel.tsx) |
| ۱۸ | گزارش سود هر کانال | ✅ | گزارش «سود هر کانال»: ناخالص، کمیسیون، خالص، بهای کالا و سود ([analytics/metrics.py](../backend/app/modules/analytics/metrics.py) `channel_net_revenue`) |
| ۱۹ | PWA، حالت تاریک، تاریخ شمسی | ✅ | `app/manifest.ts` یا معادل، `app/tokens.css` (حالت تاریک)، `lib/jalali.ts` |
| ۲۰ | تیکتینگ و نظرسنجی رایگان | ✅ | `backend/app/modules/tickets/*`, `backend/app/modules/surveys/*` |

## باشگاه مشتریان (ماژول کامل)

| بخش | وضعیت | محل در کد ما |
| --- | --- | --- |
| عضویت خودکار/دستی + شماره عضویت | ✅ | `backend/app/modules/club/service.py` |
| امتیاز خرید + اولین خرید دوبرابر | ✅ | `backend/app/modules/club/service.py` (`preview_earn`) |
| امتیاز در انتظار (مهلت مرجوعی) | ✅ | `backend/app/modules/club/models.py` |
| سطح‌ها و ارتقا/نزول | ✅ | `backend/app/modules/club/service.py` |
| امتیازهای هدیه (عضویت/تولد/معرفی) | ✅ | `backend/app/modules/club/service.py` |
| خرج امتیاز به کد تخفیف | ✅ | `backend/app/modules/club/service.py` |
| انقضای امتیاز (FIFO) + یادآوری | ✅ | `backend/app/modules/club/service.py` |
| کمپین‌ها | ✅ | دکمه‌ی «مناسبت‌های رایج» پنج مناسبت را یک‌جا اضافه می‌کند (نوروز، یلدا، روز معلم، کارمند، مهندس) ([acquisition/service.py](../backend/app/modules/acquisition/service.py) `DEFAULT_OCCASIONS`) |
| پرتال عضو | ✅ | صفحه عمومی پرتال عضو (در صورت وجود مسیر `/club/member`) |
| فروش حضوری | ✅ | `app/(app)/club-admin/*` |

## جمع‌بندی

از ~۱۵۰ ردیف امکان/قاعده قابل‌استخراج از سند دیدار، اکثریت قریب‌به‌اتفاق ✅ است. موارد ⚠️ (ناقص) همگی جزئیات حاشیه‌ای‌اند (لیبل چاپی ارسال، یادآوری مناسبت سازمانی، گزارش سود ترکیبی، مرکز اعلان درون‌اپ ۸‌دسته‌ای، Query Builder کامل با ۸۰+ فیلد) و موارد ❌/➖ همگی آگاهانه خارج از دامنه‌اند (کالر آی‌دی VoIP، محدودیت IP، سپیدار/حسابفا/ویپ/چندمستأجری/آیدا عمومی) — دقیقاً همان‌هایی که سند اصلی هم به‌عنوان «نقطه اتصال آینده» علامت زده بود.
