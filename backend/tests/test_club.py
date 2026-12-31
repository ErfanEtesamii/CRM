"""SPEC 8.14: enrollment, earn, idempotency, pending->available, FIFO, caps, concurrency, expiry, tiers, coupons, Woo, referrals,
merge, portal, in-person."""
import asyncio
from datetime import date, datetime, timedelta, timezone

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import func, select

from app.core.base import utcnow
from app.core.events import dispatch_once
from app.main import app
from app.modules.billing import service as bsv
from app.modules.club import service as club
from app.modules.club.models import ClubMember, Coupon, CouponRedemption, EarnRule, PointsLedger, Referral
from app.modules.identity.service import Conflict
from app.modules.people import service as ps
from app.modules.pipelines import service as pv
from app.modules.sync import service as sync
from app.seed import ensure_activity_types
from tests.conftest import PASSWORD

M = 10_000   # 1 point per 10,000 rials


@pytest.fixture
async def client():
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as c:
        yield c


async def drain(sm):
    for _ in range(10):
        if await dispatch_once(sm) == 0:
            return


async def base(s):
    await ensure_activity_types(s)
    await club.get_program(s)
    p = await pv.save_pipeline(s, kind="deal", name="سفارشات", stages_in=[pv.StageIn(name="جدید", default_probability=10)])
    return p, (await pv.stages(s, p.id))[0]


async def person(s, mobile="09121110000", first="علی", last="رضایی", birthday=None):
    p, _, _ = await ps.create_person(s, first_name=first, last_name=last, phones=[ps.PhoneIn(mobile, "mobile", True, False)])
    if birthday:
        p.birthday = birthday
    return p


async def won(s, pl, st, p, amount, *, ref=None, product=None, pay=True):
    lines = [{"product_id": product.id if product else None, "title": "کالا", "qty": 1, "unit_price": amount, "discount_type": "amount", "discount_value": 0}]
    it, _ = await pv.create_item(s, kind="deal", title="سفارش", pipeline_id=pl.id, stage_id=st.id, user=None, person_id=p.id, lines=lines, amount=amount, external_ref=ref)
    if pay:
        await bsv.create_payment(s, item_id=it.id, amount=amount, method="pos", paid_now=True, user=None)
    await pv.mark_won(s, it, user=None, planned_action="cancel")
    return it


async def rows(s, m, **kw):
    q = select(PointsLedger).where(PointsLedger.member_id == m.id)
    for k, v in kw.items():
        q = q.where(getattr(PointsLedger, k) == v)
    return (await s.execute(q.order_by(PointsLedger.created_at))).scalars().all()


async def test_enrollment_and_first_purchase_earn(sm, make_user):
    async with sm() as s:
        pl, st = await base(s)
        p = await person(s)
        it = await won(s, pl, st, p, 5_000_000)
        row = await club.on_deal_won(s, it)
        m = (await s.execute(select(ClubMember))).scalar_one()
        assert m.member_no.startswith("FH-") and p.club_member_id == m.id
        assert row.points == 1000 and row.status == "pending"                      # 500 pts x2 first purchase
        assert m.points_available == 200 and m.points_pending == 1000              # +200 join bonus
        assert m.joined_via == "auto"


async def test_no_mobile_no_enrollment_and_unpaid_waits(sm, make_user):
    async with sm() as s:
        pl, st = await base(s)
        p, _, _ = await ps.create_person(s, first_name="بی‌موبایل", last_name="x", phones=[])
        it = await won(s, pl, st, p, 1_000_000)
        assert await club.on_deal_won(s, it) is None
        q = await person(s, "09131112222")
        unpaid = await won(s, pl, st, q, 1_000_000, pay=False)
        assert await club.on_deal_won(s, unpaid) is None
        await bsv.create_payment(s, item_id=unpaid.id, amount=1_000_000, method="pos", paid_now=True, user=None)
        assert await club.on_deal_won(s, unpaid) is not None                       # earns once paid


