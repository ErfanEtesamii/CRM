"""The CRM's SMS panel drives the same controller as the bot buttons (src/panel_bridge.py)."""
import json
import time

from src.panel_bridge import PanelBridge
from src.sms_batch import BUTTON_CLEAR, BUTTON_TEST
from tests.test_sms_batch import _enqueue, _env, _run, repo, world  # noqa: F401  (shared fixtures)


def _send(bridge, repo, tmp_path, action, at=None, **args):
    (tmp_path / "inbox" / "c.json").write_text(
        json.dumps({"id": "c1", "action": action, "at": at or time.time(), "args": args}), encoding="utf-8")
    bridge.run(repo)
    state = json.loads((tmp_path / "state.json").read_text(encoding="utf-8"))
    return [r for r in state["results"] if r["id"] == "c1"][-1], state


def test_state_edit_clear_and_stale_commands(repo, world, tmp_path):
    _, sms, ctl, _ = world
    _enqueue(sms, repo, 2)
    bridge = PanelBridge(ctl, tmp_path)
    bridge.run(repo)
    state = json.loads((tmp_path / "state.json").read_text(encoding="utf-8"))
    assert state["counts"]["pending"] == 2 and len(state["queue"]) == 2 and state["batch"] is None
    rowid = state["queue"][0]["rowid"]

    result, state = _send(bridge, repo, tmp_path, "edit", rowid=rowid, name="جواد رضایی", phone="09121234567")
    assert result["ok"] and state["queue"][0]["name"] == "جواد رضایی"
    result, _ = _send(bridge, repo, tmp_path, "edit", rowid=rowid, phone="123")
    assert not result["ok"]
    result, state = _send(bridge, repo, tmp_path, "clear", at=time.time() - 600)
    assert not result["ok"] and state["counts"]["pending"] == 2        # an old command never runs
    result, state = _send(bridge, repo, tmp_path, "clear")
    assert result["ok"] and state["counts"]["pending"] == 0
    assert not (tmp_path / "inbox" / "c.json").exists()


def test_start_sends_the_queue(repo, world, tmp_path):
    _, sms, ctl, _ = world
    _enqueue(sms, repo, 1)
    bridge = PanelBridge(ctl, tmp_path)
    result, state = _send(bridge, repo, tmp_path, "start", override_quiet=True, ip="192.168.1.43")
    assert result["ok"], result
    assert state["batch"]["state"] == "running" and state["batch"]["total"] == 1
    result, _ = _send(bridge, repo, tmp_path, "clear")
    assert not result["ok"]                                              # not while sending


def test_custom_text_and_hidden_buttons(world, monkeypatch):
    from src.customer_sms import build_message
    _, _, ctl, _ = world
    monkeypatch.setenv("CUSTOMER_SMS_TEXT", "سلام {name}")
    assert build_message("مینا") == "سلام مینا"
    monkeypatch.setenv("CUSTOMER_SMS_HIDDEN", "clear,test")
    labels = [b["text"] for row in ctl.sms1_keyboard()["keyboard"] for b in row]
    assert BUTTON_CLEAR not in labels and BUTTON_TEST not in labels and len(labels) == 7
