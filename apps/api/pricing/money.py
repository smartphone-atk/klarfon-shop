"""Money helpers. All amounts are integer cents; VAT rates are basis points.

The rounding rule (per line, then sum) is provisional until the ADR agreed with
the tax advisor. See docs/adr/0003-money-rounding.md.
"""

import re

# 1.234,50 (German with thousands, decimals required so "1.234" stays ambiguous),
# 1234,5 (German), 1234.50 (plain). Everything else is refused.
_EUROS = [
    re.compile(r"(?P<int>\d{1,3}(?:\.\d{3})+),(?P<dec>\d{1,2})"),
    re.compile(r"(?P<int>\d+)(?:,(?P<dec>\d{1,2}))?"),
    re.compile(r"(?P<int>\d+)\.(?P<dec>\d{1,2})"),
]


def _check_int(name, value):
    if isinstance(value, bool) or not isinstance(value, int):
        raise TypeError(f"{name} must be int cents, got {type(value).__name__}")
    if value < 0:
        raise ValueError(f"{name} must not be negative")


def split_gross(gross_cents, vat_rate_bp):
    """Split a gross amount into (net, vat), rounding net half up. net + vat == gross."""
    _check_int("gross_cents", gross_cents)
    _check_int("vat_rate_bp", vat_rate_bp)
    divisor = 10000 + vat_rate_bp
    net = (2 * gross_cents * 10000 + divisor) // (2 * divisor)
    return net, gross_cents - net


def apply_basis_points(amount_cents, bp):
    """Return amount * bp / 10000, rounded half up to a whole cent."""
    _check_int("amount_cents", amount_cents)
    _check_int("bp", bp)
    return (2 * amount_cents * bp + 10000) // 20000


def format_eur(cents):
    """German display format: 1.234,56 €. Display only, never calculate with it."""
    sign = "-" if cents < 0 else ""
    euros, rest = divmod(abs(cents), 100)
    return f"{sign}{euros:,}".replace(",", ".") + f",{rest:02d} €"


def format_amount(cents):
    """Like format_eur without the currency sign, for CSV columns."""
    return format_eur(cents)[:-2]


def parse_euros(text):
    """Read an amount typed in euros ("119,90", "1.234,50", "119.90", "12 €") as
    integer cents, exactly. Ambiguous input ("1.234", "12,345") raises ValueError."""
    value = str(text).replace("€", "").strip()
    for pattern in _EUROS:
        match = pattern.fullmatch(value)
        if match:
            euros = int(match["int"].replace(".", ""))
            decimals = (match["dec"] or "").ljust(2, "0")
            return euros * 100 + int(decimals)
    raise ValueError(f"Kein gültiger Eurobetrag: {text!r}")
