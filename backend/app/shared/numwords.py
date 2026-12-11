"""Persian number to words (عدد به حروف) for invoice amounts."""
ONES = ["", "یک", "دو", "سه", "چهار", "پنج", "شش", "هفت", "هشت", "نه", "ده", "یازده", "دوازده", "سیزده",
        "چهارده", "پانزده", "شانزده", "هفده", "هجده", "نوزده"]
TENS = ["", "", "بیست", "سی", "چهل", "پنجاه", "شصت", "هفتاد", "هشتاد", "نود"]
HUNDREDS = ["", "یکصد", "دویست", "سیصد", "چهارصد", "پانصد", "ششصد", "هفتصد", "هشتصد", "نهصد"]
SCALES = ["", "هزار", "میلیون", "میلیارد", "تریلیون", "کوادریلیون"]


def _triple(n: int) -> str:
    parts = []
    h, r = divmod(n, 100)
    if h:
        parts.append(HUNDREDS[h])
    if r:
        if r < 20:
            parts.append(ONES[r])
        else:
            t, o = divmod(r, 10)
            parts.append(TENS[t] + (" و " + ONES[o] if o else ""))
    return " و ".join(parts)


def number_to_words(n: int) -> str:
    n = int(n)
    if n == 0:
        return "صفر"
    if n < 0:
        return "منفی " + number_to_words(-n)
    groups = []
    i = 0
    while n:
        n, r = divmod(n, 1000)
        if r:
            groups.append((_triple(r) + (" " + SCALES[i] if SCALES[i] else "")))
        i += 1
    return " و ".join(reversed(groups))


def amount_in_words(rials: int, unit: str = "ریال") -> str:
    return f"{number_to_words(rials)} {unit}"