async def test_tier_and_rule_multipliers_and_idempotency(sm, make_user):
    async with sm() as s:
        pl, st = await base(s)
        p = await person(s)
        first = await won(s, pl, st, p, 1_000_000)
        await club.on_deal_won(s, first)
        m = (await s.execute(select(ClubMember))).scalar_one()
        ts = await club.tiers(s)
        m.tier_id = ts[1].id                                                       # silver x1.25
        prog = await club.get_program(s)
        s.add(EarnRule(program_id=prog.id, name="کمپین", trigger="purchase", multiplier=1.5, conditions={"channels": ["website"]}))
        await s.flush()
        it = await won(s, pl, st, p, 4_000_000)
        r1 = await club.on_deal_won(s, it)
        r2 = await club.on_deal_won(s, it)                                         # duplicate event
        assert r2 is None and r1.points == int(400 * 1.5)                          # highest multiplier wins (not 1.25x1.5), no first bonus
        assert len(await rows(s, m, type="earn")) == 2


async def test_event_path_enrolls_and_is_idempotent(sm, make_user):
    async with sm() as s:
        pl, st = await base(s)
        p = await person(s)
        await won(s, pl, st, p, 2_000_000)
        await s.commit()
    await drain(sm)
    async with sm() as s:
        assert (await s.execute(select(func.count()).select_from(PointsLedger).where(PointsLedger.type == "earn"))).scalar_one() == 1
        from app.core.events import OutboxEvent
        from sqlalchemy import update
        await s.execute(update(OutboxEvent).values(processed_at=None))
        await s.commit()
    await drain(sm)
    async with sm() as s:
        assert (await s.execute(select(func.count()).select_from(PointsLedger).where(PointsLedger.type == "earn"))).scalar_one() == 1


async def test_pending_to_available_after_window(sm, make_user):
    async with sm() as s:
        pl, st = await base(s)
        p = await person(s)
        it = await won(s, pl, st, p, 3_000_000)
        await club.on_deal_won(s, it)
        m = (await s.execute(select(ClubMember))).scalar_one()
        assert await club.release_pending(s, utcnow() + timedelta(days=13)) == 0
        assert await club.release_pending(s, utcnow() + timedelta(days=15)) == 1
        await s.refresh(m)
        assert m.points_pending == 0 and m.points_available == 200 + 600
        e = (await rows(s, m, type="earn"))[0]
        assert e.status == "available" and e.remaining == 600 and e.expires_at > utcnow() + timedelta(days=360)


async def mk_member_with_rows(s, specs):
    """specs: [(points, expires_in_days)] as available earn rows."""
    p = await person(s)
    m = await club.ensure_member(s, p)
    for r in await rows(s, m):
        r.status, r.remaining = "consumed", 0
    for i, (pts, days) in enumerate(specs):
        await club.add_ledger(s, m, type="earn", points=pts, status="available", source_type="deal", source_id=f"seed{i}", available_at=utcnow(),
                              expires_at=utcnow() + timedelta(days=days), remaining=pts)
    await club.recompute(s, m)
    return m


async def test_fifo_redemption_across_rows(sm, make_user):
    async with sm() as s:
        await base(s)
        m = await mk_member_with_rows(s, [(300, 200), (400, 30), (500, 100)])
        out = await club.redeem(s, m.id, 800, "wallet")
        rs = {r.source_id: r for r in await rows(s, m, type="earn")}
        assert rs["seed1"].remaining == 0 and rs["seed1"].status == "consumed"       # soonest expiry first
        assert rs["seed2"].remaining == 100 and rs["seed0"].remaining == 300
        await s.refresh(m)
        assert m.points_available == 400 and m.wallet_balance == 800 * 1000


async def test_redeem_rules_cap_min_and_staff_otp(sm, make_user):
    async with sm() as s:
        await base(s)
        m = await mk_member_with_rows(s, [(2000, 100)])
        with pytest.raises(Conflict):
            await club.redeem(s, m.id, 100, "wallet")                                # below minimum 500
        with pytest.raises(Conflict):
            await club.redeem(s, m.id, 3000, "wallet")                               # more than available
        with pytest.raises(Conflict):
            await club.redeem(s, m.id, 1000, "discount", order_total=2_000_000)      # 1M rials > 30% of 2M
        ok = await club.redeem(s, m.id, 600, "discount", order_total=2_000_000)
        assert ok["discount_rials"] == 600_000
        with pytest.raises(Conflict):
            await club.redeem(s, m.id, 500, "coupon", staff=True, otp=None)           # staff needs the customer's OTP
        code = await club.issue_redeem_otp(s, m)
        with pytest.raises(Conflict):
            await club.redeem(s, m.id, 500, "coupon", staff=True, otp="000000")
        c = await club.redeem(s, m.id, 500, "coupon", staff=True, otp=code)
        assert c.kind == "amount" and c.value == 500_000 and c.member_id == m.id


