"""Demo/seed data for Part 1 (owner demo rule, SPEC 13.1).

Run: python -m app.seed   (idempotent)
Creates: tenant, system roles, sequences, owner + 5 demo users, visibility groups, teams,
Iranian fixed-date holidays for 1405-1406, a few notifications and audit entries.
"""
import uuid
import asyncio

from datetime import timedelta

from sqlalchemy import select

from app.core.config import get_settings
from app.core.context import Actor, current_tenant_id, set_actor, set_tenant
from app.core.db import sessionmaker
from app.models import load_all  # noqa: F401
from app.modules.identity import service as svc
from app.modules.identity.models import Team, TeamMember, Tenant, User, VisibilityGroup
from app.shared.jalali import from_jalali
from app.shared.models import Holiday
from app.shared.notifications import notify
from app.shared.sequences import ensure_sequences

DEMO_PASSWORD = "Demo!2026pass"
FIXED_HOLIDAYS = [(1, 1, "نوروز"), (1, 2, "نوروز"), (1, 3, "نوروز"), (1, 4, "نوروز"),
                  (1, 12, "روز جمهوری اسلامی"), (1, 13, "روز طبیعت"), (3, 14, "رحلت امام خمینی"),
                  (3, 15, "قیام ۱۵ خرداد"), (11, 22, "پیروزی انقلاب"), (12, 29, "ملی شدن صنعت نفت")]


# SPEC 6.1 product groups, in the order given there
PRODUCT_GROUPS = ["خاتم", "پرداز", "قاب", "مسی", "متفرقه", "هنر پارچه", "تخته", "آیینه", "مینا", "فیروزه", "ساعت",
                  "خوراکی", "الماس تراش", "قلم‌زنی", "نقاشی", "ملیله", "اکسسوری", "پک"]
# Demo catalog (invented names and prices, only for the owner demo): code, title, group, price, tehran, isfahan
DEMO_PRODUCTS = [
    ("KH-101", "جعبه خاتم‌کاری ۲۰ سانتی", "خاتم", 12_000_000, 14, 6), ("KH-102", "قاب آینه خاتم", "خاتم", 18_500_000, 5, 2),
    ("KH-103", "جاکلیدی خاتم", "خاتم", 1_200_000, 120, 40), ("PR-201", "سینی پرداز طرح گل و مرغ", "پرداز", 7_800_000, 9, 3),
    ("PR-202", "گلدان پرداز بزرگ", "پرداز", 9_900_000, 4, 0), ("GH-301", "قاب عکس منبت ۲۰×۳۰", "قاب", 4_800_000, 25, 10),
    ("GH-302", "قاب آینه چوبی", "قاب", 6_100_000, 11, 4), ("MS-401", "گلدان قلم‌زنی مس", "مسی", 6_200_000, 18, 9),
    ("MS-402", "سماور مسی تزئینی", "مسی", 15_500_000, 3, 1), ("MT-501", "نعلبکی و استکان طرح سنتی", "متفرقه", 2_300_000, 60, 12),
    ("HP-601", "رومیزی ترمه", "هنر پارچه", 3_900_000, 30, 8), ("HP-602", "شال ترمه یزد", "هنر پارچه", 5_400_000, 14, 0),
    ("TK-701", "تخته نرد منبت", "تخته", 8_700_000, 6, 2), ("AY-801", "آینه و شمعدان نقره‌کوب", "آیینه", 11_200_000, 7, 3),
    ("MN-901", "بشقاب میناکاری ۲۰ سانتی", "مینا", 9_500_000, 22, 7), ("MN-902", "جعبه جواهر میناکاری", "مینا", 13_800_000, 5, 1),
    ("FR-001", "تابلو فیروزه‌کوبی ۳۰×۴۰", "فیروزه", 48_000_000, 4, 2), ("FR-002", "انگشتر فیروزه نیشابور", "فیروزه", 7_300_000, 16, 5),
    ("SA-011", "ساعت رومیزی خاتم", "ساعت", 14_900_000, 4, 0), ("KH-021", "گز و سوهان هدیه", "خوراکی", 1_750_000, 200, 90),
    ("DT-031", "گردنبند الماس تراش", "الماس تراش", 26_000_000, 3, 0), ("GZ-041", "قلم‌زنی سینی بزرگ", "قلم‌زنی", 21_000_000, 2, 1),
    ("NQ-051", "تابلو نقاشی مینیاتور", "نقاشی", 32_000_000, 3, 0), ("ML-061", "جعبه ملیله نقره", "ملیله", 17_400_000, 6, 2),
    ("AC-071", "گوشواره دست‌ساز", "اکسسوری", 2_900_000, 45, 12), ("PK-081", "پک هدیه سازمانی ویژه", "پک", 3_400_000, 90, 40),
    ("PK-082", "پک هدیه نوروزی", "پک", 2_600_000, 150, 60), ("TD-091", "تندیس همایش (سفارشی)", "متفرقه", 5_200_000, 40, 0),
]


SMS_TEMPLATES = [
    ("birthday", "تبریک تولد", "{{person.first_name}} عزیز، تولدت مبارک! فرازهنر"),
    ("canned_reply", "پاسخ آماده: تماس می‌گیریم", "سلام {{person.display_name}}، ممنون از پیام شما. همکاران ما به‌زودی تماس می‌گیرند. فرازهنر"),
    ("canned_reply", "پاسخ آماده: آدرس", "فرازهنر — اصفهان. ساعت کاری شنبه تا چهارشنبه ۹ تا ۱۷. برای هماهنگی تماس بگیرید."),
    ("stage_message", "سفارش: پیامک ۱ (ثبت سفارش)", "{{person.first_name}} عزیز، سفارش شما به شماره {{deal.number}} ثبت شد. فرازهنر"),
    ("stage_message", "سفارش: پیامک ۲ (ارسال)", "سفارش {{deal.number}} ارسال شد. کد رهگیری {{shipment.tracking_code}} ({{shipment.carrier}})"),
    ("stage_message", "سفارش: پیامک ۳ (تحویل)", "{{person.first_name}} عزیز، امیدواریم سفارش {{deal.number}} به دستتان رسیده باشد. نظر شما برای ما ارزشمند است."),
    ("payment_reminder", "یادآوری قسط", "{{person.first_name}} عزیز، قسط {{installment.amount}} ریال در تاریخ {{installment.due_date}} سررسید می‌شود."),
    ("club", "خوش‌آمد باشگاه", "به باشگاه مشتریان فرازهنر خوش آمدید! امتیاز شما: {{club.points}} — سطح {{club.tier}}"),
]
# Examples in Didar's own placeholder style, converted with sms.service.convert_didar (invented samples; replace
# with the real exported templates when the Didar data arrives).
DIDAR_SAMPLE_TEMPLATES = [
    ("canned_reply", "دیدار: پیش‌فاکتور آماده", "[*contact.FullName*] گرامی، پیش‌فاکتور شما آماده است. [*user.FullName*]"),
    ("canned_reply", "دیدار: پیگیری", "[*contact.FirstName*] عزیز، برای پیگیری معامله [*deal.Title*] در خدمتیم."),
]


