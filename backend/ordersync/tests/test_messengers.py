import json

import httpx

from src import messengers


class Fake:
    def __init__(self, updates):
        self.updates, self.calls = updates, []

    def post(self, path, json=None, **kw):
        self.calls.append((path, json))
        result = self.updates if path.endswith("getUpdates") else True
        return httpx.Response(200, json={"ok": True, "result": result},
                              request=httpx.Request("POST", "http://x" + path))

    def close(self):
        pass


def test_chat_ids():
    assert messengers.parse_chat_id("12") == 12
    assert messengers.parse_chat_id("bale:12") == "bale:12"
    assert messengers.parse_chat_id("@chan") == "@chan"
    assert messengers.parse_chat_id("nope") is None


def test_bale_messages_are_routed_to_bale(tmp_path):
    client = messengers.MessengerClient("t", "b", timeout=5, state_path=tmp_path / "o.json")
    tg, bale = Fake([]), Fake([])
    client._clients = {"telegram": tg, "bale": bale}
    client.post("/sendMessage", json={"chat_id": "bale:7", "text": "a"})
    client.post("/sendMessage", json={"chat_id": 8, "text": "b"})
    assert bale.calls == [("/sendMessage", {"chat_id": "7", "text": "a"})]     # prefix removed
    assert tg.calls == [("/sendMessage", {"chat_id": 8, "text": "b"})]


def test_updates_of_both_bots_are_merged_and_bale_chats_are_tagged(tmp_path):
    client = messengers.MessengerClient("t", "b", timeout=5, state_path=tmp_path / "o.json")
    update = {"update_id": 5, "message": {"chat": {"id": 7}, "text": "/report"}}
    client._clients = {"telegram": Fake([]), "bale": Fake([update])}
    client.post("/getUpdates", json={"offset": 0})          # first sight only skips the backlog
    client._clients["bale"].updates = [{**update, "update_id": 6}]
    merged = client.post("/getUpdates", json={"offset": 0}).json()["result"]
    assert [u["message"]["chat"]["id"] for u in merged] == ["bale:7"]
