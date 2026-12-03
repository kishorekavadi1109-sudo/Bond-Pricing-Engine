# Deterministic Bond Pricing Engine

This is a dependency-free Python 3.14 reference implementation for fixed-rate bullet bonds. It uses `Decimal` arithmetic for curve interpolation, coupon accrual, discounted cash flows, and price outputs. The elasticity projection uses an analytical estimate; it is not part of the settlement-grade pricing path.

## Supported conventions

- Coupon frequencies that divide 12, including monthly, quarterly, semiannual, and annual.
- Backward-generated schedules anchored at maturity, end-of-month roll, and a short initial stub when issue is off-cycle.
- ACT/360, ACT/365 Fixed, ACT/ACT ISDA, and 30/360 US.
- Unadjusted, Following, Modified Following, and Preceding payment-date adjustments; weekends and caller-supplied holidays.
- Clean and dirty prices from a market discount-factor curve, with settlement-date discount normalization.
- Constant-elasticity demand projection: `baseDemand * (cleanPrice / referencePrice) ^ elasticity`.

## Market-data contract and deliberate limits

The curve is a valuation date plus dated, positive discount factors. Discount factors are interpolated linearly by calendar day from the implicit valuation-date factor of 1.0; extrapolation is rejected rather than silently guessed. The caller owns quote validation, curve construction/calibration, and market-data versioning. The implementation is deterministic for the same normalized inputs and runtime.

This reference version models fixed-rate bullet bonds only. It does not model ex-coupon periods, amortization, floating-rate resets, inflation indexation, settlement lags, calendars beyond weekends plus the supplied holiday set, or yield-to-maturity solving. Settlement is explicit. Accrued interest follows the selected day-count convention over the current unadjusted accrual period. Unadjusted accrual boundaries are kept separate from adjusted payment dates.

For production deployment, wrap inputs in immutable, versioned market snapshots; batch price requests against shared prebuilt schedules/curves; define a supported currency/rounding policy; and compare results to an independent market-standard library and golden fixtures before release.

## Backend API and React dashboard

The Python 3.14 FastAPI backend links this pricing engine into a JSON REST service. `GET /api/health` reports service health, `GET /api/policies` publishes the active policy limits, and `POST /api/pricing` validates policy, prices the requested bond, and returns summary values plus cash flows. Validation and policy rejections return structured 400/422 responses.

The policy engine is versioned (`bond-pricing-policy/1.0`) and currently enforces face-value and coupon bounds, a 100-year maximum tenor, supported coupon frequencies and conventions, maximum curve/holiday input sizes, discount factors between `1e-12` and `100`, and demand/elasticity limits. These are sample platform guardrails; review them with desk owners before treating them as production policy.

The Vite/React dashboard edits bond terms, settlement and valuation dates, discount factors, holidays, and demand assumptions. It displays the policy version, clean/dirty price, accrued interest, projected demand, and generated cash-flow schedule. The price and cash-flow amounts use the same units as the submitted face value; currency and market-data source are not inferred.

Run locally with Python 3.14 and Node.js installed:

```powershell
cd backend
python -m pip install -r requirements.txt
python -m uvicorn app:app --host 0.0.0.0 --port 5050
```

In another terminal:

```powershell
cd frontend
npm install
npm run dev
```

Open `http://localhost:5173`. Set `VITE_API_BASE_URL` if the API is hosted somewhere other than `http://localhost:5050`. CORS is intentionally restricted to the local Vite origin for this demo.

## Run

Run the Python engine tests:

```powershell
cd backend
python -m unittest test_bond_engine.py
```

The test script compiles the source in memory and checks day counts, pricing, accrued interest, end-of-month schedules, modified-following dates, demand projection, and rejection of unsupported curve extrapolation.

## Architecture decisions to defend

- **Explicit discount-factor inputs:** isolates market-data calibration from pricing and avoids embedding an undocumented rate/compounding convention.
- **Fail-closed curve bounds:** an out-of-range cash flow cannot receive a plausible but unreviewed extrapolated price.
- **Unadjusted accrual vs. adjusted payment date:** coupon accrual follows the term sheet while cash settlement follows its business-day rule.
- **Separate demand calculation:** elasticity informs demand scenarios without changing the contractual cash flows or market price.
- **Known trade-offs:** linear discount-factor interpolation is simple and transparent, but production systems may select log-linear discount factors or a calibrated curve model, consistently with desk policy.
