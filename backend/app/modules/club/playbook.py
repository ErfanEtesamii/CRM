"""The club plan from the «باشگاه مشتریان» document, applied to the live program.

Run once after `alembic upgrade head`:  python -m app.modules.club.playbook
Also reachable from the club plan page. Safe to repeat: a second run changes nothing, and settings already
edited in the UI are kept. Sends no SMS.
Amounts in the document are Toman; the database stores Rials.
"""
import asyncio

from sqlalchemy import select

from app.modules.club import service as svc
from app.modules.club.models import ClubCampaign, ClubMember, ClubTier

VERSION = 2
MT = 10_000_000          # one million Toman, in Rials

B2B_TIERS = [("همراه", 0, 1, "#64748b"), ("همکار", 50 * MT, 2, "#0ea5e9"), ("شریک سازمانی", 150 * MT, 4, "#eab308"),
             ("VIP (قرارداد)", 300 * MT + 1, 6, "#7c3aed")]

OFFERS = {
    "b2b": ["اولویت در موجودی خاص", "ارسال نمونه قبل از خرید عمده", "پیشنهاد اختصاصی قبل از انتشار در سایت", "مشاور اختصاصی سازمان‌ها",
            "یادآوری مناسبت‌ها", "طراحی اختصاصی کارت، بسته یا پیام تبریک", "قفل قیمت تا تاریخ مشخص", "ارسال رایگان", "ارتقای بسته‌بندی",
            "افزودن آیتم هدیه", "شرایط پرداخت منعطف", "اعتبار تکرار خرید (کارت اعتباری)", "نامه‌ی تشکر مدیرعامل (ویدئو یا صوت)",
            "پک منحصربه‌فرد سازمان", "تخفیف خوش‌آمدگویی", "لیبل رایگان", "هدیه‌ی تولد", "کارت خوش‌آمدگویی دیجیتال",
            "معرفی سازمان در فضای مجازی به‌عنوان حامی مددجویان", "هدیه‌ی ویژه‌ی مسئول خرید با کارت شخصی"],
    "online": ["کد تخفیف خرید بعدی (زمان‌دار)", "هدیه‌ی کوچک داخل بسته", "ارسال رایگان خرید بعدی", "امتیاز دوبرابر خرید دوم",
               "بسته‌بندی ویژه‌ی باشگاه", "کارت تشکر داخل بسته", "قرعه‌کشی ماهانه"],
    "in_person": ["هدیه‌ی کوچک (مثل سرکلیدی)", "دعوت به رویداد یلدا و نوروز", "کارت تشکر دست‌نویس", "گفتن داستان محصول",
                  "امتیاز دوبرابر در روزهای خاص", "تخفیف خرید بعدی حضوری", "امتیاز قابل تبدیل به هدیه"],
}

SETTINGS = {
    "online_next_percent": 5, "online_next_days": 7, "thank_you_percent": 5, "thank_you_days": 10,
    "second_purchase_multiplier": 2, "birthday_days_before": 5,
    "milestones": [{"orders": 3, "reward": "هدیه‌ی کوچک"}, {"orders": 5, "reward": "بسته‌بندی VIP"}, {"orders": 7, "reward": "هدیه‌ی هنری خاص"}],
    "b2b_follow_up_days": 3,
    "b2b_call_script": "خواستم مطمئن بشم سفارش به خوبی تحویل داده شده و رضایت داشتید؟ اگر هم مناسبتی در آینده در پیش داشته باشید، خوشحال می‌شیم در کنارتون باشیم.",
    "welcome_messages": {
        "b2b": "{{first_name}} گرامی، به باشگاه مشتریان سازمانی فرازهنر خوش آمدید. شماره عضویت: {{member_no}}",
        "online": "شما به باشگاه هنردوستان فرازهنر اضافه شدید. هر خرید امتیاز دارد. شماره عضویت: {{member_no}}",
        "in_person": "{{first_name}} عزیز، از خرید شما سپاسگزاریم و به باشگاه فرازهنر خوش آمدید. شماره عضویت: {{member_no}}",
    },
    "offers": OFFERS,
}

# Offers of the document that version 1 left out.
MORE_OFFERS = {
    "b2b": ["هدیه از محصولات خودمان", "ارسال رایگان تا سقف مبلغ مشخص", "ارسال رایگان در سال (مثلاً ۸ بار)",
            "کارت اعتبار خوش‌آمدگویی ۲۰۰ یا ۳۰۰ هزار تومان (زمان‌دار و غیرقابل انتقال)"],
    "online": ["تخفیف مخصوص اولین خرید بعدی"],
}

