"""Part 7 bots: link codes, commands, callbacks, dedupe, broadcast, express counter (fake HTTP, never the real API)."""
from datetime import timedelta

from app.shared.jalali import tehran_today
import pytest
from sqlalchemy import select, update

from app.core.base import utcnow
from app.core.events import dispatch_once
from app.modules.activities.models import Activity
from app.modules.bots import service as bs
from app.modules.bots.models import BotChannel, BotLinkCode
from app.modules.identity.models import User
from app.modules.pipelines import service as pv
from app.seed import ensure_activity_types


@pytest.fixture
def sent(monkeypatch):
    out = []

    async def fake(url, payload):
        out.append((url.rsplit("/", 1)[-1], payload))
        return 200, {"ok": True, "result": {}}
    monkeypatch.setattr(bs, "HTTP", fake)
    monkeypatch.setattr(bs, "_cfg", lambda t: ("TOKEN", "https://api.test"))
    return out


def msg(chat, text, uid=1):
    return {"update_id": uid, "message": {"chat": {"id": chat}, "text": text}}


async def link(s, user, chat="555", transport="telegram"):
    code = (await bs.create_link_code(s, user, transport))["code"]
    assert await bs.handle_update(s, transport, msg(chat, f"/start {code}", 1))
    await s.refresh(user)


async def test_link_code_single_use_and_expiry(sm, make_user, sent):
    u = await make_user("b1@x.com")
    async with sm() as s:
        user = await s.get(User, u.id)
        c = (await bs.create_link_code(s, user, "telegram"))["code"]
        assert (await bs.consume_link_code(s, "telegram", "9", c)).id == u.id
        assert await bs.consume_link_code(s, "telegram", "10", c) is None           # single use
        c2 = (await bs.create_link_code(s, user, "bale"))["code"]
        await s.execute(update(BotLinkCode).values(expires_at=utcnow() - timedelta(minutes=1)))
        assert await bs.consume_link_code(s, "bale", "9", c2) is None               # expired
        raw = (await s.execute(select(BotLinkCode.code_hash))).scalars().all()
        assert c not in raw and c2 not in raw                                       # stored hashed


async def test_commands_callbacks_and_dedupe(sm, make_user, sent):
    owner = await make_user("b2@x.com")
    other = await make_user("b3@x.com")
    async with sm() as s:
        types = await ensure_activity_types(s)
        user = await s.get(User, owner.id)
        await link(s, user)
        assert user.telegram_chat_id == "555"
        a = Activity(type_id=types["تماس جدید"].id, title="تماس با علی", owner_id=owner.id, due_date=tehran_today(), due_at=utcnow() + timedelta(hours=1))
        b = Activity(type_id=types["تماس جدید"].id, title="مال دیگری", owner_id=other.id, due_date=tehran_today(), due_at=utcnow() + timedelta(hours=1))
        s.add_all([a, b])
        await s.flush()
        n = len(sent)
        await bs.handle_update(s, "telegram", msg("555", "/today", 2))
        assert len(sent) == n + 1 and "تماس با علی" in sent[-1][1]["text"] and "مال دیگری" not in sent[-1][1]["text"]
        n = len(sent)
        await bs.handle_update(s, "telegram", msg("555", "/today", 2))               # same update_id: ignored
        assert len(sent) == n
        cb = lambda uid, data: {"update_id": uid, "callback_query": {"id": "q", "data": data, "message": {"chat": {"id": 555}}}}
        await bs.handle_update(s, "telegram", cb(3, f"act:done:{b.id}"))             # someone else's activity
        await s.refresh(b)
        assert not b.done
        old = a.due_at
        await bs.handle_update(s, "telegram", cb(4, f"act:1h:{a.id}"))
        await s.refresh(a)
        assert a.due_at > old
        await bs.handle_update(s, "telegram", cb(5, f"act:done:{a.id}"))
        await s.refresh(a)
        assert a.done
        # unknown chat gets no data
        n = len(sent)
        await bs.handle_update(s, "telegram", msg("999", "/today", 6))
        assert all("تماس با علی" not in p["text"] for _, p in sent[n:])


async def test_broadcast_to_channels_and_unconfigured_noop(sm, make_user, sent, monkeypatch):
    async with sm() as s:
        s.add(BotChannel(name="سفارش", transport="telegram", chat_id="-100", topics=["new_orders"], active=True))
        s.add(BotChannel(name="خاموش", transport="bale", chat_id="-200", topics=["new_orders"], active=False))
        await s.flush()
        assert await bs.broadcast(s, "new_orders", "سفارش جدید") == 1
        assert sent[-1][1]["chat_id"] == "-100"
        assert await bs.broadcast(s, "other_topic", "x") == 0
        monkeypatch.setattr(bs, "_cfg", lambda t: ("", ""))
        assert await bs.broadcast(s, "new_orders", "x") == 0


async def test_express_announcement_counter(sm, make_user, sent):
    owner = await make_user("b4@x.com")
    async with sm() as s:
        await ensure_activity_types(s)
        p = await pv.save_pipeline(s, kind="deal", name="سفارشات", stages_in=[pv.StageIn(name="جدید", default_probability=10)])
        st = (await pv.stages(s, p.id))[0]
        s.add(BotChannel(name="سفارش", transport="telegram", chat_id="-100", topics=["new_orders"], active=True))
        await pv.create_item(s, kind="deal", title="سفارش", pipeline_id=p.id, stage_id=st.id, owner_id=owner.id, user=None)
        await s.commit()
    for _ in range(5):
        if await dispatch_once(sm) == 0:
            break
    assert any(m == "sendMessage" and p["chat_id"] == "-100" for m, p in sent)
