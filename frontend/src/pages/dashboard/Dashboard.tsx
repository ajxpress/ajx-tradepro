import { CardSkeleton, KPICardsSkeleton, PageHeaderSkeleton } from "@/components/LoadingSkeleton";
import { useCachedFetch } from "@/lib/useCache";
import { format } from "date-fns";
import { AlertTriangle, DollarSign, ShoppingBag, TrendingUp } from "lucide-react";

// Type definitions for the data we expect back
type SalesSummary = {
  total_orders: number;
  total_sales: string;
  gross_profit: string;
  average_order_value: string;
};

type LowStockItem = {
  product_id: string;
  product_name: string;
  current_stock: string;
  reorder_level: string;
};

export default function Dashboard() {
  const today = new Date();
  const thirtyDaysAgo = new Date();
  thirtyDaysAgo.setDate(today.getDate() - 30);
  const fromDate = format(thirtyDaysAgo, "yyyy-MM-dd");
  const toDate = format(today, "yyyy-MM-dd");

  const { data: summary, isLoading: isSummaryLoading } = useCachedFetch<SalesSummary>(
    "dashboard-sales",
    `/reports/sales-summary?from_date=${fromDate}&to_date=${toDate}`
  );
  const { data: lowStockData, isLoading: isLowStockLoading } = useCachedFetch<LowStockItem[]>(
    "dashboard-low-stock",
    "/reports/low-stock"
  );
  const lowStock = lowStockData ?? [];
  const isLoading = isSummaryLoading || isLowStockLoading;

  // --- SKELETON LOADING STATE ---
  if (isLoading) {
    return (
      <div className="space-y-6">
        <PageHeaderSkeleton />
        <KPICardsSkeleton count={3} />
        <CardSkeleton height="h-64" />
      </div>
    );
  }

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-bold text-slate-900">Dashboard Overview</h1>
        <p className="text-sm text-slate-500">Here is what is happening in your business (last 30 days).</p>
      </div>

      {/* KPI Cards */}
      <div className="grid grid-cols-1 md:grid-cols-3 gap-6">
        <div className="bg-white p-6 rounded-xl border border-slate-200 shadow-sm">
          <div className="flex items-center justify-between">
            <div>
              <p className="text-sm font-medium text-slate-500">Total Sales</p>
              <p className="text-2xl font-bold text-slate-900 mt-2">
                KES {Number(summary?.total_sales || 0).toLocaleString()}
              </p>
            </div>
            <div className="h-12 w-12 rounded-full bg-blue-50 flex items-center justify-center">
              <DollarSign className="h-6 w-6 text-blue-600" />
            </div>
          </div>
        </div>

        <div className="bg-white p-6 rounded-xl border border-slate-200 shadow-sm">
          <div className="flex items-center justify-between">
            <div>
              <p className="text-sm font-medium text-slate-500">Gross Profit</p>
              <p className="text-2xl font-bold text-slate-900 mt-2">
                KES {Number(summary?.gross_profit || 0).toLocaleString()}
              </p>
            </div>
            <div className="h-12 w-12 rounded-full bg-green-50 flex items-center justify-center">
              <TrendingUp className="h-6 w-6 text-green-600" />
            </div>
          </div>
        </div>

        <div className="bg-white p-6 rounded-xl border border-slate-200 shadow-sm">
          <div className="flex items-center justify-between">
            <div>
              <p className="text-sm font-medium text-slate-500">Orders</p>
              <p className="text-2xl font-bold text-slate-900 mt-2">
                {summary?.total_orders || 0}
              </p>
            </div>
            <div className="h-12 w-12 rounded-full bg-purple-50 flex items-center justify-center">
              <ShoppingBag className="h-6 w-6 text-purple-600" />
            </div>
          </div>
        </div>
      </div>

      {/* Low Stock Alert List */}
      <div className="bg-white rounded-xl border border-slate-200 shadow-sm overflow-hidden">
        <div className="px-6 py-4 border-b border-slate-200 flex items-center">
          <AlertTriangle className="h-5 w-5 text-orange-500 mr-2" />
          <h2 className="font-semibold text-slate-900">Low Stock Alerts</h2>
        </div>

        {lowStock.length === 0 ? (
          <div className="p-6 text-center text-slate-500 text-sm">
            All products are sufficiently stocked.
          </div>
        ) : (
          <ul className="divide-y divide-slate-100">
            {lowStock.map((item) => (
              <li key={item.product_id} className="px-6 py-4 flex justify-between items-center hover:bg-slate-50">
                <div>
                  <p className="font-medium text-slate-900">{item.product_name}</p>
                  <p className="text-sm text-red-600">
                    Only {Number(item.current_stock).toFixed(2)} left (Reorder at {Number(item.reorder_level).toFixed(2)})
                  </p>
                </div>
                <a href="/products" className="text-sm text-blue-600 hover:text-blue-800 font-medium">
                  Restock
                </a>
              </li>
            ))}
          </ul>
        )}
      </div>
    </div>
  );
}