async def seed_cadences(session):
    """Part 7 demo data (idempotent): Farazhonar's order cadences wired to the سفارشات stages, plus the custom
    fields the cadences read (shipping type, tracking code, carrier)."""
    from sqlalchemy import select as sel
    from app.modules.automation.models import CadenceTemplate
    from app.modules.activities.models import ActivityType
    from app.modules.pipelines.models import Pipeline, Stage
    from app.modules.sms.models import SmsTemplate
    from app.shared.models import CustomFieldDef
    pipe = (await session.execute(sel(Pipeline).where(Pipeline.name == "سفارشات", Pipeline.kind == "deal"))).scalars().first()
    if pipe is None or (await session.execute(sel(CadenceTemplate.id).limit(1))).first() is not None:
        return
    for i, (key, label, typ, opts) in enumerate([("shipping_type", "نوع ارسال", "select", ["عادی", "express"]),
                                                  ("tracking_code", "کد رهگیری", "text", []), ("carrier", "حامل", "text", [])]):
        if (await session.execute(sel(CustomFieldDef.id).where(CustomFieldDef.entity == "deal", CustomFieldDef.key == key))).first() is None:
            session.add(CustomFieldDef(entity="deal", key=key, label=label, type=typ, options=opts, order=100 + i))
    types = {t.name: t.id for t in (await session.execute(sel(ActivityType))).scalars()}
    tpl = {t.title: t.id for t in (await session.execute(sel(SmsTemplate))).scalars()}
    stages = {s.name: s for s in (await session.execute(sel(Stage).where(Stage.pipeline_id == pipe.id))).scalars()}
    plans = {
        "مشتری جدید": [
            {"activity_type_id": str(types["پیامک ۱"]), "sms_template_id": str(tpl["سفارش: پیامک ۱ (ثبت سفارش)"]),
             "sms_mode": "manual_batch", "offset": {"value": 0, "unit": "minutes"}},
            {"activity_type_id": str(types["تماس جدید"]), "offset": {"value": 2, "unit": "hours"},
             "condition": {"field": "deal.custom.shipping_type", "cmp": "eq", "value": "express"}}],
        "ارسال": [
            {"activity_type_id": str(types["ارسال محصول"]), "offset": {"value": 0, "unit": "minutes"}},
            {"activity_type_id": str(types["پیامک ۲"]), "sms_template_id": str(tpl["سفارش: پیامک ۲ (ارسال)"]),
             "sms_mode": "manual_batch", "offset": {"value": 0, "unit": "minutes"},
             "condition": {"field": "deal.custom.tracking_code", "cmp": "not_empty"}, "defer_until_condition": True}],
        "تحویل": [
            {"activity_type_id": str(types["پیامک ۳"]), "sms_template_id": str(tpl["سفارش: پیامک ۳ (تحویل)"]),
             "sms_mode": "manual_batch", "offset": {"value": 1, "unit": "days"}},
            {"activity_type_id": str(types["تماس رضایت"]), "offset": {"value": 7, "unit": "days"}, "requires_result": True}],
    }
    for stage_name, steps in plans.items():
        st = stages.get(stage_name)
        if st is None:
            continue
        c = CadenceTemplate(name=f"سفارشات — {stage_name}", steps=steps)
        session.add(c)
        await session.flush()
        st.cadence_template_id = c.id


async def seed_sync_sources(session):
    """Part 8 (idempotent): the eight order sources, inactive, pointed at «سفارشات» / «مشتری جدید»."""
    from sqlalchemy import select as sel
    from app.modules.pipelines.models import Pipeline, Stage
    from app.modules.sync import service as sync
    pipe = (await session.execute(sel(Pipeline).where(Pipeline.name == "سفارشات", Pipeline.kind == "deal"))).scalars().first()
    st = (await session.execute(sel(Stage).where(Stage.pipeline_id == pipe.id, Stage.name == "مشتری جدید"))).scalars().first() if pipe else None
    for s in await sync.ensure_sources(session):
        if s.pipeline_id is None and pipe is not None and st is not None:
            s.pipeline_id, s.stage_id = pipe.id, st.id


async def seed_analytics(session):
    """Part 10 (idempotent): demo goals, then a first fact build and RFM scoring so the dashboard is not empty."""
    from datetime import date
    from sqlalchemy import select as sel
    from app.modules.analytics import facts, rfm
    from app.modules.analytics.models import Goal
    from app.shared import jalali
    if (await session.execute(sel(Goal.id).limit(1))).first() is None:
        start = jalali.month_bounds(jalali.tehran_today())[0]
        session.add_all([Goal(name="فروش ماهانه (تعداد)", kind="deals_won", unit="count", start_date=start, target=30, period="monthly", recurring=True),
                         Goal(name="معاملات جدید ماهانه", kind="deals_added", unit="count", start_date=start, target=60, period="monthly", recurring=True),
                         Goal(name="فعالیت‌های انجام‌شده ماهانه", kind="activities_done", unit="count", start_date=start, target=200, period="monthly", recurring=True)])
    await facts.rebuild_all(session)
    await rfm.run(session)


async def seed_club(session):
    """Part 9 (idempotent): demo program (default tiers/rules), draft campaign templates and a few demo members."""
    from datetime import timedelta
    from sqlalchemy import select as sel
    from app.core.base import utcnow
    from app.modules.club import service as club
    from app.modules.club.models import ClubCampaign, ClubMember
    from app.modules.people.models import Person
    await club.get_program(session)
    if (await session.execute(sel(ClubCampaign.id).limit(1))).first() is None:
        for name, aud, reward, msg in [
            ("خوش‌آمدگویی اعضای جدید", {"club": {"joined_within_days": 7}}, {"points": 100}, "به باشگاه مشتریان فرازهنر خوش آمدید! ۱۰۰ امتیاز هدیه برای شما فعال شد."),
            ("بازگشت مشتریان غیرفعال", {"club": {"inactive_days": 90}}, {"coupon": {"percent": 10, "valid_days": 14}}, "دلتنگتان شده‌ایم! این کد تخفیف ۱۰٪ برای شماست: {coupon}"),
            ("تشویق ارتقای سطح", {"club": {"near_next_tier": True}}, {"points": 50}, "با کمی خرید بیشتر به سطح بعدی باشگاه می‌رسید."),
            ("مناسبت‌ها", {"club": {}}, {"coupon": {"percent": 15, "valid_days": 7}}, "مناسبت ویژه، تخفیف ویژه: {coupon}"),
            ("نظرسنجی پس از خرید", {"club": {"purchased_within_days": 14}}, {"points": 50}, "نظرتان درباره خرید اخیر را بنویسید و ۵۰ امتیاز بگیرید."),
        ]:
            session.add(ClubCampaign(name=name, audience=aud, reward=reward, message=msg, channel="sms", status="draft", schedule={"mode": "once"}))
    if (await session.execute(sel(ClubMember.id).limit(1))).first() is not None:
        return
    people = (await session.execute(sel(Person).order_by(Person.created_at).limit(12))).scalars().all()
    n = 0
    for p in people:
        m = await club.ensure_member(session, p, via="seed")
        if m is None:
            continue
        pts = 300 + n * 450
        await club.add_ledger(session, m, type="earn", points=pts, status="available", source_type="seed", source_id=f"demo{n}",
                              available_at=utcnow(), expires_at=utcnow() + timedelta(days=120 + n * 20), remaining=pts, note="داده نمونه")
        await club.recompute(session, m)
        n += 1
        if n >= 6:
            break


