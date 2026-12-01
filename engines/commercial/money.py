"""Rounding and margin formulas."""

from decimal import ROUND_HALF_UP, Decimal

CENT = Decimal("0.01")
RATIO = Decimal("0.0001")


def money(value: Decimal) -> Decimal:
    return value.quantize(CENT, rounding=ROUND_HALF_UP)


def gross_margin(revenue: Decimal, cost: Decimal) -> Decimal | None:
    """Gross profit divided by revenue. None when there is no revenue: the ratio is undefined."""
    if revenue < 0 or cost < 0:
        raise ValueError("revenue and cost cannot be negative")
    if revenue == 0:
        return None
    return ((revenue - cost) / revenue).quantize(RATIO, rounding=ROUND_HALF_UP)


def price_for_margin(cost: Decimal, target_margin: Decimal) -> Decimal:
    """Price at which gross margin equals the target. This is not a markup on cost."""
    if cost < 0:
        raise ValueError("cost cannot be negative")
    if not 0 <= target_margin < 1:
        raise ValueError("target margin must be at least 0 and below 1")
    return money(cost / (1 - target_margin))


def utilisation(assigned_hours: Decimal, productive_hours: Decimal) -> Decimal | None:
    """Assigned effort over productive capacity. Over-assignment is an error, not above 100 percent."""
    if assigned_hours < 0 or productive_hours < 0:
        raise ValueError("hours cannot be negative")
    if assigned_hours > productive_hours:
        raise ValueError("assigned effort exceeds productive capacity")
    if productive_hours == 0:
        return None
    return (assigned_hours / productive_hours).quantize(RATIO, rounding=ROUND_HALF_UP)
