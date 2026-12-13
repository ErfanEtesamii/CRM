"""Persian-aware normalisation and global search (SPEC 2.3)."""
import asyncio
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
import re
import unicodedata

_CHAR_MAP = str.maketrans({
    "ي": "ی", "ى": "ی", "ئ": "ی", "ك": "ک", "ة": "ه", "ۀ": "ه", "أ": "ا", "إ": "ا", "آ": "ا", "ٱ": "ا", "ؤ": "و",
    "۰": "0", "۱": "1", "۲": "2", "۳": "3", "۴": "4", "۵": "5", "۶": "6", "۷": "7", "۸": "8", "۹": "9",
    "٠": "0", "١": "1", "٢": "2", "٣": "3", "٤": "4", "٥": "5", "٦": "6", "٧": "7", "٨": "8", "٩": "9",
    "ـ": None,                       # tatweel
    "‌": " ", "‍": None, "‎": None, "‏": None, " ": " ",  # ZWNJ/ZWJ/marks/nbsp
})
_DIACRITICS = re.compile(r"[ً-ٰٟۖ-ۭ]")
_SPACES = re.compile(r"\s+")


def normalize_fa(text: str | None) -> str:
    if not text:
        return ""
    t = unicodedata.normalize("NFC", str(text)).translate(_CHAR_MAP)
    t = _DIACRITICS.sub("", t)
    return _SPACES.sub(" ", t).strip().lower()


_DISPLAY_CHAR_MAP = str.maketrans({"ي": "ی", "ى": "ی", "ك": "ک", "ة": "ه", "ۀ": "ه",
                                   "ـ": None, "‌": None, "‍": None, "‎": None, "‏": None})


def normalize_fa_display(text: str | None) -> str:
    """Unify Arabic/Persian look-alike letters and strip ZWNJ/tatweel for stored names and titles —
    case and digits are left as typed (unlike normalize_fa, which is for search text only)."""
    if not text:
        return ""
    t = unicodedata.normalize("NFC", str(text)).translate(_DISPLAY_CHAR_MAP)
    return _SPACES.sub(" ", t).strip()


def normalize_phone(text: str | None) -> str:
    """'+98 912 345 6789' / '۰۹۱۲۳۴۵۶۷۸۹' / '00989123456789' -> '09123456789'."""
    digits = re.sub(r"\D", "", normalize_fa(text))
    if not digits:
        return ""
    if digits.startswith("0098"):
        digits = "0" + digits[4:]
    elif digits.startswith("98") and len(digits) == 12:
        digits = "0" + digits[2:]
    elif len(digits) == 10 and digits.startswith("9"):
        digits = "0" + digits
    return digits


def build_search_text(*parts) -> str:
    out = []
    for p in parts:
        if p is None:
            continue
        if isinstance(p, (list, tuple, set)):
            out.extend(normalize_fa(x) for x in p if x)
        else:
            out.append(normalize_fa(p))
    return " ".join(x for x in out if x)


# ---------- global search ("دیداریاب") ----------

@dataclass
class Hit:
    type: str
    id: str
    title: str
    subtitle: str = ""
    link: str = ""
    rank: float = 0.0           # higher is better


@dataclass
class SearchProvider:
    """A module registers one provider per searchable entity. `run(session, user, q_norm)`
    returns candidate hits already filtered by visibility()."""
    type: str
    label: str
    run: Callable[..., Awaitable[list[Hit]]]
    keys: Callable[[Hit], list[str]] = field(default=lambda h: [])


PROVIDERS: dict[str, SearchProvider] = {}


def register_provider(p: SearchProvider):
    PROVIDERS[p.type] = p


def rank(q_norm: str, codes_and_phones: list[str], text: str, similarity: float) -> float:
    """Exact code/phone match first (3), then prefix (2), then trigram similarity (0..1)."""
    qp = normalize_phone(q_norm) if any(c.isdigit() for c in q_norm) else ""
    for k in codes_and_phones:
        if k and (k == q_norm or (qp and k == qp)):
            return 3.0
    words = text.split()
    if text.startswith(q_norm) or any(w.startswith(q_norm) for w in words):
        return 2.0 + similarity
    return similarity


async def global_search(session_factory, user, q: str, per_type: int = 5) -> dict[str, list[Hit]]:
    q_norm = normalize_fa(q)
    if len(q_norm) < 2:
        return {}

    async def one(p: SearchProvider):
        async with session_factory() as s:
            hits = await p.run(s, user, q_norm)
        return p.type, sorted(hits, key=lambda h: -h.rank)[:per_type]

    results = await asyncio.gather(*(one(p) for p in PROVIDERS.values()))
    return {t: h for t, h in results if h}