async def seed_sms(session, owner, javad, sara, reza, maryam):
    """Module 7 demo data (idempotent): lines (switched off until the phone address is entered), templates,
    inbound rules, settings, a conversation and a batch waiting for name review."""
    from sqlalchemy import select as sel
    from app.modules.sms import service as ss
    from app.modules.sms.models import SmsInboundRule, SmsLine, SmsMessage, SmsTemplate
    from app.core.base import utcnow
    from app.modules.people.models import Person
    st = await ss.get_settings(session)
    if owner.settings.get("sms_seeded"):
        return
    st.report_recipients = [str(owner.id)]
    line = SmsLine(name="سیم‌کارت فرازهنر", number="", driver="android_gateway", active=False, is_default=True,
                   receives_inbound=True, send_interval_sec=60,
                   driver_config={"local_url": "", "cloud_url": "", "username": "", "password": ""})
    panel = SmsLine(name="پنل مدیر پیامک (۳۰۰۰۵۰۵)", number="3000505", driver="panel_modirpayamak", active=False,
                    send_interval_sec=1, driver_config={"api_url": "", "username": "", "password": "", "sender": "3000505"})
    session.add_all([line, panel])
    tpl = {}
    for kind, title, body in SMS_TEMPLATES:
        t = SmsTemplate(title=title, kind=kind, body=body)
        session.add(t)
        tpl[title] = t
    for kind, title, body in DIDAR_SAMPLE_TEMPLATES:
        session.add(SmsTemplate(title=title, kind=kind, body=ss.convert_didar(body)[0]))
    await session.flush()
    session.add_all([
        SmsInboundRule(title="عضویت در باشگاه", match_kind="equals", match_text="عضویت", order=1,
                       actions=[{"kind": "club_join"}, {"kind": "auto_reply", "template_id": str(tpl["خوش‌آمد باشگاه"].id)}]),
        SmsInboundRule(title="پاسخ به «آدرس»", match_kind="contains", match_text="آدرس", order=2,
                       actions=[{"kind": "auto_reply", "template_id": str(tpl["پاسخ آماده: آدرس"].id)}]),
        SmsInboundRule(title="ثبت فرستنده ناشناس", match_kind="any", active=False, order=9,
                       actions=[{"kind": "add_sender_as_person"}]),
    ])
    people = [p for p in (await session.execute(sel(Person).order_by(Person.created_at))).scalars()]
    from app.modules.people.service import PhoneIn as _P  # noqa: F401
    with_mobile = []
    for p in people:
        n = await ss.primary_mobile(session, p.id)
        if n:
            with_mobile.append((p, n))
    if with_mobile:
        p0, n0 = with_mobile[0]
        now = utcnow()
        session.add_all([
            SmsMessage(direction="in", line_id=line.id, number=n0, person_id=p0.id, body="سلام، قیمت آینه نقره‌کوب چنده؟",
                       status="received", kind="inbound", parts=1, created_at=now - timedelta(hours=3), action_log=[]),
            SmsMessage(direction="out", line_id=line.id, number=n0, person_id=p0.id, body=f"سلام {p0.display_name}، ممنون از پیام شما. همکاران ما به‌زودی تماس می‌گیرند. فرازهنر",
                       status="sent", kind="manual", parts=2, sent_at=now - timedelta(hours=2), created_at=now - timedelta(hours=2),
                       created_by=owner.id),
        ])
        ids = [p.id for p, _ in with_mobile[:5]]
        await ss.create_batch(session, user=owner, name="تبریک سال نو — نمونه", body="{{person.first_name}} عزیز، سال نو مبارک! فرازهنر",
                              line_id=line.id, person_ids=ids, marketing=True, review_required=True)
    owner.settings = {**owner.settings, "sms_seeded": True}


async def seed_billing(session, owner, javad, sara, reza, maryam):
    """Module 6 demo data (idempotent): groups, products with stock, billing settings, and documents in every state."""
    from datetime import timedelta
    from sqlalchemy import select as sel
    from app.modules.billing import service as bs
    from app.modules.billing.models import Invoice, Payment, Product, ProductGroup, Quote
    from app.modules.pipelines.models import PipelineItem
    from app.shared.jalali import tehran_today
    gmap = {}
    for i, name in enumerate(PRODUCT_GROUPS):
        g = (await session.execute(sel(ProductGroup).where(ProductGroup.name == name))).scalar_one_or_none()
        if g is None:
            g = ProductGroup(name=name, order=i)
            session.add(g)
            await session.flush()
        gmap[name] = g.id
    await bs.get_billing(session)
    if owner.settings.get("billing_seeded"):
        return
    prod = {}
    for code, title, grp, price, th, isf in DEMO_PRODUCTS:
        p = (await session.execute(sel(Product).where(Product.code == code))).scalar_one_or_none()
        if p is None:
            p = await bs.create_product(session, {"code": code, "title": title, "group_id": gmap[grp], "price": price,
                                                  "cost_price": int(price * 0.55), "tax_percent": 10 if grp != "خوراکی" else 0})
            await bs.adjust_stock(session, p.id, "tehran", new_on_hand=th, source="import")
            await bs.adjust_stock(session, p.id, "isfahan", new_on_hand=isf, source="import")
        prod[code] = p
    st = await bs.get_billing(session)
    st.economic_code, st.province, st.city, st.default_tax_percent = "", "اصفهان", "اصفهان", 10
    today = tehran_today()
    deal = {d.title: d for d in (await session.execute(sel(PipelineItem).where(PipelineItem.kind == "deal"))).scalars()}

    def L(code, qty, disc_type="amount", disc=0):
        p = prod[code]
        return {"product_id": p.id, "title": p.title, "qty": qty, "unit_price": p.price, "tax_percent": float(p.tax_percent),
                "discount_type": disc_type, "discount_value": disc}
    # 1) a proforma sent to Bank Mellat, with a 3-step payment plan attached (accepted from the public page in the demo)
    d1 = deal["هدایای نوروزی بانک ملت"]
    q1 = await bs.create_quote(session, user=javad, item_id=d1.id, lines=[L("PK-082", 200, "percent", 5), L("TD-091", 20)],
                               payment_plan={"count": 3, "first_due": str(today + timedelta(days=10)),
                                             "interval_days": 30, "down_payment": 100_000_000,
                                             "down_payment_due": str(today + timedelta(days=2))})
    await bs.send_quote(session, q1, javad, send_sms=False)
    # 2) a proforma whose discount is above the threshold: waiting for a manager
    d2 = deal["تندیس‌های همایش فولاد مبارکه"]
    await bs.create_quote(session, user=sara, item_id=d2.id, lines=[L("TD-091", 150, "percent", 25)])
    # 3) an issued invoice with installments: one paid, one due soon, one overdue
    d3 = deal["سفارش حضوری نرگس طاهری"]
    inv = await bs.create_invoice(session, user=owner, item_id=d3.id, issue=True,
                                  lines=[L("FR-001", 0.5), L("MN-901", 1), L("HP-601", 2)])
    d3.amount = inv.total
    parts = await bs.create_schedule(session, d3, count=4, first_due=today - timedelta(days=14), interval_days=7,
                                     total=inv.total, invoice=inv, user=None)
    await bs.mark_paid(session, parts[0], user=owner, method="card_to_card", reference="1405091200123")
    await bs.run_payment_automation(session, today)
    # 4) a paid invoice and an old accepted proforma
    d4 = deal["سفارش اینترنتی #۴۸۲۱"]
    inv2 = await bs.create_invoice(session, user=owner, item_id=d4.id, issue=True)
    await bs.create_payment(session, item_id=d4.id, invoice_id=inv2.id, amount=inv2.total, user=owner, paid_now=True,
                            method="gateway", reference="ZP-998877")
    await bs.recompute_reserved(session)
    owner.settings = {**owner.settings, "billing_seeded": True}


async def seed_part11(session, owner, javad, sara):
    """Part 11 (idempotent): a contact form, a CSAT survey, demo tickets, a warranty batch, AI config (fake provider), a webhook-free sample token."""
    from sqlalchemy import select as sel
    from app.modules.forms import service as fsv
    from app.modules.forms.models import WebForm
    from app.modules.integrations import settings as modset
    from app.modules.people import service as people_svc
    from app.modules.people.models import Person
    from app.modules.pipelines import service as pipe_svc
    from app.modules.surveys import service as sv
    from app.modules.surveys.models import Survey
    from app.modules.tickets import service as tk
    from app.modules.tickets.models import TicketMeta
    from app.modules.warranty import service as wr
    from app.modules.warranty.models import WarrantyBatch
    if (await session.execute(sel(WebForm.id).limit(1))).first() is None:
        pl = await pipe_svc.save_pipeline(session, kind="case", name="سرنخ‌های وب‌سایت", stages_in=[pipe_svc.StageIn(name="جدید"), pipe_svc.StageIn(name="پیگیری شد")])
        session.add(WebForm(name="تماس با ما (هدیه سازمانی)", target={"kind": "case", "pipeline_id": str(pl.id)}, owner_rule={"mode": "fixed", "user_id": str(javad.id)},
                            fields=fsv.validate_definition([
                                {"key": "name", "label": "نام", "type": "text", "maps_to": "person.first_name", "required": True},
                                {"key": "family", "label": "نام خانوادگی", "type": "text", "maps_to": "person.last_name"},
                                {"key": "mobile", "label": "شماره موبایل", "type": "phone", "maps_to": "person.mobile", "required": True},
                                {"key": "need", "label": "نیاز شما", "type": "select", "maps_to": "note", "options": ["هدیه سازمانی", "خرید شخصی", "همکاری"]},
                                {"key": "msg", "label": "توضیحات", "type": "textarea", "maps_to": "note"}]),
                            webhook_secret="demo-form-secret", club_join=True, created_by=owner.id))
    if (await session.execute(sel(Survey.id).limit(1))).first() is None:
        await sv.ensure_default_csat(session)
    if (await session.execute(sel(TicketMeta.id).limit(1))).first() is None:
        people = (await session.execute(sel(Person).where(Person.system_key.is_(None)).limit(3))).scalars().all()
        for i, (cat, pr, subj) in enumerate([("damaged", "high", "لبه‌ی قاب شکسته رسید"), ("delivery_delay", "medium", "سفارشم هنوز نرسیده"), ("warranty", "low", "سؤال درباره‌ی گارانتی ساعت")]):
            if i < len(people):
                it, meta = await tk.create_ticket(session, person_id=people[i].id, subject=subj, body="نمونه‌ی دمو", category=cat, priority=pr, channel="phone",
                                                  owner_id=sara.id if i % 2 == 0 else javad.id)
    if (await session.execute(sel(WarrantyBatch.id).limit(1))).first() is None:
        await wr.create_batch(session, name="دسته‌ی نمونه — ساعت مینا", count=20, months=18)
    cfg = await modset.get(session, "ai")
    if not cfg.get("enabled"):
        await modset.put(session, "ai", {**cfg, "enabled": True, "provider": "fake"})


