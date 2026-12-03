import calendar
import math
from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from enum import Enum
from typing import Iterable


class DayCountConvention(str, Enum):
    ACT360 = "act360"
    ACT365_FIXED = "act365Fixed"
    ACTACT_ISDA = "actActIsda"
    THIRTY360_US = "thirty360Us"


class BusinessDayConvention(str, Enum):
    UNADJUSTED = "unadjusted"
    FOLLOWING = "following"
    MODIFIED_FOLLOWING = "modifiedFollowing"
    PRECEDING = "preceding"


@dataclass(frozen=True)
class CurveNode:
    date: date
    discount_factor: Decimal


class DiscountCurve:
    def __init__(self, valuation_date: date, curve_nodes: Iterable[CurveNode]):
        self.valuation_date = valuation_date
        nodes = list(curve_nodes)
        if not nodes:
            raise ValueError("At least one discount-curve node is required.")
        nodes.sort(key=lambda node: node.date)
        previous = valuation_date
        for node in nodes:
            if node.date <= previous:
                raise ValueError("Curve node dates must be unique and after the valuation date.")
            if node.discount_factor <= 0:
                raise ValueError("Discount factors must be positive.")
            previous = node.date
        self.nodes = nodes

    def get_discount_factor(self, target: date) -> Decimal:
        if target < self.valuation_date:
            raise ValueError("Curve dates before valuation are not supported.")
        if target == self.valuation_date:
            return Decimal("1")
        if target > self.nodes[-1].date:
            raise ValueError("Curve extrapolation is not supported.")
        left_date = self.valuation_date
        left_factor = Decimal("1")
        for right in self.nodes:
            if target == right.date:
                return right.discount_factor
            if target < right.date:
                elapsed = Decimal((target - left_date).days)
                interval = Decimal((right.date - left_date).days)
                return left_factor + (right.discount_factor - left_factor) * elapsed / interval
            left_date = right.date
            left_factor = right.discount_factor
        raise RuntimeError("Could not interpolate the requested curve date.")


@dataclass(frozen=True)
class BondTerms:
    issue_date: date
    maturity_date: date
    face_value: Decimal
    annual_coupon_rate: Decimal
    coupon_frequency: int
    day_count: DayCountConvention
    business_day: BusinessDayConvention
    holidays: frozenset[date]


@dataclass(frozen=True)
class CashFlow:
    accrual_start: date
    accrual_end: date
    payment_date: date
    amount: Decimal


@dataclass(frozen=True)
class PricingResult:
    dirty_price: Decimal
    accrued_interest: Decimal
    clean_price: Decimal
    projected_demand: Decimal | None
    cash_flows: tuple[CashFlow, ...]


def year_fraction(start: date, end: date, convention: DayCountConvention) -> Decimal:
    if end < start:
        return -year_fraction(end, start, convention)
    if convention == DayCountConvention.ACT360:
        return Decimal((end - start).days) / Decimal("360")
    if convention == DayCountConvention.ACT365_FIXED:
        return Decimal((end - start).days) / Decimal("365")
    if convention == DayCountConvention.ACTACT_ISDA:
        fraction = Decimal("0")
        cursor = start
        while cursor < end:
            next_year = date(cursor.year + 1, 1, 1)
            segment_end = next_year if next_year < end else end
            days_in_year = 366 if calendar.isleap(cursor.year) else 365
            fraction += Decimal((segment_end - cursor).days) / Decimal(days_in_year)
            cursor = segment_end
        return fraction
    if convention == DayCountConvention.THIRTY360_US:
        return Decimal(_thirty360_us_days(start, end)) / Decimal("360")
    raise ValueError("Unsupported day-count convention.")


def _is_last_day_of_february(value: date) -> bool:
    return value.month == 2 and value.day == calendar.monthrange(value.year, 2)[1]


def _thirty360_us_days(start: date, end: date) -> int:
    d1 = start.day
    d2 = end.day
    start_is_eom = _is_last_day_of_february(start)
    end_is_eom = _is_last_day_of_february(end)
    if start_is_eom:
        d1 = 30
    if end_is_eom and start_is_eom:
        d2 = 30
    if d2 == 31 and d1 >= 30:
        d2 = 30
    if d1 == 31:
        d1 = 30
    return 360 * (end.year - start.year) + 30 * (end.month - start.month) + d2 - d1


