import { useEffect, useState } from "react";
import { api } from "@/lib/api";
import { format, subDays } from "date-fns";
import { 
  BarChart, Bar, XAxis, YAxis, CartesianGrid, Tooltip, ResponsiveContainer, 
  PieChart, Pie, Cell, Legend
} from "recharts";
import { TrendingUp, DollarSign, Package, AlertTriangle } from "lucide-react";

type SalesSummary = { total_sales: string; gross_profit: string; total_orders: number; gross_margin_pct: string };
type ProfitPerProduct = { product_name: string; gross_profit: string; total_revenue: string };
type SalesByTier = { tier_name: string; gross_profit: string; total_revenue: string };
type Payable = { supplier_name: string; balance_due: string };
type PnLData = { operating_expenses: string; net_profit: string }; // <-- ADDED

const COLORS = ["#3b82f6", "#10b981", "#f59e0b", "#ef4444", "#8b5cf6"];

export default function ReportsPage() {
  const [summary, setSummary] = useState<SalesSummary | null>(null);
  const [topProducts, setTopProducts] = useState<ProfitPerProduct[]>([]);
  const [salesByTier, setSalesByTier] = useState<SalesByTier[]>([]);
  const [payables, setPayables] = useState<Payable[]>([]);
  const [pnl, setPnl] = useState<PnLData | null>(null); // <-- ADDED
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
          api.get(`/reports/profit-and-loss?from_date=${fromStr}&to_date=${toStr}`), // <-- ADDED
        ]);

        setSummary(sumRes.data);
        setTopProducts(prodRes.data.slice(0, 5)); // top 5
        setSalesByTier(tierRes.data);
        setPayables(payablesRes.data.filter((p: any) => Number(p.balance_due) > 0));
        setPnl(pnlRes.data); // <-- ADDED
      } catch (err) {
        console.error("Failed to load reports", err);
      } finally {
        setIsLoading(false);
      }
    };
    loadReports();
  }, []);

  if (isLoading) return <div className="text-center py-20 text-slate-500">Crunching numbers...</div>;

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-bold text-slate-900">Reports & Analytics</h1>
        <p className="text-sm text-slate-500">Last 30 days performance overview.</p>
      </div>

      {/* KPI Row — now 5 cards */}
      <div className="grid grid-cols-1 md:grid-cols-5 gap-4">
        <KpiCard title="Total Sales" value={`KES ${Number(summary?.total_sales || 0).toLocaleString()}`} icon={DollarSign} color="blue" />
        <KpiCard title="Gross Profit" value={`KES ${Number(summary?.gross_profit || 0).toLocaleString()}`} icon={TrendingUp} color="green" />
        <KpiCard title="Expenses" value={`KES ${Number(pnl?.operating_expenses || 0).toLocaleString()}`} icon={AlertTriangle} color="orange" />
        <KpiCard title="Net Profit" value={`KES ${Number(pnl?.net_profit || 0).toLocaleString()}`} icon={TrendingUp} color="purple" />
        <KpiCard title="Total Orders" value={summary?.total_orders?.toString() || "0"} icon={Package} color="blue" />
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        {/* Chart 1: Profit by Product */}
        <div className="bg-white p-6 rounded-xl border border-slate-200 shadow-sm">
          <h3 className="font-semibold text-slate-900 mb-4">Top Products by Profit</h3>
          <div className="h-64">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={topProducts} layout="vertical" margin={{ left: 20 }}>
                <CartesianGrid strokeDasharray="3 3" horizontal={false} />
                <XAxis type="number" hide />
                {/* INCREASED WIDTH so product names fit */}
                <YAxis type="category" dataKey="product_name" width={150} tick={{fontSize: 12}} />
                <Tooltip formatter={(value: any) => `KES ${Number(value).toLocaleString()}`} />
                <Bar dataKey="gross_profit" fill="#3b82f6" radius={[0, 4, 4, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </div>

        {/* Chart 2: Sales by Tier */}
        <div className="bg-white p-6 rounded-xl border border-slate-200 shadow-sm">
          <h3 className="font-semibold text-slate-900 mb-4">Revenue by Price Tier</h3>
          <div className="h-64">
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
      <div className="bg-white rounded-xl border border-slate-200 shadow-sm overflow-hidden">
        <div className="px-6 py-4 border-b border-slate-200">
          <h3 className="font-semibold text-slate-900">Supplier Payables (Outstanding)</h3>
        </div>
        {payables.length === 0 ? (
          <div className="p-6 text-center text-slate-500 text-sm">No outstanding payments. All suppliers are paid up.</div>
        ) : (
          <ul className="divide-y divide-slate-100">
            {payables.map((p, i) => (
              <li key={i} className="px-6 py-4 flex justify-between items-center hover:bg-slate-50">
                <span className="font-medium text-slate-900">{p.supplier_name}</span>
                <span className="text-red-600 font-semibold">KES {Number(p.balance_due).toLocaleString()}</span>
              </li>
            ))}
          </ul>
        )}
      </div>
    </div>
  );
}

// Small helper component for KPI cards
function KpiCard({ title, value, icon: Icon, color }: any) {
  const colorMap: any = {
    blue: "bg-blue-50 text-blue-600",
    green: "bg-green-50 text-green-600",
    purple: "bg-purple-50 text-purple-600",
    orange: "bg-orange-50 text-orange-600",
  };
  return (
    <div className="bg-white p-6 rounded-xl border border-slate-200 shadow-sm flex items-center justify-between">
      <div>
        <p className="text-sm font-medium text-slate-500">{title}</p>
        <p className="text-2xl font-bold text-slate-900 mt-2">{value}</p>
      </div>
      <div className={`h-12 w-12 rounded-full flex items-center justify-center ${colorMap[color]}`}>
        <Icon className="h-6 w-6" />
      </div>
    </div>
  );
}