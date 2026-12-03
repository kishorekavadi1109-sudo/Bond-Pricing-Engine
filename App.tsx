import { useEffect, useMemo, useState, type FormEvent } from "react";

const API_BASE = import.meta.env.VITE_API_BASE_URL ?? "http://localhost:5050";

type DayCount = "act360" | "act365Fixed" | "actActIsda" | "thirty360Us";
type BusinessDay = "unadjusted" | "following" | "modifiedFollowing" | "preceding";
type CurveNode = { date: string; discountFactor: string };
type CashFlow = {
  accrualStart: string;
  accrualEnd: string;
  paymentDate: string;
  amount: number;
};
type PricingResponse = {
  policyVersion: string;
  faceValue: number;
  cleanPrice: number;
  dirtyPrice: number;
  accruedInterest: number;
  projectedDemand: number | null;
  cashFlows: CashFlow[];
};
type PolicySummary = {
  version: string;
  minimumFaceValue: number;
  maximumFaceValue: number;
  maximumCouponRate: number;
  minimumDiscountFactor: number;
  maximumDiscountFactor: number;
  maximumTenorYears: number;
  maximumCurveNodes: number;
  maximumHolidayDates: number;
  maximumDemand: number;
  minimumElasticity: number;
  maximumElasticity: number;
  supportedCouponFrequencies: number[];
};

const initialCurve: CurveNode[] = [
  { date: "2027-12-03", discountFactor: "0.96" },
  { date: "2029-12-03", discountFactor: "0.90" },
  { date: "2031-12-03", discountFactor: "0.84" },
];

function formatMoney(value: number): string {
  return new Intl.NumberFormat("en-US", {
    minimumFractionDigits: 4,
    maximumFractionDigits: 4,
  }).format(value);
}

function dateOnly(value: string): string {
  return `${value}T00:00:00`;
}

function CashFlowChart({ flows }: { flows: CashFlow[] }) {
  const width = 420;
  const height = 150;
  const padding = { left: 8, right: 8, top: 12, bottom: 24 };
  const chartWidth = width - padding.left - padding.right;
  const chartHeight = height - padding.top - padding.bottom;
  const maximum = Math.max(...flows.map((flow) => flow.amount), 1);
  const bars = flows.map((flow, index) => {
    const slotWidth = chartWidth / flows.length;
    const barWidth = Math.max(3, Math.min(22, slotWidth * 0.58));
    const barHeight = (flow.amount / maximum) * chartHeight;
    const x = padding.left + index * slotWidth + (slotWidth - barWidth) / 2;
    const y = padding.top + chartHeight - barHeight;
    return { x, y, width: barWidth, height: barHeight, amount: flow.amount, date: flow.paymentDate.slice(0, 10) };
  });

  return (
    <section className="panel chart-panel">
      <div className="panel-heading compact">
        <div><p className="eyebrow">PROJECTION</p><h2>Cash-flow amounts</h2></div>
        <span className="chart-key"><i />Payment amount</span>
      </div>
      {bars.length ? (
        <div className="chart-wrap">
          <svg viewBox={`0 0 ${width} ${height}`} role="img" aria-label="Bar chart of cash-flow payment amounts">
            {[0, 1, 2, 3].map((grid) => {
              const y = padding.top + (grid / 3) * chartHeight;
              return <line key={grid} x1={padding.left} x2={width - padding.right} y1={y} y2={y} className="chart-grid" />;
            })}
            {bars.map((bar, index) => (
              <rect key={`${bar.date}-${index}`} x={bar.x} y={bar.y} width={bar.width} height={bar.height} rx="2" className={`chart-bar chart-bar-${index % 5}`}>
                <title>{`${bar.date}: ${formatMoney(bar.amount)}`}</title>
              </rect>
            ))}
            <text x={padding.left} y={height - 4} className="chart-label">{bars[0].date}</text>
            <text x={width - padding.right} y={height - 4} textAnchor="end" className="chart-label">{bars[bars.length - 1].date}</text>
          </svg>
        </div>
      ) : <div className="chart-empty">No cash flows available</div>}
    </section>
  );
}