async def seed():
    if get_settings().environment.lower() == "production":
        raise RuntimeError("app.seed creates demo users and data and must never run in production; use app.bootstrap")
    set_actor(Actor(type="system", name="راه‌اندازی اولیه"))
    s = get_settings()
    async with sessionmaker()() as session:
        if await session.get(Tenant, current_tenant_id()) is None:
            session.add(Tenant(id=current_tenant_id(), name="فرازهنر"))
            await session.flush()
        await ensure_sequences(session)
        roles = await svc.seed_roles(session)
        await svc.get_security(session)

        groups = {}
        for name, rules in [
            ("فروش اینترنتی", {"deal": "owner_and_group", "case": "owner_and_group", "person": "everyone", "company": "everyone"}),
            ("فروش سازمانی", {"deal": "owner_and_team", "case": "owner_and_team", "person": "owner_and_team", "company": "everyone"}),
            ("فقط موارد خودم", {"deal": "owner_only", "case": "owner_only", "person": "owner_only", "company": "owner_only"}),
        ]:
            g = (await session.execute(select(VisibilityGroup).where(VisibilityGroup.name == name))).scalar_one_or_none()
            if g is None:
                g = VisibilityGroup(name=name, rules=rules)
                session.add(g)
                await session.flush()
            groups[name] = g

        async def user(email, name, role, group=None, mobile=None, password=DEMO_PASSWORD):
            u = (await session.execute(select(User).where(User.email == email, User.tenant_id == current_tenant_id()))).scalar_one_or_none()
            if u is None:
                u = await svc.create_user(session, email, name, password, roles[role], mobile,
                                          groups[group].id if group else None)
            return u

        owner = await user(s.seed_owner_email, "عرفان اعتصامی", "owner", password=s.seed_owner_password)
        javad = await user("javad@farazhonar.com", "جواد ترک ترابی", "manager", "فروش سازمانی", "09120000001")
        sara = await user("sara@farazhonar.com", "سارا محمدی", "user", "فروش اینترنتی", "09120000002")
        reza = await user("reza@farazhonar.com", "رضا کریمی", "user", "فروش اینترنتی", "09120000003")
        maryam = await user("maryam@farazhonar.com", "مریم احمدی", "user", "فروش سازمانی", "09120000004")
        ali = await user("ali@farazhonar.com", "علی رضایی", "user", "فقط موارد خودم", "09120000005")

        for tname, mgr, members, desc in [
            ("تیم فروش اینترنتی", sara, [(sara, 2), (reza, 1)], "پیگیری سفارش‌های سایت و بازارها"),
            ("تیم فروش سازمانی", javad, [(javad, 1), (maryam, 1)], "هدایای سازمانی و مشتریان B2B"),
        ]:
            t = (await session.execute(select(Team).where(Team.name == tname))).scalar_one_or_none()
            if t is None:
                t = Team(name=tname, manager_user_id=mgr.id, description=desc)
                session.add(t)
                await session.flush()
                for u, w in members:
                    session.add(TeamMember(team_id=t.id, user_id=u.id, weight=w))

        for jy in (1405, 1406):
            for m, d, title in FIXED_HOLIDAYS:
                day = from_jalali(jy, m, d)
                if (await session.execute(select(Holiday).where(Holiday.day == day))).first() is None:
                    session.add(Holiday(day=day, title=title))

        await seed_people(session, owner, javad, sara, reza, maryam)
        await seed_pipelines(session, owner, javad, sara, reza, maryam)
        await seed_activities(session, owner, javad, sara, reza, maryam)
        await seed_billing(session, owner, javad, sara, reza, maryam)
        await seed_sms(session, owner, javad, sara, reza, maryam)
        await seed_cadences(session)
        await seed_sync_sources(session)
        await seed_club(session)
        await seed_part11(session, owner, javad, sara)
        await seed_analytics(session)
        await seed_acquisition(session, owner, javad, sara)
        await seed_notes(session, owner, javad, sara)
        await seed_connectors(session, owner, javad)

        if not owner.settings.get("demo_seeded"):
            await notify(session, owner, "system", "به Faraz CRM خوش آمدید", "بخش ۱ (کاربران، دسترسی‌ها و موتورهای مشترک) آماده است.")
            await notify(session, owner, "security", "سه بار ورود ناموفق برای ali@farazhonar.com",
                         "نمونه اعلان امنیتی", link="/settings/audit")
            await notify(session, owner, "mention", "جواد ترک ترابی از شما نام برد", "نمونه اعلان مهم", important=True)
            owner.settings = {**owner.settings, "demo_seeded": True}
        await session.commit()
    await seed_second_company(s.seed_owner_email)
    print("seed done — owner:", s.seed_owner_email, "| demo users password:", "(see docs/demo.md)")


SECOND_TENANT_ID = uuid.UUID("00000000-0000-0000-0000-000000000002")


async def seed_second_company(owner_email: str):
    """A second, independent tenant that shares the owner's email, purely so «تغییر شرکت» (company switch) has
    somewhere real to switch to in the demo: its own tenant row, its own owner role, and one lightweight branch
    of data, kept deliberately small since this feature's own data is the switcher itself, not this tenant."""
    tok = set_tenant(SECOND_TENANT_ID)
    try:
        async with sessionmaker()() as session:
            if await session.get(Tenant, SECOND_TENANT_ID) is not None:
                return
            session.add(Tenant(id=SECOND_TENANT_ID, name="فراز هنر - دفتر مشهد"))
            await session.flush()
            await ensure_sequences(session)
            roles = await svc.seed_roles(session)
            await svc.get_security(session)
            owner2 = await svc.create_user(session, owner_email, "عرفان اعتصامی", "ChangeMe!2026-branch2",
                                           roles["owner"], None)
            await notify(session, owner2, "system", "خوش آمدید به دفتر مشهد",
                        "این یک شرکت نمایشی جداگانه است تا «تغییر شرکت» را امتحان کنید؛ داده‌هایش مستقل از دفتر اصلی است.")
            await session.commit()
    finally:
        tok.var.reset(tok)


PERSON_GROUPS = ["سفارشات اینترنتی", "باشگاه مشتریان", "بانک‌ها", "پرسنل فرازهنر", "دانشگاه", "سفارشات حضوری",
                 "سفارشات سازمانی", "صنعت فولاد", "فرهنگ و هنر", "گفتینو", "نمایشگاه الکامپ"]
COMPANY_GROUPS = ["مشتریان سازمانی", "بانک‌ها", "دانشگاه", "صنعت فولاد"]


