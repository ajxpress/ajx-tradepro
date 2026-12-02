import { api } from "@/lib/api";
import { AlertTriangle, DollarSign, Package, TrendingUp } from "lucide-react";
import { useCallback, useEffect, useMemo, useState } from "react";
import {
  Bar,
  BarChart,
  CartesianGrid,
  Cell, Legend,
  Pie,
  PieChart,
  ResponsiveContainer,
  Tooltip,
  XAxis, YAxis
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

type SalesSummary = { total_sales: string; gross_profit: string; total_orders: number; gross_margin_pct: string };
type ProfitPerProduct = { product_name: string; gross_profit: string; total_revenue: string };
type SalesByTier = { tier_name: string; gross_profit: string; total_revenue: string };
type Payable = { supplier_name: string; balance_due: string };
type PnLData = { operating_expenses: string; net_profit: string };

interface Branch {
  id: string;
  name: string;
}

const COLORS = ["#3b82f6", "#10b981", "#f59e0b", "#ef4444", "#8b5cf6"];

export default function ReportsPage() {
  // ---- Filter state (persisted) ----
  const initial = useMemo(() => {
    const stored = loadStoredFilter();
    return buildFilterState(stored.preset, stored.branchId, stored.custom);
  }, []);

  const [filter, setFilter] = useState<ReportsFilterState>(initial);
  const [branches, setBranches] = useState<Branch[]>([]);

  // ---- Data state ----
  const [summary, setSummary] = useState<SalesSummary | null>(null);
  const [topProducts, setTopProducts] = useState<ProfitPerProduct[]>([]);
  const [salesByTier, setSalesByTier] = useState<SalesByTier[]>([]);
  const [payables, setPayables] = useState<Payable[]>([]);
  const [pnl, setPnl] = useState<PnLData | null>(null);
  const [isLoading, setIsLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  // ---- Load branch list once (owner only needs it; managers get their own) ----
  useEffect(() => {
    api
      .get("/branches")
      .then((res) => setBranches(res.data || []))
      .catch(() => setBranches([]));
  }, []);

  // ---- Fetch reports whenever filter changes ----
  const loadReports = useCallback(async () => {
    try {
      setIsLoading(true);
      setError(null);

      const fromStr = filter.range.from;
      const toStr = filter.range.to;
      const branchQs = filter.branchId ? `&branch_id=${filter.branchId}` : "";

      const [sumRes, prodRes, tierRes, payablesRes, pnlRes] =
        await Promise.all([
          api.get(
            `/reports/sales-summary?from_date=${fromStr}&to_date=${toStr}${branchQs}`
          ),
          api.get(
            `/reports/profit-per-product?from_date=${fromStr}&to_date=${toStr}${branchQs}`
          ),
          api.get(
            `/reports/sales-by-tier?from_date=${fromStr}&to_date=${toStr}${branchQs}`
          ),
          api.get(`/reports/supplier-payables${filter.branchId ? `?branch_id=${filter.branchId}` : ""}`),
          api.get(
            `/reports/profit-and-loss?from_date=${fromStr}&to_date=${toStr}${branchQs}`
          ),
        ]);

      setSummary(sumRes.data);
      setTopProducts(prodRes.data.slice(0, 5));
      setSalesByTier(tierRes.data);
      setPayables(
        payablesRes.data.filter((p: any) => Number(p.balance_due) > 0)
      );
      setPnl(pnlRes.data);
    } catch (err: any) {
      setError(
        err?.response?.data?.detail ||
        "Failed to load reports. Please try again."
      );
    } finally {
      setIsLoading(false);
    }
  }, [filter]);

  useEffect(() => {
    loadReports();
  }, [loadReports]);

  // ---- Handle filter change ----
  const handleFilterChange = (next: {
    preset: DateRangePreset;
    branchId: string | null;
    custom?: DateRange;
  }) => {
    persistFilter(next);
    setFilter(buildFilterState(next.preset, next.branchId, next.custom));
  };

  return (
    <div className="reports-container">
      <div className="reports-header">
        <h1>Reports & Analytics</h1>
        <p>
          {filter.label} — {new Date(filter.range.from + "T00:00:00").toLocaleDateString("en-KE", { month: "short", day: "numeric" })}{" "}
          to{" "}
          {new Date(filter.range.to + "T00:00:00").toLocaleDateString("en-KE", { month: "short", day: "numeric", year: "numeric" })}
        </p>
      </div>

      <ReportsFilterBar
        state={filter}
        onChange={handleFilterChange}
        branches={branches}
        showBranchSelector={true}
      />

      {error && (
        <div className="reports-error-banner">
          <AlertTriangle size={16} />
          {error}
        </div>
      )}

      {isLoading ? (
        <div className="loading-state">Crunching numbers...</div>
      ) : (
        <>
          {/* KPI Row */}
          <div className="kpi-grid">
            <KpiCard
              title="Total Sales"
              value={`KES ${Number(summary?.total_sales || 0).toLocaleString()}`}
              icon={DollarSign}
              color="blue"
            />
            <KpiCard
              title="Gross Profit"
              value={`KES ${Number(summary?.gross_profit || 0).toLocaleString()}`}
              icon={TrendingUp}
              color="green"
            />
            <KpiCard
              title="Expenses"
              value={`KES ${Number(pnl?.operating_expenses || 0).toLocaleString()}`}
              icon={AlertTriangle}
              color="orange"
            />
            <KpiCard
              title="Net Profit"
              value={`KES ${Number(pnl?.net_profit || 0).toLocaleString()}`}
              icon={TrendingUp}
              color="purple"
            />
            <KpiCard
              title="Total Orders"
              value={summary?.total_orders?.toString() || "0"}
              icon={Package}
              color="blue"
            />
          </div>

          <div className="charts-grid">
            {/* Chart 1: Profit by Product */}
            <div className="chart-panel">
              <h3>Top Products by Profit</h3>
              <div className="chart-container">
                {topProducts.length === 0 ? (
                  <div className="chart-empty">No sales in this period.</div>
                ) : (
                  <ResponsiveContainer width="100%" height="100%">
                    <BarChart
                      data={topProducts}
                      layout="vertical"
                      margin={{ left: 20 }}
                    >
                      <CartesianGrid strokeDasharray="3 3" horizontal={false} />
                      <XAxis type="number" hide />
                      <YAxis
                        type="category"
                        dataKey="product_name"
                        width={150}
                        tick={{ fontSize: 12 }}
                      />
                      <Tooltip
                        formatter={(value: any) =>
                          `KES ${Number(value).toLocaleString()}`
                        }
                      />
                      <Bar
                        dataKey="gross_profit"
                        fill="#3b82f6"
                        radius={[0, 4, 4, 0]}
                      />
                    </BarChart>
                  </ResponsiveContainer>
                )}
              </div>
            </div>

            {/* Chart 2: Sales by Tier */}
            <div className="chart-panel">
              <h3>Revenue by Price Tier</h3>
              <div className="chart-container">
                {salesByTier.length === 0 ? (
                  <div className="chart-empty">No sales in this period.</div>
                ) : (
                  <ResponsiveContainer width="100%" height="100%">
                    <PieChart>
                      <Pie
                        data={salesByTier}
                        dataKey="total_revenue"
                        nameKey="tier_name"
                        cx="50%"
                        cy="50%"
                        innerRadius={60}
                        outerRadius={80}
                        paddingAngle={5}
                      >
                        {salesByTier.map((_, index) => (
                          <Cell
                            key={`cell-${index}`}
                            fill={COLORS[index % COLORS.length]}
                          />
                        ))}
                      </Pie>
                      <Tooltip
                        formatter={(value: any) =>
                          `KES ${Number(value).toLocaleString()}`
                        }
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
          </div>

          {/* Supplier Payables */}
          <div className="payables-panel">
            <div className="payables-header">
              <h3>Supplier Payables (Outstanding)</h3>
            </div>
            {payables.length === 0 ? (
              <div className="payables-empty">
                No outstanding payments. All suppliers are paid up.
              </div>
            ) : (
              <ul className="payables-list">
                {payables.map((p, i) => (
                  <li key={i} className="payables-item">
                    <span className="payables-name">{p.supplier_name}</span>
                    <span className="payables-amount">
                      KES {Number(p.balance_due).toLocaleString()}
                    </span>
                  </li>
                ))}
              </ul>
            )}
          </div>
        </>
      )}
    </div>
  );
}

function KpiCard({ title, value, icon: Icon, color }: any) {
  return (
    <div className="kpi-card">
      <div className="kpi-content">
        <p className="kpi-title">{title}</p>
        <p className="kpi-value">{value}</p>
      </div>
      <div className={`kpi-icon-wrapper kpi-${color}`}>
        <Icon size={24} />
      </div>
    </div>
  );
}