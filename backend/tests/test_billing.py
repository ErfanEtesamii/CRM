"""SPEC 6.5: totals equality (backend side of the shared fixture), discount approval gate, proforma
versions and accept -> invoice + won deal, stock reserve / deduct / reverse, payment status,
reminder activity exactly N days before due, RTL PDF; plus approval queue, void, products, API."""
import json
from datetime import date, timedelta
from pathlib import Path
import subprocess

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import func, select

from app.core import money
from app.core.events import dispatch_once
from app.main import app
from app.modules.activities.models import Activity
from app.modules.billing import pdf
from app.modules.billing import service as bs
from app.modules.billing.models import Invoice, Payment, Product, ProductGroup, Quote, StockLevel, StockMove
from app.modules.identity.service import Conflict
from app.modules.pipelines import service as pv
from app.seed import ensure_activity_types
from app.shared import jalali
from app.shared.models import Notification, OutboxEvent
from app.shared.numwords import number_to_words
from tests.conftest import PASSWORD

FIXTURE = Path(__file__).parent / "fixtures" / "totals_cases.json"


@pytest.fixture
async def client():
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as c:
        yield c


async def login(client, email):
    r = await client.post("/api/v1/auth/login", json={"email": email, "password": PASSWORD})
    assert r.status_code == 200, r.text
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


async def deal_env(s, owner, source=None):
    await ensure_activity_types(s)
    await pv.ensure_lookups(s)
    p = await pv.save_pipeline(s, kind="deal", name="سفارشات", stages_in=[
        pv.StageIn(name="جدید", default_probability=10), pv.StageIn(name="تحویل", default_probability=100, is_final=True)])
    return p


async def product(s, code="P-1", price=1_000_000, stock=10, tax=10, wh="tehran"):
    g = (await s.execute(select(ProductGroup))).scalars().first() or ProductGroup(name="خاتم")
    s.add(g)
    await s.flush()
    p = await bs.create_product(s, {"code": code, "title": f"کالا {code}", "price": price, "tax_percent": tax, "group_id": g.id})
    await bs.adjust_stock(s, p.id, wh, new_on_hand=stock)
    return p


def line(p, qty=1, **kw):
    return {"product_id": p.id, "title": p.title, "qty": qty, "unit_price": p.price, "tax_percent": float(p.tax_percent), **kw}


# ---------------- 6.3.1 totals ----------------

@pytest.mark.parametrize("case", json.loads(FIXTURE.read_text()), ids=lambda c: c["name"])
def test_totals_fixture(case):
    s, t, tot = money.doc_totals(case["lines"], case["shipping"], case["doc_discount"])
    assert {"subtotal": s, "tax_total": t, "total": tot} == case["expected"]


def test_totals_hand_checked_and_pipeline_uses_same_arithmetic():
    # 2 x 1,250,000 less 10% = 2,250,000; tax 10% = 225,000
    assert money.line_amounts(2, 1_250_000, "percent", 10, 10) == (2_250_000, 225_000)
    assert pv.line_total(2, 1_250_000, "percent", 10, 10) == 2_475_000
    assert money.line_amounts(1, 105, "amount", 0, 10) == (105, 11)       # 10.5 rounds half up
    assert money.doc_totals([], 5, 0) == (0, 0, 5)


def test_number_to_words():
    assert number_to_words(0) == "صفر"
    assert number_to_words(2_925_000) == "دو میلیون و نهصد و بیست و پنج هزار"
    assert number_to_words(121) == "یکصد و بیست و یک"
    assert number_to_words(1_000_000_000) == "یک میلیارد"


def test_split_amounts():
    assert bs.split_amounts(100, 3) == [33, 33, 34]
    assert bs.split_amounts(100, 2, down_payment=40) == [30, 30]
    assert bs.split_amounts(100, 2, [70, 30]) == [70, 30]
    with pytest.raises(Conflict):
        bs.split_amounts(100, 2, [70, 20])
    with pytest.raises(Conflict):
        bs.split_amounts(100, 2, down_payment=200)


# ---------------- 6.3.2 discount approval ----------------