async def test_concurrent_redemptions_cannot_overspend(sm, make_user):
    async with sm() as s:
        await base(s)
        m = await mk_member_with_rows(s, [(1000, 100)])
        mid = m.id
        await s.commit()

    async def attempt():
        async with sm() as s2:
            try:
                await club.redeem(s2, mid, 700, "wallet")
                await s2.commit()
                return True
            except Conflict:
                await s2.rollback()
                return False
    res = await asyncio.gather(attempt(), attempt())
    assert sorted(res) == [False, True]
    async with sm() as s:
        m = await s.get(ClubMember, mid)
        await club.recompute(s, m)
        assert m.points_available == 300 and m.wallet_balance == 700_000


async def test_expiry_job_and_reminders(sm, make_user):
    async with sm() as s:
        await base(s)
        m = await mk_member_with_rows(s, [(100, 5), (200, 400)])
        assert await club.expiry_reminders(s) == 1
        assert await club.expiry_reminders(s) == 0                                  # not twice
        assert await club.expire_points(s, utcnow() + timedelta(days=6)) == 1
        await s.refresh(m)
        assert m.points_available == 200
        assert [r.points for r in await rows(s, m, type="expire")] == [-100]


async def test_reversal_creates_debt_repaid_by_future_earnings(sm, make_user):
    async with sm() as s:
        pl, st = await base(s)
        p = await person(s)
        it = await won(s, pl, st, p, 4_000_000)
        await club.on_deal_won(s, it)
        m = (await s.execute(select(ClubMember))).scalar_one()
        await club.release_pending(s, utcnow() + timedelta(days=20))
        await s.refresh(m)
        avail = m.points_available                                                  # 200 join + 800 earn
        await club.redeem(s, m.id, 900, "wallet")
        await pv.reopen(s, it, user=None)
        await club.on_deal_reversed(s, it)
        await s.refresh(m)
        assert m.points_available < 0                                              # negative balance allowed
        it2 = await won(s, pl, st, p, 5_000_000)
        await club.on_deal_won(s, it2)
        await club.release_pending(s, utcnow() + timedelta(days=40))
        await s.refresh(m)
        assert m.points_available >= 0                                             # repaid first by new earnings


async def test_pending_reversal_cancels_points(sm, make_user):
    async with sm() as s:
        pl, st = await base(s)
        p = await person(s)
        it = await won(s, pl, st, p, 2_000_000)
        await club.on_deal_won(s, it)
        m = (await s.execute(select(ClubMember))).scalar_one()
        await pv.reopen(s, it, user=None)
        await club.on_deal_reversed(s, it)
        await s.refresh(m)
        assert m.points_pending == 0 and (await rows(s, m, type="earn"))[0].status == "cancelled"


async def test_tier_upgrade_immediate_and_downgrade_after_lock_one_level(sm, make_user):
    async with sm() as s:
        pl, st = await base(s)
        p = await person(s)
        it = await won(s, pl, st, p, 700_000_000)                                   # > 600M rials = gold
        await club.on_deal_won(s, it)
        m = (await s.execute(select(ClubMember))).scalar_one()
        ts = {t.name: t for t in await club.tiers(s)}
        assert m.tier_id == ts["طلایی"].id and m.tier_locked_until is not None      # jumped straight to gold
        today = date.today()
        await club.update_spend_and_tier(s, m, today + timedelta(days=100))        # spend still in window, nothing changes
        assert m.tier_id == ts["طلایی"].id
        it.won_at = utcnow() - timedelta(days=400)                                  # spend leaves the 12-month window
        await s.flush()
        await club.update_spend_and_tier(s, m, today + timedelta(days=100))         # lock still active
        assert m.tier_id == ts["طلایی"].id
        later = (m.tier_locked_until or today) + timedelta(days=1)
        await club.update_spend_and_tier(s, m, later)
        assert m.tier_id == ts["نقره‌ای"].id                                        # one level only
        await club.update_spend_and_tier(s, m, later + timedelta(days=1))           # new 90-day lock
        assert m.tier_id == ts["نقره‌ای"].id