# The written parts of the document, shown and edited on the club plan page. The note in parentheses says how a line
# is carried out: خودکار (the system does it), کمپین (a campaign that must be activated), دستی (staff).
PLAN = {
    "goals": ["افزایش خرید مجدد", "ایجاد تمایز نسبت به رقبا", "وفاداری سازمان‌ها و جلوگیری از ریزش مشتری"],
    "statement": "باشگاه مشتریان ما برای افزایش خرید مجدد مشتریان سازمانی و حفظ ارتباط بعد از تحویل سفارش ایجاد می‌شود.",
    "avoid": ["تخفیف دائمی", "قوانین طولانی", "امتیازهای غیرقابل استفاده"],
    "brochure": ["مقدمه‌ی جذاب", "معرفی باشگاه", "سطح‌ها", "مزایا", "نمونه‌ی بسته‌ی تقدیمی VIP", "فرایند عضویت", "تماس و دعوت به اقدام"],
    "segments": {
        "b2b": {
            "traits": ["طلایی‌ترین گروه", "خرید با مبلغ بالا", "تصمیم‌گیر منطقی و فرایندی", "حساس به اعتبار، تعهد و نظم",
                       "خرید مناسبتی (نوروز، یلدا، رویدادها)"],
            "approach": "باشگاه احساسی نمی‌خواهند؛ باشگاه باید حرفه‌ای و بر پایه‌ی امتیاز و مزیت واقعی باشد.",
            "follow_up": ["تماس رضایت سازمانی (خودکار)", "پیام تبریک مناسبتی (کمپین)", "پیشنهاد موردی قبل از مناسبت‌ها (کمپین)"],
            "messages": ["خوش‌آمدگویی به باشگاه (خودکار)", "ارتقای سطح عضویت (خودکار)", "پیام قبل از هر مناسبت (کمپین)",
                         "قدردانی بعد از هر خرید (دستی)", "تبریک تولد (خودکار)", "سالگرد تأسیس (دستی)"],
            "level_names": ["زرین، فرازین، فرهیخت", "سامان، اشکانی، هخامنش", "مهر، مهرواره، مهرگان", "فر، فرهیخت، فرهیخته"],
        },
        "online": {
            "traits": ["کم‌وفادار و قیمت‌محور", "تصمیم سریع", "رقابت شدید", "با مدیریت درست، بهترین منبع مشتری وفادار"],
            "approach": "یک پیام واضح، یک اقدام ساده و یک جایزه‌ی مشخص برای همین خرید؛ فاصله‌ی خرید تا دریافت تشویق خیلی کوتاه باشد.",
            "follow_up": ["پاداش همین حالا یا حداکثر در خرید بعدی مصرف شود"],
            "messages": ["خوش‌آمدگویی عضویت (خودکار)", "پاداش بعد از خرید (خودکار)", "یادآوری استفاده از امتیاز (کمپین)",
                         "پیامک تبریک مناسبتی (دستی)", "تبریک تولد ۵ روز قبل با کد ویژه (خودکار)", "بازگشت مشتری غیرفعال (کمپین)",
                         "تماس تبریک تولد (دستی)"],
            "level_names": ["ماه، ماهور، مهتاب", "نقش، هنر، هنرمند", "دُر، گوهر، جواهر", "نگین، نگار، نگارین"],
        },
        "in_person": {
            "traits": ["احساسی‌ترین گروه", "ارتباط چهره‌به‌چهره", "اعتماد بالا", "وفاداری عالی", "علاقه‌مند به تجربه و احترام"],
            "approach": "باشگاه احساسی و تجربه‌ی خوب می‌خواهند.",
            "follow_up": ["ثبت شماره، نام و نام خانوادگی، تاریخ خرید و محصول (دستی)", "پیامک خوش‌آمدگویی بلافاصله بعد از خرید (خودکار)"],
            "messages": ["خوش‌آمدگویی بعد از خرید (خودکار)", "یادآوری امتیاز (کمپین)", "دعوت به بازگشت (کمپین)", "تبریک تولد (خودکار)",
                         "مناسبت‌های خاص: نوروز و یلدا (کمپین)"],
            "level_names": [],
        },
    },
}