async def test_discount_gate_blocks_send_and_print_until_manager_approves(sm, make_user):
    sales = await make_user("sales@farazhonar.com")
    mgr = await make_user("mgr@farazhonar.com", role="manager")
    async with sm() as s:
        p = await deal_env(s, sales)
        pr = await product(s)
        it, _ = await pv.create_item(s, kind="deal", title="د", pipeline_id=p.id, owner_id=sales.id)
        q = await bs.create_quote(s, user=sales, item_id=it.id, lines=[line(pr, 2, discount_type="percent", discount_value=25)])
        assert q.status == "pending_approval" and float(q.max_discount_percent) == 25.0
        with pytest.raises(Conflict):
            await bs.send_quote(s, q, sales)
        with pytest.raises(Conflict):
            bs._ensure_sendable(q)                                  # what the PDF endpoint calls
        assert (await s.execute(select(func.count()).select_from(Notification).where(
            Notification.user_id == mgr.id))).scalar_one() == 1       # managers were notified
        with pytest.raises(bs.Forbidden):
            await bs.approve_document(s, q, sales)
        await bs.approve_document(s, q, mgr)
        assert q.status == "draft" and q.approved_by == mgr.id
        await bs.send_quote(s, q, sales, send_sms=False)
        assert q.status == "sent"
        # a manager's own discount needs no second approval; under the threshold never waits
        q2 = await bs.create_quote(s, user=mgr, item_id=it.id, lines=[line(pr, 1, discount_type="percent", discount_value=40)])
        q3 = await bs.create_quote(s, user=sales, item_id=it.id, lines=[line(pr, 1, discount_type="percent", discount_value=9)])
        assert q2.status == "draft" and q3.status == "draft"


async def test_document_discount_and_edit_resets_approval(sm, make_user):
    sales = await make_user("s2@farazhonar.com")
    mgr = await make_user("m2@farazhonar.com", role="manager")
    async with sm() as s:
        p = await deal_env(s, sales)
        pr = await product(s, price=1_000_000)
        it, _ = await pv.create_item(s, kind="deal", title="د", pipeline_id=p.id, owner_id=sales.id)
        q = await bs.create_quote(s, user=sales, item_id=it.id, lines=[line(pr, 1)], doc_discount=200_000)
        assert q.status == "pending_approval"                      # 200k of 1.2M gross is above 10%
        await bs.approve_document(s, q, mgr)
        await bs.update_quote(s, q, {"doc_discount": 300_000}, sales)        # bigger discount: approval is void again
        assert q.status == "pending_approval" and q.approved_by is None
        await bs.update_quote(s, q, {"doc_discount": 0}, sales)
        assert q.status == "draft"


# ---------------- 6.3.3 versions, 6.3.4 accept ----------------

async def test_new_version_supersedes_and_public_link_shows_latest(sm, make_user, client):
    u = await make_user("v@farazhonar.com")
    async with sm() as s:
        p = await deal_env(s, u)
        pr = await product(s)
        it, _ = await pv.create_item(s, kind="deal", title="د", pipeline_id=p.id, owner_id=u.id)
        q1 = await bs.create_quote(s, user=u, item_id=it.id, lines=[line(pr, 1)])
        await bs.send_quote(s, q1, u, send_sms=False)
        q2 = await bs.new_version(s, q1, u)
        await bs.update_quote(s, q2, {"lines": [line(pr, 3)]}, u)
        await bs.send_quote(s, q2, u, send_sms=False)
        assert (q1.status, q2.status, q2.version, q2.number) == ("superseded", "sent", 2, q1.number)
        assert q1.series_id == q2.series_id
        with pytest.raises(Conflict):
            await bs.new_version(s, q1, u)                           # only the latest can be versioned
        with pytest.raises(Conflict):
            await bs.update_quote(s, q1, {"notes": "x"}, u)          # a sent version is frozen
        await s.commit()
        tok1 = q1.public_token
    r = await client.get(f"/api/v1/public/quotes/{tok1}")            # the OLD link
    assert r.status_code == 200 and r.json()["version"] == 2 and r.json()["total"] == 3_300_000


