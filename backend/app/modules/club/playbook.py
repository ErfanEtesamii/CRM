"""The club plan from the «باشگاه مشتریان» document, applied to the live program.

Run once after `alembic upgrade head`:  python -m app.modules.club.playbook
Safe to repeat: a second run changes nothing (settings edited in the UI are kept). Sends no SMS.
Amounts in the document are Toman; the database stores Rials.
"""
import asyncio

from sqlalchemy import select

from app.modules.club import service as svc
from app.modules.club.models import ClubCampaign, ClubMember, ClubTier

VERSION = 1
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
    if (program.settings or {}).get("playbook_version", 0) >= VERSION:
        return {"applied": False}
    program.earn_rate = 1_000_000                       # 100,000 Toman = 1 point
    program.min_redeem_points = 5                       # the old 500 would be unreachable at the new earn rate
    program.channels_enabled = sorted({*(program.channels_enabled or []), "b2b", "in_person"})
    program.settings = {**(program.settings or {}), **SETTINGS, "playbook_version": VERSION}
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
    return {"applied": True, "members": len(members)}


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
