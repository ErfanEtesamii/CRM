"""Website assistant (Aida), accounting (Hesabfa push, Sepidar workbook), VoIP presets and click-to-call guards."""
import io

import pytest
from httpx import ASGITransport, AsyncClient
from openpyxl import load_workbook
from sqlalchemy import select

from app.core.events import dispatch_once
from app.main import app
from app.modules.acquisition import accounting as acc, aida
from app.modules.acquisition import service as acq
from app.modules.acquisition.models import AccountingPush, CallEvent, ChatSession
from app.modules.billing import service as bs
from app.modules.identity.service import Conflict
from app.modules.integrations import settings as modset
from app.modules.people import service as ps
from app.modules.pipelines import service as pv
from app.modules.pipelines.models import PipelineItem
from tests.test_billing import deal_env, line, product


@pytest.fixture
async def client():
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as c:
        yield c


def test_faq_matching():
    faq = [{"q": "هزینه ارسال به تهران", "a": "رایگان"}, {"q": "هدیه سازمانی دارید", "a": "بله"}]
    assert aida.faq_answer(faq, "ارسال تهران چنده؟") == "رایگان"
    assert aida.faq_answer(faq, "سلام") is None


async def test_aida_answers_asks_contact_and_makes_one_lead(sm, make_user):
    u = await make_user("aida@x.com", role="manager")
    async with sm() as s:
        pl = await pv.save_pipeline(s, kind="case", name="سرنخ", stages_in=[pv.StageIn(name="جدید")])
        with pytest.raises(Conflict):
            await aida.start(s, None, None)                                   # off by default
        await modset.put(s, "aida", {"enabled": True, "faq": [{"q": "هدیه سازمانی دارید", "a": "بله، پک سازمانی داریم."}],
                                     "pipeline_id": str(pl.id), "owner_id": str(u.id), "ask_contact_after": 2})
        c = await aida.start(s, "https://site/x", "1.1.1.1")
        r1 = await aida.message(s, c, "هدیه سازمانی برای کارکنان دارید؟")
        assert r1["reply"].startswith("بله") and not r1["ask_contact"]
        r2 = await aida.message(s, c, "قیمتش چند است؟")
        assert r2["ask_contact"] and "شماره" in r2["reply"]                  # fallback + contact prompt
        r3 = await aida.message(s, c, "سارا نیک ۰۹۱۲۱۱۱۲۲۳۳")
        assert r3["lead"]
        await s.commit()
        c = await s.get(ChatSession, c.id)
        assert c.name == "سارا نیک" and c.mobile == "09121112233" and c.item_id
        it = await s.get(PipelineItem, c.item_id)
        assert it.owner_id == u.id and "قیمتش" in it.description
        await aida.message(s, c, "09121112233")                              # again: no second lead
        assert (await s.execute(select(PipelineItem).where(PipelineItem.pipeline_id == pl.id))).scalars().all().__len__() == 1


async def test_hesabfa_push_once_and_errors_recorded(sm, make_user):
    owner = await make_user("acc@x.com", role="owner")
    calls = []

    async def fake_http(url, body):
        calls.append((url.rsplit("/", 2)[-2] + "/" + url.rsplit("/", 1)[-1], body))
        if url.endswith("invoice/save") and body["invoice"]["Number"] == "BAD":
            return {"Success": False, "ErrorMessage": "کالا یافت نشد"}
        return {"Success": True, "Result": {"Number": body.get("invoice", {}).get("Number", "C")}}
    acc.HTTP = fake_http
    try:
        async with sm() as s:
            p = await deal_env(s, owner)
            pr = await product(s, price=1_000_000)
            it, _ = await pv.create_item(s, kind="deal", title="د", pipeline_id=p.id, owner_id=owner.id)
            inv = await bs.create_invoice(s, user=owner, item_id=it.id, issue=True, lines=[line(pr, 2)])
            await acc.save(s, {"provider": "hesabfa", "auto_push": True, "api_key": "K", "login_token": "T"})
            rec = await acc.push_invoice(s, inv.id)
            assert rec.ok and [c[0] for c in calls] == ["contact/save", "invoice/save"]
            body = calls[1][1]["invoice"]
            assert body["InvoiceItems"][0]["Quantity"] == 2 and body["InvoiceItems"][0]["UnitPrice"] == 1_000_000 and calls[1][1]["apiKey"] == "K"
            assert (await acc.push_invoice(s, inv.id)).ok and len(calls) == 2      # already sent: no second call
            inv.number = "BAD"
            bad = await acc.push_invoice(s, inv.id, force=True)
            assert not bad.ok and "کالا یافت نشد" in bad.error
            await s.commit()
            assert len((await s.execute(select(AccountingPush))).scalars().all()) == 1
            wb = load_workbook(io.BytesIO(await acc.sepidar_workbook(s)))
            rows = list(wb.active.values)
            assert rows[0][0] == "شماره فاکتور" and rows[1][7] == 2
    finally:
        acc.HTTP = None


async def test_voip_presets_and_dial_guards(sm, make_user, client):
    u = await make_user("voip@x.com", role="manager")
    async with sm() as s:
        await ps.create_person(s, first_name="علی", phones=[ps.PhoneIn("09124445566", "mobile", True)], source="api")
        await acq.ensure_token(s)
        await modset.put(s, "telephony", {"enabled": True, "preset": "gap", "extensions": {"101": str(u.id)}})
        token = (await acq.tel_settings(s))["token"]
        with pytest.raises(Conflict):
            await acq.dial(s, u, "09124445566")                               # no click-to-call URL yet
        await s.commit()
    r = await client.post(f"/api/v1/acquisition-public/call/{token}", json={"from": "09124445566", "to": "101", "event": "ringing"})
    assert r.status_code == 200 and r.json()["known"]
    async with sm() as s:
        ev = (await s.execute(select(CallEvent))).scalar_one()
        assert ev.extension == "101" and ev.user_id == u.id and ev.direction == "in"
