import { api } from "@/lib/api";
import { format, subDays } from "date-fns";
import { AlertTriangle, DollarSign, Package, TrendingUp } from "lucide-react";
import { useEffect, useState } from "react";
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
import "./ReportsPage.css";

type SalesSummary = { total_sales: string; gross_profit: string; total_orders: number; gross_margin_pct: string };
type ProfitPerProduct = { product_name: string; gross_profit: string; total_revenue: string };
type SalesByTier = { tier_name: string; gross_profit: string; total_revenue: string };
type Payable = { supplier_name: string; balance_due: string };
type PnLData = { operating_expenses: string; net_profit: string };

const COLORS = ["#3b82f6", "#10b981", "#f59e0b", "#ef4444", "#8b5cf6"];

export default function ReportsPage() {
  const [summary, setSummary] = useState<SalesSummary | null>(null);
  const [topProducts, setTopProducts] = useState<ProfitPerProduct[]>([]);
  const [salesByTier, setSalesByTier] = useState<SalesByTier[]>([]);
  const [payables, setPayables] = useState<Payable[]>([]);
  const [pnl, setPnl] = useState<PnLData | null>(null);
  const [isLoading, setIsLoading] = useState(true);

  useEffect(() => {
    const loadReports = async () => {
      try {
        setIsLoading(true);
        const today = new Date();
        const start = subDays(today, 30);
        const fromStr = format(start, "yyyy-MM-dd");
        const toStr = format(today, "yyyy-MM-dd");

        const [sumRes, prodRes, tierRes, payablesRes, pnlRes] = await Promise.all([
          api.get(`/reports/sales-summary?from_date=${fromStr}&to_date=${toStr}`),
          api.get(`/reports/profit-per-product?from_date=${fromStr}&to_date=${toStr}`),
          api.get(`/reports/sales-by-tier?from_date=${fromStr}&to_date=${toStr}`),
          api.get(`/reports/supplier-payables`),
          api.get(`/reports/profit-and-loss?from_date=${fromStr}&to_date=${toStr}`),
        ]);

        setSummary(sumRes.data);
        setTopProducts(prodRes.data.slice(0, 5));
        setSalesByTier(tierRes.data);
        setPayables(payablesRes.data.filter((p: any) => Number(p.balance_due) > 0));
        setPnl(pnlRes.data);
      } catch (err) {
        console.error("Failed to load reports", err);
      } finally {
        setIsLoading(false);
      }
    };
    loadReports();
  }, []);

  if (isLoading) return <div className="loading-state">Crunching numbers...</div>;

  return (
    <div className="reports-container">
      <div className="reports-header">
        <h1>Reports & Analytics</h1>
        <p>Last 30 days performance overview.</p>
      </div>

      {/* KPI Row */}
      <div className="kpi-grid">
        <KpiCard title="Total Sales" value={`KES ${Number(summary?.total_sales || 0).toLocaleString()}`} icon={DollarSign} color="blue" />
        <KpiCard title="Gross Profit" value={`KES ${Number(summary?.gross_profit || 0).toLocaleString()}`} icon={TrendingUp} color="green" />
        <KpiCard title="Expenses" value={`KES ${Number(pnl?.operating_expenses || 0).toLocaleString()}`} icon={AlertTriangle} color="orange" />
        <KpiCard title="Net Profit" value={`KES ${Number(pnl?.net_profit || 0).toLocaleString()}`} icon={TrendingUp} color="purple" />
        <KpiCard title="Total Orders" value={summary?.total_orders?.toString() || "0"} icon={Package} color="blue" />
      </div>

      <div className="charts-grid">
        {/* Chart 1: Profit by Product */}
        <div className="chart-panel">
          <h3>Top Products by Profit</h3>
          <div className="chart-container">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={topProducts} layout="vertical" margin={{ left: 20 }}>
                <CartesianGrid strokeDasharray="3 3" horizontal={false} />
                <XAxis type="number" hide />
                <YAxis type="category" dataKey="product_name" width={150} tick={{ fontSize: 12 }} />
                <Tooltip formatter={(value: any) => `KES ${Number(value).toLocaleString()}`} />
                <Bar dataKey="gross_profit" fill="#3b82f6" radius={[0, 4, 4, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </div>

        {/* Chart 2: Sales by Tier */}
        <div className="chart-panel">
          <h3>Revenue by Price Tier</h3>
          <div className="chart-container">
            <ResponsiveContainer width="100%" height="100%">
              <PieChart>
                <Pie
                  data={salesByTier}
                  dataKey="total_revenue"
                  nameKey="tier_name"
                  cx="50%" cy="50%"
                  innerRadius={60} outerRadius={80}
                  paddingAngle={5}
                >
                  {salesByTier.map((_, index) => (
                    <Cell key={`cell-${index}`} fill={COLORS[index % COLORS.length]} />
                  ))}
                </Pie>
                <Tooltip formatter={(value: any) => `KES ${Number(value).toLocaleString()}`} />
                <Legend verticalAlign="bottom" height={36} iconType="circle" />
              </PieChart>
            </ResponsiveContainer>
          </div>
        </div>
      </div>

      {/* Supplier Payables */}
      <div className="payables-panel">
        <div className="payables-header">
          <h3>Supplier Payables (Outstanding)</h3>
        </div>
        {payables.length === 0 ? (
          <div className="payables-empty">No outstanding payments. All suppliers are paid up.</div>
        ) : (
          <ul className="payables-list">
            {payables.map((p, i) => (
              <li key={i} className="payables-item">
                <span className="payables-name">{p.supplier_name}</span>
                <span className="payables-amount">KES {Number(p.balance_due).toLocaleString()}</span>
              </li>
            ))}
          </ul>
        )}
      </div>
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