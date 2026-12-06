
import { api } from "@/lib/api";
import { format, isValid, parseISO } from "date-fns";
import type { LucideIcon } from "lucide-react";
import {
  AlertTriangle,
  ArrowDownRight,
  ArrowUpRight,
  Banknote,
  Boxes,
  BriefcaseBusiness,
  CheckCircle2,
  CreditCard,
  DollarSign,
  Package,
  RefreshCw,
  ShoppingBag,
  TrendingDown,
  TrendingUp,
  Truck,
  Users,
  Wallet,
  Wrench,
} from "lucide-react";
import {
  useCallback,
  useEffect,
  useMemo,
  useRef,
  useState,
} from "react";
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
// Types matching backend/app/schemas/reports.py and reports.py
// -----------------------------------------------------------------------------

type Numeric = string | number | null | undefined;

type SalesSummary = {
  from_date: string;
  to_date: string;
  total_orders: number;
  total_sales: Numeric;
  total_cogs: Numeric;
  gross_profit: Numeric;
  average_order_value: Numeric;
  gross_margin_pct: Numeric;
};

type PnLData = {
  from_date: string;
  to_date: string;
  revenue: Numeric;
  cogs: Numeric;
  gross_profit: Numeric;
  gross_margin_pct: Numeric;
  wastage_loss: Numeric;
  returns_revenue_reduction: Numeric;
  returns_cogs_reduction: Numeric;
  repair_parts_cost: Numeric;
  repair_labor_revenue: Numeric;
  operating_expenses: Numeric;
  net_expenses: Numeric;
  net_profit: Numeric;
  net_margin_pct: Numeric;
};

type PaymentMethodSummary = {
  method: string;
  amount: Numeric;
  count: number;
};

type DailySummary = {
  date?: string | null;
  from_date?: string;
  to_date?: string;
  total_revenue?: Numeric;
  gross_profit?: Numeric;
  cash_collected?: Numeric;
  mpesa_collected?: Numeric;
  card_collected?: Numeric;
  bank_collected?: Numeric;
  credit_issued?: Numeric;
  total_discounts?: Numeric;
  total_returns?: Numeric;
  total_expenses?: Numeric;
  expected_cash_in_drawer?: Numeric;
  payment_methods?: PaymentMethodSummary[];
};

type TrendRow = {
  date: string;
  revenue: number;
  profit: number;
  orders: number;
};

type CategoryRow = {
  category: string;
  revenue: Numeric;
};

type CashierRow = {
  user_id: string;
  cashier: string;
  revenue: Numeric;
  orders: number;
};

type BreakdownData = {
  categories: CategoryRow[];
  payment_methods: PaymentMethodSummary[];
  cashiers: CashierRow[];
};

type SalesByTierRow = {
  tier_name: string;
  total_quantity: Numeric;
  total_revenue: Numeric;
  total_cogs: Numeric;
  gross_profit: Numeric;
};

type ProfitPerProductRow = {
  product_id: string;
  product_name: string;
  units_sold: Numeric;
  total_revenue: Numeric;
  total_cogs: Numeric;
  gross_profit: Numeric;
  margin_pct: Numeric;
};

type LowStockRow = {
  product_id: string;
  product_name: string;
  sku: string;
  current_stock: Numeric;
  reorder_level: Numeric;
  shortfall: Numeric;
};

type StockAgingRow = {
  product_id: string;
  product_name: string;
  sku: string;
  current_stock: Numeric;
  last_sold_at?: string | null;
  days_since_last_sale?: number | null;
};

type ReturnsRateRow = {
  from_date: string;
  to_date: string;
  total_sales: Numeric;
  total_returns: Numeric;
  returns_rate_pct: Numeric;
};

type WastageRow = {
  reason: string;
  total_quantity: Numeric;
  total_loss: Numeric;
};

type RepairPnLRow = {
  repair_number: string;
  product_name: string;
  status: string;
  is_under_warranty: boolean;
  labor_cost: Numeric;
  parts_cost: Numeric;
  total_cost: Numeric;
  amount_paid: Numeric;
  profit: Numeric;
};

type SupplierPayableRow = {
  supplier_id: string;
  supplier_name: string;
  total_purchases: Numeric;
  total_paid: Numeric;
  balance_due: Numeric;
};

type Branch = {
  id: string;
  name: string;
};

type ReportResult<T> = {
  data: T | null;
  failed: boolean;
};

// -----------------------------------------------------------------------------
// Constants and helpers
// -----------------------------------------------------------------------------

const CHART_COLORS = [
  "#2563eb",
  "#059669",
  "#d97706",
  "#dc2626",
  "#7c3aed",
  "#0891b2",
  "#db2777",
  "#64748b",
];


const toNumber = (value: Numeric): number => {
  const parsed = Number(value ?? 0);
  return Number.isFinite(parsed) ? parsed : 0;
};

const money = (value: Numeric): string =>
  `KES ${toNumber(value).toLocaleString("en-KE", {
    minimumFractionDigits: 2,
    maximumFractionDigits: 2,
  })}`;

const compactMoney = (value: number): string => {
  const amount = Number(value || 0);

  if (Math.abs(amount) >= 1_000_000) {
    return `KES ${(amount / 1_000_000).toFixed(1)}M`;
  }

  if (Math.abs(amount) >= 1_000) {
    return `KES ${(amount / 1_000).toFixed(1)}K`;
  }

  return `KES ${amount.toFixed(0)}`;
};

const quantity = (value: Numeric): string =>
  toNumber(value).toLocaleString("en-KE", {
    maximumFractionDigits: 3,
  });

const percentage = (value: Numeric): string =>
  `${toNumber(value).toFixed(1)}%`;

const safeDate = (value?: string | null, pattern = "MMM d, yyyy") => {
  if (!value) return "—";

  try {
    const parsed = parseISO(value);
    return isValid(parsed) ? format(parsed, pattern) : value;
  } catch {
    return value;
  }
};

const titleCase = (value: string): string =>
  value
    .replace(/_/g, " ")
    .toLowerCase()
    .replace(/\b\w/g, (letter) => letter.toUpperCase());

const paymentLabel = (method: string): string => {
  const labels: Record<string, string> = {
    CASH: "Cash",
    MPESA: "M-Pesa",
    CARD: "Card",
    BANK_TRANSFER: "Bank transfer",
    ON_ACCOUNT: "Customer credit",
  };

  return labels[method.toUpperCase()] || titleCase(method);
};