async def seed_people(session, owner, javad, sara, reza, maryam):
    """Module 3 demo data (idempotent): groups, the Digikala placeholder person, companies,
    people (incl. a Finglish marketplace name, a shared family phone and two near-duplicates)."""
    from app.modules.people import service as ps
    from app.modules.people.models import ContactGroup, Person
    groups = {}
    for entity, names in (("person", PERSON_GROUPS), ("company", COMPANY_GROUPS)):
        for i, n in enumerate(names):
            g = (await session.execute(select(ContactGroup).where(ContactGroup.entity == entity,
                                                                  ContactGroup.name == n))).scalar_one_or_none()
            if g is None:
                g = ContactGroup(entity=entity, name=n, sort=i)
                session.add(g)
                await session.flush()
            groups[(entity, n)] = g.id
    await ps.get_system_person(session, "digikala_fbd")
    if owner.settings.get("people_seeded"):
        return
    P, A, L = ps.PhoneIn, ps.AddressIn, ps.CompanyLinkIn
    comp = {}
    for name, ind, city, owner_u, nid, grp, tel in [
        ("بانک ملت - اداره کل اصفهان", "بانکداری", "اصفهان", javad, "10100834460", "بانک‌ها", "03132220001"),
        ("فولاد مبارکه", "فولاد", "مبارکه", javad, "10260289498", "صنعت فولاد", "03152730002"),
        ("دانشگاه اصفهان", "آموزش عالی", "اصفهان", maryam, "14000190351", "دانشگاه", "03137930003"),
        ("گالری نقش جهان", "صنایع دستی", "اصفهان", sara, None, "مشتریان سازمانی", "03132210004"),
    ]:
        c, _, _ = await ps.create_company(session, name=name, industry=ind, owner_id=owner_u.id,
                                          created_by=owner.id, national_id=nid, source="seed",
                                          addresses=[A(province="اصفهان", city=city)],
                                          phones=[P(tel, "phone")],
                                          group_ids=[groups[("company", grp)]])
        comp[name] = c
    people = [
        ("مریم", "احمدی", "09121234567", "maryam.ahmadi@example.com", sara, ["سفارشات اینترنتی", "باشگاه مشتریان"],
         "تهران", None, True),
        ("علی", "رضایی", "09131112233", None, reza, ["سفارشات اینترنتی"], "اصفهان", None, False),
        ("Mohammad", "Karimi", "09351234567", None, reza, ["سفارشات اینترنتی"], "شیراز", None, False),
        ("زهرا", "موسوی", "09139876543", "z.mousavi@example.com", javad, ["سفارشات سازمانی"], "اصفهان",
         ("بانک ملت - اداره کل اصفهان", "مدیر روابط عمومی"), True),
        ("حسین", "نجفی", "09133334444", None, javad, ["صنعت فولاد", "سفارشات سازمانی"], "مبارکه",
         ("فولاد مبارکه", "کارشناس خرید"), False),
        ("سارا", "کاظمی", "09125556677", None, maryam, ["دانشگاه"], "اصفهان", ("دانشگاه اصفهان", "معاون اداری"), False),
        ("نرگس", "طاهری", "09127778899", None, sara, ["سفارشات حضوری", "باشگاه مشتریان"], "اصفهان", None, False),
        ("رضا", "امینی", "09124445566", None, sara, ["نمایشگاه الکامپ"], "تهران", None, False),
        ("فاطمه", "صادقی", "09361239876", "f.sadeghi@example.com", reza, ["فرهنگ و هنر"], "کاشان",
         ("گالری نقش جهان", "مدیر گالری"), True),
        ("امیر", "حسینی", "09102223344", None, sara, ["گفتینو"], "تهران", None, False),
    ]
    made = {}
    for first, last, mob, email, own, grps, city, link, vip in people:
        p, _, _ = await ps.create_person(
            session, first_name=first, last_name=last, phones=[P(mob)], emails=[email] if email else [],
            addresses=[A(city=city, province="اصفهان" if city in ("اصفهان", "کاشان", "مبارکه") else None)],
            group_ids=[groups[("person", g)] for g in grps], owner_id=own.id, created_by=owner.id, source="seed",
            vip=vip, companies=[L(comp[link[0]].id, link[1], True)] if link else [])
        made[(first, last)] = p
    # family phone shared by mother and son (confirmed on create => flagged shared)
    await ps.create_person(session, first_name="محسن", last_name="رضایی", phones=[P("09131112233")],
                           addresses=[A(city="اصفهان")], owner_id=reza.id, created_by=owner.id, force=True)
    # near-duplicate of «مریم احمدی» typed differently by a marketplace => merge candidate
    await ps.create_person(session, first_name="مريم", last_name="احمدي", phones=[P("09901234567")],
                           addresses=[A(city="تهران")], owner_id=sara.id, created_by=owner.id, source="seed")
    await ps.set_followup(session, "person", made[("زهرا", "موسوی")].id, "monthly", javad.id)
    await ps.set_followup(session, "company", comp["فولاد مبارکه"].id, "quarterly", javad.id)
    await ps.refresh_stats(session)
    owner.settings = {**owner.settings, "people_seeded": True}


# Didar's pipelines at Farazhonar (DIDAR_FEATURES.md). Stage lists for سفارشات and سرنخ تازه are
# Didar's; the others are reasonable defaults (DECISIONS.md) the owner edits in the pipeline editor.
# (name, emoji, probability, stagnant_days, rotten_days, is_final)
DEAL_PIPELINES = [
    ("سفارشات", True, 10, [
        ("مشتری جدید", "🆕", 10, 2, None, False), ("اکسپرس", "⚡", 20, 1, None, False),
        ("درحال بررسی", "🔍", 30, 3, None, False), ("درحال هماهنگی", "📞", 40, 3, None, False),
        ("کالا", "📦", 50, 5, None, False), ("بسته‌بندی", "🎁", 70, 2, None, False),
        ("آماده ارسال", "✅", 80, 2, None, False), ("ارسال", "🚚", 90, 5, None, False),
        ("تحویل", "🏁", 100, None, None, True)]),
    ("تیم فروش", True, 21, [
        ("سرنخ واجد شرایط", "🎯", 10, 7, 14, False), ("تماس اولیه", "☎️", 20, 7, 14, False),
        ("ارسال پیش‌فاکتور", "📄", 40, 10, 21, False), ("مذاکره", "🤝", 60, 10, 21, False),
        ("قرارداد", "✍️", 90, 7, 14, True)]),
    ("باشگاه اینترنتی", False, 30, [
        ("عضو جدید", "🌱", 0, None, None, False), ("خرید اول", "🛒", 0, 30, None, False),
        ("خرید دوم", "🔁", 0, 60, None, False), ("مشتری وفادار", "💎", 0, None, None, True)]),
    ("باشگاه سازمانی", False, 60, [
        ("عضو جدید", "🌱", 0, None, None, False), ("خرید اول", "🛒", 0, 60, None, False),
        ("قرارداد سالانه", "📑", 0, None, None, True)]),
    ("باشگاه حضوری", False, 30, [
        ("عضو جدید", "🌱", 0, None, None, False), ("خرید اول", "🛒", 0, 30, None, False),
        ("مشتری وفادار", "💎", 0, None, None, True)]),
    ("فعال‌سازی گارانتی", False, None, [
        ("درخواست جدید", "📥", 0, 2, None, False), ("بررسی مدارک", "🔍", 0, 3, None, False),
        ("فعال شد", "🛡️", 0, None, None, True)]),
    ("دریافت کاتالوگ", True, 14, [
        ("درخواست کاتالوگ", "📥", 10, 2, None, False), ("ارسال کاتالوگ", "📘", 20, 3, None, False),
        ("پیگیری", "📞", 40, 7, None, False), ("علاقه‌مند به خرید", "⭐", 60, None, None, True)]),
]
CASE_PIPELINES = [
    ("سرنخ تازه", False, 7, [
        ("سرنخ اولیه", "🌱", 0, 2, None, False), ("درحال تماس", "📞", 0, 3, None, False),
        ("تماس گرفته شد", "☑️", 0, 5, None, False), ("معامله ایجاد شد", "🤝", 0, None, None, True),
        ("سرنخ مهم", "⭐", 0, 3, None, False)]),
    ("تسویه فاکتورهای سازمانی", False, 30, [
        ("فاکتور صادر شد", "🧾", 0, 7, None, False), ("ارسال به امور مالی", "📤", 0, 14, None, False),
        ("در انتظار پرداخت", "⏳", 0, 21, None, False), ("تسویه شد", "✅", 0, None, None, True)]),
]


