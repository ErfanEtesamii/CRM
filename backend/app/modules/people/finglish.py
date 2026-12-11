"""Finglish -> Persian name conversion for marketplace orders (SPEC 3.5).

Marketplaces send names like "Mohammad Rezaei". A dictionary of common Iranian names
handles most cases; unknown words fall back to letter rules. The result is only a
suggestion: staff correct it on the profile (display_name_locked) and the corrected
name is what SMS templates use.
"""
import re

_LATIN = re.compile(r"[A-Za-z]")

NAMES = {
    "mohammad": "محمد", "mohamad": "محمد", "muhammad": "محمد", "mohammed": "محمد", "ali": "علی",
    "reza": "رضا", "hossein": "حسین", "hosein": "حسین", "hasan": "حسن", "hassan": "حسن", "mahdi": "مهدی",
    "mehdi": "مهدی", "amir": "امیر", "ahmad": "احمد", "mahmoud": "محمود", "javad": "جواد", "saeed": "سعید",
    "said": "سعید", "hamid": "حمید", "majid": "مجید", "morteza": "مرتضی", "mostafa": "مصطفی", "mojtaba": "مجتبی",
    "abbas": "عباس", "erfan": "عرفان", "arash": "آرش", "babak": "بابک", "behnam": "بهنام", "farhad": "فرهاد",
    "hamed": "حامد", "iman": "ایمان", "kamran": "کامران", "masoud": "مسعود", "milad": "میلاد", "mohsen": "محسن",
    "navid": "نوید", "omid": "امید", "pouya": "پویا", "ramin": "رامین", "saman": "سامان", "sina": "سینا",
    "vahid": "وحید", "yousef": "یوسف", "zahra": "زهرا", "fatemeh": "فاطمه", "fatemah": "فاطمه", "maryam": "مریم",
    "sara": "سارا", "sarah": "سارا", "narges": "نرگس", "zeynab": "زینب", "zeinab": "زینب", "masoumeh": "معصومه",
    "maedeh": "مائده", "mahsa": "مهسا", "mina": "مینا", "neda": "ندا", "nazanin": "نازنین", "niloofar": "نیلوفر",
    "parisa": "پریسا", "samira": "سمیرا", "shirin": "شیرین", "somayeh": "سمیه", "elham": "الهام", "fereshteh": "فرشته",
    "leila": "لیلا", "leyla": "لیلا", "atena": "آتنا", "hoda": "هدی", "kobra": "کبری", "akram": "اکرم",
    "azadeh": "آزاده", "roya": "رویا", "tahereh": "طاهره", "golnaz": "گلناز", "negar": "نگار", "sepideh": "سپیده",
    "ahmadi": "احمدی", "mohammadi": "محمدی", "hosseini": "حسینی", "hoseini": "حسینی", "rezaei": "رضایی",
    "rezaee": "رضایی", "karimi": "کریمی", "moradi": "مرادی", "jafari": "جعفری", "rahimi": "رحیمی",
    "kazemi": "کاظمی", "ghasemi": "قاسمی", "ebrahimi": "ابراهیمی", "akbari": "اکبری", "heidari": "حیدری",
    "sadeghi": "صادقی", "mousavi": "موسوی", "musavi": "موسوی", "hashemi": "هاشمی", "abbasi": "عباسی",
    "rahmani": "رحمانی", "nazari": "نظری", "salehi": "صالحی", "safari": "صفری", "zare": "زارع",
    "yousefi": "یوسفی", "bagheri": "باقری", "tehrani": "تهرانی", "esfahani": "اصفهانی", "isfahani": "اصفهانی",
    "shirazi": "شیرازی", "etesami": "اعتصامی", "alavi": "علوی", "najafi": "نجفی", "amini": "امینی",
    "asadi": "اسدی", "azizi": "عزیزی", "taheri": "طاهری", "soltani": "سلطانی", "khani": "خانی",
}

# Longest patterns first.
_RULES = [
    ("kh", "خ"), ("sh", "ش"), ("ch", "چ"), ("gh", "ق"), ("zh", "ژ"), ("ou", "و"), ("oo", "و"), ("ee", "ی"),
    ("ei", "ی"), ("ey", "ی"), ("ai", "ای"), ("aa", "ا"),
    ("a", "ا"), ("b", "ب"), ("c", "ک"), ("d", "د"), ("e", ""), ("f", "ف"), ("g", "گ"), ("h", "ه"), ("i", "ی"),
    ("j", "ج"), ("k", "ک"), ("l", "ل"), ("m", "م"), ("n", "ن"), ("o", "و"), ("p", "پ"), ("q", "ق"), ("r", "ر"),
    ("s", "س"), ("t", "ت"), ("u", "و"), ("v", "و"), ("w", "و"), ("x", "کس"), ("y", "ی"), ("z", "ز"),
]


def is_finglish(text: str | None) -> bool:
    return bool(text and _LATIN.search(text))


def _word(w: str) -> str:
    lw = w.lower()
    if lw in NAMES:
        return NAMES[lw]
    if not _LATIN.search(w):
        return w
    out, i = [], 0
    while i < len(lw):
        for pat, fa in _RULES:
            if lw.startswith(pat, i):
                # initial vowels need an alef
                if i == 0 and pat[0] in "aeiou":
                    fa = {"a": "آ", "aa": "آ"}.get(pat, "ا" + (fa if pat not in ("e",) else ""))
                # word-final "e" sounds like ه
                if pat == "e" and i == len(lw) - 1:
                    fa = "ه"
                out.append(fa)
                i += len(pat)
                break
        else:
            out.append(lw[i])
            i += 1
    return "".join(out)


def to_persian(text: str | None) -> str:
    if not text:
        return ""
    return " ".join(_word(w) for w in text.split())
