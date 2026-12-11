"""Document totals (SPEC 6.3). The SAME arithmetic exists in frontend/lib/money.ts; both are
tested against backend/tests/fixtures/totals_cases.json so they can never drift apart.

All amounts are integers in Rials. Rounding is half-up. Per line:
    gross = qty * unit_price
    disc  = gross * value / 100  (percent)  or  value  (amount)
    net   = round(max(gross - disc, 0))
    tax   = round(net * tax_percent / 100)
Per document:
    subtotal = sum(net); total = subtotal - doc_discount + sum(tax) + shipping
"""
from decimal import ROUND_HALF_UP, Decimal


def _d(x) -> Decimal:
    return Decimal(str(x if x not in (None, "") else 0))


def rnd(x: Decimal) -> int:
    return int(x.quantize(Decimal(1), rounding=ROUND_HALF_UP))


def line_discount(qty, unit_price, discount_type="amount", discount_value=0) -> Decimal:
    gross = _d(qty) * _d(unit_price)
    v = _d(discount_value)
    disc = gross * v / 100 if discount_type == "percent" else v
    return min(max(disc, Decimal(0)), gross)


def line_amounts(qty, unit_price, discount_type="amount", discount_value=0, tax_percent=0) -> tuple[int, int]:
    """(net, tax) of one line."""
    gross = _d(qty) * _d(unit_price)
    net = rnd(max(gross - line_discount(qty, unit_price, discount_type, discount_value), Decimal(0)))
    tax = rnd(Decimal(net) * _d(tax_percent) / 100)
    return net, tax


def line_total(qty, unit_price, discount_type="amount", discount_value=0, tax_percent=0) -> int:
    net, tax = line_amounts(qty, unit_price, discount_type, discount_value, tax_percent)
    return net + tax


def doc_totals(lines: list[dict], shipping: int = 0, doc_discount: int = 0) -> tuple[int, int, int]:
    """(subtotal, tax_total, total) for lines given as dicts."""
    subtotal = tax_total = 0
    for ln in lines:
        net, tax = line_amounts(ln.get("qty"), ln.get("unit_price"), ln.get("discount_type") or "amount",
                                ln.get("discount_value"), ln.get("tax_percent"))
        subtotal += net
        tax_total += tax
    total = subtotal - int(doc_discount or 0) + tax_total + int(shipping or 0)
    return subtotal, tax_total, total


def discount_percent_of(lines: list[dict], doc_discount: int = 0) -> float:
    """Largest discount, as a percent of its base: used by the approval gate (SPEC 6.3.2)."""
    worst = 0.0
    sub = 0
    for ln in lines:
        gross = _d(ln.get("qty")) * _d(ln.get("unit_price"))
        if gross > 0:
            worst = max(worst, float(line_discount(ln.get("qty"), ln.get("unit_price"),
                                                   ln.get("discount_type") or "amount",
                                                   ln.get("discount_value")) * 100 / gross))
        sub += line_amounts(ln.get("qty"), ln.get("unit_price"), ln.get("discount_type") or "amount",
                            ln.get("discount_value"), ln.get("tax_percent"))[0]
    if doc_discount and (sub + int(doc_discount)) > 0:
        worst = max(worst, float(Decimal(int(doc_discount)) * 100 / Decimal(sub + int(doc_discount))))
    return worst
