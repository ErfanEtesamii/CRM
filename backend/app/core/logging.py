"""Logging with secret redaction (Part 0 rule 7): tokens and keys never reach logs."""
import logging
import re

_PATTERNS = [
    (re.compile(r"(?i)(bearer\s+)[A-Za-z0-9\-._~+/]+=*"), r"\1***"),
    (re.compile(r"(?i)((?:api[_-]?key|token|secret|password|authorization|refresh_token|access_token)[\"']?\s*[:=]\s*[\"']?)[^\s\"',&}]+"), r"\1***"),
    (re.compile(r"\b(?:fz_(?:live|test)_|whsec_|sk-|xox[bp]-)[A-Za-z0-9_\-]{6,}"), "***key***"),          # CRM API tokens, webhook secrets, vendor keys
    (re.compile(r"(?i)([?&](?:token|key|secret|code|otp)=)[^&\s]+"), r"\1***"),
    (re.compile(r"eyJ[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+"), "***jwt***"),
]


def redact(text: str) -> str:
    for pat, repl in _PATTERNS:
        text = pat.sub(repl, text)
    return text


class RedactingFilter(logging.Filter):
    def filter(self, record: logging.LogRecord) -> bool:
        try:
            message = record.getMessage()
        except Exception:  # noqa: BLE001
            message = str(record.msg)
        record.msg, record.args = redact(message), None
        return True


def setup_logging(level: int = logging.INFO):
    handler = logging.StreamHandler()
    handler.addFilter(RedactingFilter())
    handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(name)s %(message)s"))
    root = logging.getLogger()
    root.handlers = [handler]
    root.setLevel(level)
