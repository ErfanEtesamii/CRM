# PROMPT — Faraz CRM UI polish (2 rounds) using the AttendanceHub design language

You are working in `C:\Users\OMEN\Desktop\Git\CRM` (Next.js 15, Tailwind 3, TanStack Query, Persian RTL, Vazirmatn). Do NOT change backend, API contracts, routes, `data-testid`s or business logic. Everything below is visual/UX. Work in two rounds; finish and verify Round 1 before Round 2. After each round: `npx tsc --noEmit`, `npm run build`, run the Playwright e2e in `frontend/e2e`, then update `CHANGELOG.md` (0.13.0 / 0.14.0), `docs/PROGRESS.md`, and add a short "what changed" scenario to `docs/demo.md`. Record every non-obvious choice in `DECISIONS.md`.

Persistent rules (unchanged from the project): ask before anything destructive; never put secrets in logs or commits; no `Co-Authored-By`/session trailers in commits; never invent business rules silently.

## 0. Design language (source: AttendanceHub `hub/frontend/app/tokens.css`, `ui.css`)
Same family look as the attendance system: deep indigo surfaces, one warm amber accent, teal as the second accent, soft lifted shadows, 44px controls, generous radii. Dark is the default theme, light is a full equal citizen. The amber accent is used for **primary actions and the active state only** — one memorable colour, everything else quiet.

### 0.1 Tokens (put in `app/tokens.css`, import in `layout.tsx` before `globals.css`)
Copy these values from AttendanceHub (do not re-invent):

| Token | Dark (`:root, [data-theme=dark]`) | Light (`[data-theme=light]`) |
|---|---|---|
| `--bg` / `--bg-2` | `#17143a` / `#1d1a47` | `#f4f3fb` / `#ebe9f7` |
| `--card` / `--card-2` / `--field` | `#231f55` / `#2d2968` / `#2d2968` | `#ffffff` / `#e8e5f5` / `#e8e5f5` |
| `--text` / `--hint` | `#f1f0fb` / `#a9a6cf` | `#2b2560` / `#5f5b7f` |
| `--border` | `rgba(255,255,255,.07)` | `rgba(43,37,96,.10)` |
| `--brand` / `--brand-soft` / `--on-brand` | `#b7b2f5` / `rgba(183,178,245,.14)` / `#17143a` | `#322c79` / `rgba(50,44,121,.08)` / `#fff` |
| `--accent` / `--accent-dark` / `--accent-hi` / `--on-accent` | `#f7a01d` / `#ffb13d` / `#ffc766` / `#17143a` | `#f7a01d` / `#d9820a` / `#ffbc55` / `#2b2560` |
| `--accent-2` (teal) / soft | `#3fd0d9` / `rgba(63,208,217,.15)` | take from AttendanceHub light block |
| `--green` `--orange` `--red` `--yellow` `--blue` `--purple` + each `-soft` | dark values from AttendanceHub | light values from AttendanceHub (darker text-safe tones) |
| `--rail` / `--rail-text` / `--rail-active-text` | `#100e2b` / `#d6d3f2` / `#f1f0fb` | from AttendanceHub |
| shadows | `--shadow-1`, `--shadow-2`, `--lift-sm/md/lg/pop` | same names, indigo-tinted alpha |

Also copy the non-colour tokens: `--fs-xs 13 / sm 14 / md 16 / lg 20 / xl 28`, `--space-1..6`, `--radius-sm 10 / md 16 / lg 22`, `--control-min-height 44px`, `--motion-fast 160ms / normal 300ms / enter 340ms`, `--ease-out cubic-bezier(.2,.8,.2,1)`.

Read each remaining value (teal, status colours, rail, light-theme variants) from the AttendanceHub file itself; do not guess.