async function readProblem(response: Response): Promise<string> {
  const body: unknown = await response.json().catch(() => null);
  if (body && typeof body === "object") {
    const problem = body as { detail?: string; title?: string; violations?: string[] };
    if (problem.violations?.length) return problem.violations.join(" ");
    if (problem.detail) return problem.detail;
    if (problem.title) return problem.title;
  }
  return `Request failed with status ${response.status}.`;
}

export default function App() {
  const [valuationDate, setValuationDate] = useState("2026-12-03");
  const [settlementDate, setSettlementDate] = useState("2026-12-03");
  const [issueDate, setIssueDate] = useState("2026-01-01");
  const [maturityDate, setMaturityDate] = useState("2031-01-01");
  const [faceValue, setFaceValue] = useState("100");
  const [couponRate, setCouponRate] = useState("0.05");
  const [frequency, setFrequency] = useState("2");
  const [dayCount, setDayCount] = useState<DayCount>("actActIsda");
  const [businessDay, setBusinessDay] = useState<BusinessDay>("modifiedFollowing");
  const [curveNodes, setCurveNodes] = useState<CurveNode[]>(initialCurve);
  const [holidays, setHolidays] = useState("");
  const [baseDemand, setBaseDemand] = useState("500");
  const [referencePrice, setReferencePrice] = useState("100");
  const [elasticity, setElasticity] = useState("-1.2");
  const [includeDemand, setIncludeDemand] = useState(true);
  const [policy, setPolicy] = useState<PolicySummary | null>(null);
  const [result, setResult] = useState<PricingResponse | null>(null);
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(false);
  const [policyError, setPolicyError] = useState("");

  useEffect(() => {
    let active = true;
    fetch(`${API_BASE}/api/policies`)
      .then(async (response) => {
        if (!response.ok) throw new Error(await readProblem(response));
        return (await response.json()) as PolicySummary;
      })
      .then((data) => {
        if (active) setPolicy(data);
      })
      .catch((cause: unknown) => {
        if (active) setPolicyError(cause instanceof Error ? cause.message : "Policy service unavailable.");
      });
    return () => {
      active = false;
    };
  }, []);

  const policyLabel = useMemo(
    () => policy?.version ?? (policyError ? "Policy service unavailable" : "Loading policy…"),
    [policy, policyError],
  );

  function updateCurve(index: number, patch: Partial<CurveNode>) {
    setCurveNodes((current) =>
      current.map((node, nodeIndex) => (nodeIndex === index ? { ...node, ...patch } : node)),
    );
  }

  async function priceBond(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setLoading(true);
    setError("");
    setResult(null);
    try {
      const request = {
        valuationDate: dateOnly(valuationDate),
        settlementDate: dateOnly(settlementDate),
        issueDate: dateOnly(issueDate),
        maturityDate: dateOnly(maturityDate),
        faceValue: Number(faceValue),
        annualCouponRate: Number(couponRate),
        couponFrequency: Number(frequency),
        dayCount,
        businessDay,
        holidays: holidays
          .split(",")
          .map((date) => date.trim())
          .filter(Boolean)
          .map(dateOnly),
        curveNodes: curveNodes.map((node) => ({
          date: dateOnly(node.date),
          discountFactor: Number(node.discountFactor),
        })),
        baseDemand: includeDemand ? Number(baseDemand) : null,
        referenceCleanPrice: includeDemand ? Number(referencePrice) : null,
        priceElasticity: includeDemand ? Number(elasticity) : null,
      };

      const response = await fetch(`${API_BASE}/api/pricing`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(request),
      });
      if (!response.ok) throw new Error(await readProblem(response));
      setResult((await response.json()) as PricingResponse);
    } catch (cause: unknown) {
      setError(cause instanceof Error ? cause.message : "Unable to price this bond.");
    } finally {
      setLoading(false);
    }
  }

  return (
    <div className="app-shell">
      <header className="topbar">
        <a className="brand" href="#" aria-label="Bond desk home">
          <span className="brand-mark">B</span>
          <span>northstar<span className="brand-light"> / bond desk</span></span>
        </a>
        <div className="topbar-right">
          <span className={`service-dot ${policy ? "online" : ""}`} />
          <span>{policy ? "Policy service connected" : policyLabel}</span>
          <span className="version-pill">{policy?.version ?? "API"}</span>
        </div>
      </header>

      <main className="workspace">
        <section className="page-heading">
          <div>
            <p className="eyebrow">FIXED INCOME / ANALYTICS</p>
            <h1>Bond Pricing &amp; Valuation</h1>
            <p className="subtitle">Market-based pricing with transparent assumptions, conventions, and cash-flow projections.</p>
          </div>
          <div className="policy-chip"><span className="shield">✓</span> Policy checked on every request</div>
        </section>

        {policyError && <div className="notice warning" role="status">{policyError}</div>}
        {error && <div className="notice error" role="alert"><strong>Pricing request rejected</strong><span>{error}</span></div>}

        <div className="main-grid">
          <form className="panel form-panel" onSubmit={priceBond}>
            <div className="panel-heading">
              <div><p className="eyebrow">INPUTS</p><h2>Instrument & market data</h2></div>
              <span className="step-badge">01</span>
            </div>

            <fieldset>
              <legend>Bond terms</legend>
              <div className="form-grid">
                <label>Issue date<input type="date" value={issueDate} onChange={(e) => setIssueDate(e.target.value)} required /></label>
                <label>Maturity date<input type="date" value={maturityDate} onChange={(e) => setMaturityDate(e.target.value)} required /></label>
                <label>Face value<input type="number" min="0.01" step="any" value={faceValue} onChange={(e) => setFaceValue(e.target.value)} required /></label>
                <label>Annual coupon rate<input type="number" min="0" max="1" step="0.0001" value={couponRate} onChange={(e) => setCouponRate(e.target.value)} required /><small>Decimal, e.g. 0.05 = 5%</small></label>
                <label>Coupon frequency<select value={frequency} onChange={(e) => setFrequency(e.target.value)}>{(policy?.supportedCouponFrequencies ?? [1, 2, 3, 4, 6, 12]).map((value) => <option key={value} value={value}>{value}× per year</option>)}</select></label>
                <label>Day-count convention<select value={dayCount} onChange={(e) => setDayCount(e.target.value as DayCount)}><option value="actActIsda">ACT/ACT ISDA</option><option value="act360">ACT/360</option><option value="act365Fixed">ACT/365 Fixed</option><option value="thirty360Us">30/360 US</option></select></label>
                <label className="span-two">Payment date adjustment<select value={businessDay} onChange={(e) => setBusinessDay(e.target.value as BusinessDay)}><option value="modifiedFollowing">Modified following</option><option value="following">Following</option><option value="preceding">Preceding</option><option value="unadjusted">Unadjusted</option></select></label>
              </div>
            </fieldset>

            <fieldset>
              <legend>Valuation & curve</legend>
              <div className="form-grid">
                <label>Valuation date<input type="date" value={valuationDate} onChange={(e) => setValuationDate(e.target.value)} required /></label>
                <label>Settlement date<input type="date" value={settlementDate} onChange={(e) => setSettlementDate(e.target.value)} required /></label>
              </div>
              <div className="curve-heading"><span>Discount factors</span><button className="text-button" type="button" onClick={() => setCurveNodes((nodes) => [...nodes, { date: "", discountFactor: "" }])}>+ Add node</button></div>
              <div className="curve-list">
                {curveNodes.map((node, index) => (
                  <div className="curve-row" key={`curve-${index}`}>
                    <label className="visually-hidden" htmlFor={`curve-date-${index}`}>Node date {index + 1}</label>
                    <input id={`curve-date-${index}`} type="date" value={node.date} onChange={(e) => updateCurve(index, { date: e.target.value })} required />
                    <label className="visually-hidden" htmlFor={`curve-df-${index}`}>Discount factor {index + 1}</label>
                    <input id={`curve-df-${index}`} type="number" min="0.000001" step="any" placeholder="Discount factor" value={node.discountFactor} onChange={(e) => updateCurve(index, { discountFactor: e.target.value })} required />
                    <button className="icon-button" type="button" aria-label={`Remove curve node ${index + 1}`} disabled={curveNodes.length <= 1} onClick={() => setCurveNodes((nodes) => nodes.filter((_, i) => i !== index))}>×</button>
                  </div>
                ))}
              </div>
              <label className="field-gap">Holiday dates <span className="optional">optional, comma-separated</span><input type="text" placeholder="2027-01-01, 2027-12-25" value={holidays} onChange={(e) => setHolidays(e.target.value)} /></label>
              <p className="hint">Factors {policy ? `${policy.minimumDiscountFactor}–${policy.maximumDiscountFactor}` : "within policy limits"} are interpolated by calendar day. Extrapolation beyond the final node is rejected.</p>
            </fieldset>

            <fieldset className="demand-fieldset">
              <div className="legend-row"><legend>Demand scenario</legend><label className="toggle"><input type="checkbox" checked={includeDemand} onChange={(e) => setIncludeDemand(e.target.checked)} /><span>Include</span></label></div>
              {includeDemand && <div className="form-grid">
                <label>Base demand<input type="number" min="0" step="any" value={baseDemand} onChange={(e) => setBaseDemand(e.target.value)} /></label>
                <label>Reference clean price<input type="number" min="0.000001" step="any" value={referencePrice} onChange={(e) => setReferencePrice(e.target.value)} /></label>
                <label>Price elasticity<input type="number" min="-10" max="10" step="any" value={elasticity} onChange={(e) => setElasticity(e.target.value)} /><small>Negative values model lower demand at higher prices.</small></label>
              </div>}
            </fieldset>

            <div className="form-footer">
              <span>Ruleset: <strong>{policy?.version ?? "loading"}</strong></span>
              <button className="primary-button" type="submit" disabled={loading}>{loading ? <><span className="spinner" /> Pricing…</> : <>Calculate valuation <span aria-hidden="true">→</span></>}</button>
            </div>
          </form>

          <aside className="results-column">
            <section className={`panel result-panel ${result ? "has-result" : ""}`}>
              <div className="panel-heading">
                <div><p className="eyebrow">OUTPUT</p><h2>Valuation result</h2></div>
                <span className="step-badge">02</span>
              </div>
              {result ? <>
                <p className="result-caption">Clean price · same units as face value</p>
                <div className="hero-price">{formatMoney(result.cleanPrice)}<span> / {formatMoney(result.faceValue)} face</span></div>
                <div className="metric-list">
                  <div><span>Dirty price</span><strong>{formatMoney(result.dirtyPrice)}</strong></div>
                  <div><span>Accrued interest</span><strong>{formatMoney(result.accruedInterest)}</strong></div>
                  {result.projectedDemand !== null && <div><span>Projected demand</span><strong>{formatMoney(result.projectedDemand)}</strong></div>}
                </div>
                <div className="result-footnote"><span className="success-icon">✓</span> Approved by {result.policyVersion}</div>
              </> : <div className="empty-state"><div className="empty-graphic"><span /><span /><span /></div><h3>Ready when you are</h3><p>Enter bond terms and a discount curve, then calculate to see price, accrued interest, and projected demand.</p></div>}
            </section>

            {result && <section className="panel cashflow-panel">
              <div className="panel-heading compact"><div><p className="eyebrow">SCHEDULE</p><h2>Cash flows</h2></div><span className="count-pill">{result.cashFlows.length} periods</span></div>
              <div className="table-wrap">
                <table>
                  <thead><tr><th>Accrual period</th><th>Payment</th><th className="numeric">Amount</th></tr></thead>
                  <tbody>{result.cashFlows.map((flow, index) => <tr key={`${flow.paymentDate}-${index}`}><td>{flow.accrualStart.slice(0, 10)}<span className="date-separator"> → </span>{flow.accrualEnd.slice(0, 10)}</td><td>{flow.paymentDate.slice(0, 10)}</td><td className="numeric">{formatMoney(flow.amount)}</td></tr>)}</tbody>
                </table>
              </div>
            </section>}

            {result && <CashFlowChart flows={result.cashFlows} />}

            {policy && <section className="policy-card">
              <div className="policy-card-icon">⌘</div>
              <div><strong>Active pricing policy</strong><p>Max tenor {policy.maximumTenorYears} years · {policy.maximumCurveNodes} curve nodes · {policy.maximumHolidayDates} holidays</p></div>
            </section>}
          </aside>
        </div>
        <footer className="page-footer"><span>Bond Pricing Engine</span><span>Prices are indicative and subject to market-data and convention validation.</span></footer>
      </main>
    </div>
  );
}
