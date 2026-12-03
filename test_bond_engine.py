import unittest
from datetime import date
from decimal import Decimal

from bond_engine import (
    BondTerms,
    CurveNode,
    DiscountCurve,
    DayCountConvention,
    BusinessDayConvention,
    year_fraction,
    price_bond,
)


class BondEngineTests(unittest.TestCase):
    def test_act360_year_fraction(self):
        self.assertEqual(
            year_fraction(
                date(2026, 1, 1),
                date(2026, 7, 1),
                DayCountConvention.ACT360,
            ),
            Decimal("181") / Decimal("360"),
        )

    def test_annual_bond_with_principal(self):
        terms = BondTerms(
            issue_date=date(2026, 1, 1),
            maturity_date=date(2027, 1, 1),
            face_value=Decimal("100"),
            annual_coupon_rate=Decimal("0.05"),
            coupon_frequency=1,
            day_count=DayCountConvention.ACTACT_ISDA,
            business_day=BusinessDayConvention.UNADJUSTED,
            holidays=frozenset(),
        )
        curve = DiscountCurve(
            date(2026, 1, 1),
            [CurveNode(date(2027, 1, 1), Decimal("0.95"))],
        )
        result = price_bond(
            terms,
            curve,
            date(2026, 1, 1),
            base_demand=Decimal("500"),
            reference_clean_price=Decimal("100"),
            price_elasticity=Decimal("-1.2"),
        )
        self.assertGreater(result.dirty_price, Decimal("0"))
        self.assertEqual(result.accrued_interest, Decimal("0"))
        self.assertEqual(len(result.cash_flows), 1)

    def test_curve_rejects_extrapolation(self):
        curve = DiscountCurve(
            date(2026, 1, 1),
            [CurveNode(date(2027, 1, 1), Decimal("0.95"))],
        )
        with self.assertRaises(ValueError):
            curve.get_discount_factor(date(2028, 1, 1))


if __name__ == "__main__":
    unittest.main()