### 0.2 Wiring into Tailwind
In `tailwind.config.ts` map every token to a semantic colour so components never use raw palette classes:
`bg-bg, bg-card, bg-card2, bg-field, text-text, text-hint, border-line, brand, brand-soft, accent, accent-dark, on-accent, teal, success, warning, danger, info` + `-soft` variants, all as `rgb(var(--…))`-style or direct `var(--…)`. Radii `rounded-sm/md/lg` = the tokens. `darkMode: ['class','[data-theme="dark"]']`. Add `fontVariantNumeric` utility `tabular`.
Rule after this: **zero** raw `bg-green-*`, `text-red-*`, `bg-amber-*`, `stone-*` classes in components (currently ~52 + many `stone-*`). Replace them all with semantic ones; add an ESLint/grep check script `scripts/no-raw-colors.mjs` that fails the build when one appears.

### 0.3 Typography
- Keep Vazirmatn Variable (already installed). Scale: page title 28/700, section title 20/700, card title 14/800 with the 4×16 amber bar before it (same as AttendanceHub `.card h3::before`), body 14–16/400, meta 13/400 in `--hint`.
- Persian digits everywhere via the existing `faDigits`; every number, money value, count, percent and date gets `font-variant-numeric: tabular-nums` so columns align. Money: thousands separators + «تومان»/«ریال» in `--hint` smaller weight.
- Line-height 1.9 for Persian body, 1.5 for dense tables/controls. Max line length ≈ 70ch for any prose (help text, descriptions, ticket bodies).
- Never use ALL CAPS labels; no decorative eyebrows above headings.

## ROUND 1 — Foundation (do first)

### 1.1 Theme system and toggle
- `ThemeProvider` in `components/providers.tsx`: stores `light|dark|system` in `localStorage` (try/catch), sets `data-theme` and the `dark` class on `<html>`, no flash on load (inline script in `layout.tsx` head), updates `<meta name=theme-color>` per theme (dark `#17143a`, light `#f4f3fb`).
- Toggle button (sun/moon/auto, 44px) in the header and on the login page; keyboard accessible, `aria-label` in Persian («تم تاریک / روشن / خودکار»).
- Respect `prefers-reduced-motion`: disable all non-essential transitions/animations globally.
- Acceptance: every page is readable in both themes; contrast ≥ 4.5:1 for text, ≥ 3:1 for UI borders (check status badges in particular — they currently have no dark variants).

### 1.2 Primitives (`components/ui`) — rebuild on tokens, keep the same exports/props
Split `index.tsx` into files under `components/ui/` and keep `index.tsx` re-exporting everything so no import changes.
- **Button**: variants `primary` (amber bg, `--on-accent`, hover `--accent-dark`), `secondary` (card-2), `ghost`, `outline`, `danger` (`--red-solid`), `link`. Sizes `sm 36 / md 44 / lg 48`. `loading` prop (spinner + disabled + keeps width), `icon` prop, `active:scale(.98)`, visible focus ring (`2px --accent`, offset 2).
- **Input / Select / Textarea / Checkbox / Radio / Switch**: 44px, `--field` background, 1px `--border`, focus = amber ring, error state (`aria-invalid` → red border + message below with icon), helper text slot, RTL-aware icon slots, `dir="ltr"` helper for phone/email/URL/IDs.
- **Field** wrapper: label + control + hint + error with proper `htmlFor/aria-describedby` wiring; replaces ad-hoc `Label`.
- **Card** with three levels: `Card` (base: `--card`, radius-lg, `--shadow-1`), `Card tone="raised"` (`--card-2`, `--shadow-2`) for the one thing that matters on a screen, `Card tone="flat"` (no shadow, border only) for nested/secondary blocks. Optional `title`, `action`, `footer` props; title uses the amber bar.
- **Badge** → `Badge tone="success|warning|danger|info|brand|neutral"` using `-soft` background + readable text colour in both themes; `dot` variant for status.
- **Modal** → real dialog: focus trap, Escape, scroll lock, return focus, sizes `sm/md/lg`, bottom sheet on mobile (≤640px) with drag-handle, enter animation 300ms `--ease-out`.
- **Drawer** (new) for mobile nav and detail side panels.
- **Tabs, Tooltip (replaces the `Info` `title=`), Dropdown menu, Popover, Avatar (initials on tinted bg, deterministic colour per user id), Progress, Skeleton, Spinner, Kbd** (for shortcut hints).
- **Toast system** (new, global): `useToast()` with `success/error/info/undo`, stacked bottom-start (RTL: bottom-left), 4s auto-dismiss, `role="status"`, pause on hover, optional "برگرداندن" action. Replace the local toast state in `item-detail.tsx`, `kanban.tsx` and every other ad-hoc success/error banner. Action verbs match: button «ذخیره» → toast «ذخیره شد»; «حذف» → «حذف شد» + undo where the backend supports it (otherwise no undo).
- **ConfirmDialog**: one component for destructive actions with the item named in the message («حذف معامله “…”؟»); danger button on the trailing side.

