from decimal import ROUND_HALF_UP, Decimal

CENT = Decimal("0.01")


def round_money(amount) -> Decimal:
    """An amount with two places; half a cent is rounded up."""
    return Decimal(str(amount)).quantize(CENT, rounding=ROUND_HALF_UP)