async def test_public_accept_with_otp_creates_invoice_won_deal_and_schedule(sm, make_user, client):
    owner = await make_user("o@farazhonar.com", role="owner")
    async with sm() as s:
        p = await deal_env(s, owner)
        pr = await product(s, price=1_000_000, stock=10)
        it, _ = await pv.create_item(s, kind="deal", title="معامله قبولی", pipeline_id=p.id, owner_id=owner.id)
        today = jalali.tehran_today()
        q = await bs.create_quote(s, user=owner, item_id=it.id, lines=[line(pr, 4)], payment_plan={
            "count": 2, "first_due": str(today + timedelta(days=30)), "interval_days": 30, "down_payment": 1_000_000})
        await bs.send_quote(s, q, owner, send_sms=False)
        await s.commit()
        tok, qid, iid = q.public_token, q.id, it.id
    # not yet accepted: wrong code, then the right one
    r = await client.post(f"/api/v1/public/quotes/{tok}/otp", json={"name": "علی رضایی", "mobile": "۰۹۱۲۱۱۱۲۲۲۳"})
    assert r.status_code == 200, r.text
    code = r.json()["dev_code"]
    again = await client.post(f"/api/v1/public/quotes/{tok}/otp", json={"name": "علی رضایی", "mobile": "09121112223"})
    assert again.status_code == 409                                       # resend cooldown
    bad = await client.post(f"/api/v1/public/quotes/{tok}/accept", json={"name": "علی رضایی", "mobile": "09121112223",
                                                                         "code": "000000"})
    assert bad.status_code == 409
    ok = await client.post(f"/api/v1/public/quotes/{tok}/accept", json={"name": "علی رضایی", "mobile": "09121112223",
                                                                        "code": code})
    assert ok.status_code == 200, ok.text
    twice = await client.post(f"/api/v1/public/quotes/{tok}/accept", json={"name": "علی رضایی", "mobile": "09121112223",
                                                                           "code": code})
    assert twice.status_code == 409                                       # code is single-use
    async with sm() as s:
        q = await s.get(Quote, qid)
        inv = (await s.execute(select(Invoice))).scalar_one()
        item = await s.get(pv.PipelineItem, iid)
        pays = (await s.execute(select(Payment).order_by(Payment.installment_no))).scalars().all()
        assert q.status == "accepted" and q.accepted_name == "علی رضایی" and q.accepted_via == "public"
        assert inv.status == "issued" and inv.total == 4_400_000 and inv.quote_id == q.id and q.invoice_id == inv.id
        assert item.status == "won" and item.amount == 4_400_000
        assert [x.amount for x in pays] == [1_000_000, 1_700_000, 1_700_000] and sum(x.amount for x in pays) == inv.total
        assert all(x.invoice_id == inv.id for x in pays)
        assert (await s.execute(select(func.count()).select_from(Notification).where(
            Notification.user_id == owner.id, Notification.title.like("%پذیرفته شد%")))).scalar_one() == 1


async def test_accept_setting_off_does_not_win_the_deal_and_lines_are_snapshots(sm, make_user):
    owner = await make_user("o2@farazhonar.com", role="owner")
    async with sm() as s:
        p = await deal_env(s, owner)
        pr = await product(s, price=1_000_000)
        st = await bs.get_billing(s)
        st.accept_is_won = False
        it, _ = await pv.create_item(s, kind="deal", title="د", pipeline_id=p.id, owner_id=owner.id)
        q = await bs.create_quote(s, user=owner, item_id=it.id, lines=[line(pr, 1)])
        await bs.send_quote(s, q, owner, send_sms=False)
        pr.price = 9_000_000                                           # 6.4: price changes never touch documents
        inv = await bs.accept_quote(s, q, via="staff", name="کارمند", user=owner)
        assert it.status == "open" and inv.lines[0]["unit_price"] == 1_000_000 and inv.total == 1_100_000


async def test_expired_and_superseded_cannot_be_accepted(sm, make_user):
    u = await make_user("e@farazhonar.com", role="owner")
    async with sm() as s:
        p = await deal_env(s, u)
        pr = await product(s)
        it, _ = await pv.create_item(s, kind="deal", title="د", pipeline_id=p.id, owner_id=u.id)
        q = await bs.create_quote(s, user=u, item_id=it.id, lines=[line(pr, 1)], valid_until=jalali.tehran_today() - timedelta(days=1))
        with pytest.raises(Conflict):
            await bs.accept_quote(s, q, via="staff", user=u)
        assert await bs.expire_quotes(s) == 1 and q.status == "expired"


# ---------------- 6.3.5 inventory ----------------