### 1.3 Navigation shell (`app/(app)/layout.tsx`) — the biggest UX fix
Problems today: no mobile menu at all (sidebar is `hidden md:flex` with no replacement), 41 flat items, duplicate icons, no grouping.
- **Desktop (≥1024px)**: right-side rail (`--rail` background, `--rail-text`, active item = `--brand-soft` pill + 3px amber bar on the inner edge). Width 248px, collapsible to a 72px icon rail (persisted). Logo block on top (فراز CRM wordmark + small mark; use the existing icon).
- **Groups (collapsible, state persisted, active group auto-open)** — keep every existing route, just regroup, and every item gets a *unique* icon:
  1. «کار روزانه»: کارهای امروز من, فعالیت‌ها, اعلان‌ها (if exists)
  2. «فروش»: معاملات, کارت‌ها, اشخاص و شرکت‌ها, صورت‌های مالی, فروش حضوری
  3. «ارتباط»: پیامک, پشتیبانی و تیکت, نظرسنجی‌ها, فرم‌های وب, ربات‌ها
  4. «مشتریان»: باشگاه مشتریان, گارانتی
  5. «تحلیل»: نشانگر, گزارش‌ها, اهداف
  6. «تنظیمات» (single entry → `/settings` hub page, see 1.4)
  Role/permission-hidden items disappear; empty groups disappear.
- **Mobile/tablet (<1024px)**: hamburger in header → right-side `Drawer` with the same groups; **plus a bottom tab bar** (4 items + «بیشتر»): امروز, معاملات, اشخاص, تیکت/اعلان, بیشتر (opens the drawer). Safe-area insets (`env(safe-area-inset-bottom)`), 56px high, hidden when the on-screen keyboard is open. Main content gets matching bottom padding.
- **Header**: global search (existing, with `/` hint as `Kbd`), quick-add «+» menu (معامله، کارت، شخص، فعالیت، پیامک), notifications bell, theme toggle, user menu (avatar + name → پروفایل، تغییر رمز، میانبرها، خروج). Sticky, blurred (`backdrop-blur`), 1px bottom border.
- **Breadcrumbs / page header** pattern (see 1.5) under it.
- Keyboard: existing shortcuts stay; add `[` to collapse the rail; `?` overlay restyled with `Kbd`.

### 1.4 Settings hub (`/settings`)
Replace the 20+ sidebar entries with one `/settings` page: left (right in RTL) sub-navigation grouped as «کاربران و دسترسی», «فروش و مالی», «ارتباطات», «یکپارچه‌سازی», «داده», «امنیت و سوابق»; content on the other side. Each settings page keeps its URL. Add a settings search box at the top. Mobile: sub-nav becomes a select/segmented list above the content.

### 1.5 Page scaffolding (consistency)
New `PageHeader` component used on **every** page: title (28/700), one-line description in `--hint` (≤ 70 chars), primary action on the trailing side (amber button), secondary actions in a menu, optional tabs under it. Page content width: `max-w-[1400px]` centered for data pages, `max-w-3xl` for forms/settings. Consistent vertical rhythm: 24px between blocks, 16px inside cards, 20px card padding (16px on mobile).

