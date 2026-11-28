import {
  CardSkeleton,
  KPICardsSkeleton,
  PageHeaderSkeleton,
} from "@/components/LoadingSkeleton";

import { useAuthStore } from "@/lib/auth";
import { useCachedFetch } from "@/lib/useCache";
import { format } from "date-fns";
import { Link } from "react-router-dom"; // NEW: for client-side routing
import { api } from "../../lib/api"; // for session fetch

import {
  AlertTriangle,
  Banknote,
  Building2,
  CalendarDays,
  CheckCircle2,
  Clock3,
  CreditCard,
  DollarSign,
  Globe,
  Lock,
  Package,
  ShoppingBag,
  Sparkles,
  TrendingUp,
  Wallet,
} from "lucide-react";

import { useEffect, useState } from "react";
import "./Dashboard.css";

// ==========================================
// TYPE DEFINITIONS
// ==========================================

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

type PaymentMethodSummary = {
  method: string;
  amount: number;
  count: number;
};

type DailySummary = {
  date: string;
  total_revenue: number;
  cash_collected: number;
  mpesa_collected: number;
  card_collected: number;
  bank_collected: number;
  credit_issued: number;
  payment_methods: PaymentMethodSummary[];
};

type TopProduct = {
  product_id: string;
  product_name: string;
  units_sold: string;
  total_revenue: string;
  gross_profit: string;
};

// NEW: Types for session dashboard strip
type LiveSessionSummary = {
  session_id: string;
  session_date: string;
  status: string;
  channel_summaries: {
    method: string;
    detail: string | null;
    detail_key: string;
    opening_balance: string;
    total_received: string;
    total_refunds: string;
    total_expenses: string;
    expected_balance: string;
    actual_balance: string | null;
    variance: string | null;
  }[];
};

// ==========================================
// HELPER FUNCTIONS
// ==========================================

const getGreeting = (date: Date) => {
  const hour = date.getHours();
  const minute = date.getMinutes();

  if (hour < 12) return "Good Morning";
  if (hour < 15 || (hour === 15 && minute === 0)) return "Good Afternoon";
  if (hour < 19) return "Good Evening";
  return "Good Night";
};

const getProfileText = (...values: unknown[]): string | null => {
  for (const value of values) {
    if (typeof value === "string" && value.trim()) {
      return value.trim();
    }
  }
  return null;
};

// ==========================================
// DASHBOARD COMPONENT
// ==========================================

