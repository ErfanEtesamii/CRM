"""Bulk-SMS provider drivers map their documented responses (no network: a fake http function)."""
from app.modules.sms import drivers as d


def fake(code, data, seen):
    async def http(method, url, **kw):
        seen.append((method, url, kw))
        return code, data
    return http


async def test_kavenegar_ok_and_error():
    seen = []
    r = await d.KavenegarDriver({"api_key": "K", "sender": "1000"}, fake(200, {"return": {"status": 200}, "entries": [{"messageid": 77}]}, seen)).send("0912", "سلام")
    assert r.ok and r.provider_id == "77" and "/K/sms/send.json" in seen[0][1] and seen[0][2]["data"]["receptor"] == "0912"
    r = await d.KavenegarDriver({"api_key": "K"}, fake(400, {"return": {"status": 418}}, [])).send("0912", "x")
    assert not r.ok and not r.retryable and r.error == "kavenegar_418"
    assert not (await d.KavenegarDriver({}, fake(200, {}, [])).send("0912", "x")).ok


async def test_smsir_ippanel_melipayamak_ghasedak():
    seen = []
    assert (await d.SmsIrDriver({"api_key": "A", "sender": "3000"}, fake(200, {"status": 1, "data": {"messageIds": [5]}}, seen)).send("0912", "x")).provider_id == "5"
    assert seen[-1][2]["headers"]["X-API-KEY"] == "A" and seen[-1][2]["json"]["mobiles"] == ["0912"]
    assert (await d.IppanelDriver({"api_key": "B"}, fake(200, {"status": "OK", "data": {"message_id": 9}}, seen)).send("0912", "x")).provider_id == "9"
    assert (await d.MelipayamakDriver({"username": "u", "password": "p"}, fake(200, {"RetStatus": 1, "Value": "123"}, seen)).send("0912", "x")).provider_id == "123"
    bad = await d.MelipayamakDriver({"username": "u", "password": "p"}, fake(200, {"RetStatus": 0}, seen)).send("0912", "x")
    assert not bad.ok and bad.error == "melipayamak_0"
    assert (await d.GhasedakDriver({"api_key": "G"}, fake(200, {"result": {"code": 200}, "items": [44]}, seen)).send("0912", "x")).provider_id == "44"
    retry = await d.SmsIrDriver({"api_key": "A"}, fake(503, {}, seen)).send("0912", "x")
    assert not retry.ok and retry.retryable


async def test_modirpayamak_token_uses_the_edge_api_and_password_lines_keep_the_old_one():
    seen = []
    r = await d.ModirPayamakDriver({"api_key": "TK", "sender": "+983000"}, fake(200, {"meta": {"status": True}, "data": {"message_outbox_ids": [11]}}, seen)).send("09121234567", "سلام")
    assert r.ok and r.provider_id == "11" and seen[0][1] == d.ModirPayamakDriver.EDGE_URL
    assert seen[0][2]["headers"] == {"Authorization": "TK"} and seen[0][2]["json"]["params"]["recipients"] == ["+989121234567"]
    await d.ModirPayamakDriver({"username": "u", "password": "p"}, fake(200, {"RetStatus": 1}, seen)).send("0912", "x")
    assert "payamak-panel" in seen[1][1]


async def test_custom_http_fills_placeholders_safely():
    seen = []
    cfg = {"api_url": "https://sms.test/send?k={api_key}", "api_key": "a&b", "sender": "3000",
           "headers": '{"X-Key": "{api_key}"}', "body": '{"mobile": "{to}", "msg": "{text}", "from": "{sender}"}'}
    r = await d.CustomHttpDriver(cfg, fake(200, {"id": 5}, seen)).send("0912", 'x " {api_key}')
    assert r.ok and r.provider_id == "5" and seen[0][1] == "https://sms.test/send?k=a%26b"
    assert seen[0][2]["json"] == {"mobile": "0912", "msg": 'x " {api_key}', "from": "3000"}
    assert not (await d.CustomHttpDriver({**cfg, "body": "{bad"}, fake(200, {}, [])).send("0912", "x")).ok
    assert not (await d.CustomHttpDriver({}, fake(200, {}, [])).send("0912", "x")).ok
