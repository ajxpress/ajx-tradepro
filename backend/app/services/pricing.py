from decimal import Decimal, ROUND_HALF_UP
from typing import Iterable

from app.models.enums import PriceType, Role
from app.models.product_price_tier import ProductPriceTier
from app.schemas.pos import DiscountSpec
from app.schemas.settings import DiscountPolicy

MONEY = Decimal("0.01")


def money(value: Decimal) -> Decimal:
    return value.quantize(MONEY, rounding=ROUND_HALF_UP)


def price_for_quantity(
    price_tier: ProductPriceTier,
    price_type: PriceType,
    quantity: Decimal,
) -> Decimal:
    if price_type == PriceType.WHOLESALE:
        base_price = price_tier.wholesale_price
        if base_price is None:
            base_price = price_tier.price
    else:
        base_price = price_tier.price

    matching = [
        tier
        for tier in price_tier.quantity_price_tiers
        if tier.price_type == price_type.value and tier.minimum_quantity <= quantity
    ]
    if matching:
        selected = max(matching, key=lambda tier: tier.minimum_quantity)
        base_price = selected.unit_price

    if base_price < 0:
        raise ValueError("A configured selling price cannot be negative")
    return money(Decimal(base_price))


def calculate_discount(base: Decimal, discount: DiscountSpec | None) -> Decimal:
    if discount is None:
        return Decimal("0.00")
    if discount.type == "PERCENTAGE":
        if discount.value > 100:
            raise ValueError("Percentage discounts cannot exceed 100%")
        amount = base * discount.value / Decimal("100")
    else:
        amount = discount.value
    amount = money(amount)
    if amount > base:
        raise ValueError("Discount cannot exceed the amount being discounted")
    return amount


def allocate_discount(amount: Decimal, bases: Iterable[Decimal]) -> list[Decimal]:
    line_bases = list(bases)
    if not line_bases:
        return []
    total = sum(line_bases, Decimal("0.00"))
    if amount == 0 or total == 0:
        return [Decimal("0.00") for _ in line_bases]

    allocations: list[Decimal] = []
    allocated = Decimal("0.00")
    for base in line_bases[:-1]:
        share = money(amount * base / total)
        share = min(share, base)
        allocations.append(share)
        allocated += share

    allocations.append(min(amount - allocated, line_bases[-1]))
    remainder = amount - sum(allocations, Decimal("0.00"))
    if remainder:
        for index in range(len(allocations) - 1, -1, -1):
            capacity = line_bases[index] - allocations[index]
            adjustment = min(remainder, capacity)
            allocations[index] += adjustment
            remainder -= adjustment
            if remainder == 0:
                break
    if remainder:
        raise ValueError("Discount cannot exceed the order subtotal")
    return allocations


def role_discount_limit(policy_data: dict | None, role: Role) -> Decimal:
    policy = DiscountPolicy.model_validate(policy_data or {})
    return policy.role_max_percent.get(role.value, Decimal("0"))