const getDelta = (current?: Numeric, previous?: Numeric) => {
  const currentValue = toNumber(current);
  const previousValue = toNumber(previous);

  if (previousValue === 0) {
    if (currentValue === 0) return null;

    return {
      value: null,
      direction: "up" as const,
      label: "New",
    };
  }

  const change =
    ((currentValue - previousValue) / Math.abs(previousValue)) * 100;

  return {
    value: Math.abs(change),
    direction: change >= 0 ? ("up" as const) : ("down" as const),
    label: `${Math.abs(change).toFixed(1)}%`,
  };
};

const buildQuery = (
  from?: string,
  to?: string,
  branchId?: string | null,
) => {
  const params = new URLSearchParams();

  if (from) params.set("from_date", from);
  if (to) params.set("to_date", to);
  if (branchId) params.set("branch_id", branchId);

  return params.toString();
};

const branchQuery = (branchId?: string | null) => {
  const params = new URLSearchParams();
  if (branchId) params.set("branch_id", branchId);
  return params.toString();
};

// -----------------------------------------------------------------------------
// Main Reports Page
// -----------------------------------------------------------------------------

export default function ReportsPage() {
  const initialFilter = useMemo(() => {
    const stored = loadStoredFilter();

    return buildFilterState(
      stored.preset,
      stored.branchId,
      stored.custom,
    );
  }, []);

  const [filter, setFilter] =
    useState<ReportsFilterState>(initialFilter);

  const [branches, setBranches] = useState<Branch[]>([]);

  const [summary, setSummary] = useState<SalesSummary | null>(null);
  const [previousSummary, setPreviousSummary] =
    useState<SalesSummary | null>(null);

  const [pnl, setPnl] = useState<PnLData | null>(null);
  const [previousPnl, setPreviousPnl] = useState<PnLData | null>(null);

  const [daily, setDaily] = useState<DailySummary | null>(null);
  const [trend, setTrend] = useState<TrendRow[]>([]);
  const [breakdown, setBreakdown] = useState<BreakdownData | null>(null);

  const [salesTiers, setSalesTiers] = useState<SalesByTierRow[]>([]);
  const [productProfits, setProductProfits] =
    useState<ProfitPerProductRow[]>([]);

  const [lowStock, setLowStock] = useState<LowStockRow[]>([]);
  const [stockAging, setStockAging] = useState<StockAgingRow[]>([]);

  const [returnsRate, setReturnsRate] = useState<ReturnsRateRow | null>(null);
  const [wastage, setWastage] = useState<WastageRow[]>([]);
  const [repairs, setRepairs] = useState<RepairPnLRow[]>([]);
  const [supplierPayables, setSupplierPayables] =
    useState<SupplierPayableRow[]>([]);

  const [isLoading, setIsLoading] = useState(true);
  const [isRefreshing, setIsRefreshing] = useState(false);
  const [loadErrors, setLoadErrors] = useState<string[]>([]);
  const [fatalError, setFatalError] = useState<string | null>(null);

  const requestNumber = useRef(0);

  // ---------------------------------------------------------------------------
  // Branches
  // ---------------------------------------------------------------------------

  useEffect(() => {
    let active = true;

    api
      .get("/branches")
      .then((response) => {
        if (!active) return;

        const data = Array.isArray(response.data) ? response.data : [];
        setBranches(data);
      })
      .catch((error) => {
        console.error(
          "Failed to load report branches:",
          error?.response?.data || error,
        );
      });

    return () => {
      active = false;
    };
  }, []);

  // ---------------------------------------------------------------------------
  // Report requests
  // ---------------------------------------------------------------------------

  const loadReports = useCallback(async (manualRefresh = false) => {
    const currentRequest = ++requestNumber.current;

    if (manualRefresh) {
      setIsRefreshing(true);
    } else {
      setIsLoading(true);
    }

    setFatalError(null);
    setLoadErrors([]);

    const { from, to } = filter.range;
    const { from: previousFrom, to: previousTo } = filter.comparison;

    const currentQuery = buildQuery(from, to, filter.branchId);
    const previousQuery = buildQuery(
      previousFrom,
      previousTo,
      filter.branchId,
    );
    const inventoryQuery = branchQuery(filter.branchId);

    const failedRequests: string[] = [];

    const safeGet = async <T,>(
      label: string,
      url: string,
    ): Promise<ReportResult<T>> => {
      try {
        const response = await api.get(url);

        return {
          data: response.data as T,
          failed: false,
        };
      } catch (error: any) {
        console.error(
          `Reports endpoint failed (${label}):`,
          error?.response?.data || error,
        );

        failedRequests.push(label);

        return {
          data: null,
          failed: true,
        };
      }
    };

    try {
      const [
        currentSales,
        previousSales,
        currentPnl,
        previousPnl,
        dailySummary,
        financialTrend,
        salesBreakdown,
        tierSales,
        productProfit,
        lowStockReport,
        stockAgingReport,
        returnsReport,
        wastageReport,
        repairReport,
        supplierReport,
      ] = await Promise.all([
        safeGet<SalesSummary>(
          "Sales summary",
          `/reports/sales-summary?${currentQuery}`,
        ),

        safeGet<SalesSummary>(
          "Previous sales summary",
          `/reports/sales-summary?${previousQuery}`,
        ),

        safeGet<PnLData>(
          "Profit and loss",
          `/reports/profit-and-loss?${currentQuery}`,
        ),

        safeGet<PnLData>(
          "Previous profit and loss",
          `/reports/profit-and-loss?${previousQuery}`,
        ),

        safeGet<DailySummary>(
          "Daily financial summary",
          `/reports/daily-summary?${currentQuery}`,
        ),

        safeGet<TrendRow[]>(
          "Financial trend",
          `/reports/financial-trend?${currentQuery}`,
        ),

        safeGet<BreakdownData>(
          "Sales breakdown",
          `/reports/sales-breakdown?${currentQuery}`,
        ),

        safeGet<SalesByTierRow[]>(
          "Sales by tier",
          `/reports/sales-by-tier?${currentQuery}`,
        ),

        safeGet<ProfitPerProductRow[]>(
          "Profit per product",
          `/reports/profit-per-product?${currentQuery}`,
        ),

        safeGet<LowStockRow[]>(
          "Low stock",
          `/reports/low-stock${inventoryQuery ? `?${inventoryQuery}` : ""}`,
        ),

        safeGet<StockAgingRow[]>(
          "Stock aging",
          `/reports/stock-aging?min_days=60${inventoryQuery ? `&${inventoryQuery}` : ""}`,
        ),

        safeGet<ReturnsRateRow>(
          "Returns rate",
          `/reports/returns-rate?${currentQuery}`,
        ),

        safeGet<WastageRow[]>(
          "Wastage by reason",
          `/reports/wastage-by-reason?${currentQuery}`,
        ),

        safeGet<RepairPnLRow[]>(
          "Repair profitability",
          `/reports/repair-pnl?${currentQuery}`,
        ),

        safeGet<SupplierPayableRow[]>(
          "Supplier payables",
          `/reports/supplier-payables${inventoryQuery ? `?${inventoryQuery}` : ""}`,
        ),
      ]);

      // Ignore older responses if the user has changed the filters.
      if (currentRequest !== requestNumber.current) return;

      setSummary(currentSales.data);
      setPreviousSummary(previousSales.data);

      setPnl(currentPnl.data);
      setPreviousPnl(previousPnl.data);

      setDaily(dailySummary.data);

      setTrend(
        Array.isArray(financialTrend.data)
          ? financialTrend.data
          : [],
      );

      setBreakdown(salesBreakdown.data);

      setSalesTiers(
        Array.isArray(tierSales.data) ? tierSales.data : [],
      );

      setProductProfits(
        Array.isArray(productProfit.data) ? productProfit.data : [],
      );

      setLowStock(
        Array.isArray(lowStockReport.data) ? lowStockReport.data : [],
      );

      setStockAging(
        Array.isArray(stockAgingReport.data)
          ? stockAgingReport.data
          : [],
      );

      setReturnsRate(returnsReport.data);
      setWastage(
        Array.isArray(wastageReport.data) ? wastageReport.data : [],
      );

      setRepairs(
        Array.isArray(repairReport.data) ? repairReport.data : [],
      );

      setSupplierPayables(
        Array.isArray(supplierReport.data)
          ? supplierReport.data
          : [],
      );

      setLoadErrors(failedRequests);

      // A partial failure should not hide all the successful sections.
      const coreReportsFailed =
        currentSales.failed &&
        currentPnl.failed &&
        dailySummary.failed &&
        financialTrend.failed;

      if (coreReportsFailed) {
        setFatalError(
          "The main financial reports could not be loaded. Check your connection and try again.",
        );
      }
    } catch (error: any) {
      if (currentRequest !== requestNumber.current) return;

      setFatalError(
        error?.response?.data?.detail ||
        "Something went wrong while loading reports.",
      );
    } finally {
      if (currentRequest === requestNumber.current) {
        setIsLoading(false);
        setIsRefreshing(false);
      }
    }
  }, [filter]);

  useEffect(() => {
    loadReports();
  }, [loadReports]);

  // ---------------------------------------------------------------------------
  // Filters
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
        next.custom,
      ),
    );
  };

  // ---------------------------------------------------------------------------
  // Derived data
  // ---------------------------------------------------------------------------

  const paymentMethods = useMemo(
    () => daily?.payment_methods || breakdown?.payment_methods || [],
    [daily, breakdown],
  );

  const paymentTotal = useMemo(
    () =>
      paymentMethods.reduce(
        (total, item) => total + toNumber(item.amount),
        0,
      ),
    [paymentMethods],
  );

  const totalSupplierBalance = useMemo(
    () =>
      supplierPayables.reduce(
        (total, supplier) => total + toNumber(supplier.balance_due),
        0,
      ),
    [supplierPayables],
  );

  const totalWastageLoss = useMemo(
    () =>
      wastage.reduce(
        (total, item) => total + toNumber(item.total_loss),
        0,
      ),
    [wastage],
  );

  const totalRepairProfit = useMemo(
    () =>
      repairs.reduce(
        (total, repair) => total + toNumber(repair.profit),
        0,
      ),
    [repairs],
  );

  const categoryData = useMemo(
    () =>
      (breakdown?.categories || []).map((item) => ({
        ...item,
        revenue: toNumber(item.revenue),
      })),
    [breakdown],
  );

  const paymentChartData = useMemo(
    () =>
      paymentMethods.map((item) => ({
        ...item,
        label: paymentLabel(item.method),
        amount: toNumber(item.amount),
      })),
    [paymentMethods],
  );

  const tierChartData = useMemo(
    () =>
      salesTiers.map((item) => ({
        ...item,
        revenue: toNumber(item.total_revenue),
        profit: toNumber(item.gross_profit),
      })),
    [salesTiers],
  );

  // ---------------------------------------------------------------------------
  // Render
  // ---------------------------------------------------------------------------

  return (
    <main className="reports-container">
      {/* Header */}
      <header className="reports-heading">
        <div className="reports-heading-copy">
          <div className="reports-eyebrow">
            AJX TRADEPRO <span> / </span> BUSINESS INTELLIGENCE
          </div>

          <h1>Reports &amp; Analytics</h1>

          <p>
            Understand your sales, profitability, cash flow and business
            performance in one place.
          </p>
        </div>

        <button
          type="button"
          className="reports-refresh-button"
          onClick={() => loadReports(true)}
          disabled={isLoading || isRefreshing}
        >
          <RefreshCw
            size={16}
            className={isRefreshing ? "reports-spinning" : ""}
          />
          <span>{isRefreshing ? "Refreshing..." : "Refresh reports"}</span>
        </button>
      </header>

      {/* Global filters */}
      <section className="reports-filter-shell">
        <ReportsFilterBar
          state={filter}
          onChange={handleFilterChange}
          branches={branches}
        />
      </section>

      {/* Selected period */}
      <div className="reports-period-line">
        <div>
          <span className="reports-period-label">REPORTING PERIOD</span>
          <strong>{filter.label}</strong>
        </div>

        <span className="reports-period-dates">
          {filter.range.from} <span>to</span> {filter.range.to}
        </span>
      </div>

      {fatalError && (
        <div className="reports-alert reports-alert-error">
          <AlertTriangle size={18} />
          <span>{fatalError}</span>
        </div>
      )}

      {!fatalError && loadErrors.length > 0 && !isLoading && (
        <div className="reports-alert reports-alert-warning">
          <AlertTriangle size={18} />
          <div>
            <strong>Some report sections could not be loaded.</strong>
            <span>
              Available reports are still displayed. Failed sections:{" "}
              {loadErrors.join(", ")}.
            </span>
          </div>
        </div>
      )}

      {isLoading ? (
        <ReportsLoading />
      ) : (
        <>
          {/* -----------------------------------------------------------------
              KPI CARDS
          ----------------------------------------------------------------- */}

          <section className="reports-section">
            <SectionHeading
              eyebrow="PERFORMANCE OVERVIEW"
              title="Business at a glance"
              description="Your key performance indicators for the selected period."
            />

            <div className="reports-kpi-grid">
              <KpiCard
                title="Total Sales"
                value={money(summary?.total_sales)}
                icon={DollarSign}
                color="blue"
                delta={getDelta(
                  summary?.total_sales,
                  previousSummary?.total_sales,
                )}
              />

              <KpiCard
                title="Gross Profit"
                value={money(summary?.gross_profit)}
                icon={TrendingUp}
                color="green"
                delta={getDelta(
                  summary?.gross_profit,
                  previousSummary?.gross_profit,
                )}
              />

              <KpiCard
                title="Net Profit"
                value={money(pnl?.net_profit)}
                icon={Wallet}
                color="purple"
                delta={getDelta(
                  pnl?.net_profit,
                  previousPnl?.net_profit,
                )}
              />

              <KpiCard
                title="Total Orders"
                value={quantity(summary?.total_orders)}
                icon={ShoppingBag}
                color="orange"
                delta={getDelta(
                  summary?.total_orders,
                  previousSummary?.total_orders,
                )}
              />

              <KpiCard
                title="Average Order"
                value={money(summary?.average_order_value)}
                icon={Banknote}
                color="cyan"
                delta={getDelta(
                  summary?.average_order_value,
                  previousSummary?.average_order_value,
                )}
              />

              <KpiCard
                title="Gross Margin"
                value={percentage(summary?.gross_margin_pct)}
                icon={TrendingUp}
                color="rose"
              />
            </div>
          </section>

          {/* -----------------------------------------------------------------
              REVENUE AND PROFIT TREND
          ----------------------------------------------------------------- */}

          <section className="reports-section">
            <SectionHeading
              eyebrow="FINANCIAL PERFORMANCE"
              title="Revenue & profit trend"
              description="Daily, weekly or monthly performance depending on the selected date range."
            />

            <div className="reports-panel reports-trend-panel">
              <div className="reports-panel-heading">
                <div>
                  <h3>Revenue vs gross profit</h3>
                  <p>Values are based on confirmed sales.</p>
                </div>

                <span className="reports-chart-tag">
                  {trend.length} periods
                </span>
              </div>

              {trend.length === 0 ? (
                <EmptyState
                  title="No trend data"
                  description="There are no confirmed sales in this reporting period."
                />
              ) : (
                <div className="reports-chart reports-trend-chart">
                  <ResponsiveContainer width="100%" height="100%">
                    <LineChart
                      data={trend}
                      margin={{
                        top: 12,
                        right: 14,
                        left: 8,
                        bottom: 4,
                      }}
                    >
                      <CartesianGrid
                        strokeDasharray="3 3"
                        vertical={false}
                        stroke="#e8edf4"
                      />

                      <XAxis
                        dataKey="date"
                        tickFormatter={(value) =>
                          safeDate(value, "MMM d")
                        }
                        tick={{ fontSize: 11, fill: "#64748b" }}
                        axisLine={false}
                        tickLine={false}
                        minTickGap={24}
                      />

                      <YAxis
                        tickFormatter={compactMoney}
                        tick={{ fontSize: 11, fill: "#64748b" }}
                        axisLine={false}
                        tickLine={false}
                        width={88}
                      />

                      <Tooltip
                        formatter={(value: any, name: any) => [
                          money(value),
                          name,
                        ]}
                        labelFormatter={(label: any) =>
                          safeDate(String(label), "MMM d, yyyy")
                        }
                        contentStyle={{
                          borderRadius: 12,
                          border: "1px solid #e2e8f0",
                          boxShadow: "0 8px 24px rgba(15, 23, 42, .08)",
                        }}
                      />

                      <Legend
                        verticalAlign="top"
                        align="right"
                        height={38}
                        iconType="circle"
                      />

                      <Line
                        type="monotone"
                        name="Revenue"
                        dataKey="revenue"
                        stroke="#2563eb"
                        strokeWidth={3}
                        dot={false}
                        activeDot={{ r: 5 }}
                      />

                      <Line
                        type="monotone"
                        name="Gross profit"
                        dataKey="profit"
                        stroke="#059669"
                        strokeWidth={3}
                        dot={false}
                        activeDot={{ r: 5 }}
                      />
                    </LineChart>
                  </ResponsiveContainer>
                </div>
              )}
            </div>
          </section>

          {/* -----------------------------------------------------------------
              SALES MIX
          ----------------------------------------------------------------- */}

          <section className="reports-section">
            <SectionHeading
              eyebrow="SALES INTELLIGENCE"
              title="Where your sales come from"
              description="See how sales are distributed across product categories and payment methods."
            />

            <div className="reports-two-column">
              <div className="reports-panel">
                <div className="reports-panel-heading">
                  <div>
                    <h3>Sales by category</h3>
                    <p>Revenue grouped by product category.</p>
                  </div>
                </div>

                {categoryData.length === 0 ? (
                  <EmptyState
                    title="No category sales"
                    description="Category performance will appear when products are sold."
                  />
                ) : (
                  <>
                    <div className="reports-chart reports-donut-chart">
                      <ResponsiveContainer width="100%" height="100%">
                        <PieChart>
                          <Pie
                            data={categoryData}
                            dataKey="revenue"
                            nameKey="category"
                            cx="50%"
                            cy="50%"
                            innerRadius="54%"
                            outerRadius="78%"
                            paddingAngle={3}
                            stroke="none"
                          >
                            {categoryData.map((item, index) => (
                              <Cell
                                key={`${item.category}-${index}`}
                                fill={
                                  CHART_COLORS[index % CHART_COLORS.length]
                                }
                              />
                            ))}
                          </Pie>

                          <Tooltip
                            formatter={(value: any) => money(value)}
                          />
                        </PieChart>
                      </ResponsiveContainer>
                    </div>

                    <div className="reports-legend-list">
                      {categoryData.map((item, index) => (
                        <div
                          className="reports-legend-row"
                          key={`${item.category}-${index}`}
                        >
                          <span
                            className="reports-legend-dot"
                            style={{
                              background:
                                CHART_COLORS[index % CHART_COLORS.length],
                            }}
                          />
                          <span className="reports-legend-name">
                            {item.category}
                          </span>
                          <strong>{money(item.revenue)}</strong>
                        </div>
                      ))}
                    </div>
                  </>
                )}
              </div>

              <div className="reports-panel">
                <div className="reports-panel-heading">
                  <div>
                    <h3>Sales by payment method</h3>
                    <p>
                      Confirmed payments, with cash shown after change given.
                    </p>
                  </div>
                </div>

                {paymentChartData.length === 0 ? (
                  <EmptyState
                    title="No payment data"
                    description="Confirmed payment methods will appear here."
                  />
                ) : (
                  <>
                    <div className="reports-chart reports-payment-chart">
                      <ResponsiveContainer width="100%" height="100%">
                        <BarChart
                          data={paymentChartData}
                          layout="vertical"
                          margin={{
                            top: 8,
                            right: 14,
                            left: 8,
                            bottom: 8,
                          }}
                        >
                          <CartesianGrid
                            strokeDasharray="3 3"
                            horizontal={false}
                            stroke="#e8edf4"
                          />

                          <XAxis
                            type="number"
                            tickFormatter={compactMoney}
                            tick={{ fontSize: 10, fill: "#64748b" }}
                            axisLine={false}
                            tickLine={false}
                          />

                          <YAxis
                            type="category"
                            dataKey="label"
                            width={100}
                            tick={{ fontSize: 11, fill: "#475569" }}
                            axisLine={false}
                            tickLine={false}
                          />

                          <Tooltip
                            formatter={(value: any) => money(value)}
                            cursor={{ fill: "#f1f5f9" }}
                          />

                          <Bar
                            dataKey="amount"
                            name="Confirmed payments"
                            fill="#2563eb"
                            radius={[0, 6, 6, 0]}
                            maxBarSize={24}
                          >
                            {paymentChartData.map((item, index) => (
                              <Cell
                                key={`${item.method}-${index}`}
                                fill={
                                  CHART_COLORS[index % CHART_COLORS.length]
                                }
                              />
                            ))}
                          </Bar>
                        </BarChart>
                      </ResponsiveContainer>
                    </div>

                    <div className="reports-payment-total">
                      <span>Total confirmed payments</span>
                      <strong>{money(paymentTotal)}</strong>
                    </div>
                  </>
                )}
              </div>
            </div>
          </section>

          {/* -----------------------------------------------------------------
              CASH FLOW
          ----------------------------------------------------------------- */}

          <section className="reports-section">
            <SectionHeading
              eyebrow="CASH CONTROL"
              title="Cash flow breakdown"
              description="Understand money received, credit issued, refunds, expenses and the expected cash drawer."
            />

            <div className="reports-two-column reports-cash-grid">
              <div className="reports-panel">
                <div className="reports-panel-heading">
                  <div>
                    <h3>Money received</h3>
                    <p>Confirmed payment totals for the selected period.</p>
                  </div>
                  <div className="reports-heading-icon blue">
                    <Wallet size={19} />
                  </div>
                </div>

                <div className="reports-cash-list">
                  <MetricRow
                    icon={Banknote}
                    label="Cash collected"
                    value={money(daily?.cash_collected)}
                    tone="green"
                  />

                  <MetricRow
                    icon={Wallet}
                    label="M-Pesa collected"
                    value={money(daily?.mpesa_collected)}
                    tone="blue"
                  />

                  <MetricRow
                    icon={CreditCard}
                    label="Card collected"
                    value={money(daily?.card_collected)}
                    tone="purple"
                  />

                  <MetricRow
                    icon={BriefcaseBusiness}
                    label="Bank collected"
                    value={money(daily?.bank_collected)}
                    tone="cyan"
                  />

                  <MetricRow
                    icon={ShoppingBag}
                    label="Customer credit issued"
                    value={money(daily?.credit_issued)}
                    tone="orange"
                  />
                </div>
              </div>

              <div className="reports-panel reports-drawer-panel">
                <div className="reports-panel-heading">
                  <div>
                    <h3>Cash drawer position</h3>
                    <p>
                      Expected physical cash after the recorded cash movements.
                    </p>
                  </div>
                  <div className="reports-heading-icon green">
                    <Banknote size={19} />
                  </div>
                </div>

                <div className="reports-drawer-total">
                  <span>Expected cash in drawer</span>
                  <strong>{money(daily?.expected_cash_in_drawer)}</strong>
                  <small>
                    {filter.range.from === filter.range.to
                      ? "Includes the opening cash float for this business day."
                      : "Shows net cash movement for the selected period, not summed daily drawer balances."}
                  </small>
                </div>

                <div className="reports-cash-list">
                  <MetricRow
                    icon={ArrowDownRight}
                    label="Returns / refunds"
                    value={money(daily?.total_returns)}
                    tone="red"
                    negative
                  />

                  <MetricRow
                    icon={TrendingDown}
                    label="Total expenses"
                    value={money(daily?.total_expenses)}
                    tone="red"
                    negative
                  />

                  <MetricRow
                    icon={DollarSign}
                    label="Discounts given"
                    value={money(daily?.total_discounts)}
                    tone="orange"
                    negative
                  />
                </div>
              </div>
            </div>
          </section>

          {/* -----------------------------------------------------------------
              PROFIT AND LOSS
          ----------------------------------------------------------------- */}

          <section className="reports-section">
            <SectionHeading
              eyebrow="PROFITABILITY"
              title="Profit & loss overview"
              description="Understand how sales revenue becomes gross profit and net profit."
            />

            <div className="reports-panel">
              <div className="reports-panel-heading">
                <div>
                  <h3>Profit and loss statement</h3>
                  <p>Based on the backend profit-and-loss calculation.</p>
                </div>

                <span
                  className={`reports-profit-status ${toNumber(pnl?.net_profit) >= 0 ? "positive" : "negative"
                    }`}
                >
                  {toNumber(pnl?.net_profit) >= 0
                    ? "Positive net profit"
                    : "Net loss"}
                </span>
              </div>

              <div className="reports-pnl-grid">
                <div className="reports-pnl-main">
                  <div className="reports-pnl-line">
                    <span>Revenue after returns</span>
                    <strong>{money(pnl?.revenue)}</strong>
                  </div>

                  <div className="reports-pnl-line deduction">
                    <span>Cost of goods sold</span>
                    <strong>{money(pnl?.cogs)}</strong>
                  </div>

                  <div className="reports-pnl-line reports-pnl-subtotal">
                    <span>Gross profit</span>
                    <strong>{money(pnl?.gross_profit)}</strong>
                  </div>

                  <div className="reports-pnl-line deduction">
                    <span>Wastage loss</span>
                    <strong>{money(pnl?.wastage_loss)}</strong>
                  </div>

                  <div className="reports-pnl-line deduction">
                    <span>Repair parts cost</span>
                    <strong>{money(pnl?.repair_parts_cost)}</strong>
                  </div>

                  <div className="reports-pnl-line">
                    <span>Repair labor revenue</span>
                    <strong className="reports-positive-text">
                      {money(pnl?.repair_labor_revenue)}
                    </strong>
                  </div>

                  <div className="reports-pnl-line deduction">
                    <span>Operating expenses</span>
                    <strong>{money(pnl?.operating_expenses)}</strong>
                  </div>

                  <div className="reports-pnl-line reports-pnl-subtotal">
                    <span>Net expenses</span>
                    <strong>{money(pnl?.net_expenses)}</strong>
                  </div>

                  <div className="reports-pnl-line reports-pnl-final">
                    <span>Net profit</span>
                    <strong>{money(pnl?.net_profit)}</strong>
                  </div>
                </div>

                <div className="reports-pnl-side">
                  <div className="reports-margin-card">
                    <span>Gross margin</span>
                    <strong>{percentage(pnl?.gross_margin_pct)}</strong>
                    <small>Gross profit as a percentage of revenue</small>
                  </div>

                  <div className="reports-margin-card">
                    <span>Net margin</span>
                    <strong>{percentage(pnl?.net_margin_pct)}</strong>
                    <small>Net profit as a percentage of revenue</small>
                  </div>

                  <div className="reports-return-note">
                    <span>Returns adjustment</span>
                    <strong>
                      {money(pnl?.returns_revenue_reduction)}
                    </strong>
                    <small>
                      COGS reversed for restocked returned items:{" "}
                      {money(pnl?.returns_cogs_reduction)}
                    </small>
                  </div>
                </div>
              </div>
            </div>
          </section>

          {/* -----------------------------------------------------------------
              TIER PERFORMANCE
          ----------------------------------------------------------------- */}

          <section className="reports-section">
            <SectionHeading
              eyebrow="PRICING INTELLIGENCE"
              title="Performance by selling tier"
              description="Compare revenue and profit across the different price tiers used by your business."
            />

            <div className="reports-two-column">
              <div className="reports-panel">
                <div className="reports-panel-heading">
                  <div>
                    <h3>Revenue by tier</h3>
                    <p>Sales revenue grouped by tier name.</p>
                  </div>
                </div>

                {tierChartData.length === 0 ? (
                  <EmptyState
                    title="No tier sales"
                    description="Tier performance will appear when products are sold."
                  />
                ) : (
                  <div className="reports-chart reports-tier-chart">
                    <ResponsiveContainer width="100%" height="100%">
                      <BarChart
                        data={tierChartData}
                        margin={{
                          top: 10,
                          right: 10,
                          left: 4,
                          bottom: 8,
                        }}
                      >
                        <CartesianGrid
                          strokeDasharray="3 3"
                          vertical={false}
                          stroke="#e8edf4"
                        />

                        <XAxis
                          dataKey="tier_name"
                          tick={{ fontSize: 10, fill: "#64748b" }}
                          axisLine={false}
                          tickLine={false}
                        />

                        <YAxis
                          tickFormatter={compactMoney}
                          tick={{ fontSize: 10, fill: "#64748b" }}
                          axisLine={false}
                          tickLine={false}
                          width={78}
                        />

                        <Tooltip
                          formatter={(value: any) => money(value)}
                        />

                        <Legend verticalAlign="top" height={34} />

                        <Bar
                          dataKey="revenue"
                          name="Revenue"
                          fill="#2563eb"
                          radius={[5, 5, 0, 0]}
                        />

                        <Bar
                          dataKey="profit"
                          name="Gross profit"
                          fill="#059669"
                          radius={[5, 5, 0, 0]}
                        />
                      </BarChart>
                    </ResponsiveContainer>
                  </div>
                )}
              </div>

              <div className="reports-panel">
                <div className="reports-panel-heading">
                  <div>
                    <h3>Tier performance details</h3>
                    <p>Quantity, revenue, COGS and gross profit.</p>
                  </div>
                </div>

                <div className="reports-table-wrap">
                  {salesTiers.length === 0 ? (
                    <EmptyState
                      title="No tier details"
                      description="There is no tier sales data for this period."
                    />
                  ) : (
                    <table className="reports-table">
                      <thead>
                        <tr>
                          <th>Tier</th>
                          <th>Quantity</th>
                          <th>Revenue</th>
                          <th>Profit</th>
                        </tr>
                      </thead>

                      <tbody>
                        {salesTiers.map((item, index) => (
                          <tr key={`${item.tier_name}-${index}`}>
                            <td>
                              <strong>{item.tier_name || "Unspecified"}</strong>
                            </td>
                            <td>{quantity(item.total_quantity)}</td>
                            <td>{money(item.total_revenue)}</td>
                            <td className="reports-positive-text">
                              {money(item.gross_profit)}
                            </td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  )}
                </div>
              </div>
            </div>
          </section>

          {/* -----------------------------------------------------------------
              PRODUCT PROFITABILITY
          ----------------------------------------------------------------- */}

          <section className="reports-section">
            <SectionHeading
              eyebrow="PRODUCT PERFORMANCE"
              title="Most profitable products"
              description="See which products contribute the most gross profit in the selected period."
            />

            <div className="reports-panel">
              <div className="reports-panel-heading">
                <div>
                  <h3>Product profitability</h3>
                  <p>Products ranked by gross profit.</p>
                </div>

                <span className="reports-chart-tag">
                  {productProfits.length} products
                </span>
              </div>

              <div className="reports-table-wrap">
                {productProfits.length === 0 ? (
                  <EmptyState
                    title="No product profit data"
                    description="Product profitability will appear after confirmed sales."
                  />
                ) : (
                  <table className="reports-table">
                    <thead>
                      <tr>
                        <th>Product</th>
                        <th>Units sold</th>
                        <th>Revenue</th>
                        <th>COGS</th>
                        <th>Gross profit</th>
                        <th>Margin</th>
                      </tr>
                    </thead>

                    <tbody>
                      {productProfits.slice(0, 15).map((item) => (
                        <tr key={item.product_id}>
                          <td>
                            <strong>{item.product_name}</strong>
                          </td>
                          <td>{quantity(item.units_sold)}</td>
                          <td>{money(item.total_revenue)}</td>
                          <td>{money(item.total_cogs)}</td>
                          <td className="reports-positive-text">
                            {money(item.gross_profit)}
                          </td>
                          <td>
                            <span className="reports-margin-pill">
                              {percentage(item.margin_pct)}
                            </span>
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                )}
              </div>
            </div>
          </section>

          {/* -----------------------------------------------------------------
              CASHIER PERFORMANCE
          ----------------------------------------------------------------- */}

          <section className="reports-section">
            <SectionHeading
              eyebrow="TEAM PERFORMANCE"
              title="Sales by cashier"
              description="Compare cashier sales revenue and order volumes."
            />

            <div className="reports-panel">
              <div className="reports-panel-heading">
                <div>
                  <h3>Cashier leaderboard</h3>
                  <p>Ranked by confirmed sales revenue.</p>
                </div>

                <div className="reports-heading-icon purple">
                  <Users size={19} />
                </div>
              </div>

              <div className="reports-table-wrap">
                {!breakdown?.cashiers?.length ? (
                  <EmptyState
                    title="No cashier activity"
                    description="Cashier performance will appear when sales are recorded."
                  />
                ) : (
                  <table className="reports-table reports-cashier-table">
                    <thead>
                      <tr>
                        <th>Rank</th>
                        <th>Cashier</th>
                        <th>Orders</th>
                        <th>Revenue</th>
                        <th>Average order</th>
                      </tr>
                    </thead>

                    <tbody>
                      {breakdown.cashiers.map((cashier, index) => {
                        const orders = toNumber(cashier.orders);
                        const average =
                          orders > 0
                            ? toNumber(cashier.revenue) / orders
                            : 0;

                        return (
                          <tr key={cashier.user_id}>
                            <td>
                              <span className="reports-rank">
                                {index + 1}
                              </span>
                            </td>

                            <td>
                              <strong>{cashier.cashier}</strong>
                            </td>

                            <td>{quantity(cashier.orders)}</td>

                            <td className="reports-cashier-revenue">
                              {money(cashier.revenue)}
                            </td>

                            <td>{money(average)}</td>
                          </tr>
                        );
                      })}
                    </tbody>
                  </table>
                )}
              </div>
            </div>
          </section>

          {/* -----------------------------------------------------------------
              INVENTORY INTELLIGENCE
          ----------------------------------------------------------------- */}

          <section className="reports-section">
            <SectionHeading
              eyebrow="INVENTORY CONTROL"
              title="Stock health"
              description="Identify products that need replenishment and stock that has remained unsold."
            />

            <div className="reports-inventory-summary">
              <div className="reports-inventory-stat">
                <div className="reports-heading-icon orange">
                  <AlertTriangle size={19} />
                </div>
                <div>
                  <span>Low-stock products</span>
                  <strong>{lowStock.length}</strong>
                </div>
              </div>

              <div className="reports-inventory-stat">
                <div className="reports-heading-icon purple">
                  <Boxes size={19} />
                </div>
                <div>
                  <span>Slow / aging stock</span>
                  <strong>{stockAging.length}</strong>
                </div>
              </div>
            </div>

            <div className="reports-two-column">
              <div className="reports-panel">
                <div className="reports-panel-heading">
                  <div>
                    <h3>Low stock alerts</h3>
                    <p>Products at or below their reorder level.</p>
                  </div>
                </div>

                <div className="reports-table-wrap">
                  {lowStock.length === 0 ? (
                    <EmptyState
                      title="No low-stock alerts"
                      description="No active products are currently at or below their reorder level."
                      success
                    />
                  ) : (
                    <table className="reports-table">
                      <thead>
                        <tr>
                          <th>Product</th>
                          <th>SKU</th>
                          <th>Current</th>
                          <th>Reorder</th>
                          <th>Shortfall</th>
                        </tr>
                      </thead>

                      <tbody>
                        {lowStock.slice(0, 12).map((item) => (
                          <tr key={item.product_id}>
                            <td>
                              <strong>{item.product_name}</strong>
                            </td>
                            <td>{item.sku}</td>
                            <td>{quantity(item.current_stock)}</td>
                            <td>{quantity(item.reorder_level)}</td>
                            <td>
                              <span className="reports-warning-pill">
                                {quantity(item.shortfall)}
                              </span>
                            </td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  )}
                </div>
              </div>

              <div className="reports-panel">
                <div className="reports-panel-heading">
                  <div>
                    <h3>Stock aging</h3>
                    <p>Products with stock but no recent sale (60+ days).</p>
                  </div>
                </div>

                <div className="reports-table-wrap">
                  {stockAging.length === 0 ? (
                    <EmptyState
                      title="No aging stock"
                      description="No products currently meet the stock-aging threshold."
                      success
                    />
                  ) : (
                    <table className="reports-table">
                      <thead>
                        <tr>
                          <th>Product</th>
                          <th>SKU</th>
                          <th>Stock</th>
                          <th>Last sold</th>
                          <th>Days</th>
                        </tr>
                      </thead>

                      <tbody>
                        {stockAging.slice(0, 12).map((item) => (
                          <tr key={item.product_id}>
                            <td>
                              <strong>{item.product_name}</strong>
                            </td>
                            <td>{item.sku}</td>
                            <td>{quantity(item.current_stock)}</td>
                            <td>{safeDate(item.last_sold_at)}</td>
                            <td>
                              <span className="reports-warning-pill">
                                {item.days_since_last_sale ?? "Never"}
                              </span>
                            </td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  )}
                </div>
              </div>
            </div>
          </section>

          {/* -----------------------------------------------------------------
              RETURNS AND WASTAGE
          ----------------------------------------------------------------- */}

          <section className="reports-section">
            <SectionHeading
              eyebrow="LOSS PREVENTION"
              title="Returns & wastage"
              description="Monitor refunds and stock losses that affect business profitability."
            />

            <div className="reports-two-column">
              <div className="reports-panel">
                <div className="reports-panel-heading">
                  <div>
                    <h3>Returns performance</h3>
                    <p>Completed returns compared with sales revenue.</p>
                  </div>

                  <div className="reports-heading-icon orange">
                    <RefreshCw size={19} />
                  </div>
                </div>

                <div className="reports-return-stat">
                  <div>
                    <span>Returns rate</span>
                    <strong>
                      {percentage(returnsRate?.returns_rate_pct)}
                    </strong>
                  </div>

                  <div className="reports-return-track">
                    <span
                      style={{
                        width: `${Math.min(
                          Math.max(
                            toNumber(returnsRate?.returns_rate_pct),
                            0,
                          ),
                          100,
                        )}%`,
                      }}
                    />
                  </div>
                </div>

                <div className="reports-cash-list">
                  <MetricRow
                    label="Total sales"
                    value={money(returnsRate?.total_sales)}
                  />
                  <MetricRow
                    label="Total returns"
                    value={money(returnsRate?.total_returns)}
                    tone="red"
                    negative
                  />
                </div>
              </div>

              <div className="reports-panel">
                <div className="reports-panel-heading">
                  <div>
                    <h3>Wastage by reason</h3>
                    <p>Financial loss grouped by wastage reason.</p>
                  </div>

                  <div className="reports-heading-icon red">
                    <TrendingDown size={19} />
                  </div>
                </div>

                <div className="reports-wastage-total">
                  <span>Total recorded wastage loss</span>
                  <strong>{money(totalWastageLoss)}</strong>
                </div>

                {wastage.length === 0 ? (
                  <EmptyState
                    title="No wastage recorded"
                    description="Recorded wastage will be broken down by reason here."
                    success
                  />
                ) : (
                  <div className="reports-wastage-list">
                    {wastage.map((item, index) => {
                      const share =
                        totalWastageLoss > 0
                          ? (toNumber(item.total_loss) /
                            totalWastageLoss) *
                          100
                          : 0;

                      return (
                        <div
                          className="reports-wastage-item"
                          key={`${item.reason}-${index}`}
                        >
                          <div className="reports-wastage-top">
                            <strong>{titleCase(item.reason)}</strong>
                            <span>{money(item.total_loss)}</span>
                          </div>

                          <div className="reports-wastage-track">
                            <span
                              style={{
                                width: `${Math.min(share, 100)}%`,
                              }}
                            />
                          </div>

                          <small>
                            Quantity: {quantity(item.total_quantity)}
                          </small>
                        </div>
                      );
                    })}
                  </div>
                )}
              </div>
            </div>
          </section>

          {/* -----------------------------------------------------------------
              REPAIRS AND SUPPLIERS
          ----------------------------------------------------------------- */}

          <section className="reports-section">
            <SectionHeading
              eyebrow="BUSINESS OPERATIONS"
              title="Repairs & supplier balances"
              description="Track repair profitability and outstanding supplier liabilities."
            />

            <div className="reports-two-column">
              <div className="reports-panel">
                <div className="reports-panel-heading">
                  <div>
                    <h3>Repair profitability</h3>
                    <p>Repair activity received during this period.</p>
                  </div>

                  <div className="reports-heading-icon purple">
                    <Wrench size={19} />
                  </div>
                </div>

                <div className="reports-repair-total">
                  <span>Total repair profit</span>
                  <strong>{money(totalRepairProfit)}</strong>
                </div>

                <div className="reports-table-wrap">
                  {repairs.length === 0 ? (
                    <EmptyState
                      title="No repair records"
                      description="Repair profitability will appear when repair jobs are recorded."
                    />
                  ) : (
                    <table className="reports-table">
                      <thead>
                        <tr>
                          <th>Repair</th>
                          <th>Product</th>
                          <th>Status</th>
                          <th>Paid</th>
                          <th>Profit</th>
                        </tr>
                      </thead>

                      <tbody>
                        {repairs.slice(0, 12).map((item, index) => (
                          <tr key={`${item.repair_number}-${index}`}>
                            <td>
                              <strong>{item.repair_number}</strong>
                            </td>
                            <td>{item.product_name}</td>
                            <td>
                              <span className="reports-neutral-pill">
                                {titleCase(item.status)}
                              </span>
                            </td>
                            <td>{money(item.amount_paid)}</td>
                            <td
                              className={
                                toNumber(item.profit) >= 0
                                  ? "reports-positive-text"
                                  : "reports-negative-text"
                              }
                            >
                              {money(item.profit)}
                            </td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  )}
                </div>
              </div>

              <div className="reports-panel">
                <div className="reports-panel-heading">
                  <div>
                    <h3>Supplier payables</h3>
                    <p>Outstanding balances for received purchases.</p>
                  </div>

                  <div className="reports-heading-icon orange">
                    <Truck size={19} />
                  </div>
                </div>

                <div className="reports-supplier-total">
                  <span>Total outstanding supplier balance</span>
                  <strong>{money(totalSupplierBalance)}</strong>
                </div>

                <div className="reports-table-wrap">
                  {supplierPayables.length === 0 ? (
                    <EmptyState
                      title="No outstanding payables"
                      description="There are no supplier balances currently due."
                      success
                    />
                  ) : (
                    <table className="reports-table">
                      <thead>
                        <tr>
                          <th>Supplier</th>
                          <th>Purchases</th>
                          <th>Paid</th>
                          <th>Balance due</th>
                        </tr>
                      </thead>

                      <tbody>
                        {supplierPayables.map((item) => (
                          <tr key={item.supplier_id}>
                            <td>
                              <strong>{item.supplier_name}</strong>
                            </td>
                            <td>{money(item.total_purchases)}</td>
                            <td>{money(item.total_paid)}</td>
                            <td className="reports-negative-text">
                              {money(item.balance_due)}
                            </td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  )}
                </div>
              </div>
            </div>
          </section>

          {/* Footer */}
          <footer className="reports-footer">
            <div>
              <CheckCircle2 size={15} />
              <span>AJX TradePro reporting workspace</span>
            </div>

            <span>
              Figures reflect the selected reporting period and branch scope.
            </span>
          </footer>
        </>
      )}
    </main>
  );
}

// -----------------------------------------------------------------------------
// Reusable components
// -----------------------------------------------------------------------------

function SectionHeading({
  eyebrow,
  title,
  description,
}: {
  eyebrow: string;
  title: string;
  description: string;
}) {
  return (
    <div className="reports-section-heading">
      <div>
        <span>{eyebrow}</span>
        <h2>{title}</h2>
        <p>{description}</p>
      </div>
    </div>
  );
}

function KpiCard({
  title,
  value,
  icon: Icon,
  color,
  delta,
}: {
  title: string;
  value: string;
  icon: LucideIcon;
  color: string;
  delta?: ReturnType<typeof getDelta> | null;
}) {
  return (
    <article className="reports-kpi-card">
      <div className={`reports-kpi-icon ${color}`}>
        <Icon size={20} strokeWidth={2.1} />
      </div>

      <div className="reports-kpi-copy">
        <span>{title}</span>
        <strong>{value}</strong>

        {delta && (
          <div className={`reports-kpi-delta ${delta.direction}`}>
            {delta.direction === "up" ? (
              <ArrowUpRight size={13} />
            ) : (
              <ArrowDownRight size={13} />
            )}

            <strong>{delta.label}</strong>
            <small>vs previous period</small>
          </div>
        )}
      </div>
    </article>
  );
}

function MetricRow({
  icon: Icon,
  label,
  value,
  tone = "blue",
  negative = false,
}: {
  icon?: LucideIcon;
  label: string;
  value: string;
  tone?: string;
  negative?: boolean;
}) {
  return (
    <div className="reports-metric-row">
      <div className="reports-metric-label">
        {Icon && (
          <span className={`reports-metric-icon ${tone}`}>
            <Icon size={15} />
          </span>
        )}
        <span>{label}</span>
      </div>

      <strong className={negative ? "reports-negative-text" : ""}>
        {value}
      </strong>
    </div>
  );
}

function EmptyState({
  title,
  description,
  success = false,
}: {
  title: string;
  description: string;
  success?: boolean;
}) {
  return (
    <div className={`reports-empty ${success ? "success" : ""}`}>
      <div>
        {success ? (
          <CheckCircle2 size={22} />
        ) : (
          <Package size={22} />
        )}
      </div>

      <strong>{title}</strong>
      <span>{description}</span>
    </div>
  );
}

function ReportsLoading() {
  return (
    <div className="reports-loading">
      <div className="reports-loading-heading">
        <span />
        <span />
      </div>

      <div className="reports-loading-kpis">
        {Array.from({ length: 6 }).map((_, index) => (
          <div className="reports-skeleton-card" key={index}>
            <span />
            <strong />
            <small />
          </div>
        ))}
      </div>

      <div className="reports-skeleton-panel" />
      <div className="reports-loading-columns">
        <div className="reports-skeleton-panel" />
        <div className="reports-skeleton-panel" />
      </div>
    </div>
  );
}