export default function Dashboard() {
  const { user } = useAuthStore();

  // ==========================================
  // LIVE CLOCK
  // ==========================================

  const [currentTime, setCurrentTime] = useState(() => new Date());

  useEffect(() => {
    const interval = window.setInterval(() => {
      setCurrentTime(new Date());
    }, 1000);
    return () => window.clearInterval(interval);
  }, []);

  // ==========================================
  // USER / BUSINESS / BRANCH INFORMATION
  // ==========================================

  const profile = (user ?? {}) as Record<string, any>;

  const fullName = getProfileText(
    profile.first_name,
    profile.full_name,
    profile.name,
    profile.username
  );

  const displayName = fullName ? fullName.split(/\s+/)[0] : "there";

  const businessName =
    getProfileText(
      profile.business?.name,
      profile.organization?.name,
      profile.company?.name,
      profile.tenant?.name,
      profile.business_name,
      profile.organization_name,
      profile.company_name
    ) ?? "your business";

  const branchName =
    getProfileText(
      profile.branch?.name,
      profile.current_branch?.name,
      profile.active_branch?.name,
      profile.branch_name,
      profile.current_branch_name
    ) ?? "Current Branch";

  const greeting = getGreeting(currentTime);
  const formattedTime = format(currentTime, "hh:mm:ss a");
  const formattedDate = format(currentTime, "EEEE, d MMMM yyyy");

  // ==========================================
  // BRANCH FILTER
  // ==========================================

  const [viewCurrentBranchOnly, setViewCurrentBranchOnly] = useState(
    user?.role !== "OWNER"
  );

  const today = new Date();
  const thirtyDaysAgo = new Date();
  thirtyDaysAgo.setDate(today.getDate() - 30);

  const fromDate = format(thirtyDaysAgo, "yyyy-MM-dd");
  const toDate = format(today, "yyyy-MM-dd");

  const activeBranchId = viewCurrentBranchOnly ? user?.branch_id : null;
  const branchQuery = activeBranchId ? `&branch_id=${activeBranchId}` : "";
  const cacheSuffix = activeBranchId || "all";

  // ==========================================
  // NEW: TODAY'S SESSION STATE
  // ==========================================

  const [todaySession, setTodaySession] = useState<{
    id: string;
    status: string;
    opening_cash: string;
  } | null>(null);
  const [liveSummary, setLiveSummary] = useState<LiveSessionSummary | null>(null);
  const [sessionLoading, setSessionLoading] = useState(true);

  useEffect(() => {
    if (!user?.branch_id) {
      setSessionLoading(false);
      return;
    }
    setSessionLoading(true);
    (async () => {
      try {
        const res = await api.get(`/daily-sessions/current?branch_id=${user.branch_id}`);
        setTodaySession(res.data);
        if (res.data?.id) {
          const live = await api.get(`/daily-sessions/${res.data.id}/live-summary`);
          setLiveSummary(live.data);
        } else {
          setLiveSummary(null);
        }
      } catch {
        setTodaySession(null);
        setLiveSummary(null);
      } finally {
        setSessionLoading(false);
      }
    })();
  }, [user?.branch_id]);

  // ==========================================
  // DATA FETCHING
  // ==========================================

  const {
    data: summary,
    isLoading: isSummaryLoading,
  } = useCachedFetch<SalesSummary>(
    `dashboard-sales-${cacheSuffix}`,
    `/reports/sales-summary?from_date=${fromDate}&to_date=${toDate}${branchQuery}`
  );

  const {
    data: lowStockData,
    isLoading: isLowStockLoading,
  } = useCachedFetch<LowStockItem[]>(
    `dashboard-low-stock-${cacheSuffix}`,
    `/reports/low-stock${activeBranchId ? `?branch_id=${activeBranchId}` : ""}`
  );

  const {
    data: summaryData,
    isLoading: isPaymentLoading,
  } = useCachedFetch<any>(
    `dashboard-payments-${cacheSuffix}`,
    `/reports/profit-and-loss?from_date=${fromDate}&to_date=${toDate}${branchQuery}`
  );

  const {
    data: topProductsData,
    isLoading: isTopProductsLoading,
  } = useCachedFetch<TopProduct[]>(
    `dashboard-top-products-${cacheSuffix}`,
    `/reports/profit-per-product?from_date=${fromDate}&to_date=${toDate}${branchQuery}`
  );

  // ==========================================
  // PREPARE DATA
  // ==========================================

  const lowStock = lowStockData ?? [];
  const topProducts = (topProductsData ?? []).slice(0, 5);

  const isLoading =
    isSummaryLoading ||
    isLowStockLoading ||
    isPaymentLoading ||
    isTopProductsLoading;

  // ==========================================
  // LOADING STATE
  // ==========================================

  if (isLoading) {
    return (
      <div className="space-y-6">
        <PageHeaderSkeleton />
        <KPICardsSkeleton count={3} />
        <div className="grid grid-cols-1 md:grid-cols-3 gap-6">
          <CardSkeleton height="h-64" />
          <CardSkeleton height="h-64" />
          <CardSkeleton height="h-64" />
        </div>
      </div>
    );
  }

  // ==========================================
  // DASHBOARD UI
  // ==========================================

  return (
    <div className="space-y-6 pb-10">

      {/* WELCOME SECTION */}
      <section className="dashboard-welcome">
        <div className="dashboard-welcome-content">
          <div className="dashboard-welcome-message">
            <div className="dashboard-welcome-label">
              <Sparkles size={15} />
              <span>YOUR BUSINESS AT A GLANCE</span>
            </div>
            <h1>
              {greeting}, <span className="dashboard-welcome-name">{displayName}</span>
            </h1>
            <p className="dashboard-welcome-description">
              Here's what's happening today in <strong>{businessName}</strong>
              {" — "}
              <strong>
                {viewCurrentBranchOnly ? `${branchName} Branch` : "All Branches"}
              </strong>.
            </p>
          </div>
          <div className="dashboard-welcome-clock">
            <div className="dashboard-clock-time">
              <Clock3 size={19} />
              <span>{formattedTime}</span>
            </div>
            <div className="dashboard-clock-date">
              <CalendarDays size={17} />
              <span>{formattedDate}</span>
            </div>
          </div>
        </div>
        <div className="dashboard-welcome-bottom">
          <span>AJX TRADEPRO</span>
          <span>SMARTER BUSINESS MANAGEMENT. BETTER BUSINESS DECISIONS.</span>
        </div>
      </section>

      {/* =====================================
          TODAY'S SESSION STRIP
      ===================================== */}
      {!sessionLoading && (
        <>
          {!todaySession ? (
            // Session NOT open
            <div className="bg-amber-50 border border-amber-200 rounded-xl p-5 flex items-center justify-between flex-wrap gap-3">
              <div className="flex items-center gap-3">
                <div className="p-2 bg-amber-100 rounded-lg">
                  <Lock size={20} className="text-amber-700" />
                </div>
                <div>
                  <p className="font-bold text-amber-900">
                    Daily Session Not Open
                  </p>
                  <p className="text-sm text-amber-800">
                    Open a session before accepting sales today.
                  </p>
                </div>
              </div>
              <Link
                to="/daily-sessions"
                className="px-4 py-2 bg-amber-600 hover:bg-amber-700 text-white font-semibold text-sm rounded-lg transition-colors"
              >
                Open Session
              </Link>
            </div>
          ) : liveSummary ? (
            // Session open — show per-channel summary
            <div className="bg-white border border-slate-200 rounded-xl overflow-hidden shadow-sm">
              <div className="px-5 py-3 bg-gradient-to-r from-blue-600 to-blue-500 flex items-center justify-between">
                <div className="flex items-center gap-2 text-white">
                  <CheckCircle2 size={18} />
                  <span className="font-bold text-sm">
                    Today's Session — Active
                  </span>
                  <span className="text-xs text-blue-100 font-medium">
                    Opened at {format(new Date(), "hh:mm a")}
                  </span>
                </div>
                <Link
                  to="/daily-sessions"
                  className="text-xs font-bold text-white bg-white/20 hover:bg-white/30 px-3 py-1.5 rounded-md transition-colors"
                >
                  Manage →
                </Link>
              </div>
              <div className="grid grid-cols-1 sm:grid-cols-2 md:grid-cols-3 lg:grid-cols-4 gap-3 p-4">
                {liveSummary.channel_summaries.map((ch) => (
                  <div
                    key={`${ch.method}-${ch.detail_key}`}
                    className="p-3 border border-slate-200 rounded-lg bg-slate-50"
                  >
                    <div className="flex items-center justify-between mb-2">
                      <span className="text-xs font-bold text-slate-700 uppercase tracking-wider">
                        {ch.method} {ch.detail && `· ${ch.detail}`}
                      </span>
                      <Wallet size={14} className="text-slate-400" />
                    </div>
                    <div className="flex justify-between text-xs text-slate-500 mb-1">
                      <span>Opening</span>
                      <span>KES {Number(ch.opening_balance).toLocaleString()}</span>
                    </div>
                    <div className="flex justify-between text-xs text-green-700 mb-1">
                      <span>Received</span>
                      <span>+ KES {Number(ch.total_received).toLocaleString()}</span>
                    </div>
                    {Number(ch.total_refunds) > 0 && (
                      <div className="flex justify-between text-xs text-red-700 mb-1">
                        <span>Refunds</span>
                        <span>- KES {Number(ch.total_refunds).toLocaleString()}</span>
                      </div>
                    )}
                    <div className="flex justify-between items-baseline pt-2 border-t border-slate-200 mt-2">
                      <span className="text-xs font-semibold text-slate-600">Expected</span>
                      <span className="font-bold text-blue-700 text-base">
                        KES {Number(ch.expected_balance).toLocaleString()}
                      </span>
                    </div>
                  </div>
                ))}
              </div>
            </div>
          ) : null}
        </>
      )}

      {/* =====================================
          HEADER WITH BRANCH SCOPE TOGGLE
      ===================================== */}
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold text-slate-900">
            Dashboard Overview
          </h1>
          <p className="text-sm text-slate-500">
            Performance metrics for the last 30 days.
          </p>
        </div>

        {user?.role === "OWNER" && (
          <div className="flex bg-slate-200/50 p-1 rounded-xl">
            <button
              onClick={() => setViewCurrentBranchOnly(false)}
              className={`flex items-center gap-2 px-4 py-2 text-sm font-bold rounded-lg transition-all ${!viewCurrentBranchOnly
                ? "bg-white text-slate-900 shadow-sm"
                : "text-slate-500 hover:text-slate-700"
                }`}
            >
              <Globe size={16} />
              All Branches
            </button>
            <button
              onClick={() => setViewCurrentBranchOnly(true)}
              className={`flex items-center gap-2 px-4 py-2 text-sm font-bold rounded-lg transition-all ${viewCurrentBranchOnly
                ? "bg-white text-slate-900 shadow-sm"
                : "text-slate-500 hover:text-slate-700"
                }`}
            >
              <Building2 size={16} />
              Current Branch
            </button>
          </div>
        )}
      </div>

      {/* KPI CARDS */}
      <div className="grid grid-cols-1 md:grid-cols-3 gap-6">
        <div className="bg-gradient-to-br from-slate-900 to-slate-800 p-6 rounded-2xl shadow-lg border border-slate-700 relative overflow-hidden group">
          <div className="absolute top-0 right-0 -mt-4 -mr-4 w-24 h-24 bg-white/5 rounded-full blur-2xl group-hover:bg-white/10 transition-all"></div>
          <div className="flex items-center justify-between relative z-10">
            <div>
              <p className="text-sm font-medium text-slate-400">
                Total Sales {viewCurrentBranchOnly ? "(Branch)" : "(All)"}
              </p>
              <p className="text-3xl font-bold text-white mt-2">
                KES {Number(summary?.total_sales || 0).toLocaleString()}
              </p>
            </div>
            <div className="h-12 w-12 rounded-xl bg-white/10 flex items-center justify-center backdrop-blur-sm">
              <DollarSign className="h-6 w-6 text-emerald-400" />
            </div>
          </div>
        </div>

        <div className="bg-white p-6 rounded-2xl border border-slate-200 shadow-sm hover:shadow-md transition-shadow">
          <div className="flex items-center justify-between">
            <div>
              <p className="text-sm font-medium text-slate-500">Gross Profit</p>
              <p className="text-3xl font-bold text-slate-900 mt-2">
                KES {Number(summary?.gross_profit || 0).toLocaleString()}
              </p>
              <p className="text-xs text-green-600 font-medium mt-1">
                Margin:{" "}
                {Number(summary?.total_sales || 0) > 0
                  ? (
                    (Number(summary?.gross_profit) /
                      Number(summary?.total_sales)) *
                    100
                  ).toFixed(1)
                  : 0}
                %
              </p>
            </div>
            <div className="h-12 w-12 rounded-xl bg-green-50 flex items-center justify-center">
              <TrendingUp className="h-6 w-6 text-green-600" />
            </div>
          </div>
        </div>

        <div className="bg-white p-6 rounded-2xl border border-slate-200 shadow-sm hover:shadow-md transition-shadow">
          <div className="flex items-center justify-between">
            <div>
              <p className="text-sm font-medium text-slate-500">Total Orders</p>
              <p className="text-3xl font-bold text-slate-900 mt-2">
                {summary?.total_orders || 0}
              </p>
              <p className="text-xs text-slate-500 font-medium mt-1">
                Avg: KES{" "}
                {Number(summary?.average_order_value || 0).toLocaleString()}
              </p>
            </div>
            <div className="h-12 w-12 rounded-xl bg-purple-50 flex items-center justify-center">
              <ShoppingBag className="h-6 w-6 text-purple-600" />
            </div>
          </div>
        </div>
      </div>

      {/* MIDDLE ROW */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        <div className="bg-white rounded-2xl border border-slate-200 shadow-sm overflow-hidden flex flex-col">
          <div className="px-6 py-5 border-b border-slate-100 flex items-center justify-between">
            <div className="flex items-center">
              <div className="p-2 bg-blue-50 rounded-lg mr-3">
                <Package className="h-5 w-5 text-blue-600" />
              </div>
              <h2 className="font-bold text-slate-900 text-lg">Top Selling Products</h2>
            </div>
            <span className="text-xs font-bold text-slate-400 uppercase tracking-wider">
              Last 30 Days
            </span>
          </div>

          {topProducts.length === 0 ? (
            <div className="p-8 text-center text-slate-500 text-sm flex-1 flex flex-col items-center justify-center">
              <Package className="h-10 w-10 text-slate-300 mb-3" />
              No sales data yet.
            </div>
          ) : (
            <ul className="divide-y divide-slate-100 flex-1">
              {topProducts.map((item, index) => (
                <li
                  key={item.product_id}
                  className="px-6 py-4 flex items-center hover:bg-slate-50 transition-colors"
                >
                  <span
                    className={`w-8 h-8 rounded-full flex items-center justify-center text-sm font-bold mr-4 ${index === 0
                      ? "bg-amber-100 text-amber-700"
                      : index === 1
                        ? "bg-slate-200 text-slate-700"
                        : index === 2
                          ? "bg-orange-100 text-orange-700"
                          : "bg-slate-50 text-slate-500"
                      }`}
                  >
                    {index + 1}
                  </span>
                  <div className="flex-1 min-w-0">
                    <p className="font-bold text-slate-900 truncate">
                      {item.product_name}
                    </p>
                    <p className="text-xs text-slate-500 font-medium">
                      {Number(item.units_sold).toFixed(0)} units sold
                    </p>
                  </div>
                  <div className="text-right">
                    <p className="text-sm font-bold text-slate-900">
                      KES {Number(item.total_revenue).toLocaleString()}
                    </p>
                    <p className="text-xs text-emerald-600 font-medium">
                      Profit: KES {Number(item.gross_profit).toLocaleString()}
                    </p>
                  </div>
                </li>
              ))}
            </ul>
          )}
        </div>

        <div className="bg-white rounded-2xl border border-slate-200 shadow-sm overflow-hidden flex flex-col">
          <div className="px-6 py-5 border-b border-slate-100 flex items-center justify-between">
            <div className="flex items-center">
              <div className="p-2 bg-indigo-50 rounded-lg mr-3">
                <CreditCard className="h-5 w-5 text-indigo-600" />
              </div>
              <h2 className="font-bold text-slate-900 text-lg">Financial Breakdown</h2>
            </div>
            <span className="text-xs font-bold text-slate-400 uppercase tracking-wider">
              Last 30 Days
            </span>
          </div>

          <div className="p-6 flex-1 flex flex-col justify-center">
            <div className="space-y-4">
              <div className="flex justify-between items-center pb-3 border-b border-slate-100">
                <div className="flex items-center gap-2 text-slate-600">
                  <DollarSign size={16} className="text-slate-400" />
                  <span className="font-medium">Gross Revenue</span>
                </div>
                <span className="font-bold text-slate-900">
                  KES {Number(summaryData?.revenue || 0).toLocaleString()}
                </span>
              </div>

              <div className="flex justify-between items-center pb-3 border-b border-slate-100">
                <div className="flex items-center gap-2 text-slate-600">
                  <Package size={16} className="text-slate-400" />
                  <span className="font-medium">Cost of Goods Sold</span>
                </div>
                <span className="font-bold text-red-600">
                  - KES {Number(summaryData?.cogs || 0).toLocaleString()}
                </span>
              </div>

              <div className="flex justify-between items-center pb-3 border-b border-slate-100">
                <div className="flex items-center gap-2 text-slate-600">
                  <Banknote size={16} className="text-slate-400" />
                  <span className="font-medium">Operating Expenses</span>
                </div>
                <span className="font-bold text-red-600">
                  - KES{" "}
                  {Number(summaryData?.operating_expenses || 0).toLocaleString()}
                </span>
              </div>

              <div className="flex justify-between items-center pt-2">
                <div className="flex items-center gap-2 text-slate-900">
                  <TrendingUp size={18} className="text-emerald-500" />
                  <span className="font-bold text-lg">Net Profit</span>
                </div>
                <span className="font-bold text-xl text-emerald-600">
                  KES {Number(summaryData?.net_profit || 0).toLocaleString()}
                </span>
              </div>
            </div>
          </div>
        </div>
      </div>

      {/* LOW STOCK ALERTS */}
      <div className="bg-white rounded-2xl border border-slate-200 shadow-sm overflow-hidden">
        <div className="px-6 py-5 border-b border-slate-100 flex items-center justify-between">
          <div className="flex items-center">
            <div className="p-2 bg-orange-50 rounded-lg mr-3">
              <AlertTriangle className="h-5 w-5 text-orange-600" />
            </div>
            <h2 className="font-bold text-slate-900 text-lg">
              Low Stock Alerts{" "}
              {viewCurrentBranchOnly ? "(Branch)" : "(All Branches)"}
            </h2>
          </div>
        </div>

        {lowStock.length === 0 ? (
          <div className="p-8 text-center text-slate-500 text-sm flex flex-col items-center">
            <Package className="h-10 w-10 text-slate-300 mb-3" />
            All products are sufficiently stocked.
          </div>
        ) : (
          <ul className="divide-y divide-slate-100">
            {lowStock.map((item) => (
              <li
                key={item.product_id}
                className="px-6 py-4 flex justify-between items-center hover:bg-slate-50 transition-colors"
              >
                <div>
                  <p className="font-bold text-slate-900">{item.product_name}</p>
                  <p className="text-sm text-red-600 font-medium">
                    Only {Number(item.current_stock).toFixed(2)} left (Reorder at{" "}
                    {Number(item.reorder_level).toFixed(2)})
                  </p>
                </div>
                <Link
                  to="/products"
                  className="px-4 py-2 text-xs font-bold uppercase tracking-wider text-blue-600 bg-blue-50 rounded-lg hover:bg-blue-100 transition-colors"
                >
                  Restock
                </Link>
              </li>
            ))}
          </ul>
        )}
      </div>
    </div>
  );
}