async def seed_pipelines(session, owner, javad, sara, reza, maryam):
    """Module 4 demo data (idempotent): lookups, Didar's pipelines and demo deals and cases."""
    from datetime import timedelta
    from app.core.base import utcnow
    from app.modules.people.models import Company, Person
    from app.modules.pipelines import service as pv
    from app.modules.pipelines.models import LostReason, Pipeline, Source, Tag
    from app.shared.jalali import tehran_today
    await pv.ensure_lookups(session)
    if owner.settings.get("pipelines_seeded"):
        return
    pls = {}
    for kind, defs in (("deal", DEAL_PIPELINES), ("case", CASE_PIPELINES)):
        for name, use_prob, rot, stages in defs:
            ex = (await session.execute(select(Pipeline).where(Pipeline.kind == kind, Pipeline.name == name))
                  ).scalar_one_or_none()
            if ex is None:
                ex = await pv.save_pipeline(session, kind=kind, name=name, use_probability=use_prob,
                                            global_rotten_days=rot, stages_in=[
                                                pv.StageIn(name=n, emoji=e, default_probability=p, stagnant_days=sd,
                                                           rotten_days=rd, is_final=f)
                                                for n, e, p, sd, rd, f in stages])
            pls[name] = {s.name: s for s in await pv.stages(session, ex.id)}
    person = {p.display_name: p for p in (await session.execute(select(Person))).scalars()}
    comp = {c.name: c for c in (await session.execute(select(Company))).scalars()}
    tag = {t.name: t.id for t in (await session.execute(select(Tag))).scalars()}
    src = {s.name: s.id for s in (await session.execute(select(Source))).scalars()}
    reasons = {r.name: r.id for r in (await session.execute(select(LostReason))).scalars()}
    today, now = tehran_today(), utcnow()

    async def deal(pipe, stage, title, who, owner_u, amount=None, lines=None, days_old=0, tags=(), source=None,
                   close_in=None, company=None, ext=None):
        it, _ = await pv.create_item(
            session, kind="deal", title=title, stage_id=pls[pipe][stage].id, person_id=person[who].id if who else None,
            company_id=comp[company].id if company else None, owner_id=owner_u.id, amount=amount, lines=lines,
            tags=[tag[t] for t in tags], source_id=src.get(source), external_ref=ext,
            expected_close_date=today + timedelta(days=close_in) if close_in is not None else None)
        if days_old:
            it.created_at = it.stage_entered_at = now - timedelta(days=days_old)
            await pv.recompute_health(session, it)
        return it

    L = lambda t, q, p: {"title": t, "qty": q, "unit_price": p}  # noqa: E731
    await deal("سفارشات", "مشتری جدید", "سفارش اینترنتی #۴۸۲۱", "مریم احمدی", sara,
               lines=[L("تابلو فیروزه‌کوبی ۳۰×۴۰", 1, 48_000_000), L("بشقاب میناکاری ۲۰ سانتی", 2, 9_500_000)],
               source="سایت فرازهنر", tags=["هدیه"], ext="woo-4821")
    await deal("سفارشات", "اکسپرس", "سفارش دیجی‌کالا ۹۸۳۴۵۶۱", "سفارشات انبار دیجی‌کالا", reza,
               lines=[L("گلدان قلم‌زنی مس", 3, 6_200_000)], source="دیجی‌کالا", tags=["اکسپرس"], ext="dk-9834561")
    await deal("سفارشات", "درحال هماهنگی", "سفارش باسلام - علی رضایی", "علی رضایی", reza,
               lines=[L("جعبه خاتم‌کاری", 1, 12_000_000)], source="باسلام", days_old=5)
    await deal("سفارشات", "بسته‌بندی", "سفارش حضوری نرگس طاهری", "نرگس طاهری", sara, amount=27_500_000,
               days_old=1)
    await deal("سفارشات", "ارسال", "سفارش اسنپ‌شاپ ۷۷۲۱", "محمد کریمی", reza,
               lines=[L("قاب عکس منبت", 2, 4_800_000)], source="اسنپ‌شاپ", days_old=7)
    await deal("تیم فروش", "سرنخ واجد شرایط", "هدایای نوروزی بانک ملت", "زهرا موسوی", javad,
               amount=850_000_000, company="بانک ملت - اداره کل اصفهان", tags=["سازمانی", "فوری"],
               source="معرفی مشتری", close_in=20)
    await deal("تیم فروش", "ارسال پیش‌فاکتور", "تندیس‌های همایش فولاد مبارکه", "حسین نجفی", javad,
               amount=1_200_000_000, company="فولاد مبارکه", tags=["سازمانی"], source="نمایشگاه", close_in=45,
               days_old=12)
    await deal("تیم فروش", "مذاکره", "هدیه اساتید دانشگاه اصفهان", "سارا کاظمی", maryam, amount=320_000_000,
               company="دانشگاه اصفهان", tags=["سازمانی"], close_in=75)
    await deal("تیم فروش", "تماس اولیه", "تجهیز گالری نقش جهان", "فاطمه صادقی", sara, amount=95_000_000,
               company="گالری نقش جهان", days_old=25)                        # rotten: 25 days without activity
    await deal("تیم فروش", "مذاکره", "پکیج هدیه کارکنان گفتینو", "امیر حسینی", sara, amount=140_000_000)
    won = await deal("تیم فروش", "قرارداد", "سفارش سالانه بانک ملت ۱۴۰۴", "زهرا موسوی", javad, amount=640_000_000,
                     company="بانک ملت - اداره کل اصفهان", tags=["سازمانی", "مشتری قدیمی"])
    await pv.mark_won(session, won)
    lost = await deal("تیم فروش", "ارسال پیش‌فاکتور", "هدایای نمایشگاه الکامپ", "رضا امینی", sara,
                      amount=210_000_000, source="نمایشگاه")
    await pv.mark_lost(session, lost, reasons["قیمت بالا"], "پیشنهاد رقیب ۱۵٪ ارزان‌تر بود")
    await deal("دریافت کاتالوگ", "ارسال کاتالوگ", "کاتالوگ هدایای سازمانی - گفتینو", "امیر حسینی", sara,
               amount=60_000_000, source="گوگل", close_in=35)
    await deal("فعال‌سازی گارانتی", "درخواست جدید", "گارانتی تابلو فیروزه‌کوبی", "مریم احمدی", sara)
    await deal("باشگاه اینترنتی", "خرید اول", "عضویت باشگاه - مریم احمدی", "مریم احمدی", sara)

    async def case(pipe, stage, title, who, owner_u, company=None, tags=()):
        it, _ = await pv.create_item(session, kind="case", title=title, stage_id=pls[pipe][stage].id,
                                     person_id=person[who].id if who else None, owner_id=owner_u.id,
                                     company_id=comp[company].id if company else None, tags=[tag[t] for t in tags])
        return it
    await case("سرنخ تازه", "سرنخ اولیه", "تماس ورودی - رضا امینی", "رضا امینی", sara)
    await case("سرنخ تازه", "سرنخ مهم", "درخواست کاتالوگ فولاد مبارکه", "حسین نجفی", javad, "فولاد مبارکه",
               ["سازمانی"])
    lead = await case("سرنخ تازه", "تماس گرفته شد", "سرنخ نمایشگاه - امیر حسینی", "امیر حسینی", sara)
    await pv.convert_case_to_deal(session, lead, (await session.get(Pipeline, pls["تیم فروش"]["تماس اولیه"]
                                                                   .pipeline_id)).id)
    await case("تسویه فاکتورهای سازمانی", "در انتظار پرداخت", "تسویه فاکتور ۱۰۲ بانک ملت", "زهرا موسوی", javad,
               "بانک ملت - اداره کل اصفهان")
    owner.settings = {**owner.settings, "pipelines_seeded": True}