async def test_stock_reserve_deduct_and_reverse(sm, make_user):
    u = await make_user("st@farazhonar.com", role="owner")
    async with sm() as s:
        p = await deal_env(s, u)
        pr = await product(s, stock=10)
        it, _ = await pv.create_item(s, kind="deal", title="د", pipeline_id=p.id, owner_id=u.id, lines=[
            {"product_id": pr.id, "title": pr.title, "qty": 3, "unit_price": pr.price}])
        await s.commit()
        pid, iid = pr.id, it.id
    async with sm() as s:
        await dispatch_once(sm)                                        # deal.created -> reserved
    async def level(wh="tehran"):
        async with sm() as s:
            lv = (await s.execute(select(StockLevel).where(StockLevel.product_id == pid, StockLevel.warehouse == wh))).scalar_one()
            return lv.on_hand, lv.reserved
    assert await level() == (10, 3)                                    # open deal reserves
    async with sm() as s:
        it = await s.get(pv.PipelineItem, iid)
        await pv.mark_won(s, it, u, planned_action="keep")
        await s.commit()
    await dispatch_once(sm)
    assert await level() == (7, 0)                                     # deducted, no longer reserved
    await dispatch_once(sm)                                            # replaying events never deducts twice
    assert await level() == (7, 0)
    async with sm() as s:
        it = await s.get(pv.PipelineItem, iid)
        await pv.reopen(s, it, u)
        await s.commit()
    await dispatch_once(sm)
    assert await level() == (10, 3)                                    # reversed and reserved again
    async with sm() as s:
        reasons = [m.reason for m in (await s.execute(select(StockMove).where(StockMove.ref == str(iid)).order_by(StockMove.at))).scalars()]
        assert reasons == ["deal_won", "deal_reopened"]


async def test_won_beyond_stock_warns_but_does_not_block_and_warehouse_by_source(sm, make_user):
    u = await make_user("w@farazhonar.com", role="owner")
    async with sm() as s:
        p = await deal_env(s, u)
        pr = await product(s, stock=2, wh="isfahan")
        from app.modules.pipelines.models import Source
        s.add_all([Source(name="اسنپ‌شاپ «صنایع دستی خراطی»"), Source(name="دیجی‌کالا FBD")])
        await s.flush()
        src = {x.name: x.id for x in (await s.execute(select(Source))).scalars()}
        it, _ = await pv.create_item(s, kind="deal", title="د", pipeline_id=p.id, owner_id=u.id,
                                     source_id=src["اسنپ‌شاپ «صنایع دستی خراطی»"],
                                     lines=[{"product_id": pr.id, "title": pr.title, "qty": 5, "unit_price": 1000}])
        assert await bs.item_warehouse(s, it) == "isfahan"
        assert bs.warehouse_for(None, "دیجی‌کالا FBD") == "digikala_fbd" and bs.warehouse_for(None, "سایت") == "tehran"
        await pv.mark_won(s, it, u, planned_action="keep")
        await s.commit()
    await dispatch_once(sm)
    async with sm() as s:
        lv = (await s.execute(select(StockLevel).where(StockLevel.warehouse == "isfahan"))).scalar_one()
        assert lv.on_hand == -3                                         # not blocked
        assert (await s.execute(select(func.count()).select_from(Notification).where(
            Notification.title.like("%موجودی انبار%")))).scalar_one() == 1


async def test_availability_badges(sm, make_user):
    u = await make_user("av@farazhonar.com", role="owner")
    async with sm() as s:
        p = await deal_env(s, u)
        pr = await product(s, stock=5)
        other, _ = await pv.create_item(s, kind="deal", title="دیگر", pipeline_id=p.id, owner_id=u.id,
                                        lines=[{"product_id": pr.id, "title": pr.title, "qty": 4, "unit_price": 1}])
        await bs.recompute_reserved(s)
        r = await bs.availability(s, [{"product_id": str(pr.id), "qty": 1}, {"product_id": str(pr.id), "qty": 2},
                                      {"product_id": str(pr.id), "qty": 9}, {"title": "بدون محصول", "qty": 1}], None)
        assert [x["badge"] for x in r] == ["green", "amber", "red", None]     # 5 on hand, 4 reserved by another deal


# ---------------- 6.3.6 payments ----------------

async def test_payment_status_transitions_and_invoice_status(sm, make_user):
    owner = await make_user("pay@farazhonar.com", role="owner")
    async with sm() as s:
        p = await deal_env(s, owner)
        pr = await product(s, price=1_000_000)
        it, _ = await pv.create_item(s, kind="deal", title="د", pipeline_id=p.id, owner_id=owner.id, lines=[
            {"product_id": pr.id, "title": pr.title, "qty": 1, "unit_price": 1_000_000}])
        inv = await bs.create_invoice(s, user=owner, item_id=it.id, issue=True, lines=[line(pr, 1, tax_percent=0)])
        it.amount = 1_000_000
        a = await bs.create_payment(s, item_id=it.id, amount=400_000, user=owner)
        b = await bs.create_payment(s, item_id=it.id, amount=600_000, user=owner)
        assert a.invoice_id == inv.id and it.payment_status == "unpaid" and inv.status == "issued"
        await bs.mark_paid(s, a, user=owner, method="cash")
        assert it.payment_status == "partial" and inv.status == "partially_paid" and inv.paid_total == 400_000
        await bs.mark_paid(s, b, user=owner, method="cheque", cheque_no="123")
        assert it.payment_status == "paid" and inv.status == "paid"
        await bs.set_bounced(s, b, owner)                               # a bounced cheque is not money
        assert b.status == "bounced" and it.payment_status == "partial" and inv.status == "partially_paid"
        with pytest.raises(Conflict):
            await bs.void_invoice(s, inv, "اشتباه", owner)              # paid money blocks voiding