### 1.6 Loading, empty and error states
- Replace all 22 «در حال بارگذاری…» texts with skeletons shaped like the real content (list rows, cards, kanban columns, table rows, KPI tiles). Shimmer 1.4s, disabled under reduced motion. No layout shift when data arrives.
- `Empty` becomes `EmptyState`: small tinted icon, one-line title, one-line explanation of the benefit, **one primary action** that fixes it («هنوز معامله‌ای نیست — معامله‌ی اول را بساز»). Different copy for "no data yet" vs "no results for this filter" (second one offers «پاک کردن فیلترها»).
- Error state component: what failed + what to do + «تلاش دوباره»; never a bare error code; errors don't apologise. Global `error.tsx`/`not-found.tsx` in the same style. Offline banner (works with the PWA) at the top: «اتصال برقرار نیست؛ تغییرات ذخیره نمی‌شوند.»
- Copy rules: sentence-style Persian, plain verbs, same name for an action through the whole flow, no emoji in the UI chrome (remove the 👌 in My day).

### 1.7 Login page
Two-column on desktop: the form card on the start side; a brand panel on the other (indigo gradient from `--bg` to `--bg-2`, the logo large, 3 short value lines about the CRM in plain language, no stock illustration). Mobile: single column, brand strip on top. Theme toggle in the corner. Inline field errors, password show/hide, `Enter` submits, busy state on the button. Keep the «فراموشی رمز» flow text.

### 1.8 Accessibility floor (Round 1 acceptance)
Visible focus on everything, 44px touch targets, skip-to-content link, `aria-current="page"` on nav, labelled icon-only buttons, all dialogs trapped, tables have `<th scope>`, colour never the only signal (status badges also have text/icon). Run `@axe-core/playwright` on login, My day, deals, a deal page, people, settings hub in both themes — zero serious/critical violations.

## ROUND 2 — Screens

### 2.1 Tables and lists (24 tables)
One `DataTable` primitive: sticky header, row hover `--ov-04`, zebra off, 48px rows with density toggle (فشرده 40 / معمولی 48 / راحت 56, persisted), column alignment (text start, numbers end with tabular-nums), sortable headers with an indicator, column visibility menu where the screen already has it, checkbox selection with a floating bulk-action bar, pagination footer showing «۱–۵۰ از ۲٬۳۴۰», empty/loading states built in. On mobile (<640px) rows collapse to stacked cards (title, two key facts, status badge) — no horizontal-scroll tables for people/deals/tickets.

### 2.2 Kanban (deals/cases/tickets)
- Columns: `--card` surface, header with stage name, count badge, and total amount (tabular), a 3px top bar in the stage colour (derive from a fixed 8-colour stage palette made of the semantic tokens).
- Cards: title (2 lines max), person/company line, amount prominent, owner Avatar at the end, next-activity chip («فردا ۱۰:۰۰» → warning tone when overdue), **health strip** on the leading edge (green/yellow/red from the existing health colours), tags as small soft badges, stagnant/rotten icons with tooltips.
- Drag: lifted card (`--lift-pop`, 2° tilt), drop-target column highlighted with `--brand-soft` dashed outline, smooth reorder 160ms; optimistic move + toast on failure (card snaps back). Keyboard alternative: card menu «انتقال به مرحله…».
- Column virtualization is not needed (20 per page) — keep paging «بیشتر».
- Mobile: columns as horizontal snap-scroll with a stage switcher chip row on top.

### 2.3 Deal/case detail page
Two-column on desktop (details/side info on the end side, timeline main), single column on mobile. Stage progress bar as a stepped track (current step amber, done steps teal check, clickable), «موفق شد» (success) and «ناموفق شد» (danger-outline) buttons grouped on the header's end. Sticky header on scroll with title + stage + primary actions. Timeline items: icon in a tinted circle per type, relative time + exact on hover, comment composer with mention picker and attachment chips. Quick-add tabs (فعالیت / یادداشت / فاکتور) as a segmented control.

### 2.4 My day (home)
Top: greeting line and date (existing), a row of 3–4 **KPI tiles** (امروز / عقب‌افتاده / بدون قدم بعدی / راکد) — the *only* place with large numbers, each links to its section; the overdue tile uses `--red-soft`. Below: today's timeline by hour (current hour marker line in amber), overdue list with the «۳۰۰ از N» note (already built), no-next-step list with one-click schedule, goals ring/bar, club tasks. Right/side column collapses under the main on mobile.

