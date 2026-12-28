"""Supervisor process of the embedded Order Sync engine: `python -m app.modules.ordersync.runner`.

Run exactly one. It starts `python -m src.main` in backend/ordersync with the environment built from the
panel (and nothing from the CRM's own environment), restarts it when the settings change, and writes a
heartbeat and the last log lines back for the «اتوماسیون سفارشات» page."""
import asyncio
import hashlib
import json
import logging
import os
import signal
import subprocess
import sys
import threading
import time
from collections import deque
from pathlib import Path

from app.core.base import utcnow
from app.core.config import get_settings
from app.core.context import Actor, set_actor, set_tenant
from app.core.db import sessionmaker
from app.models import load_all  # noqa: F401
from app.modules.ordersync import bootstrap, service

log = logging.getLogger("ordersync.runner")
ENGINE_DIR = Path(__file__).resolve().parents[3] / "ordersync"
INHERITED = ("PATH", "HOME", "LANG", "LC_ALL", "TZ", "PYTHONPATH", "HTTPS_PROXY", "HTTP_PROXY", "NO_PROXY",
             "SSL_CERT_FILE", "REQUESTS_CA_BUNDLE", "SYSTEMROOT", "WINDIR", "COMSPEC", "TEMP", "TMP", "USERPROFILE")
CHECK_SECONDS = 5
RESTART_BACKOFF = 30


def data_dir() -> Path:
    s = get_settings()
    return Path(s.ordersync_data_dir or os.path.join(s.storage_dir, "ordersync")).resolve()


def child_env(panel_env: dict[str, str], directory: Path) -> dict[str, str]:
    env = {k: v for k, v in os.environ.items() if k in INHERITED}
    env.update(panel_env)
    env["DB_PATH"] = str(directory / "sync.db")
    env["DIDAR_PRODUCT_CATALOG_XLSX"] = str(ENGINE_DIR / "data" / "didar_product_catalog.xlsx")
    env["PANEL_DIR"] = str(directory / "panel")   # the CRM's SMS panel talks to the engine through here
    env["PYTHONUNBUFFERED"] = "1"
    env["PYTHONUTF8"] = "1"    # Windows would otherwise use the ANSI code page and fail on Persian text
    return env


def reset_changed_digikala_tokens(directory: Path, env: dict[str, str]):
    """The engine prefers its cached (rotated) Digikala tokens over the environment. When new tokens are
    entered in the panel, the stale cache has to go."""
    for prefix, cache in (("DIGIKALA_", "digikala_tokens.json"), ("DIGIKALA2_", "digikala2_tokens.json")):
        token = env.get(prefix + "REFRESH_TOKEN")
        if not token:
            continue
        marker = directory / (cache + ".panel")
        digest = hashlib.sha256(token.encode()).hexdigest()
        if marker.exists() and marker.read_text() != digest:
            (directory / cache).unlink(missing_ok=True)
        marker.write_text(digest)


class Engine:
    def __init__(self, command: list[str] | None = None):
        self.command = command or [get_settings().ordersync_python or sys.executable, "-m", "src.main"]
        self.process: subprocess.Popen | None = None
        self.fingerprint = ""
        self.lines: deque[str] = deque(maxlen=200)
        self.secrets: list[str] = []
        self.exited_at = 0.0
        self.last_exit: int | None = None

    @property
    def running(self) -> bool:
        return self.process is not None and self.process.poll() is None

    def _pump(self, stream):
        for line in stream:
            for secret in self.secrets:
                line = line.replace(secret, "***")
            self.lines.append(line.rstrip("\n")[:500])
            sys.stdout.write(line)

    def start(self, env: dict[str, str], fingerprint: str):
        self.secrets = [v for k, v in env.items()
                        if any(w in k for w in ("TOKEN", "SECRET", "PASSWORD", "API_KEY")) and len(v) >= 8]
        self.fingerprint = fingerprint
        self.process = subprocess.Popen(self.command, cwd=ENGINE_DIR, env=env, stdout=subprocess.PIPE,
                                        stderr=subprocess.STDOUT, text=True, encoding="utf-8", errors="replace")
        threading.Thread(target=self._pump, args=(self.process.stdout,), daemon=True).start()
        log.info("engine started (pid %s)", self.process.pid)

    def stop(self):
        if self.running:
            self.process.terminate()
            try:
                self.process.wait(timeout=30)
            except subprocess.TimeoutExpired:
                self.process.kill()
                self.process.wait()
            log.info("engine stopped")
        self.process, self.fingerprint = None, ""


async def tick(engine: Engine):
    set_tenant(get_settings().default_tenant_id)
    set_actor(Actor(type="system", name="اجرای اتوماسیون سفارشات"))
    async with sessionmaker()() as session:
        row = await bootstrap.state_row(session)
        warnings: list[str] = []
        if not row.enabled:
            engine.stop()
            engine.exited_at = 0.0
        else:
            panel_env, warnings = await service.build_env(session)
            directory = data_dir()
            directory.mkdir(parents=True, exist_ok=True)
            env = child_env(panel_env, directory)
            fingerprint = hashlib.sha256(json.dumps([env, row.restart_nonce], sort_keys=True).encode()).hexdigest()
            if engine.process is not None and not engine.running:
                engine.last_exit, engine.exited_at = engine.process.returncode, time.monotonic()
                engine.process = None
            if engine.running and engine.fingerprint != fingerprint:
                engine.stop()
                engine.exited_at = 0.0
            if not engine.running and (engine.fingerprint != fingerprint
                                       or time.monotonic() - engine.exited_at >= RESTART_BACKOFF):
                reset_changed_digikala_tokens(directory, env)
                engine.start(env, fingerprint)
        row.heartbeat_at = utcnow()
        row.status = {"running": engine.running, "warnings": warnings, "last_exit": engine.last_exit}
        row.log_tail = "\n".join(engine.lines)
        await session.commit()


async def main():
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(name)s %(levelname)s %(message)s")
    engine, stopping = Engine(), asyncio.Event()
    loop = asyncio.get_running_loop()
    for sig in (signal.SIGTERM, signal.SIGINT):
        try:
            loop.add_signal_handler(sig, stopping.set)
        except NotImplementedError:     # Windows event loops have no add_signal_handler
            signal.signal(sig, lambda *_: loop.call_soon_threadsafe(stopping.set))
    try:
        while not stopping.is_set():
            try:
                await tick(engine)
            except Exception:  # noqa: BLE001  (the database may still be starting)
                log.exception("runner tick failed")
            try:
                await asyncio.wait_for(stopping.wait(), CHECK_SECONDS)
            except TimeoutError:
                pass
    finally:
        engine.stop()


if __name__ == "__main__":
    asyncio.run(main())