async def test_mark_paid_goes_to_approval_queue_without_permission(sm, make_user):
    owner = await make_user("a1@farazhonar.com", role="owner")
    sales = await make_user("a2@farazhonar.com")
    async with sm() as s:
        p = await deal_env(s, owner)
        it, _ = await pv.create_item(s, kind="deal", title="د", pipeline_id=p.id, owner_id=sales.id, amount=500_000)
        pay = await bs.create_payment(s, item_id=it.id, amount=500_000, user=sales)
        await bs.mark_paid(s, pay, user=sales, method="card_to_card", reference="777")
        assert pay.status == "scheduled" and pay.claimed_by == sales.id and it.payment_status == "unpaid"
        with pytest.raises(bs.Forbidden):
            await bs.approve_payment(s, pay, sales)
        await bs.approve_payment(s, pay, owner)
        assert pay.status == "paid" and pay.approved_by == owner.id and pay.reference == "777"
        assert it.payment_status == "paid"


async def test_void_keeps_number_and_numbers_are_never_reused(sm, make_user):
    owner = await make_user("vd@farazhonar.com", role="owner")
    async with sm() as s:
        p = await deal_env(s, owner)
        pr = await product(s)
        it, _ = await pv.create_item(s, kind="deal", title="د", pipeline_id=p.id, owner_id=owner.id)
        i1 = await bs.create_invoice(s, user=owner, item_id=it.id, issue=True, lines=[line(pr, 1)])
        sched = await bs.create_schedule(s, it, count=2, first_due=jalali.tehran_today(), total=i1.total, invoice=i1)
        await bs.void_invoice(s, i1, "ثبت اشتباه", owner)
        i2 = await bs.create_invoice(s, user=owner, item_id=it.id, issue=True, lines=[line(pr, 1)])
        assert i1.status == "void" and i1.number == "103" and i2.number == "104"
        assert all(x.status == "cancelled" for x in sched)               # open installments of a void invoice
        with pytest.raises(Conflict):
            await bs.issue_invoice(s, i1, owner)


async def test_schedule_wizard_down_payment_and_amounts(sm, make_user):
    owner = await make_user("sc@farazhonar.com", role="owner")
    async with sm() as s:
        p = await deal_env(s, owner)
        it, _ = await pv.create_item(s, kind="deal", title="د", pipeline_id=p.id, owner_id=owner.id, amount=1_000_000)
        d = jalali.tehran_today()
        ps = await bs.create_schedule(s, it, count=3, first_due=d + timedelta(days=30), interval_days=15,
                                      down_payment=100_000, user=owner)
        assert [x.installment_no for x in ps] == [0, 1, 2, 3]
        assert [x.amount for x in ps] == [100_000, 300_000, 300_000, 300_000]
        assert [x.due_date for x in ps[1:]] == [d + timedelta(days=30), d + timedelta(days=45), d + timedelta(days=60)]
        with pytest.raises(Conflict):
            await bs.create_schedule(s, it, count=2, first_due=d, user=owner)      # already has a schedule


# ---------------- 6.3.7 automation ----------------