async def test_coupon_validation_rules(sm, make_user):
    async with sm() as s:
        await base(s)
        m = await mk_member_with_rows(s, [(10, 100)])
        other = await club.ensure_member(s, await person(s, "09131112222"))
        c = await club.issue_coupon(s, kind="percent", value=10, member=m, min_order=1_000_000, max_discount=50_000, channels=["in_person"], push_woo=False)
        v = lambda **k: club.validate_coupon(s, c.code, **{"order_total": 2_000_000, "channel": "in_person", "member_id": m.id, **k})
        assert (await v())["discount"] == 50_000                                    # capped
        assert not (await v(order_total=500_000))["valid"]
        assert not (await v(channel="website"))["valid"]
        assert not (await v(member_id=other.id))["valid"]
        assert not (await club.validate_coupon(s, "FH-NOPE-NOPE", order_total=1, channel="website"))["valid"]
        assert not (await v(now=utcnow() + timedelta(days=31)))["valid"]
        await club.use_coupon(s, c.code, channel="in_person", discount=50_000)
        assert not (await v())["valid"]                                             # single use
        assert c.code.startswith("FH-") and not set(c.code[3:].replace("-", "")) & set("01OI")


async def test_woo_coupon_pushed_and_marked_used_from_synced_order(sm, make_user):
    from app.modules.sync import adapters
    pushed = []

    async def fake_post(url, auth, body):
        pushed.append((url, body))
        return 201, {"id": 777}
    club.WOO_POST = fake_post
    try:
        async with sm() as s:
            pl, st = await base(s)
            woo = next(x for x in await sync.ensure_sources(s) if x.key == "woo")
            woo.pipeline_id, woo.stage_id, woo.active = pl.id, st.id, True
            sync.set_config(woo, {"base_url": "https://farazhonar.com", "consumer_key": "ck", "consumer_secret": "cs"})
            from app.modules.billing.models import Product
            prod = await bsv.create_product(s, {"code": "C1", "sku": "P1", "title": "کالا", "price": 1000}, user=None)
            m = await mk_member_with_rows(s, [(10, 100)])
            c = await club.issue_coupon(s, kind="percent", value=10, member=m)
            assert c.woo_coupon_id == "777" and pushed[0][1]["code"] == c.code.lower() and pushed[0][1]["usage_limit"] == 1
            raw = {"id": 9001, "date_created_gmt": "2026-12-01T08:00:00", "status": "processing", "total": "2000", "date_paid": "2026-12-01T08:01:00",
                   "billing": {"first_name": "علی", "last_name": "رضایی", "phone": "09121110000"},
                   "line_items": [{"product_id": 9, "sku": "P1", "name": "کالا", "quantity": 2, "price": 1000, "subtotal": "2000", "total": "2000"}],
                   "coupon_lines": [{"code": c.code}]}

            class W(adapters.WooSource):
                async def fetch_since(self, cursor):
                    return [raw], {"after": "x"}
            r = await sync.poll(s, woo, W({}))
            assert r["synced"] == 1
            await s.commit()
        await drain(sm)
        async with sm() as s:
            c = (await s.execute(select(Coupon))).scalars().first()
            assert c.status == "used" and c.used_count == 1
            red = (await s.execute(select(CouponRedemption))).scalar_one()
            assert red.order_ref == "woo:9001" and red.channel == "website"
    finally:
        club.WOO_POST = None


