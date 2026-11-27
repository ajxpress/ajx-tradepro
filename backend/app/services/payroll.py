from datetime import date, timedelta
from decimal import Decimal, ROUND_HALF_UP


CENT = Decimal("0.01")


def money(value: Decimal | int | float | str) -> Decimal:
    return Decimal(str(value)).quantize(CENT, rounding=ROUND_HALF_UP)


def eligible_calendar_days(
    period_start: date,
    period_end: date,
    employment_start: date,
) -> int:
    start = max(period_start, employment_start)
    return max((period_end - start).days + 1, 0)


def calculate_contractual_salary(
    *,
    period_start: date,
    period_end: date,
    employment_start: date,
    payment_frequency: str,
    salary_rates: list[tuple[date, Decimal]],
    monthly_day_basis: int = 30,
) -> tuple[Decimal, int]:
    """Accrue each eligible calendar day using the effective rate for that day."""
    if period_end < period_start:
        raise ValueError("Payroll period end must not precede its start.")
    if not salary_rates:
        raise ValueError("At least one effective salary rate is required.")
    if payment_frequency not in {"MONTHLY", "WEEKLY"}:
        raise ValueError("Payment frequency must be MONTHLY or WEEKLY.")
    if monthly_day_basis != 30:
        raise ValueError("Monthly salary calculations require a 30-day basis.")

    rates = sorted(salary_rates, key=lambda item: item[0])
    if rates[0][0] > max(period_start, employment_start):
        raise ValueError("No salary rate is effective at the start of eligibility.")

    start = max(period_start, employment_start)
    day_count = (period_end - start).days + 1
    if payment_frequency == "MONTHLY":
        day_count = min(day_count, monthly_day_basis)

    total = Decimal("0")
    rate_index = 0
    for offset in range(day_count):
        current_day = start + timedelta(days=offset)
        while (
            rate_index + 1 < len(rates)
            and rates[rate_index + 1][0] <= current_day
        ):
            rate_index += 1
        daily_basis = (
            Decimal(monthly_day_basis)
            if payment_frequency == "MONTHLY"
            else Decimal(7)
        )
        total += rates[rate_index][1] / daily_basis

    return money(total), day_count


def calculate_net_payable(
    contractual_salary: Decimal,
    additions: Decimal,
    deductions: Decimal,
) -> tuple[Decimal, bool]:
    gross = money(contractual_salary) + money(additions)
    requested_deductions = money(deductions)
    requires_review = requested_deductions > gross
    return money(max(gross - requested_deductions, Decimal("0"))), requires_review