# SPEC 5.1: the 13 Farazhonar activity types (name, default minutes, icon, color, is_contact, outcomes)
ACTIVITY_TYPES = [
    ("تماس جدید", 5, "phone", "#0ea5e9", True, ["answered", "no_answer", "busy", "wrong_number"]),
    ("تماس پیگیری", 5, "phone-forwarded", "#0284c7", True, ["answered", "no_answer", "busy"]),
    ("جلسه", 120, "users", "#7c3aed", True, []),
    ("ارسال کاتالوگ", 10, "book-open", "#0d9488", False, []),
    ("ارسال پیام", 5, "message-circle", "#16a34a", True, []),
    ("ارسال پیش‌فاکتور", 0, "file-text", "#ca8a04", False, []),
    ("پیگیری واریزی", 0, "wallet", "#d97706", False, []),
    ("ارسال محصول", 0, "truck", "#ea580c", False, []),
    ("پیامک ۱", 0, "message-square", "#64748b", False, []),
    ("پیامک ۲", 0, "message-square", "#64748b", False, []),
    ("تماس بی‌پاسخ", 5, "phone-missed", "#dc2626", False, []),
    ("پیامک ۳", 0, "message-square", "#64748b", False, []),
    ("تماس رضایت", 0, "smile", "#db2777", True, ["answered", "no_answer"]),
]
CANNED_NOTES = [
    ("مشتری پاسخ نداد", "مشتری پاسخ نداد، دوباره تماس گرفته شود.", "تماس جدید"),
    ("پیش‌فاکتور ارسال شد", "پیش‌فاکتور در واتساپ برای مشتری ارسال شد.", "ارسال پیش‌فاکتور"),
    ("کاتالوگ ارسال شد", "کاتالوگ محصولات سازمانی ارسال شد و منتظر انتخاب مشتری هستیم.", "ارسال کاتالوگ"),
]


async def ensure_activity_types(session):
    from app.modules.activities.models import ActivityType, CannedNote
    types = {}
    for i, (name, mins, icon, color, contact, outcomes) in enumerate(ACTIVITY_TYPES):
        t = (await session.execute(select(ActivityType).where(ActivityType.name == name))).scalar_one_or_none()
        if t is None:
            t = ActivityType(name=name, default_duration_min=mins, icon=icon, color=color, is_contact=contact,
                             outcomes=outcomes, order=i)
            session.add(t)
        types[name] = t
    await session.flush()
    for title, body, tname in CANNED_NOTES:
        if (await session.execute(select(CannedNote).where(CannedNote.title == title))).first() is None:
            session.add(CannedNote(title=title, body=body, activity_type_id=types[tname].id))
    return types


async def seed_activities(session, owner, javad, sara, reza, maryam):
    """Module 5 demo data (idempotent): types, canned notes and activities that show every
    health state: overdue, today, tomorrow, done, recurring, chronic postpones and items
    without a next activity."""
    from datetime import time, timedelta
    from app.core.base import utcnow
    from app.modules.activities import service as av
    from app.modules.people.models import Person
    from app.modules.people import service as people_svc
    from app.modules.pipelines import service as pv
    from app.modules.pipelines.models import PipelineItem
    from app.shared.jalali import tehran_today
    types = await ensure_activity_types(session)
    if owner.settings.get("activities_seeded"):
        return
    today = tehran_today()
    items = {it.title: it for it in (await session.execute(select(PipelineItem))).scalars().all()}

    async def act(tname, title, who, days, at=None, item=None, done=False, result=None, desc=None, **kw):
        it = items.get(item) if item else None
        a = await av.create_activity(
            session, user=who, type_id=types[tname].id, title=title, due_date=today + timedelta(days=days),
            due_time=time(*at) if at else None, item_id=it.id if it else None,
            person_id=it.person_id if it else kw.pop("person_id", None), description=desc, **kw)
        if done:
            await av.complete(session, a, who, result=result or "انجام شد", outcome=kw.get("outcome"))
        return a

    # done history
    await act("تماس جدید", "تماس اول با بانک ملت", javad, -6, (10, 0), "هدایای نوروزی بانک ملت", done=True,
              result="نیاز به ۳۰۰ هدیه نوروزی دارند، کاتالوگ خواستند")
    await act("ارسال کاتالوگ", "ارسال کاتالوگ نوروزی", javad, -5, None, "هدایای نوروزی بانک ملت", done=True)
    await act("ارسال پیش‌فاکتور", "ارسال پیش‌فاکتور تندیس‌ها", javad, -8, (11, 30), "تندیس‌های همایش فولاد مبارکه",
              done=True, result="پیش‌فاکتور ۱٫۲ میلیارد ارسال شد")
    await act("ارسال محصول", "تحویل به پست", reza, -1, (16, 0), "سفارش اسنپ‌شاپ ۷۷۲۱", done=True)
    # overdue
    await act("تماس پیگیری", "پیگیری پیش‌فاکتور فولاد", javad, -2, (10, 0), "تندیس‌های همایش فولاد مبارکه")
    await act("پیگیری واریزی", "پیگیری واریز بیعانه", sara, -1, None, "سفارش حضوری نرگس طاهری")
    # today (with and without time)
    await act("جلسه", "جلسه حضوری با بانک ملت", javad, 0, (11, 0), "هدایای نوروزی بانک ملت",
              reminders=[{"offset_min": 30, "channel": "inapp"}])
    await act("تماس پیگیری", "هماهنگی بسته‌بندی باسلام", reza, 0, (14, 30), "سفارش باسلام - علی رضایی")
    await act("ارسال پیام", "ارسال عکس نمونه‌کارها", sara, 0, None, "پکیج هدیه کارکنان گفتینو")
    await act("تماس جدید", "تماس با سرنخ ورودی", owner, 0, (9, 30), "تماس ورودی - رضا امینی")
    await act("ارسال محصول", "ارسال سفارش دیجی‌کالا", owner, 0, (13, 0), "سفارش دیجی‌کالا ۹۸۳۴۵۶۱")
    # later
    await act("ارسال پیش‌فاکتور", "پیش‌فاکتور هدیه اساتید", maryam, 1, (10, 0), "هدیه اساتید دانشگاه اصفهان")
    await act("ارسال کاتالوگ", "کاتالوگ گفتینو", sara, 3, None, "کاتالوگ هدایای سازمانی - گفتینو")
    await act("تماس پیگیری", "پیگیری درخواست کاتالوگ", owner, 2, (10, 0), "درخواست کاتالوگ فولاد مبارکه")
    # chronic delay
    chronic = await act("تماس پیگیری", "پیگیری گارانتی تابلو", sara, 0, (12, 0), "گارانتی تابلو فیروزه‌کوبی")
    for _ in range(3):
        await av.postpone(session, chronic, "1d", sara)
    # recurring: weekly team check on Saturdays and Tuesdays
    await act("جلسه", "جلسه هفتگی تیم فروش", owner, 0, (8, 30), recurrence_rule="FREQ=WEEKLY;BYDAY=SA,TU",
              requires_result=True)
    # periodic follow-up of a person (Module 3) becomes a planned activity
    p = (await session.execute(select(Person).where(Person.display_name == "زهرا موسوی"))).scalar_one_or_none()
    if p is not None:
        rule = await people_svc.set_followup(session, "person", p.id, "monthly", owner_id=javad.id,
                                            activity_type_id=types["تماس پیگیری"].id)
        await av.sync_followup_activity(session, rule)
    # notes
    it = items.get("هدایای نوروزی بانک ملت")
    if it is not None:
        await av.add_note(session, javad, "مشتری روی بسته‌بندی سفارشی تاکید دارد #بسته_بندی", item_id=it.id,
                          person_id=it.person_id, mentions=[owner.id])
    await pv.recompute_all_health(session)
    owner.settings = {**owner.settings, "activities_seeded": True}