### 2.5 Analytics (dashboard, reports, goals)
- Chart palette from tokens only: series 1 `--accent`, 2 `--teal`, 3 `--brand`, 4 `--purple`, 5 `--blue`, 6 `--green`; status charts use success/warning/danger. Same palette in dark and light (use the theme's tone). Gridlines `--ov-08`, axis labels 12–13px `--hint`, tabular numbers, direct labels on the last point/bar instead of separate legends where ≤ 4 series; tooltip in a `--card-2` popover with exact Persian-formatted values.
- Dashboard widgets: consistent card header (title + info tooltip + period), widget skeletons, a calm empty state per widget («در این بازه معامله‌ای ثبت نشده»). KPI tiles at the top, funnel as a horizontal tapering bar list, goals as progress bars with the "expected pace" tick.
- Filters bar sticky under the header: period (Jalali), pipeline, user, team; active filters shown as removable chips.

### 2.6 People/companies, finance, SMS, tickets, forms, surveys, warranty, club, settings pages
Apply the primitives and page scaffolding; specific upgrades:
- **People**: avatar column, VIP star, last-contact relative time with warning tone when stale; profile page with header card (avatar, name, tags, quick actions call/SMS/new deal) and tabs.
- **Finance**: invoice status badges (draft/sent/paid/overdue) with tone mapping; amounts end-aligned tabular; print view keeps a neutral print stylesheet (no dark theme in print).
- **SMS**: chat-style thread for inbox (incoming on one side, outgoing on the other, delivery state icons), composer with live segment/char counter that turns warning near the limit.
- **Tickets**: SLA chip with live remaining time (success → warning at 80% → danger on breach), priority dot, reply/internal-note toggle with visibly different note background (`--yellow-soft`).
- **Forms/surveys/public pages** (`/f/:id`, `/s/:token`, `/support`, `/w/:serial`): light-first, mobile-first, large touch controls, clear success screen, no app chrome, still on tokens (public pages follow `prefers-color-scheme`). Embedded form (iframe) keeps transparent background option.
- **Warranty print sheet**: unaffected by theme; QR grid stays black on white.
- **Settings pages**: forms in `max-w-3xl` cards with a sticky save bar («ذخیره» enabled only when dirty, «انصراف»), inline validation, dangerous actions in a separate "ناحیه‌ی خطرناک" card with `--red-soft` border and ConfirmDialog.

### 2.7 Motion (restrained)
Only motion that answers an action: modal/drawer/toast enter (300ms), kanban drop, tab underline slide (160ms), accordion open, skeleton shimmer, button press. One orchestrated moment: on first load of My day the KPI tiles count up once (≤ 600ms). No scroll-triggered fade-ins, no per-card hover lifts everywhere (only on clickable cards: `translateY(-2px)` + `--lift-sm`). Everything off under `prefers-reduced-motion`.

### 2.8 PWA/mobile finishing
Update `manifest.webmanifest` `theme_color`/`background_color` to `#17143a`; regenerate icons with the indigo background and amber mark (192, 512, maskable, apple-touch); splash/offline page restyled with tokens. Test at 360×640, 390×844, 768×1024, 1280×800, 1920×1080.

## Verification checklist (each round)
1. `tsc` and `next build` pass; `scripts/no-raw-colors.mjs` passes.
2. Playwright e2e still green (don't change `data-testid`s); add screenshot tests (both themes, 3 viewports) for: login, My day, deals board, deal page, people list, tickets, dashboard, settings hub. Store baselines under `frontend/e2e/__screenshots__`.
3. axe: zero serious/critical.
4. Lighthouse (mobile) on My day and the login page: Performance ≥ 85, Accessibility ≥ 95.
5. Manual: keyboard-only pass through nav, a modal, the kanban menu-move, and the toast undo; RTL check of every icon that implies direction (chevrons, arrows, progress).
6. Report back: list of changed files, before/after screenshots of the 8 key screens, any screen you did not get to, and any decision that needed a call.