async def test_referral_anti_fraud_and_reward(sm, make_user):
    async with sm() as s:
        pl, st = await base(s)
        referrer = await club.ensure_member(s, await person(s, "09121110000"))
        # same mobile as the referrer -> rejected
        dup = await person(s, "09121110001", first="دوست", last="الف")
        from app.modules.people.models import ContactPhone
        s.add(ContactPhone(owner_type="person", owner_id=dup.id, kind="mobile", number_raw="09121110000", number_norm="09121110000", is_primary=False, is_shared=True))
        await s.flush()
        await club.register_referral(s, None, referrer.referral_code, person=dup)
        it = await won(s, pl, st, dup, 2_000_000)
        await club.on_deal_won(s, it)
        r = (await s.execute(select(Referral).where(Referral.referee_person_id == dup.id))).scalar_one()
        assert r.status == "rejected" and "موبایل" in r.reason
        # valid friend
        friend = await person(s, "09131112222", first="دوست", last="ب")
        await club.register_referral(s, None, referrer.referral_code, person=friend)
        it2 = await won(s, pl, st, friend, 2_000_000)
        await club.on_deal_won(s, it2)
        r2 = (await s.execute(select(Referral).where(Referral.referee_person_id == friend.id))).scalar_one()
        assert r2.status == "qualified"
        before = referrer.points_available
        assert await club.reward_referrals(s, utcnow() + timedelta(days=1)) == 0       # not before the pending window
        assert await club.reward_referrals(s, utcnow() + timedelta(days=15)) == 1
        await s.refresh(referrer)
        assert referrer.points_available == before + 500
        fm = (await s.execute(select(ClubMember).where(ClubMember.person_id == friend.id))).scalar_one()
        assert fm.points_available == 200 + 500


async def test_referral_rejected_when_friend_already_bought(sm, make_user):
    async with sm() as s:
        pl, st = await base(s)
        referrer = await club.ensure_member(s, await person(s))
        friend = await person(s, "09131112222")
        old = await won(s, pl, st, friend, 1_000_000)
        old.won_at = utcnow() - timedelta(days=30)
        await club.register_referral(s, None, referrer.referral_code, person=friend)
        new = await won(s, pl, st, friend, 1_000_000)
        await club.on_deal_won(s, new)
        r = (await s.execute(select(Referral))).scalar_one()
        assert r.status == "rejected"


async def test_merge_sums_ledgers(sm, make_user):
    async with sm() as s:
        await base(s)
        a = await mk_member_with_rows(s, [(300, 100)])
        pa = await s.get(__import__("app.modules.people.models", fromlist=["Person"]).Person, a.person_id)
        pb = await person(s, "09131112222", first="ب")
        b = await club.ensure_member(s, pb)
        for r in await rows(s, b):
            r.status, r.remaining = "consumed", 0
        await club.add_ledger(s, b, type="earn", points=500, status="available", source_type="deal", source_id="x", available_at=utcnow(),
                              expires_at=utcnow() + timedelta(days=50), remaining=500)
        await club.recompute(s, b)
        ts = await club.tiers(s)
        b.tier_id, b.tier_locked_until = ts[2].id, date.today() + timedelta(days=200)
        survivor_code = a.referral_code
        await ps.merge(s, "person", pa.id, pb.id)
        await s.refresh(a)
        await s.refresh(b)
        assert a.points_available == 800 and b.points_available == 0
        assert a.tier_id == ts[2].id and a.referral_code == survivor_code
        assert b.status == "left"
        kinds = {r.type for r in await rows(s, a)} | {r.type for r in await rows(s, b)}
        assert {"transfer_in", "transfer_out"} <= kinds


async def test_birthday_coupon_and_marketing_opt_out(sm, make_user):
    async with sm() as s:
        await base(s)
        today = date.today()
        p = await person(s, birthday=today + timedelta(days=7))
        m = await club.ensure_member(s, p)
        assert await club.birthday_job(s, today) == 1
        assert await club.birthday_job(s, today) == 0                               # once per occasion
        c = (await s.execute(select(Coupon).where(Coupon.created_from == "birthday"))).scalar_one()
        assert c.kind == "percent" and c.value == 10 and c.member_id == m.id


async def test_in_person_purchase(sm, make_user):
    async with sm() as s:
        await base(s)
        out = await club.in_person_purchase(s, mobile="09121110000", first_name="علی", last_name="رضایی", birthday=None, lines=None, amount=3_000_000)
        m = (await s.execute(select(ClubMember))).scalar_one()
        assert out["payable"] == 3_000_000 and out["thank_you_coupon"]
        earn = (await rows(s, m, type="earn"))[0]
        assert earn.points == 600 and earn.status == "pending"                      # 300 x2 first purchase
        c = (await s.execute(select(Coupon).where(Coupon.created_from == "in_person_thanks"))).scalar_one()
        assert c.kind == "percent" and c.value == 5
        # second purchase: redeem points with OTP, coupon, net earning
        for r in await rows(s, m, type="earn"):
            r.status, r.remaining = "available", r.points
        await club.recompute(s, m)
        code = await club.issue_redeem_otp(s, m)
        out2 = await club.in_person_purchase(s, mobile="09121110000", first_name=None, last_name=None, birthday=None, lines=None, amount=2_000_000,
                                             coupon_code=c.code, redeem_points=500, otp=code)
        assert out2["discount"] == 100_000 and out2["points_discount"] == 500_000 and out2["payable"] == 1_400_000