async def seed_acquisition(session, owner, javad, sara):
    """Owner demo for customer acquisition: booking links with bookings, an exhibition with leads, B2B occasions,
    caller ID switched on with a few calls (idempotent)."""
    from datetime import timedelta
    from app.modules.acquisition import service as acq
    from app.modules.acquisition.models import BookingPage, CallEvent, CaptureEvent, OccasionReminder
    from app.modules.integrations import settings as modset
    from app.modules.people.models import ContactGroup
    from app.modules.pipelines.models import Pipeline
    if (await session.execute(select(BookingPage).where(BookingPage.slug == "erfan"))).first() is not None:
        return
    full = {"5": [["09:00", "13:00"], ["14:00", "18:00"]], "6": [["09:00", "13:00"], ["14:00", "18:00"]], "0": [["09:00", "13:00"], ["14:00", "18:00"]],
            "1": [["09:00", "13:00"], ["14:00", "18:00"]], "2": [["09:00", "13:00"], ["14:00", "18:00"]], "3": [["09:00", "13:00"]], "4": []}
    p1 = BookingPage(user_id=owner.id, slug="erfan", title="مشاوره هدایای سازمانی", duration_min=30, buffer_min=10, horizon_days=14,
                     min_notice_hours=2, weekly=full, location="دفتر فرازهنر، اصفهان",
                     intro="برای انتخاب هدیه سازمانی، یک جلسه کوتاه رزرو کنید.",
                     confirmation_sms="{name} عزیز، جلسه شما {date} ساعت {time} ثبت شد. فرازهنر")
    p2 = BookingPage(user_id=javad.id, slug="javad", title="جلسه حضوری فروش سازمانی", duration_min=45, horizon_days=10, min_notice_hours=4,
                     weekly=full, location="دفتر تهران")
    session.add_all([p1, p2])
    await session.flush()
    now = acq.utcnow()
    for page, name, mobile, note, pick in [(p1, "کامران نیکو", "09131112233", "هدیه نوروزی برای ۸۰ نفر", (1, 2)),
                                           (p1, "الهام صدری", "09125556677", "پک هدیه پایان سال", (2, 4)),
                                           (p2, "مهدی فرهادی", "09367778899", None, (1, 1))]:
        days = await acq.free_slots(session, page, now)
        if len(days) > pick[0] and len(days[pick[0]]["slots"]) > pick[1]:
            await acq.book(session, page, start_iso=days[pick[0]]["slots"][pick[1]]["start"], name=name, mobile=mobile, note=note, now=now)
    lead_pl = (await session.execute(select(Pipeline).where(Pipeline.name == "سرنخ تازه"))).scalar_one_or_none()
    grp = (await session.execute(select(ContactGroup).where(ContactGroup.name == "نمایشگاه الکامپ"))).scalar_one_or_none()
    ev = CaptureEvent(name="نمایشگاه صنایع دستی تهران", slug="expo-tehran", place="مصلی تهران، سالن ۸", starts_on=now.date() - timedelta(days=2),
                      ends_on=now.date() + timedelta(days=3), pipeline_id=lead_pl.id if lead_pl else None, owner_id=sara.id,
                      group_id=grp.id if grp else None, interests=["خاتم‌کاری", "مینا‌کاری", "هدیه سازمانی", "تابلو"],
                      welcome_sms="{name} عزیز، از بازدید شما از غرفه فرازهنر در {event} ممنونیم.")
    session.add(ev)
    await session.flush()
    for d, by in [({"first_name": "نازنین", "last_name": "رحیمی", "mobile": "09123334455", "company": "بانک سپه", "rating": "hot",
                    "interests": ["هدیه سازمانی"], "note": "برای ۲۰۰ نفر کارمند، فروردین"}, sara),
                  ({"first_name": "سعید", "last_name": "کاظمی", "mobile": "09351239876", "rating": "warm", "interests": ["خاتم‌کاری"]}, sara),
                  ({"first_name": "مهسا", "last_name": "نوری", "mobile": "09196667788", "rating": "cold", "interests": ["تابلو"]}, javad),
                  ({"name": "پویا شریفی", "mobile": "09171234567", "interests": ["مینا‌کاری"]}, None)]:
        await acq.capture(session, ev, d, user=by)
    corp = (await session.execute(select(ContactGroup).where(ContactGroup.entity == "company", ContactGroup.name == "مشتریان سازمانی"))).scalar_one_or_none()
    for name, m, dd, lead in acq.DEFAULT_OCCASIONS:
        session.add(OccasionReminder(name=name, jmonth=m, jday=dd, lead_days=lead, entity="company",
                                     group_ids=[corp.id] if corp else [], fallback_owner_id=javad.id, active=True))
    await session.flush()
    await acq.run_occasions(session)
    await modset.put(session, "telephony", {"enabled": True, "extensions": {"101": str(owner.id), "102": str(javad.id)}, "popup_unmapped": True})
    await acq.ensure_token(session)
    for caller, ext, st in [("09124445566", "101", "answered"), ("09131112233", "101", "missed"), ("02133334444", "102", "answered")]:
        ev_ = await acq.incoming_call(session, caller=caller, extension=ext, status=st)
        ev_.created_at = now - timedelta(hours=3)
    await session.flush()


async def seed_notes(session, owner, javad, sara):
    """Owner demo for the notes center: a few notes on deals and people with the payment hashtags Didar users keep."""
    from app.modules.activities import service as av
    from app.modules.activities.models import Hashtag, Note
    from app.modules.people.models import Person
    from app.modules.pipelines.models import PipelineItem
    if (await session.execute(select(Note).where(Note.body.like("%#قسطی%")))).first() is not None:
        return
    for name in ("قسطی", "نقدی", "چکی", "بسته_بندی", "فوری"):
        if (await session.execute(select(Hashtag).where(Hashtag.name == name))).first() is None:
            session.add(Hashtag(name=name))
    await session.flush()
    items = (await session.execute(select(PipelineItem).where(PipelineItem.kind == "deal").limit(5))).scalars().all()
    people = (await session.execute(select(Person).limit(3))).scalars().all()
    texts = [(javad, "پیش‌پرداخت ۳۰٪ و مابقی #قسطی در سه ماه؛ مدیر خرید موافقت کرد."), (sara, "مشتری #نقدی پرداخت می‌کند، ارسال #فوری تا پنجشنبه."),
             (owner, "چک سه‌ماهه گرفته شد #چکی؛ سررسید را در تقویم بگذارید."), (javad, "نمونه بسته‌بندی را عکس گرفتم و فرستادم #بسته_بندی"),
             (sara, "پیگیری بعد از نمایشگاه: علاقه‌مند به پک هدیه نوروزی است.")]
    for i, (u, t) in enumerate(texts):
        if i < len(items):
            await av.add_note(session, u, t, item_id=items[i].id, person_id=items[i].person_id)
        elif people:
            await av.add_note(session, u, t, person_id=people[i % len(people)].id)
    await session.flush()


async def seed_connectors(session, owner, javad):
    """Owner demo: the website assistant switched on with real FAQ and two finished conversations (one became a lead)."""
    from app.modules.acquisition import aida
    from app.modules.acquisition.models import ChatSession
    from app.modules.integrations import settings as modset
    from app.modules.pipelines.models import Pipeline
    if (await session.execute(select(ChatSession))).first() is not None:
        return
    pl = (await session.execute(select(Pipeline).where(Pipeline.name == "سرنخ‌های وب‌سایت"))).scalar_one_or_none()
    await modset.put(session, "aida", {
        "enabled": True, "pipeline_id": str(pl.id) if pl else "", "owner_id": str(javad.id), "notify_user_ids": [str(owner.id)],
        "about": "فرازهنر تولیدکننده‌ی صنایع دستی اصفهان (خاتم، میناکاری، قلمزنی، فیروزه‌کوبی) و هدایای سازمانی با لوگوی مشتری است.",
        "faq": [{"q": "هزینه ارسال به شهرهای دیگر", "a": "ارسال با پست پیشتاز به سراسر ایران است و برای خرید بالای ۵ میلیون تومان رایگان است."},
                {"q": "هدیه سازمانی با لوگو دارید", "a": "بله؛ پک‌های هدیه سازمانی با حک لوگو از ۲۰ عدد به بالا ساخته می‌شود."},
                {"q": "زمان تحویل سفارش", "a": "کالاهای موجود ۲ تا ۴ روز کاری و سفارش‌های سازمانی ۱۰ تا ۱۵ روز کاری تحویل می‌شوند."},
                {"q": "گارانتی و مرجوعی", "a": "همه‌ی محصولات ۷ روز مهلت مرجوعی و گارانتی اصالت دارند."}]})
    c = await aida.start(session, "https://farazhonar.com/corporate-gifts", None)
    await aida.message(session, c, "سلام، برای هدیه نوروزی کارکنان با لوگو کار می‌کنید؟")
    await aida.message(session, c, "زمان تحویل چقدره؟")
    await aida.message(session, c, "نیلوفر احمدی ۰۹۱۳۵۵۵۴۴۳۳")
    c2 = await aida.start(session, "https://farazhonar.com/khatam", None)
    await aida.message(session, c2, "هزینه ارسال به شیراز چقدر است؟")
    await session.flush()


if __name__ == "__main__":
    asyncio.run(seed())