async def test_reminder_activity_exactly_n_days_before_due_once(sm, make_user):
    owner = await make_user("rem@farazhonar.com", role="owner")
    async with sm() as s:
        p = await deal_env(s, owner)
        st = await bs.get_billing(s)
        st.reminder_before, st.reminder_unit = 3, "days"
        it, _ = await pv.create_item(s, kind="deal", title="د", pipeline_id=p.id, owner_id=owner.id, amount=900_000)
        due = jalali.tehran_today() + timedelta(days=10)
        pay = await bs.create_payment(s, item_id=it.id, amount=900_000, due_date=due, installment_no=1, user=owner)
        assert pay.reminder_activity_id is None                          # created long before: nothing yet
        count = lambda: s.execute(select(func.count()).select_from(Activity).where(Activity.source == "payment"))  # noqa: E731
        for offset, expected in ((5, 0), (4, 0), (3, 1)):                # N=3 -> on due-3
            r = await bs.run_payment_automation(s, due - timedelta(days=offset))
            assert (await count()).scalar_one() == expected, offset
        await bs.run_payment_automation(s, due - timedelta(days=2))
        await bs.run_payment_automation(s, due - timedelta(days=3))
        assert (await count()).scalar_one() == 1                         # never duplicated
        a = (await s.execute(select(Activity).where(Activity.source == "payment"))).scalar_one()
        assert a.due_date == due - timedelta(days=3) and a.owner_id == owner.id and a.item_id == it.id
        await bs.mark_paid(s, pay, user=owner, method="cash")
        await s.refresh(a)
        assert a.deleted_at is not None                                  # paid: the follow-up is no longer needed


async def test_reminder_weeks_unit_creation_inside_window_and_sms_event(sm, make_user):
    owner = await make_user("rw@farazhonar.com", role="owner")
    async with sm() as s:
        p = await deal_env(s, owner)
        st = await bs.get_billing(s)
        st.reminder_before, st.reminder_unit, st.reminder_sms_enabled = 1, "weeks", True
        from app.modules.people.models import Person
        person = Person(display_name="مشتری", first_name="مشتری", auto_code=1)
        s.add(person)
        await s.flush()
        it, _ = await pv.create_item(s, kind="deal", title="د", pipeline_id=p.id, owner_id=owner.id, amount=100,
                                     person_id=person.id)
        d = jalali.tehran_today()
        far = await bs.create_payment(s, item_id=it.id, amount=100, due_date=d + timedelta(days=20), user=owner)
        near = await bs.create_payment(s, item_id=it.id, amount=100, due_date=d + timedelta(days=5), user=owner)   # inside the 7-day window
        assert far.reminder_activity_id is None and near.reminder_activity_id is not None
        ev = (await s.execute(select(OutboxEvent).where(OutboxEvent.type == "sms.requested"))).scalars().all()
        assert len(ev) == 1 and ev[0].payload["kind"] == "payment_reminder"


async def test_overdue_the_day_after_due_and_owner_notified_once(sm, make_user):
    owner = await make_user("od@farazhonar.com", role="owner")
    async with sm() as s:
        p = await deal_env(s, owner)
        it, _ = await pv.create_item(s, kind="deal", title="د", pipeline_id=p.id, owner_id=owner.id, amount=100)
        d = jalali.tehran_today()
        pay = await bs.create_payment(s, item_id=it.id, amount=100, due_date=d, user=owner)
        await bs.run_payment_automation(s, d)
        assert pay.status == "scheduled"                                 # due today is not overdue yet
        r = await bs.run_payment_automation(s, d + timedelta(days=1))
        assert pay.status == "overdue" and r["overdue"] == 1
        await bs.run_payment_automation(s, d + timedelta(days=2))
        assert (await s.execute(select(func.count()).select_from(Notification).where(
            Notification.title == "پرداخت عقب‌افتاد"))).scalar_one() == 1
        await bs.mark_paid(s, pay, user=owner, method="cash")            # an overdue payment can still be paid
        assert pay.status == "paid"


# ---------------- 6.3.8 PDF ----------------

async def test_pdf_renders_rtl_with_persian_numbers_and_is_cached(sm, make_user, tmp_path):
    owner = await make_user("pdf@farazhonar.com", role="owner")
    async with sm() as s:
        p = await deal_env(s, owner)
        pr = await product(s, price=1_250_000)
        st = await bs.get_billing(s)
        st.seller_name = "فرازهنر"
        it, _ = await pv.create_item(s, kind="deal", title="د", pipeline_id=p.id, owner_id=owner.id)
        q = await bs.create_quote(s, user=owner, item_id=it.id, lines=[line(pr, 2, discount_type="percent", discount_value=10)])
        html = pdf.render_html(q, st, "quote")
        assert "dir='rtl'" in html and "پیش‌فاکتور" in html
        data = pdf.render_pdf(q, st, "quote")
        assert data[:4] == b"%PDF" and q.pdf_key and q.pdf_hash
        again = pdf.render_pdf(q, st, "quote")
        assert again == data                                              # served from the cache
        f = tmp_path / "q.pdf"
        f.write_bytes(data)
        text = subprocess.run(["pdftotext", "-layout", str(f), "-"], capture_output=True, text=True).stdout
        text = "".join(ch for ch in text if ch not in "\u202a\u202b\u202c\u202d\u202e\u200e\u200f")   # bidi marks
        for needle in ("۲٬۴۷۵٬۰۰۰", "دو میلیون و چهارصد و هفتاد و پنج هزار ریال", "Q-۲۴", "۱۰"):
            assert needle in text, needle
        assert "2,475,000" not in text and "2475000" not in text          # Persian digits only
        q.notes = "تغییر"
        changed = pdf.content_hash(q, st, "quote")
        assert changed != q.pdf_hash                                      # editing invalidates the cache


