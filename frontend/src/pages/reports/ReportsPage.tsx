
import { api } from "@/lib/api";
import { format } from "date-fns";
import {
  AlertTriangle,
  ArrowDownRight,
  ArrowUpRight,
  Banknote,
  CreditCard,
  DollarSign,
  Package,
  ShoppingBag,
  TrendingUp,
  Users,
  Wallet,
} from "lucide-react";
import { useCallback, useEffect, useMemo, useState } from "react";
import {
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  Legend,
  Line,
  LineChart,
  Pie,
  PieChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import ReportsFilterBar from "../../components/ReportsFilterBar";
import {
  buildFilterState,
  loadStoredFilter,
  persistFilter,
  type DateRange,
  type DateRangePreset,
  type ReportsFilterState,
} from "../../lib/useReportsFilter";
import "./ReportsPage.css";

// -----------------------------------------------------------------------------
// Types
// -----------------------------------------------------------------------------

type SalesSummary = {
  total_sales: string | number;
  gross_profit: string | number;
  total_orders: number;
  average_order_value: string | number;
};

type PnLData = {
  operating_expenses: string | number;
  net_profit: string | number;
  revenue: string | number;
  cogs: string | number;
};

type PaymentMethodSummary = {
  method: string;
  amount: string | number;
  count: number;
};

type DailySummary = {
  date?: string | null;
  from_date?: string;
  to_date?: string;

  total_revenue?: string | number;
  gross_profit?: string | number;

  cash_collected?: string | number;
  mpesa_collected?: string | number;
  card_collected?: string | number;
  bank_collected?: string | number;
  credit_issued?: string | number;

  total_discounts?: string | number;
  total_returns?: string | number;
  total_expenses?: string | number;

  expected_cash_in_drawer?: string | number;

  payment_methods?: PaymentMethodSummary[];
};

type TrendRow = {
  date: string;
  revenue: number;
  profit: number;
};

type BreakdownData = {
  categories: {
    category: string;
    revenue: number;
  }[];

  cashiers: {
    cashier: string;
    revenue: number;
    orders: number;
  }[];
};

const COLORS = [
  "#3b82f6",
  "#10b981",
  "#f59e0b",
  "#ef4444",
  "#8b5cf6",
  "#06b6d4",
];

// -----------------------------------------------------------------------------
// Reports Page
// -----------------------------------------------------------------------------

export default function ReportsPage() {
  const initial = useMemo(() => {
    const stored = loadStoredFilter();

    return buildFilterState(
      stored.preset,
      stored.branchId,
      stored.custom
    );
  }, []);

  const [filter, setFilter] = useState<ReportsFilterState>(initial);

  const [branches, setBranches] = useState<
    { id: string; name: string }[]
  >([]);

  const [summary, setSummary] = useState<SalesSummary | null>(null);
  const [prevSummary, setPrevSummary] = useState<SalesSummary | null>(null);

  const [pnl, setPnl] = useState<PnLData | null>(null);
  const [prevPnl, setPrevPnl] = useState<PnLData | null>(null);

  const [cashFlow, setCashFlow] = useState<DailySummary | null>(null);

  const [trendData, setTrendData] = useState<TrendRow[]>([]);

  const [breakdown, setBreakdown] = useState<BreakdownData | null>(null);

  const [isLoading, setIsLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  // ---------------------------------------------------------------------------
  // Load branches
  // ---------------------------------------------------------------------------

  useEffect(() => {
    api
      .get("/branches")
      .then((res) => {
        setBranches(res.data || []);
      })
      .catch((err) => {
        console.error(
          "Failed to load branches:",
          err?.response?.data || err
        );
      });
  }, []);

  // ---------------------------------------------------------------------------
  // Load reports
  // ---------------------------------------------------------------------------

  const loadReports = useCallback(async () => {
    try {
      setIsLoading(true);
      setError(null);

      const { from, to } = filter.range;

      const pFrom = filter.comparison.from;
      const pTo = filter.comparison.to;

      // Preserve the selected branch across all report requests.
      const branchParams = filter.branchId
        ? `&branch_id=${encodeURIComponent(filter.branchId)}`
        : "";

      const safeGet = (url: string) =>
        api.get(url).catch((err) => {
          console.error(
            `API Error on ${url}:`,
            err?.response?.data || err
          );

          return { data: null };
        });

      const [
        sumRes,
        prevSumRes,
        pnlRes,
        prevPnlRes,
        cashRes,
        trendRes,
        breakdownRes,
      ] = await Promise.all([
        // Current-period sales summary.
        safeGet(
          `/reports/sales-summary?from_date=${from}&to_date=${to}${branchParams}`
        ),

        // Previous-period sales summary.
        safeGet(
          `/reports/sales-summary?from_date=${pFrom}&to_date=${pTo}${branchParams}`
        ),

        // Current-period profit and loss.
        safeGet(
          `/reports/profit-and-loss?from_date=${from}&to_date=${to}${branchParams}`
        ),

        // Previous-period profit and loss.
        safeGet(
          `/reports/profit-and-loss?from_date=${pFrom}&to_date=${pTo}${branchParams}`
        ),

        // Full selected date range.
        // Do not use target_date=${to}; that only returns one day.
        safeGet(
          `/reports/daily-summary?from_date=${from}&to_date=${to}${branchParams}`
        ),

        // Financial trend.
        safeGet(
          `/reports/financial-trend?from_date=${from}&to_date=${to}${branchParams}`
        ),

        // Sales categories and cashier breakdown.
        safeGet(
          `/reports/sales-breakdown?from_date=${from}&to_date=${to}${branchParams}`
        ),
      ]);

      setSummary(sumRes.data);
      setPrevSummary(prevSumRes.data);

      setPnl(pnlRes.data);
      setPrevPnl(prevPnlRes.data);

      setCashFlow(cashRes.data);

      setTrendData(
        Array.isArray(trendRes.data)
          ? trendRes.data
          : []
      );

      setBreakdown(breakdownRes.data);
    } catch (err: any) {
      setError(
        err?.response?.data?.detail ||
        "Failed to load reports."
      );
    } finally {
      setIsLoading(false);
    }
  }, [filter]);

  useEffect(() => {
    loadReports();
  }, [loadReports]);

  // ---------------------------------------------------------------------------
  // Filter changes
  // ---------------------------------------------------------------------------

  const handleFilterChange = (next: {
    preset: DateRangePreset;
    branchId: string | null;
    custom?: DateRange;
  }) => {
    persistFilter(next);

    setFilter(
      buildFilterState(
        next.preset,
        next.branchId,
        next.custom
      )
    );
  };

  // ---------------------------------------------------------------------------
  // Formatting helpers
  // ---------------------------------------------------------------------------

  const fmt = (val: string | number | undefined) =>
    `KES ${Number(val || 0).toLocaleString("en-KE", {
      minimumFractionDigits: 2,
      maximumFractionDigits: 2,
    })}`;

  const renderDelta = (
    current?: string | number,
    previous?: string | number
  ) => {
    const c = Number(current || 0);
    const p = Number(previous || 0);

    if (p === 0) return null;

    const pct = ((c - p) / p) * 100;

    const isUp = pct > 0;
    const isFlat = pct === 0;

    if (isFlat) {
      return <span className="delta-flat">0%</span>;
    }

    return (
      <span className={`delta-badge ${isUp ? "up" : "down"}`}>
        {isUp ? (
          <ArrowUpRight size={12} />
        ) : (
          <ArrowDownRight size={12} />
        )}

        {Math.abs(pct).toFixed(1)}%
      </span>
    );
  };

  // ---------------------------------------------------------------------------
  // Payment method chart data
  // ---------------------------------------------------------------------------

  // Use the same confirmed-payment figures as Cash Flow Breakdown.
  // This avoids duplicate payment totals caused by joining allocations
  // and ensures cash is displayed after change has been deducted.
  const paymentMethodData = cashFlow?.payment_methods || [];

  // ---------------------------------------------------------------------------
  // Render
  // ---------------------------------------------------------------------------

  return (
    <div className="reports-container">
      <div className="reports-header">
        <h1>Financial Dashboard</h1>

        <p>
          Overview for {filter.label} (
          {filter.range.from} to {filter.range.to})
        </p>
      </div>

      <ReportsFilterBar
        state={filter}
        onChange={handleFilterChange}
        branches={branches}
      />

      {error && (
        <div className="reports-error-banner">
          <AlertTriangle size={16} />
          {error}
        </div>
      )}

      {isLoading ? (
        <div className="loading-state">
          Crunching numbers...
        </div>
      ) : (
        <>
          {/* -----------------------------------------------------------------
              KPI ROW
          ----------------------------------------------------------------- */}

          <div className="kpi-grid">
            <KpiCard
              title="Total Sales"
              value={fmt(summary?.total_sales)}
              delta={renderDelta(
                summary?.total_sales,
                prevSummary?.total_sales
              )}
              icon={DollarSign}
              color="blue"
            />

            <KpiCard
              title="Gross Profit"
              value={fmt(summary?.gross_profit)}
              delta={renderDelta(
                summary?.gross_profit,
                prevSummary?.gross_profit
              )}
              icon={TrendingUp}
              color="green"
            />

            <KpiCard
              title="Avg Order Value"
              value={fmt(summary?.average_order_value)}
              delta={renderDelta(
                summary?.average_order_value,
                prevSummary?.average_order_value
              )}
              icon={ShoppingBag}
              color="purple"
            />

            <KpiCard
              title="Net Profit"
              value={fmt(pnl?.net_profit)}
              delta={renderDelta(
                pnl?.net_profit,
                prevPnl?.net_profit
              )}
              icon={TrendingUp}
              color="orange"
            />

            <KpiCard
              title="Total Orders"
              value={summary?.total_orders?.toString() || "0"}
              delta={renderDelta(
                summary?.total_orders,
                prevSummary?.total_orders
              )}
              icon={Package}
              color="blue"
            />
          </div>

          {/* -----------------------------------------------------------------
              REVENUE AND PROFIT TREND
          ----------------------------------------------------------------- */}

          <div
            className="chart-panel"
            style={{ marginBottom: "1.5rem" }}
          >
            <h3>Revenue &amp; Profit Trend</h3>

            <div
              className="chart-container"
              style={{ height: "300px" }}
            >
              {trendData.length === 0 ? (
                <div className="chart-empty">
                  No data for this period.
                </div>
              ) : (
                <ResponsiveContainer width="100%" height="100%">
                  <LineChart
                    data={trendData}
                    margin={{
                      top: 10,
                      right: 10,
                      left: 0,
                      bottom: 0,
                    }}
                  >
                    <CartesianGrid
                      strokeDasharray="3 3"
                      vertical={false}
                      stroke="#e2e8f0"
                    />

                    <XAxis
                      dataKey="date"
                      tickFormatter={(val) =>
                        format(new Date(val), "MMM d")
                      }
                      tick={{
                        fontSize: 12,
                        fill: "#64748b",
                      }}
                      axisLine={false}
                      tickLine={false}
                    />

                    <YAxis
                      tickFormatter={(val) =>
                        `${val / 1000}k`
                      }
                      tick={{
                        fontSize: 12,
                        fill: "#64748b",
                      }}
                      axisLine={false}
                      tickLine={false}
                      width={50}
                    />

                    <Tooltip
                      formatter={(value: any) => fmt(value)}
                      labelFormatter={(label: any) =>
                        format(
                          new Date(label),
                          "MMM d, yyyy"
                        )
                      }
                    />

                    <Legend
                      verticalAlign="top"
                      height={36}
                      iconType="circle"
                    />

                    <Line
                      type="monotone"
                      name="Revenue"
                      dataKey="revenue"
                      stroke="#3b82f6"
                      strokeWidth={3}
                      dot={false}
                    />

                    <Line
                      type="monotone"
                      name="Gross Profit"
                      dataKey="profit"
                      stroke="#10b981"
                      strokeWidth={3}
                      dot={false}
                    />
                  </LineChart>
                </ResponsiveContainer>
              )}
            </div>
          </div>

          {/* -----------------------------------------------------------------
              SALES CHARTS
          ----------------------------------------------------------------- */}

          <div className="charts-grid">
            {/* Sales by Category */}

            <div className="chart-panel">
              <h3>Sales by Category</h3>

              <div
                className="chart-container"
                style={{ height: "260px" }}
              >
                {!breakdown?.categories?.length ? (
                  <div className="chart-empty">
                    No data.
                  </div>
                ) : (
                  <ResponsiveContainer
                    width="100%"
                    height="100%"
                  >
                    <PieChart>
                      <Pie
                        data={breakdown.categories}
                        dataKey="revenue"
                        nameKey="category"
                        cx="50%"
                        cy="50%"
                        innerRadius={50}
                        outerRadius={80}
                        paddingAngle={5}
                      >
                        {breakdown.categories.map((_, i) => (
                          <Cell
                            key={i}
                            fill={COLORS[i % COLORS.length]}
                          />
                        ))}
                      </Pie>

                      <Tooltip
                        formatter={(value: any) => fmt(value)}
                      />

                      <Legend
                        verticalAlign="bottom"
                        height={36}
                        iconType="circle"
                      />
                    </PieChart>
                  </ResponsiveContainer>
                )}
              </div>
            </div>

            {/* Sales by Payment Method */}

            <div className="chart-panel">
              <h3>Sales by Payment Method</h3>

              <div
                className="chart-container"
                style={{ height: "260px" }}
              >
                {!paymentMethodData.length ? (
                  <div className="chart-empty">
                    No payment data for this period.
                  </div>
                ) : (
                  <ResponsiveContainer
                    width="100%"
                    height="100%"
                  >
                    <BarChart
                      data={paymentMethodData}
                      margin={{
                        top: 10,
                        right: 10,
                        left: 0,
                        bottom: 0,
                      }}
                    >
                      <CartesianGrid
                        strokeDasharray="3 3"
                        vertical={false}
                        stroke="#e2e8f0"
                      />

                      <XAxis
                        dataKey="method"
                        tick={{
                          fontSize: 12,
                          fill: "#64748b",
                        }}
                        axisLine={false}
                        tickLine={false}
                      />

                      <YAxis
                        tickFormatter={(val) =>
                          `${val / 1000}k`
                        }
                        tick={{
                          fontSize: 12,
                          fill: "#64748b",
                        }}
                        axisLine={false}
                        tickLine={false}
                        width={40}
                      />

                      <Tooltip
                        formatter={(value: any) => fmt(value)}
                        cursor={{
                          fill: "#f1f5f9",
                        }}
                      />

                      <Legend
                        verticalAlign="top"
                        height={30}
                      />

                      <Bar
                        name="Confirmed Payments"
                        dataKey="amount"
                        fill="#3b82f6"
                        radius={[4, 4, 0, 0]}
                        maxBarSize={50}
                      />
                    </BarChart>
                  </ResponsiveContainer>
                )}
              </div>
            </div>
          </div>

          {/* -----------------------------------------------------------------
              CASH FLOW AND CASHIER PERFORMANCE
          ----------------------------------------------------------------- */}

          <div
            className="charts-grid"
            style={{ marginTop: "1.5rem" }}
          >
            {/* Cash Flow Breakdown */}

            <div className="chart-panel">
              <h3>Cash Flow Breakdown</h3>

              <div
                className="chart-container"
                style={{
                  height: "auto",
                  padding: "0 1rem",
                }}
              >
                <div className="cash-flow-row">
                  <div className="cf-label">
                    <Banknote size={16} />
                    Cash Collected
                  </div>

                  <div className="cf-value">
                    {fmt(cashFlow?.cash_collected)}
                  </div>
                </div>

                <div className="cash-flow-row">
                  <div className="cf-label">
                    <Wallet size={16} />
                    M-Pesa Collected
                  </div>

                  <div className="cf-value">
                    {fmt(cashFlow?.mpesa_collected)}
                  </div>
                </div>

                <div className="cash-flow-row">
                  <div className="cf-label">
                    <CreditCard size={16} />
                    Card Collected
                  </div>

                  <div className="cf-value">
                    {fmt(cashFlow?.card_collected)}
                  </div>
                </div>

                <div className="cash-flow-row">
                  <div className="cf-label">
                    <Wallet size={16} />
                    Bank Collected
                  </div>

                  <div className="cf-value">
                    {fmt(cashFlow?.bank_collected)}
                  </div>
                </div>

                <div className="cash-flow-row">
                  <div className="cf-label">
                    <CreditCard size={16} />
                    Credit Issued
                  </div>

                  <div className="cf-value text-red">
                    {fmt(cashFlow?.credit_issued)}
                  </div>
                </div>

                <div className="cash-flow-row">
                  <div className="cf-label">
                    <ArrowDownRight size={16} />
                    Total Refunds
                  </div>

                  <div className="cf-value text-red">
                    {fmt(cashFlow?.total_returns)}
                  </div>
                </div>

                <div className="cash-flow-row">
                  <div className="cf-label">
                    <ArrowDownRight size={16} />
                    Total Expenses
                  </div>

                  <div className="cf-value text-red">
                    {fmt(cashFlow?.total_expenses)}
                  </div>
                </div>

                <div className="cash-flow-row">
                  <div className="cf-label">
                    <Banknote size={16} />
                    Expected Cash in Drawer
                  </div>

                  <div className="cf-value">
                    {fmt(cashFlow?.expected_cash_in_drawer)}
                  </div>
                </div>
              </div>
            </div>

            {/* Sales by Cashier */}

            <div
              className="chart-panel"
              style={{
                padding: 0,
                overflow: "hidden",
              }}
            >
              <div
                style={{
                  padding: "1.25rem",
                  borderBottom: "1px solid #e2e8f0",
                  display: "flex",
                  alignItems: "center",
                  gap: "0.5rem",
                }}
              >
                <Users
                  size={16}
                  className="text-slate-500"
                />

                <h3 style={{ margin: 0 }}>
                  Sales by Cashier
                </h3>
              </div>

              <div
                style={{
                  maxHeight: "200px",
                  overflowY: "auto",
                }}
              >
                {!breakdown?.cashiers?.length ? (
                  <div
                    className="chart-empty"
                    style={{ height: "180px" }}
                  >
                    No data.
                  </div>
                ) : (
                  <table className="leaderboard-table">
                    <tbody>
                      {breakdown.cashiers.map((c, i) => (
                        <tr key={i}>
                          <td className="lb-rank">
                            #{i + 1}
                          </td>

                          <td className="lb-name">
                            {c.cashier}
                          </td>

                          <td className="lb-orders">
                            {c.orders} orders
                          </td>

                          <td className="lb-revenue">
                            {fmt(c.revenue)}
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                )}
              </div>
            </div>
          </div>
        </>
      )}
    </div>
  );
}

// -----------------------------------------------------------------------------
// KPI Card
// -----------------------------------------------------------------------------

function KpiCard({
  title,
  value,
  delta,
  icon: Icon,
  color,
}: any) {
  return (
    <div className="kpi-card">
      <div className="kpi-content">
        <p className="kpi-title">
          {title}
        </p>

        <p className="kpi-value">
          {value}
        </p>

        {delta && (
          <div className="kpi-delta-container">
            {delta}

            <span className="kpi-delta-label">
              vs prev period
            </span>
          </div>
        )}
      </div>

      <div className={`kpi-icon-wrapper kpi-${color}`}>
        <Icon size={24} />
      </div>
    </div>
  );
}