# All created as drafts: nothing is sent until someone activates them in Settings → Club → campaigns.
CAMPAIGNS = [
    ("پیشنهاد نوروز (سازمانی)", {"segments": ["b2b"]}, {"mode": "yearly", "jmonth": 11, "jday": 15, "hour": 10},
     "{{person.first_name}} گرامی، نوروز نزدیک است. برای هدایای سازمانی امسال در کنارتان هستیم."),
    ("پیشنهاد یلدا (سازمانی)", {"segments": ["b2b"]}, {"mode": "yearly", "jmonth": 8, "jday": 25, "hour": 10},
     "{{person.first_name}} گرامی، یلدا نزدیک است. برای هدایای سازمانی امسال در کنارتان هستیم."),
    ("دعوت نوروز (حضوری)", {"segments": ["in_person"]}, {"mode": "yearly", "jmonth": 12, "jday": 15, "hour": 10},
     "{{person.first_name}} عزیز، نوروز پیشاپیش مبارک. منتظر دیدارتان هستیم."),
    ("دعوت یلدا (حضوری)", {"segments": ["in_person"]}, {"mode": "yearly", "jmonth": 9, "jday": 20, "hour": 10},
     "{{person.first_name}} عزیز، یلدا پیشاپیش مبارک. منتظر دیدارتان هستیم."),
    ("یادآوری امتیاز", {"segments": ["online", "in_person"], "min_points": 1}, {"mode": "recurring", "every_days": 60},
     "{{person.first_name}} عزیز، {{club.points}} امتیاز در باشگاه فرازهنر دارید."),
    ("بازگشت مشتری غیرفعال", {"segments": ["online", "in_person"], "inactive_days": 90}, {"mode": "recurring", "every_days": 90},
     "{{person.first_name}} عزیز، دلمان برایتان تنگ شده. سری به فرازهنر بزنید."),
]


async def apply(session) -> dict:
    program = await svc.get_program(session)
    done = (program.settings or {}).get("playbook_version", 0)
    if done >= VERSION:
        return {"applied": False}
    members = await _rules(session, program) if done < 1 else 0
    settings = dict(program.settings or {})
    offers = dict(settings.get("offers") or {})
    for segment, extra in MORE_OFFERS.items():
        have = offers.get(segment) or []
        offers[segment] = have + [o for o in extra if o not in have]
    program.settings = {**settings, "offers": offers, "plan": {**PLAN, **(settings.get("plan") or {})}, "playbook_version": VERSION}
    await session.flush()
    return {"applied": True, "members": members}


async def _rules(session, program) -> int:
    """Version 1: points, organisational tiers, automation settings and draft campaigns."""
    program.earn_rate = 1_000_000                       # 100,000 Toman = 1 point
    program.min_redeem_points = 5                       # the old 500 would be unreachable at the new earn rate
    program.channels_enabled = sorted({*(program.channels_enabled or []), "b2b", "in_person"})
    mine = program.settings or {}
    merged = {**SETTINGS, **mine}                       # what was typed in the UI wins
    for key in ("offers", "welcome_messages"):
        merged[key] = {**SETTINGS[key], **{k: v for k, v in (mine.get(key) or {}).items() if v}}
    program.settings = merged
    existing = await svc.tiers(session, program)
    if not any(t.segment == "b2b" for t in existing):
        for i, (name, spend, orders, color) in enumerate(B2B_TIERS):
            session.add(ClubTier(program_id=program.id, name=name, segment="b2b", order=i, min_spend_rials=spend, min_orders=orders,
                                 multiplier=1, benefits={}, color=color))
    for t in existing:                                  # the document rules out permanent discounts
        if t.benefits and "discount_percent" in t.benefits:
            t.benefits = {k: v for k, v in t.benefits.items() if k != "discount_percent"}
    names = set((await session.execute(select(ClubCampaign.name))).scalars())
    for name, audience, schedule, message in CAMPAIGNS:
        if name not in names:
            session.add(ClubCampaign(name=name, audience=audience, schedule=schedule, message=message, status="draft"))
    await session.flush()
    members = (await session.execute(select(ClubMember))).scalars().all()
    for m in members:
        await svc.update_spend_and_tier(session, m, quiet=True)
    return len(members)


async def main():
    from app.core.config import get_settings
    from app.core.context import Actor, set_actor, set_tenant
    from app.core.db import sessionmaker
    from app.models import load_all
    load_all()
    set_tenant(get_settings().default_tenant_id)
    set_actor(Actor(type="system", name="برنامه‌ی باشگاه"))
    async with sessionmaker()() as session:
        out = await apply(session)
        await session.commit()
    print(out)


if __name__ == "__main__":
    asyncio.run(main())