async def test_template_cannot_fetch_remote_content(sm, make_user):
    owner = await make_user("tpl@farazhonar.com", role="owner")
    async with sm() as s:
        p = await deal_env(s, owner)
        pr = await product(s)
        st = await bs.get_billing(s)
        it, _ = await pv.create_item(s, kind="deal", title="د", pipeline_id=p.id, owner_id=owner.id)
        q = await bs.create_quote(s, user=owner, item_id=it.id, lines=[line(pr, 1)])
        st.template_html = "<div>{{number}}<img src='http://169.254.169.254/latest'></div>"
        data = pdf.render_pdf(q, st, "quote")                             # remote image is blocked, PDF still renders
        assert data[:4] == b"%PDF"


# ---------------- 6.4 products ----------------

async def test_product_unique_code_delete_used_deactivates_and_bulk_price(sm, make_user):
    u = await make_user("pr@farazhonar.com", role="owner")
    async with sm() as s:
        p = await deal_env(s, u)
        a = await product(s, "A-1", price=1_000_000)
        b = await product(s, "B-1", price=2_000_000)
        with pytest.raises(Conflict):
            await bs.create_product(s, {"code": "A-1", "title": "تکراری"}, u)
        it, _ = await pv.create_item(s, kind="deal", title="د", pipeline_id=p.id, owner_id=u.id, lines=[
            {"product_id": a.id, "title": a.title, "qty": 1, "unit_price": 1_000_000}])
        q = await bs.create_quote(s, user=u, item_id=it.id, lines=[line(a, 1)])
        assert await bs.delete_product(s, a, u) == "deactivated" and a.active is False
        assert await bs.delete_product(s, b, u) == "deleted"
        c = await product(s, "C-1", price=1_000_000)
        preview = await bs.bulk_price_update(s, group_id=None, percent=10, apply=False, user=u)
        assert c.price == 1_000_000 and preview["count"] == 1 and preview["changes"][0]["new"] == 1_100_000
        await bs.bulk_price_update(s, group_id=None, percent=10, apply=True, user=u)
        assert c.price == 1_100_000 and q.lines[0]["unit_price"] == 1_000_000      # documents keep their snapshot


# ---------------- API ----------------