# ---------------------------------------------------------------- portal and API

async def test_portal_otp_login_shows_only_own_data(sm, client, make_user):
    async with sm() as s:
        await base(s)
        a = await club.ensure_member(s, await person(s, "09121110000", first="الف"))
        b = await club.ensure_member(s, await person(s, "09131112222", first="ب"))
        await club.add_coupon if False else None
        await club.issue_coupon(s, kind="percent", value=10, member=b, push_woo=False)
        await s.commit()
        a_no = a.member_no
    sent = {}

    async def capture(session, mobile, text, **k):
        import re
        sent["code"] = re.search(r"\d{6}", text).group(0)
    from app.modules.sms import service as smssvc
    orig = smssvc.send_text
    smssvc.send_text = capture
    try:
        assert (await client.post("/api/v1/club-portal/otp", json={"mobile": "09999999999"})).json() == {"sent": True}     # unknown: same answer
        assert "code" not in sent
        assert (await client.post("/api/v1/club-portal/otp", json={"mobile": "09121110000"})).json() == {"sent": True}
        bad = await client.post("/api/v1/club-portal/login", json={"mobile": "09121110000", "code": "000000"})
        assert bad.status_code == 409
        tok = (await client.post("/api/v1/club-portal/login", json={"mobile": "09121110000", "code": sent["code"]})).json()["token"]
    finally:
        smssvc.send_text = orig
    h = {"Authorization": f"Bearer {tok}"}
    me = (await client.get("/api/v1/club-portal/me", headers=h)).json()
    assert me["member_no"] == a_no and me["coupons"] == [] and "person_id" not in me
    assert (await client.get("/api/v1/club-portal/me")).status_code == 401
    r = await client.put("/api/v1/club-portal/profile", headers=h, json={"last_name": "رضایی", "birthday": "1990-05-01"})
    assert r.status_code == 200


async def test_staff_api_permissions_and_adjust(sm, client, make_user):
    async with sm() as s:
        await base(s)
        m = await mk_member_with_rows(s, [(100, 50)])
        await s.commit()
        mid = str(m.id)
    await make_user("own@x.com", role="owner")
    await make_user("plain@x.com", perms=[])
    async def login(e):
        return {"Authorization": "Bearer " + (await client.post("/api/v1/auth/login", json={"email": e, "password": PASSWORD})).json()["access_token"]}
    h, h2 = await login("own@x.com"), await login("plain@x.com")
    assert (await client.get("/api/v1/club/members", headers=h2)).status_code == 403
    assert (await client.post(f"/api/v1/club/members/{mid}/adjust", headers=h, json={"points": 50, "reason": ""})).status_code == 422
    ok = await client.post(f"/api/v1/club/members/{mid}/adjust", headers=h, json={"points": 50, "reason": "جبران"})
    assert ok.status_code == 200 and ok.json()["points_available"] == 150
    assert (await client.post(f"/api/v1/club/members/{mid}/adjust", headers=h, json={"points": -500, "reason": "x"})).status_code == 409
    d = (await client.get("/api/v1/club/dashboard", headers=h)).json()
    assert d["active_members"] == 1 and d["liability"]["points"] == 150


def test_yearly_occasion_campaign_due_once_per_jalali_year():
    from datetime import datetime, timezone
    from app.modules.club.service import _yearly_due
    from app.shared import jalali
    yalda = {"mode": "yearly", "jmonth": 9, "jday": 30, "hour": 9}
    morning = datetime(2026, 12, 21, 4, 0, tzinfo=timezone.utc)           # 1405/09/30 07:30 Tehran: before 9
    noon = datetime(2026, 12, 21, 8, 0, tzinfo=timezone.utc)              # 11:30 Tehran
    assert jalali.to_jalali(jalali.tehran_today(noon)).day == 30
    assert not _yearly_due(yalda, None, morning)
    assert _yearly_due(yalda, None, noon)
    assert not _yearly_due(yalda, noon, noon.replace(hour=10))            # already ran this year
    assert _yearly_due(yalda, datetime(2025, 12, 21, 8, 0, tzinfo=timezone.utc), noon)   # last run was last Yalda
    assert not _yearly_due(yalda, None, datetime(2026, 12, 22, 8, 0, tzinfo=timezone.utc))


