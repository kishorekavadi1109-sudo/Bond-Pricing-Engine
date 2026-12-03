import calendar
from datetime import date
from decimal import Decimal
from typing import Optional

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

from bond_engine import (
    BondTerms,
    CurveNode,
    DiscountCurve,
    DayCountConvention,
    BusinessDayConvention,
    price_bond,
)
from pricing_policy import *


app = FastAPI(title="Bond Pricing API")
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173"],
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)


class CurveNodeRequest(BaseModel):
    date: date
    discountFactor: Decimal


class PricingRequest(BaseModel):
    valuationDate: date
    settlementDate: date
    issueDate: date
    maturityDate: date
    faceValue: Decimal
    annualCouponRate: Decimal
    couponFrequency: int
    dayCount: DayCountConvention
    businessDay: BusinessDayConvention
    holidays: list[date] = []
    curveNodes: list[CurveNodeRequest] = []
    baseDemand: Optional[Decimal] = None
    referenceCleanPrice: Optional[Decimal] = None
    priceElasticity: Optional[Decimal] = None


def policy_violations(request: PricingRequest) -> list[str]:
    failures = []
    valuation = request.valuationDate
    issue = request.issueDate
    maturity = request.maturityDate
    settlement = request.settlementDate

    if not MINIMUM_FACE_VALUE <= request.faceValue <= MAXIMUM_FACE_VALUE:
        failures.append(f"Face value must be between {MINIMUM_FACE_VALUE} and {MAXIMUM_FACE_VALUE}.")
    if not Decimal("0") <= request.annualCouponRate <= MAXIMUM_COUPON_RATE:
        failures.append(f"Annual coupon rate must be between 0 and {MAXIMUM_COUPON_RATE}.")
    if request.couponFrequency not in SUPPORTED_FREQUENCIES:
        failures.append("Coupon frequency must be one of 1, 2, 3, 4, 6, or 12.")
    if maturity <= issue:
        failures.append("Maturity date must be after issue date.")
    elif maturity > date(
        issue.year + MAXIMUM_TENOR_YEARS,
        issue.month,
        min(
            issue.day,
            calendar.monthrange(issue.year + MAXIMUM_TENOR_YEARS, issue.month)[1],
        ),
    ):
        failures.append(f"Bond tenor cannot exceed {MAXIMUM_TENOR_YEARS} years.")
    if settlement < valuation:
        failures.append("Settlement date cannot precede valuation date.")
    if settlement < issue or settlement > maturity:
        failures.append("Settlement date must be between issue and maturity.")

    if not request.curveNodes:
        failures.append("At least one discount-curve node is required.")
    else:
        if len(request.curveNodes) > MAXIMUM_CURVE_NODES:
            failures.append(f"Curve cannot contain more than {MAXIMUM_CURVE_NODES} nodes.")
        seen = set()
        for node in request.curveNodes:
            if node.date <= valuation:
                failures.append("Every curve node date must be after valuation date.")
            if node.date in seen:
                failures.append("Curve node dates must be unique.")
            seen.add(node.date)
            if not MINIMUM_DISCOUNT_FACTOR <= node.discountFactor <= MAXIMUM_DISCOUNT_FACTOR:
                failures.append(
                    f"Discount factors must be between {MINIMUM_DISCOUNT_FACTOR} and {MAXIMUM_DISCOUNT_FACTOR}."
                )
    if len(request.holidays) > MAXIMUM_HOLIDAY_DATES:
        failures.append(f"Holiday list cannot contain more than {MAXIMUM_HOLIDAY_DATES} dates.")

    demand_values = (
        request.baseDemand,
        request.referenceCleanPrice,
        request.priceElasticity,
    )
    if any(value is not None for value in demand_values) and not all(
        value is not None for value in demand_values
    ):
        failures.append("Base demand, reference clean price, and price elasticity must be supplied together.")
    if request.baseDemand is not None and not (
        Decimal("0") <= request.baseDemand <= MAXIMUM_DEMAND
    ):
        failures.append(f"Base demand must be between 0 and {MAXIMUM_DEMAND}.")
    if request.referenceCleanPrice is not None and request.referenceCleanPrice <= 0:
        failures.append("Reference clean price must be positive.")
    if request.priceElasticity is not None and not (
        MINIMUM_ELASTICITY <= request.priceElasticity <= MAXIMUM_ELASTICITY
    ):
        failures.append(
            f"Price elasticity must be between {MINIMUM_ELASTICITY} and {MAXIMUM_ELASTICITY}."
        )
    return failures


def float_or_none(value: Decimal | None) -> float | None:
    return float(value) if value is not None else None


@app.get("/api/health")
def health():
    return {"status": "ok"}


@app.get("/api/policies")
def policies():
    return describe()


@app.post("/api/pricing")
def pricing(request: PricingRequest):
    violations = policy_violations(request)
    if violations:
        raise HTTPException(
            status_code=422,
            detail={
                "title": "Pricing policy rejected the request",
                "detail": " ".join(violations),
                "violations": violations,
            },
        )
    try:
        terms = BondTerms(
            issue_date=request.issueDate,
            maturity_date=request.maturityDate,
            face_value=request.faceValue,
            annual_coupon_rate=request.annualCouponRate,
            coupon_frequency=request.couponFrequency,
            day_count=request.dayCount,
            business_day=request.businessDay,
            holidays=frozenset(request.holidays),
        )
        curve = DiscountCurve(
            request.valuationDate,
            [
                CurveNode(node.date, node.discountFactor)
                for node in request.curveNodes
            ],
        )
        priced = price_bond(
            terms,
            curve,
            request.settlementDate,
            request.baseDemand,
            request.referenceCleanPrice,
            request.priceElasticity,
        )
        return {
            "policyVersion": CURRENT_VERSION,
            "faceValue": float(request.faceValue),
            "cleanPrice": float(priced.clean_price),
            "dirtyPrice": float(priced.dirty_price),
            "accruedInterest": float(priced.accrued_interest),
            "projectedDemand": float_or_none(priced.projected_demand),
            "cashFlows": [
                {
                    "accrualStart": flow.accrual_start.isoformat(),
                    "accrualEnd": flow.accrual_end.isoformat(),
                    "paymentDate": flow.payment_date.isoformat(),
                    "amount": float(flow.amount),
                }
                for flow in priced.cash_flows
            ],
        }
    except ValueError as exception:
        raise HTTPException(
            status_code=400,
            detail={"title": "Invalid pricing request", "detail": str(exception)},
        ) from exception
    except ArithmeticError as exception:
        raise HTTPException(
            status_code=422,
            detail={
                "title": "Pricing output outside supported range",
                "detail": "Review curve values, face value, and demand assumptions.",
            },
        ) from exception
