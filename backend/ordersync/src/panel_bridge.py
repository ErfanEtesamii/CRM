"""The bot's «📱 پنل پیامکی», driven from the CRM.

The CRM and this process only share a folder (PANEL_DIR):
  state.json        written here every few seconds: queue, counts, batch progress, recent results
  inbox/<id>.json   one command written by the CRM, executed here and deleted
Everything is done by the same SmsBatchController / Repository calls the Telegram buttons use, so quiet
hours, name review, routes and retries behave identically. A command older than two minutes is dropped:
a "send" pressed while this process was down must never fire later."""
from __future__ import annotations

import json
import os
import time
from collections import deque
from datetime import datetime, timedelta, timezone
from pathlib import Path

from src.customer_sms import (CustomerSmsError, build_message, clean_full_name, first_name_of,
                              normalize_iran_mobile)
from src.logger import get_logger
from src.sms_batch import _IP_KEY, parse_ip_checked

log = get_logger(__name__)

WEB = "web"                       # pseudo chat id: replies to it are collected for the CRM
COMMAND_TTL = 120
QUEUE_LIMIT = 300


class Refused(Exception):
    pass


class PanelBridge:
    def __init__(self, controller, directory: str | Path) -> None:
        self.ctrl = controller
        self.dir = Path(directory)
        (self.dir / "inbox").mkdir(parents=True, exist_ok=True)
        self.results: deque[dict] = deque(maxlen=30)
        self._said: list[str] = []
        original = controller._say

        def say(chat_id, text, keyboard=None):
            if chat_id == WEB:
                self._said.append(text)
                self._result("", "message", True, text)
            else:
                original(chat_id, text, keyboard)

        controller._say = say

    def _result(self, command_id: str, action: str, ok: bool, message: str) -> None:
        self.results.append({"id": command_id, "action": action, "ok": ok, "message": message,
                             "at": datetime.now(timezone.utc).isoformat()})

    # ---------------- commands ----------------

    def run(self, repo) -> None:
        for path in sorted((self.dir / "inbox").glob("*.json"), key=lambda p: p.stat().st_mtime):
            try:
                command = json.loads(path.read_text(encoding="utf-8"))
                path.unlink()      # delete first: a command runs at most once
            except (OSError, ValueError):
                log.exception("panel: unreadable command %s", path.name)
                path.unlink(missing_ok=True)
                continue
            self.execute(command, repo)
        try:
            self.write_state(repo)
        except Exception:
            log.exception("panel: could not write the state file")

    def execute(self, command: dict, repo) -> None:
        command_id, action = str(command.get("id")), str(command.get("action"))
        handler = getattr(self, f"do_{action}", None)
        self._said = []
        try:
            if handler is None:
                raise Refused("دستور ناشناخته")
            if time.time() - float(command.get("at") or 0) > COMMAND_TTL:
                raise Refused("دستور قدیمی بود و اجرا نشد")
            with self.ctrl._lock:
                message = handler(repo, command.get("args") or {})
            self._result(command_id, action, True, message or (self._said[-1] if self._said else "انجام شد"))
        except Refused as exc:
            self._result(command_id, action, False, str(exc))
        except Exception:
            log.exception("panel: command %s failed", action)
            self._result(command_id, action, False, "اجرا نشد؛ گزارش سرویس را ببینید")

    def _idle(self, repo) -> None:
        state = self.ctrl._load(repo)
        if state and state.get("state") == "running":
            raise Refused("ارسال در حال انجام است؛ بعد از پایانش دوباره امتحان کنید")

    def _can_send(self) -> None:
        if not self.ctrl._sms.is_enabled():
            raise Refused("ارسال پیامک مشتری غیرفعال است (تنظیمات یا گوشی)")
        if _dry_run():
            raise Refused("حالت آزمایشی روشن است؛ چیزی ارسال نمی‌شود")

    def do_start(self, repo, args) -> str:
        ctrl = self.ctrl
        self._idle(repo)
        self._can_send()
        if ctrl._sms.mode() != "manual":
            raise Refused("حالت خودکار است؛ پیام‌ها خودشان ارسال می‌شوند")
        ctrl._release_names(repo)
        now = ctrl._now()
        ready = repo.count_pending_customer_sms() - repo.count_review_customer_sms()
        if ready - ctrl._stale_count(repo, now, exclude_review=True) <= 0:
            raise Refused("پیام آماده‌ی ارسالی در صف نیست")
        quiet = ctrl._in_quiet_hours(now)
        if quiet and not args.get("override_quiet"):
            raise Refused(f"الان ساعت سکوت ({ctrl._quiet_label()}) است")
        mode = ctrl.route_mode()
        ip = "" if mode == "cloud" else None
        if mode == "ask":
            raw = str(args.get("ip") or "").strip()
            if args.get("cloud"):
                ip = ""
            elif raw:
                ip, _ = parse_ip_checked(raw)
                if not ip:
                    raise Refused("آی‌پی قابل قبول نیست؛ فقط آی‌پی شبکه‌ی داخلی گوشی")
            else:
                ip = repo.get_report_marker(_IP_KEY)
                if not ip:
                    raise Refused("آی‌پی گوشی را وارد کنید")
        ctrl._start(repo, ip, quiet)
        return "ارسال شروع شد"

    def do_cancel(self, repo, args) -> str:
        state = self.ctrl._load(repo)
        if not state or state.get("state") == "running":
            raise Refused("درخواست منتظری برای لغو نیست")
        self.ctrl._save(repo, None)
        self.ctrl._say_all("❌ ارسال پیامک‌ها لغو شد. پیام‌ها در صف می‌مانند.")
        return "لغو شد"

    def do_clear(self, repo, args) -> None:
        self._idle(repo)
        self.ctrl._clear_answer(WEB, repo, True)

    def do_retry(self, repo, args) -> None:
        self._idle(repo)
        self.ctrl._retry_answer(WEB, repo, True)

    def do_approve(self, repo, args) -> str:
        if args.get("all"):
            ids = [r[0] for r in repo.list_review_customer_sms(0, QUEUE_LIMIT)]
        else:
            ids = [int(args.get("rowid", 0))]
        done = sum(1 for i in ids if repo.approve_customer_sms_name(i))
        if not done:
            raise Refused("این پیام دیگر در صف نیست")
        return f"{done} اسم تأیید شد"

    def do_edit(self, repo, args) -> str:
        rowid = int(args.get("rowid", 0))
        name = phone = None
        if str(args.get("phone") or "").strip():
            phone = normalize_iran_mobile(str(args["phone"]))
            if phone is None:
                raise Refused("شماره معتبر نیست؛ موبایل ۱۱ رقمی بنویسید")
        if str(args.get("name") or "").strip():
            name = clean_full_name(str(args["name"]))
            if not name or any(c.isdigit() for c in name) or len(name) < 2 or first_name_of(name) is None:
                raise Refused("اسم معتبر نیست؛ فقط حروف بنویسید")
        if not (name or phone):
            raise Refused("چیزی برای تغییر نبود")
        if not repo.update_customer_sms_recipient(
                rowid, phone=phone, customer_name=name, first_name=first_name_of(name) if name else None):
            raise Refused("این پیام دیگر در صف نیست")
        if name:       # typed by a person: approved, and remembered for next time
            original = repo.get_customer_sms_name_original(rowid)
            if original:
                repo.remember_name_fix(original, first_name_of(name))
            repo.mark_customer_sms_name_ok(rowid)
        return "ذخیره شد"

    def do_test(self, repo, args) -> None:
        self._idle(repo)
        self._can_send()
        self.ctrl._test_send(WEB, repo)

    def do_demo(self, repo, args) -> str:
        self._idle(repo)
        self._can_send()
        phone = normalize_iran_mobile(str(args.get("phone") or ""))
        if not phone:
            raise Refused("شماره معتبر نیست؛ موبایل ۱۱ رقمی بنویسید")
        name = clean_full_name(str(args.get("name") or "")) if args.get("name") else None
        try:
            sent = self.ctrl._send_one(WEB, repo, phone, build_message(first_name_of(name) if name else None), "دمو")
        except CustomerSmsError as exc:
            raise Refused(str(exc)) from None
        if not sent:
            raise Refused(self._said[-1] if self._said else "ارسال نشد")
        return "دمو به گوشی داده شد؛ نتیجه در همین صفحه می‌آید"

    # ---------------- state ----------------

    def snapshot(self, repo) -> dict:
        ctrl = self.ctrl
        now = ctrl._now()
        by = repo.count_customer_sms_by_status()
        review = {r[0]: r[6] for r in repo.list_review_customer_sms(0, QUEUE_LIMIT)}
        queue = [{"rowid": rowid, "platform": platform, "order_id": order_id, "phone": phone, "name": name or "",
                  "first_name": first or "", "review": rowid in review, "original": review.get(rowid) or ""}
                 for rowid, platform, order_id, phone, name, first
                 in repo.list_pending_customer_sms_recipients(0, QUEUE_LIMIT)]
        batch = ctrl._load(repo)
        return {
            "at": time.time(),
            "enabled": ctrl._sms.is_enabled(),
            "mode": ctrl._sms.mode(),
            "dry_run": _dry_run(),
            "route_mode": ctrl.route_mode(),
            "quiet": ctrl._in_quiet_hours(now),
            "quiet_label": ctrl._quiet_label(),
            "last_ip": repo.get_report_marker(_IP_KEY) or "",
            "test_phone": os.getenv("CUSTOMER_SMS_TEST_PHONE", ""),
            "sample": build_message("جواد"),
            "counts": {"pending": by.get("pending", 0), "review": repo.count_review_customer_sms(),
                       "stale": ctrl._stale_count(repo, now), "unconfirmed": by.get("accepted", 0),
                       "sent24": repo.count_customer_sms_sent_since(now - timedelta(hours=24)),
                       "failed": by.get("failed", 0), "skipped": by.get("skipped", 0)},
            "batch": None if not batch else {"state": batch.get("state"), "total": batch.get("total") or batch.get("pending"),
                                             "done": len(batch.get("handed", []))},
            "queue": queue,
            "unconfirmed": [{"platform": p, "order_id": o, "phone": ph}
                            for p, o, ph, _ in repo.list_customer_sms_by_status("accepted", 50)],
            "results": list(self.results),
        }

    def write_state(self, repo) -> None:
        temp = self.dir / "state.tmp"
        temp.write_text(json.dumps(self.snapshot(repo), ensure_ascii=False), encoding="utf-8")
        os.replace(temp, self.dir / "state.json")


def _dry_run() -> bool:
    from src.customer_sms import settings
    return bool(settings.dry_run) or os.getenv("CUSTOMER_SMS_DRY_RUN", "false").strip().lower() == "true"