async def test_member_list_filters_and_pages(client, sm, make_user):
    await make_user("boss@x.ir", role="owner")
    async with sm() as s:
        pl, st = await base(s)
        for i, amount in enumerate((5_000_000, 40_000_000)):
            p = await person(s, mobile=f"0912111000{i}")
            it = await won(s, pl, st, p, amount)
            await club.on_deal_won(s, it)
        await s.commit()
    r = await client.post("/api/v1/auth/login", json={"email": "boss@x.ir", "password": PASSWORD})
    h = {"Authorization": f"Bearer {r.json()['access_token']}"}

    async def get(**params):
        r = await client.get("/api/v1/club/members", params=params, headers=h)
        assert r.status_code == 200, r.text
        return r.json()

    all_ = await get()
    assert all_["total"] == 2 and all_["tiers"][0]["count"] == 2
    assert [m["spend"] for m in all_["items"]] == [40_000_000, 5_000_000]
    assert (await get(tier_id=all_["tiers"][1]["id"]))["total"] == 0
    assert (await get(min_amount=10_000_000))["total"] == 1
    assert (await get(max_amount=10_000_000))["total"] == 1
    today = date.today()
    assert (await get(date_from=str(today - timedelta(days=2)), date_to=str(today + timedelta(days=1))))["total"] == 2
    assert (await get(date_to=str(today - timedelta(days=2))))["total"] == 0
    assert (await get(page=2))["items"] == []


async def test_admin_sets_user_password(client, make_user):
    await make_user("boss2@x.ir", role="owner")
    u = await make_user("staff@x.ir")
    r = await client.post("/api/v1/auth/login", json={"email": "boss2@x.ir", "password": PASSWORD})
    h = {"Authorization": f"Bearer {r.json()['access_token']}"}
    r = await client.post(f"/api/v1/users/{u.id}/password", headers=h, json={"password": "new-pass-123"})
    assert r.status_code == 200, r.text
    r = await client.post("/api/v1/auth/login", json={"email": "staff@x.ir", "password": "new-pass-123"})
    assert r.status_code == 200
    staff = {"Authorization": f"Bearer {r.json()['access_token']}"}
    assert (await client.post(f"/api/v1/users/{u.id}/password", headers=staff, json={"password": "another-123"})).status_code == 403


async def test_admin_changes_role_but_cannot_grant_owner(client, make_user):
    await make_user("mgr@x.ir", role="manager")
    u = await make_user("staff2@x.ir")
    r = await client.post("/api/v1/auth/login", json={"email": "mgr@x.ir", "password": PASSWORD})
    h = {"Authorization": f"Bearer {r.json()['access_token']}"}
    roles = {x["key"]: x["id"] for x in (await client.get("/api/v1/roles", headers=h)).json()}
    assert (await client.patch(f"/api/v1/users/{u.id}", headers=h, json={"role_id": roles["manager"]})).status_code == 200
    assert (await client.patch(f"/api/v1/users/{u.id}", headers=h, json={"role_id": roles["owner"]})).status_code == 403


async def test_profile_photo(client, make_user):
    u = await make_user("photo@x.ir", role="owner")
    other = await make_user("plain@x.ir")

    async def login(email):
        r = await client.post("/api/v1/auth/login", json={"email": email, "password": PASSWORD})
        return {"Authorization": f"Bearer {r.json()['access_token']}"}

    h = await login("photo@x.ir")
    jpg = b"\xff\xd8\xff" + b"0" * 20
    r = await client.post(f"/api/v1/users/{other.id}/avatar", headers=h, files={"file": ("a.jpg", jpg)})
    assert r.status_code == 200, r.text
    url = r.json()["avatar"]
    got = await client.get(url)
    assert got.content == jpg and got.headers["content-type"] == "image/jpeg"
    r = await client.post(f"/api/v1/users/{other.id}/avatar", headers=h, files={"file": ("a.jpg", b"<svg/>")})
    assert r.status_code == 422
    r = await client.post(f"/api/v1/users/{u.id}/avatar", headers=await login("plain@x.ir"), files={"file": ("a.jpg", jpg)})
    assert r.status_code == 403
    assert (await client.delete(f"/api/v1/users/{other.id}/avatar", headers=h)).status_code == 200
    assert (await client.get(url)).status_code == 404


