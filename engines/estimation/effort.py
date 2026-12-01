"""Basic estimation formulas."""

from collections.abc import Iterable
from decimal import Decimal


def base_effort(quantity: int, hours_per_unit: Decimal) -> Decimal:
    if quantity < 0 or hours_per_unit < 0:
        raise ValueError("quantity and effort per unit cannot be negative")
    return quantity * hours_per_unit


def blended_complexity(mix: Iterable[tuple[Decimal, Decimal]]) -> Decimal:
    """Weighted factor from (share, factor) pairs. Shares must total 1."""
    pairs = list(mix)
    if sum(share for share, _ in pairs) != 1 or any(share < 0 or factor <= 0 for share, factor in pairs):
        raise ValueError("shares must be non-negative and total 1; factors must be positive")
    return sum((share * factor for share, factor in pairs), Decimal(0))


def adjusted_effort(base: Decimal, complexity_factor: Decimal) -> Decimal:
    if base < 0 or complexity_factor <= 0:
        raise ValueError("base cannot be negative and the factor must be positive")
    return base * complexity_factor


def pert(optimistic: Decimal, most_likely: Decimal, pessimistic: Decimal) -> Decimal:
    if not 0 <= optimistic <= most_likely <= pessimistic:
        raise ValueError("require 0 <= optimistic <= most likely <= pessimistic")
    return (optimistic + 4 * most_likely + pessimistic) / 6