async def test_api_flow_finance_list_pdf_and_payments(sm, make_user, client):
    owner = await make_user("api@farazhonar.com", role="owner")
    other = await make_user("api2@farazhonar.com")
    async with sm() as s:
        p = await deal_env(s, owner)
        pr = await product(s, price=2_000_000)
        it, _ = await pv.create_item(s, kind="deal", title="معامله API", pipeline_id=p.id, owner_id=owner.id, lines=[
            {"product_id": pr.id, "title": pr.title, "qty": 1, "unit_price": 2_000_000}])
        await s.commit()
        iid, pid = str(it.id), str(pr.id)
    h = await login(client, "api@farazhonar.com")
    r = await client.post("/api/v1/quotes", headers=h, json={"item_id": iid})
    assert r.status_code == 201, r.text
    q = r.json()
    assert q["number"] == "Q-24" and q["total"] == 2_000_000 and q["lines"][0]["product_id"] == pid
    assert (await client.get(f"/api/v1/quotes/{q['id']}/pdf", headers=h)).headers["content-type"] == "application/pdf"
    assert (await client.get(f"/api/v1/public/quotes/{q['public_url'].split('/')[-1]}")).status_code == 404     # not sent yet
    sent = await client.post(f"/api/v1/quotes/{q['id']}/send", headers=h, json={"sms": False})
    assert sent.status_code == 200
    conv = await client.post(f"/api/v1/quotes/{q['id']}/accept", headers=h)
    assert conv.status_code == 200, conv.text
    fin = await client.get(f"/api/v1/items/{iid}/finance", headers=h)
    assert fin.json()["invoices"][0]["status"] == "issued" and fin.json()["quotes"][0]["status"] == "accepted"
    sched = await client.post(f"/api/v1/items/{iid}/payment-schedule", headers=h, json={
        "count": 2, "first_due": (jalali.tehran_today() + timedelta(days=5)).isoformat(), "interval_days": 10})
    assert sched.status_code == 201 and [x["amount"] for x in sched.json()] == [1_000_000, 1_000_000]
    pay = await client.post(f"/api/v1/payments/{sched.json()[0]['id']}/pay", headers=h, json={"method": "cash"})
    assert pay.json()["status"] == "paid"
    assert (await client.get(f"/api/v1/items/{iid}/finance", headers=h)).json()["payment_status"] == "partial"
    lst = await client.get("/api/v1/finance/documents", headers=h)
    assert lst.json()["counts"] == {"all": 2, "invoice": 1, "quote": 1}
    only = await client.get("/api/v1/finance/documents?kind=invoice&q=" + "معامله", headers=h)
    assert len(only.json()["items"]) <= 1
    pending = await client.get("/api/v1/payments?pending=true", headers=h)
    assert pending.json()["total"] == 0
    # a user without invoices.manage cannot create invoices but can see products
    h2 = await login(client, "api2@farazhonar.com")
    assert (await client.post("/api/v1/invoices", headers=h2, json={"item_id": iid})).status_code == 403
    assert (await client.get("/api/v1/products", headers=h2)).status_code == 200
    assert "cost_price" not in (await client.get("/api/v1/products", headers=h2)).json()["items"][0]


async def test_api_totals_endpoint_matches_fixture(sm, make_user, client):
    await make_user("t@farazhonar.com")
    h = await login(client, "t@farazhonar.com")
    for c in json.loads(FIXTURE.read_text()):
        r = await client.post(f"/api/v1/documents/totals?shipping={c['shipping']}&doc_discount={c['doc_discount']}",
                              headers=h, json=c["lines"])
        assert r.status_code == 200, r.text
        assert r.json() == c["expected"], c["name"]


async def test_settings_secret_is_masked_and_template_requires_permission(sm, make_user, client):
    await make_user("ow@farazhonar.com", role="owner")
    await make_user("us@farazhonar.com")
    h = await login(client, "ow@farazhonar.com")
    r = await client.put("/api/v1/billing/settings", headers=h, json={
        "gateway_driver": "mock", "gateway_config": {"merchant_id": "abcdef-123456"}, "discount_threshold": 15})
    assert r.status_code == 200 and r.json()["gateway_config"]["merchant_id"].startswith("••••")
    assert "abcdef" not in r.text
    r = await client.put("/api/v1/billing/settings", headers=h, json={"gateway_config": r.json()["gateway_config"]})
    async with sm() as s:
        assert (await bs.get_billing(s)).gateway_config["merchant_id"] == "abcdef-123456"     # masked value kept the secret
    h2 = await login(client, "us@farazhonar.com")
    assert (await client.put("/api/v1/billing/settings", headers=h2, json={"paper": "A5"})).status_code == 403
    assert "gateway_config" not in (await client.get("/api/v1/billing/settings", headers=h2)).json()


async def test_mock_gateway_payment_marks_invoice_paid(sm, make_user, client):
    owner = await make_user("gw@farazhonar.com", role="owner")
    async with sm() as s:
        p = await deal_env(s, owner)
        pr = await product(s, price=1_000_000, tax=0)
        st = await bs.get_billing(s)
        st.gateway_driver = "mock"
        it, _ = await pv.create_item(s, kind="deal", title="د", pipeline_id=p.id, owner_id=owner.id)
        q = await bs.create_quote(s, user=owner, item_id=it.id, lines=[line(pr, 1)])
        await bs.send_quote(s, q, owner, send_sms=False)
        inv = await bs.accept_quote(s, q, via="staff", user=owner)
        await s.commit()
        tok, iid = q.public_token, inv.id
    r = await client.post(f"/api/v1/public/quotes/{tok}/pay")
    assert r.status_code == 200, r.text
    txn = r.json()["txn"]
    cb = await client.get(f"/api/v1/public/pay/{tok}/callback?txn={txn}&status=OK")
    assert cb.json()["paid"] is True
    async with sm() as s:
        i = await s.get(Invoice, iid)
        assert i.status == "paid" and i.paid_total == 1_000_000
