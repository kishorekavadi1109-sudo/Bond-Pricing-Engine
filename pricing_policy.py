from decimal import Decimal
from typing import Any

from bond_engine import DayCountConvention, BusinessDayConvention


CURRENT_VERSION = "bond-pricing-policy/1.0"
MINIMUM_FACE_VALUE = Decimal("0.01")
MAXIMUM_FACE_VALUE = Decimal("1000000000")
MAXIMUM_COUPON_RATE = Decimal("1")
MINIMUM_DISCOUNT_FACTOR = Decimal("0.000000000001")
MAXIMUM_DISCOUNT_FACTOR = Decimal("100")
MAXIMUM_TENOR_YEARS = 100
MAXIMUM_CURVE_NODES = 256
MAXIMUM_HOLIDAY_DATES = 500
MAXIMUM_DEMAND = Decimal("1000000000000")
MINIMUM_ELASTICITY = Decimal("-10")
MAXIMUM_ELASTICITY = Decimal("10")
SUPPORTED_FREQUENCIES = [1, 2, 3, 4, 6, 12]


def describe() -> dict[str, Any]:
    return {
        "version": CURRENT_VERSION,
        "minimumFaceValue": float(MINIMUM_FACE_VALUE),
        "maximumFaceValue": float(MAXIMUM_FACE_VALUE),
        "maximumCouponRate": float(MAXIMUM_COUPON_RATE),
        "minimumDiscountFactor": float(MINIMUM_DISCOUNT_FACTOR),
        "maximumDiscountFactor": float(MAXIMUM_DISCOUNT_FACTOR),
        "maximumTenorYears": MAXIMUM_TENOR_YEARS,
        "maximumCurveNodes": MAXIMUM_CURVE_NODES,
        "maximumHolidayDates": MAXIMUM_HOLIDAY_DATES,
        "maximumDemand": float(MAXIMUM_DEMAND),
        "minimumElasticity": float(MINIMUM_ELASTICITY),
        "maximumElasticity": float(MAXIMUM_ELASTICITY),
        "supportedCouponFrequencies": SUPPORTED_FREQUENCIES,
        "supportedDayCounts": [item.value for item in DayCountConvention],
        "supportedBusinessDayConventions": [
            item.value for item in BusinessDayConvention
        ],
    }
