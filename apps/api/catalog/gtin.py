def is_valid_gtin(code):
    """GTIN-8/12/13/14 (EAN, UPC) with a correct check digit."""
    if not code or not code.isdigit() or len(code) not in (8, 12, 13, 14):
        return False
    digits = [int(c) for c in code]
    body, check = digits[:-1], digits[-1]
    total = sum(d * (3 if i % 2 == 0 else 1) for i, d in enumerate(reversed(body)))
    return (10 - total % 10) % 10 == check


def validate_gtin(value):
    from django.core.exceptions import ValidationError

    if value and not is_valid_gtin(value):
        raise ValidationError("Keine gültige EAN/GTIN (Prüfziffer falsch oder falsche Länge).")