def add_months(value: date, months: int, end_of_month: bool) -> date:
    month_index = value.year * 12 + value.month - 1 + months
    year, month_zero = divmod(month_index, 12)
    month = month_zero + 1
    day = calendar.monthrange(year, month)[1] if end_of_month else min(
        value.day, calendar.monthrange(year, month)[1]
    )
    return date(year, month, day)


def move_to_business_day(value: date, direction: int, terms: BondTerms) -> date:
    adjusted = value
    while adjusted.weekday() >= 5 or adjusted in terms.holidays:
        adjusted = date.fromordinal(adjusted.toordinal() + direction)
    return adjusted


def adjust_payment_date(value: date, terms: BondTerms) -> date:
    if terms.business_day == BusinessDayConvention.UNADJUSTED:
        return value
    if terms.business_day == BusinessDayConvention.PRECEDING:
        return move_to_business_day(value, -1, terms)
    adjusted = move_to_business_day(value, 1, terms)
    if terms.business_day == BusinessDayConvention.MODIFIED_FOLLOWING and adjusted.month != value.month:
        adjusted = move_to_business_day(value, -1, terms)
    return adjusted


def build_cash_flows(terms: BondTerms) -> list[CashFlow]:
    months_per_period = 12 // terms.coupon_frequency
    end_of_month = terms.maturity_date.day == calendar.monthrange(
        terms.maturity_date.year, terms.maturity_date.month
    )[1]
    boundaries = [terms.maturity_date]
    boundary = terms.maturity_date
    while boundary > terms.issue_date:
        boundary = add_months(boundary, -months_per_period, end_of_month)
        if boundary > terms.issue_date:
            boundaries.append(boundary)
    boundaries.append(terms.issue_date)
    boundaries.sort()

    flows = []
    for start, end in zip(boundaries, boundaries[1:]):
        coupon = terms.face_value * terms.annual_coupon_rate * year_fraction(
            start, end, terms.day_count
        )
        if end == terms.maturity_date:
            coupon += terms.face_value
        flows.append(CashFlow(start, end, adjust_payment_date(end, terms), coupon))
    return flows


def demand_at_price(
    base_demand: Decimal,
    reference_price: Decimal,
    price: Decimal,
    elasticity: Decimal,
) -> Decimal:
    if base_demand < 0:
        raise ValueError("Base demand cannot be negative.")
    if reference_price <= 0:
        raise ValueError("Reference clean price must be positive.")
    if price <= 0:
        raise ValueError("Price must be positive.")
    projected = float(base_demand) * math.pow(
        float(price) / float(reference_price), float(elasticity)
    )
    if not math.isfinite(projected):
        raise ArithmeticError("Demand projection is outside the supported numeric range.")
    return Decimal(str(projected))


def price_bond(
    terms: BondTerms,
    curve: DiscountCurve,
    settlement: date,
    base_demand: Decimal | None = None,
    reference_clean_price: Decimal | None = None,
    price_elasticity: Decimal | None = None,
) -> PricingResult:
    if settlement < curve.valuation_date:
        raise ValueError("Settlement cannot precede curve valuation.")
    if settlement < terms.issue_date or settlement > terms.maturity_date:
        raise ValueError("Settlement must be between issue and maturity.")
    supplied = (base_demand, reference_clean_price, price_elasticity)
    if any(value is not None for value in supplied) and not all(
        value is not None for value in supplied
    ):
        raise ValueError("Base demand, reference clean price, and elasticity must be supplied together.")
    if base_demand is not None and base_demand < 0:
        raise ValueError("Base demand cannot be negative.")
    if reference_clean_price is not None and reference_clean_price <= 0:
        raise ValueError("Reference clean price must be positive.")

    flows = build_cash_flows(terms)
    settlement_discount = curve.get_discount_factor(settlement)
    dirty = Decimal("0")
    for flow in flows:
        if flow.payment_date > settlement:
            dirty += flow.amount * curve.get_discount_factor(flow.payment_date) / settlement_discount

    accrued = Decimal("0")
    if settlement < terms.maturity_date:
        period = next(
            (
                flow
                for flow in flows
                if flow.accrual_start <= settlement < flow.accrual_end
            ),
            None,
        )
        if period is not None:
            accrued = terms.face_value * terms.annual_coupon_rate * year_fraction(
                period.accrual_start, settlement, terms.day_count
            )

    projected = None
    if base_demand is not None:
        projected = demand_at_price(
            base_demand,
            reference_clean_price,
            dirty - accrued,
            price_elasticity,
        )
    return PricingResult(dirty, accrued, dirty - accrued, projected, tuple(flows))