async def test_playbook_segments_tiers_and_filters(sm):
    from app.modules.club import playbook
    async with sm() as s:
        pl, st = await base(s)
        p = await person(s, mobile="09121234001")
        first = await won(s, pl, st, p, 2_000_000)
        await club.on_deal_won(s, first)
        assert (await playbook.apply(s))["applied"] is True
        assert (await playbook.apply(s))["applied"] is False
        m = await club.ensure_member(s, p)
        assert m.segment == "online" and m.orders_12m == 1
        org = await pv.save_pipeline(s, kind="deal", name="فروش سازمانی", stages_in=[pv.StageIn(name="s", default_probability=100)])
        ost = await pv.first_stage(s, org.id)
        buyer = await person(s, mobile="09121234002")
        for _ in range(2):
            await club.on_deal_won(s, await won(s, org, ost, buyer, 300_000_000))
        b = await club.ensure_member(s, buyer)
        names = {t.id: t.name for t in await club.tiers(s)}
        assert b.segment == "b2b" and b.orders_12m == 2 and names[b.tier_id] == "همکار"
        assert b.points_pending > 0


async def test_members_joined_days_and_tier_ids(sm, client, make_user):
    """The dashboard drills into new members, and tiers carry what the screen needs to filter and colour them."""
    async with sm() as s:
        await base(s)
        old = await club.ensure_member(s, await person(s), via="staff")
        await club.ensure_member(s, await person(s, mobile="09121110001", first="مینا"), via="staff")
        old.joined_at = utcnow() - timedelta(days=100)
        await s.commit()
    await make_user("own@x.com", role="owner")
    tok = (await client.post("/api/v1/auth/login", json={"email": "own@x.com", "password": PASSWORD})).json()["access_token"]
    h = {"Authorization": f"Bearer {tok}"}
    assert (await client.get("/api/v1/club/members", headers=h)).json()["total"] == 2
    recent = (await client.get("/api/v1/club/members?joined_days=30", headers=h)).json()
    assert recent["total"] == 1 and recent["items"][0]["tier_id"] in {t["id"] for t in recent["tiers"]}
    by_tier = (await client.get("/api/v1/club/dashboard", headers=h)).json()["members_by_tier"]
    assert all(t["id"] and "color" in t and "segment" in t for t in by_tier)


async def test_plan_document_applies_from_the_api_and_keeps_ui_edits(sm, client, make_user):
    async with sm() as s:
        await base(s)
        await s.commit()
    await make_user("own@x.com", role="owner")
    await make_user("plain@x.com", perms=[])
    async def login(e):
        return {"Authorization": "Bearer " + (await client.post("/api/v1/auth/login", json={"email": e, "password": PASSWORD})).json()["access_token"]}
    h, h2 = await login("own@x.com"), await login("plain@x.com")
    mine = {"offers": {"b2b": ["آفر خودم"], "online": []}, "thank_you_percent": 7}
    assert (await client.put("/api/v1/club/program", headers=h, json={"settings": mine})).status_code == 200
    assert (await client.post("/api/v1/club/plan/apply", headers=h2)).status_code == 403
    assert (await client.post("/api/v1/club/plan/apply", headers=h)).json()["applied"] is True
    got = (await client.get("/api/v1/club/program", headers=h)).json()["settings"]
    assert got["offers"]["b2b"][0] == "آفر خودم" and "هدیه از محصولات خودمان" in got["offers"]["b2b"]
    assert len(got["offers"]["online"]) > 1 and got["thank_you_percent"] == 7 and got["plan"]["goals"]
    got["plan"]["goals"] = ["هدف تازه"]
    await client.put("/api/v1/club/program", headers=h, json={"settings": {"plan": got["plan"]}})
    assert (await client.post("/api/v1/club/plan/apply", headers=h)).json()["applied"] is False
    after = (await client.get("/api/v1/club/program", headers=h)).json()["settings"]
    assert after["plan"]["goals"] == ["هدف تازه"]
