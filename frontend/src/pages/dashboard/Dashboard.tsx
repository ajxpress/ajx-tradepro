import {
  CardSkeleton,
  KPICardsSkeleton,
  PageHeaderSkeleton,
} from "@/components/LoadingSkeleton";

import { useAuthStore } from "@/lib/auth";
import { useCachedFetch } from "@/lib/useCache";
import { format } from "date-fns";
import { Link } from "react-router-dom";
import { api } from "../../lib/api";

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
  PieChart,
  ShieldCheck,
  ShoppingBag,
  Smartphone,
  Sparkles,
  TrendingUp,
  UserCheck,
  Users,
  Wallet,
} from "lucide-react";

import { useCallback, useEffect, useState } from "react";
import type { CashierShift } from "../../lib/cashierShifts";
import "./Dashboard.css";

// ==========================================
// TYPES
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

// Reserved for the Phase 4C-2 endpoints. If they 404 (not yet shipped),
// the cards fall back to empty state and log to console.debug (not visible
// to end users). When backend ships, remove the catch swallow and the
// cards light up automatically.
type CashierPerf = {
  user_id: string;
  full_name: string;
  orders_count: number;
  revenue: number;
};

type MpesaHealth = {
  total: number;
  success: number;
  failed: number;
  pending: number;
  reconciliation_required: number;
};

// ==========================================
// HELPERS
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
    if (typeof value === "string" && value.trim()) return value.trim();
  }
  return null;
};

const getShiftCashierName = (shift: CashierShift): string => {
  const data = shift as any;
  const candidates = [
    data.cashier_name,
    data.staff_name,
    data.full_name,
    data.user_name,
    data.cashier?.full_name,
    data.cashier?.name,
    data.staff?.full_name,
    data.staff?.name,
    data.user?.full_name,
    data.user?.name,
  ];
  const name = candidates.find((value) => typeof value === "string" && value.trim());
  return name ? String(name).trim() : "Cashier";
};

// ==========================================
// DASHBOARD COMPONENT
// ==========================================

export default function Dashboard() {
  const { user } = useAuthStore();

  // Live clock
  const [currentTime, setCurrentTime] = useState(() => new Date());
  useEffect(() => {
    const interval = window.setInterval(() => setCurrentTime(new Date()), 1000);
    return () => window.clearInterval(interval);
  }, []);

  // User profile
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

  // Branch scope toggle
  const [viewCurrentBranchOnly, setViewCurrentBranchOnly] = useState(
    user?.role !== "OWNER"
  );
  const [dateRange, setDateRange] = useState<"today" | "7days" | "30days" | "year">("30days");
  const today = new Date();
  const rangeStart = new Date(today);
  if (dateRange === "today") {
    // Keep today's date as the start of the selected range.
  } else if (dateRange === "7days") {
    rangeStart.setDate(today.getDate() - 6);
  } else if (dateRange === "30days") {
    rangeStart.setDate(today.getDate() - 29);
  } else {
    rangeStart.setMonth(0, 1);
  }
  const fromDate = format(rangeStart, "yyyy-MM-dd");
  const toDate = format(today, "yyyy-MM-dd");
  const dateRangeLabel =
    dateRange === "today" ? "Today" :
      dateRange === "7days" ? "Last 7 Days" :
        dateRange === "year" ? "This Year" : "Last 30 Days";
  const activeBranchId = viewCurrentBranchOnly ? user?.branch_id : null;
  const branchQuery = activeBranchId ? `&branch_id=${activeBranchId}` : "";
  const cacheSuffix = activeBranchId || "all";

  // ==========================================
  // SESSION + SHIFTS STATE
  // ==========================================
  const [todaySession, setTodaySession] = useState<{
    id: string;
    status: string;
    opening_cash: string;
  } | null>(null);
  const [liveSummary, setLiveSummary] = useState<LiveSessionSummary | null>(null);
  const [sessionLoading, setSessionLoading] = useState(true);

  const [activeShifts, setActiveShifts] = useState<CashierShift[]>([]);
  const [pendingApprovals, setPendingApprovals] = useState<CashierShift[]>([]);
  const [mpesaHealth, setMpesaHealth] = useState<MpesaHealth | null>(null);
  const [topCashier, setTopCashier] = useState<CashierPerf | null>(null);

  const fetchSessionData = useCallback(async () => {
    if (!user?.branch_id) {
      setSessionLoading(false);
      return;
    }
    setSessionLoading(true);
    try {
      // Session + live summary
      const res = await api.get(
        `/daily-sessions/current?branch_id=${user.branch_id}`
      );
      setTodaySession(res.data);

      if (res.data?.id) {
        const live = await api.get(
          `/daily-sessions/${res.data.id}/live-summary`
        );
        setLiveSummary(live.data);

        // Active shifts (only meaningful when session is open)
        try {
          const shiftsRes = await api.get(
            `/cashier-shifts/active?branch_id=${user.branch_id}`
          );
          setActiveShifts(shiftsRes.data);
        } catch {
          setActiveShifts([]);
        }

        // Top cashier today — Phase 4C-2 endpoint, may 404. Silent fallback.
        try {
          const perfRes = await api.get(
            `/reports/cashier-performance?session_id=${res.data.id}`
          );
          if (Array.isArray(perfRes.data) && perfRes.data.length > 0) {
            setTopCashier(perfRes.data[0]);
          } else {
            setTopCashier(null);
          }
        } catch (err) {
          // eslint-disable-next-line no-console
          console.debug("cashier-performance endpoint not available:", err);
          setTopCashier(null);
        }

        // M-Pesa health today — Phase 4C-2 endpoint, may 404. Silent fallback.
        try {
          const mpRes = await api.get(
            `/reports/mpesa-attempts-summary?branch_id=${user.branch_id}&from_date=${format(
              new Date(),
              "yyyy-MM-dd"
            )}&to_date=${format(new Date(), "yyyy-MM-dd")}`
          );
          setMpesaHealth(mpRes.data);
        } catch (err) {
          // eslint-disable-next-line no-console
          console.debug("mpesa-attempts-summary endpoint not available:", err);
          setMpesaHealth(null);
        }
      } else {
        setLiveSummary(null);
        setActiveShifts([]);
        setTopCashier(null);
        setMpesaHealth(null);
      }

      // Pending approvals — depends on /cashier-shifts/list (shipped in Batch 3B)
      try {
        const paRes = await api.get(
          `/cashier-shifts/list?branch_id=${user.branch_id}&status=PENDING_APPROVAL`
        );
        setPendingApprovals(paRes.data);
      } catch {
        setPendingApprovals([]);
      }
    } catch {
      setTodaySession(null);
      setLiveSummary(null);
      setActiveShifts([]);
      setTopCashier(null);
      setMpesaHealth(null);
      setPendingApprovals([]);
    } finally {
      setSessionLoading(false);
    }
  }, [user?.branch_id]);

  useEffect(() => {
    fetchSessionData();
  }, [fetchSessionData]);

  // ==========================================
  // DATA FETCHING (unchanged from before)
  // ==========================================
  const { data: summary, isLoading: isSummaryLoading } =
    useCachedFetch<SalesSummary>(
      `dashboard-sales-${cacheSuffix}-${fromDate}-${toDate}`,
      `/reports/sales-summary?from_date=${fromDate}&to_date=${toDate}${branchQuery}`
    );

  const { data: lowStockData, isLoading: isLowStockLoading } = useCachedFetch<
    LowStockItem[]
  >(
    `dashboard-low-stock-${cacheSuffix}`,
    `/reports/low-stock${activeBranchId ? `?branch_id=${activeBranchId}` : ""}`
  );

  const { data: summaryData, isLoading: isPaymentLoading } = useCachedFetch<any>(
    `dashboard-payments-${cacheSuffix}-${fromDate}-${toDate}`,
    `/reports/profit-and-loss?from_date=${fromDate}&to_date=${toDate}${branchQuery}`
  );

  const { data: topProductsData, isLoading: isTopProductsLoading } =
    useCachedFetch<TopProduct[]>(
      `dashboard-top-products-${cacheSuffix}-${fromDate}-${toDate}`,
      `/reports/profit-per-product?from_date=${fromDate}&to_date=${toDate}${branchQuery}`
    );

  const lowStock = lowStockData ?? [];
  const topProducts = (topProductsData ?? []).slice(0, 5);

  const isLoading =
    isSummaryLoading ||
    isLowStockLoading ||
    isPaymentLoading ||
    isTopProductsLoading;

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

  // Channel breakdown donut data — from liveSummary channel expected balances
  const channelData = liveSummary
    ? liveSummary.channel_summaries
      .map((ch) => ({
        label: `${ch.method}${ch.detail ? ` · ${ch.detail}` : ""}`,
        value: Number(ch.expected_balance) || 0,
      }))
      .filter((c) => c.value > 0)
    : [];
  const channelTotal = channelData.reduce((s, c) => s + c.value, 0);

  // Alerts strip visibility
  const hasAlerts =
    !todaySession ||
    pendingApprovals.length > 0 ||
    (mpesaHealth !== null && mpesaHealth.reconciliation_required > 0);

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

      {/* QUICK ACTIONS BAR */}
      <div className="flex flex-wrap gap-2">
        <Link
          to="/pos"
          className="flex items-center gap-1.5 px-3 py-1.5 bg-blue-600 hover:bg-blue-700 text-white text-xs font-bold rounded-lg transition-colors"
        >
          <ShoppingBag size={14} />
          New Sale
        </Link>
        <Link
          to="/daily-sessions"
          className="flex items-center gap-1.5 px-3 py-1.5 bg-white border border-slate-300 hover:bg-slate-50 text-slate-700 text-xs font-bold rounded-lg transition-colors"
        >
          <Wallet size={14} />
          {todaySession ? "Manage Session" : "Open Session"}
        </Link>
        <Link
          to="/daily-sessions"
          className="flex items-center gap-1.5 px-3 py-1.5 bg-white border border-slate-300 hover:bg-slate-50 text-slate-700 text-xs font-bold rounded-lg transition-colors"
        >
          <CalendarDays size={14} />
          Daily Report
        </Link>
      </div>

      {/* ALERTS STRIP */}
      {hasAlerts && (
        <div className="space-y-2">
          {!todaySession && (
            <div className="bg-amber-50 border border-amber-200 rounded-xl p-3 flex items-center justify-between flex-wrap gap-2">
              <div className="flex items-center gap-2 text-sm">
                <Lock size={16} className="text-amber-700" />
                <span className="font-semibold text-amber-900">
                  No session open today
                </span>
                <span className="text-amber-700 text-xs">— sales are blocked</span>
              </div>
              <Link
                to="/daily-sessions"
                className="px-3 py-1 bg-amber-600 hover:bg-amber-700 text-white font-semibold text-xs rounded-md"
              >
                Open Session
              </Link>
            </div>
          )}
          {pendingApprovals.length > 0 && (
            <div className="bg-blue-50 border border-blue-200 rounded-xl p-3 flex items-center justify-between flex-wrap gap-2">
              <div className="flex items-center gap-2 text-sm">
                <ShieldCheck size={16} className="text-blue-700" />
                <span className="font-semibold text-blue-900">
                  {pendingApprovals.length} shift
                  {pendingApprovals.length !== 1 ? "s" : ""} awaiting approval
                </span>
              </div>
              <Link
                to="/daily-sessions"
                className="px-3 py-1 bg-blue-600 hover:bg-blue-700 text-white font-semibold text-xs rounded-md"
              >
                Review
              </Link>
            </div>
          )}
          {mpesaHealth && mpesaHealth.reconciliation_required > 0 && (
            <div className="bg-red-50 border border-red-200 rounded-xl p-3 flex items-center justify-between flex-wrap gap-2">
              <div className="flex items-center gap-2 text-sm">
                <AlertTriangle size={16} className="text-red-700" />
                <span className="font-semibold text-red-900">
                  {mpesaHealth.reconciliation_required} M-Pesa attempt
                  {mpesaHealth.reconciliation_required !== 1 ? "s" : ""} need
                  reconciliation
                </span>
              </div>
            </div>
          )}
        </div>
      )}

      {/* SESSION STRIP */}
      {!sessionLoading && todaySession && liveSummary && (
        <div className="bg-white border border-slate-200 rounded-xl overflow-hidden shadow-sm">
          <div className="px-5 py-3 bg-gradient-to-r from-blue-600 to-blue-500 flex items-center justify-between">
            <div className="flex items-center gap-2 text-white">
              <CheckCircle2 size={18} />
              <span className="font-bold text-sm">Today's Session — Active</span>
              <span className="text-xs text-blue-100 font-medium">
                Opened at {format(new Date(todaySession.id ? Date.now() : Date.now()), "hh:mm a")}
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
                  <span className="text-xs font-semibold text-slate-600">
                    Expected
                  </span>
                  <span className="font-bold text-blue-700 text-base">
                    KES {Number(ch.expected_balance).toLocaleString()}
                  </span>
                </div>
              </div>
            ))}
          </div>
        </div>
      )}

      {/* ACTIVE SHIFTS LIVE STRIP */}
      {activeShifts.length > 0 && (
        <div className="bg-white border border-slate-200 rounded-xl p-4 shadow-sm">
          <div className="flex items-center justify-between mb-3">
            <div className="flex items-center gap-2">
              <Users size={18} className="text-green-600" />
              <h3 className="font-bold text-slate-900">
                Cashiers On Shift ({activeShifts.length})
              </h3>
            </div>
            <Link
              to="/daily-sessions"
              className="text-xs font-bold text-blue-600 hover:underline"
            >
              Manage →
            </Link>
          </div>
          <div className="flex flex-wrap gap-2">
            {activeShifts.map((s) => (
              <div
                key={s.id}
                className="flex items-center gap-2 bg-green-50 border border-green-200 rounded-lg px-3 py-2"
              >
                <span className="w-2 h-2 rounded-full bg-green-500 animate-pulse" />
                <div className="text-xs">
                  <div className="font-bold text-green-900">
                    {getShiftCashierName(s)}
                  </div>
                  <div className="text-green-700">
                    Expected: KES {Number(s.expected_cash || 0).toLocaleString()}
                  </div>
                </div>
              </div>
            ))}
          </div>
        </div>
      )}

      {/* NEW CARDS: TOP CASHIER + MPESA HEALTH + CHANNEL SPLIT */}
      <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
        {/* Top cashier */}
        <div className="bg-white rounded-2xl border border-slate-200 shadow-sm p-5">
          <div className="flex items-center gap-2 mb-3">
            <div className="p-2 bg-emerald-50 rounded-lg">
              <UserCheck size={18} className="text-emerald-600" />
            </div>
            <h3 className="font-bold text-slate-900 text-sm">Top Cashier Today</h3>
          </div>
          {topCashier ? (
            <>
              <div className="text-2xl font-bold text-slate-900 mb-1">
                {topCashier.full_name}
              </div>
              <div className="flex items-center justify-between text-sm">
                <span className="text-slate-500">
                  {topCashier.orders_count} sales
                </span>
                <span className="font-bold text-emerald-600">
                  KES {Number(topCashier.revenue).toLocaleString()}
                </span>
              </div>
            </>
          ) : (
            <p className="text-sm text-slate-500">No cashier activity today.</p>
          )}
        </div>

        {/* M-Pesa health */}
        <div className="bg-white rounded-2xl border border-slate-200 shadow-sm p-5">
          <div className="flex items-center gap-2 mb-3">
            <div className="p-2 bg-green-50 rounded-lg">
              <Smartphone size={18} className="text-green-600" />
            </div>
            <h3 className="font-bold text-slate-900 text-sm">
              M-Pesa Health (Today)
            </h3>
          </div>
          {mpesaHealth ? (
            <div className="grid grid-cols-2 gap-2 text-sm">
              <div>
                <div className="text-xs text-slate-500">Success</div>
                <div className="font-bold text-green-700">
                  {mpesaHealth.success}
                </div>
              </div>
              <div>
                <div className="text-xs text-slate-500">Failed</div>
                <div className="font-bold text-red-700">
                  {mpesaHealth.failed}
                </div>
              </div>
              <div>
                <div className="text-xs text-slate-500">Pending</div>
                <div className="font-bold text-amber-700">
                  {mpesaHealth.pending}
                </div>
              </div>
              <div>
                <div className="text-xs text-slate-500">Reconcile</div>
                <div className="font-bold text-red-800">
                  {mpesaHealth.reconciliation_required}
                </div>
              </div>
            </div>
          ) : (
            <p className="text-sm text-slate-500">No M-Pesa activity today.</p>
          )}
        </div>

        {/* Channel split bars */}
        <div className="bg-white rounded-2xl border border-slate-200 shadow-sm p-5">
          <div className="flex items-center gap-2 mb-3">
            <div className="p-2 bg-purple-50 rounded-lg">
              <PieChart size={18} className="text-purple-600" />
            </div>
            <h3 className="font-bold text-slate-900 text-sm">Channel Split</h3>
          </div>
          {channelData.length === 0 ? (
            <p className="text-sm text-slate-500">No session open.</p>
          ) : (
            <div className="space-y-2">
              {channelData.map((ch, i) => {
                const pct = channelTotal > 0 ? (ch.value / channelTotal) * 100 : 0;
                const colors = [
                  "bg-emerald-500",
                  "bg-blue-500",
                  "bg-purple-500",
                  "bg-amber-500",
                  "bg-pink-500",
                ];
                return (
                  <div key={i}>
                    <div className="flex justify-between text-xs mb-1">
                      <span className="text-slate-600 truncate">{ch.label}</span>
                      <span className="font-bold text-slate-900">
                        {pct.toFixed(0)}%
                      </span>
                    </div>
                    <div className="h-2 bg-slate-100 rounded-full overflow-hidden">
                      <div
                        className={`h-full ${colors[i % colors.length]}`}
                        style={{ width: `${pct}%` }}
                      />
                    </div>
                  </div>
                );
              })}
            </div>
          )}
        </div>
      </div>

      {/* BRANCH SCOPE TOGGLE + KPIs */}
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold text-slate-900">
            Dashboard Overview
          </h1>
          <p className="text-sm text-slate-500">
            Performance metrics for {dateRangeLabel.toLowerCase()}.
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-3">
          <label className="flex items-center gap-2 text-xs font-semibold text-slate-600">
            <CalendarDays size={15} />
            <span className="sr-only">Dashboard date range</span>
            <select
              value={dateRange}
              onChange={(event) => setDateRange(event.target.value as typeof dateRange)}
              className="rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm font-semibold text-slate-700 outline-none focus:border-blue-500 focus:ring-2 focus:ring-blue-100"
            >
              <option value="today">Today</option>
              <option value="7days">Last 7 Days</option>
              <option value="30days">Last 30 Days</option>
              <option value="year">This Year</option>
            </select>
          </label>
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
      </div>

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

      {/* TOP PRODUCTS + FINANCIAL BREAKDOWN */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        <div className="bg-white rounded-2xl border border-slate-200 shadow-sm overflow-hidden flex flex-col">
          <div className="px-6 py-5 border-b border-slate-100 flex items-center justify-between">
            <div className="flex items-center">
              <div className="p-2 bg-blue-50 rounded-lg mr-3">
                <Package className="h-5 w-5 text-blue-600" />
              </div>
              <h2 className="font-bold text-slate-900 text-lg">
                Top Selling Products
              </h2>
            </div>
            <span className="text-xs font-bold text-slate-400 uppercase tracking-wider">
              {dateRangeLabel}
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
              <h2 className="font-bold text-slate-900 text-lg">
                Financial Breakdown
              </h2>
            </div>
            <span className="text-xs font-bold text-slate-400 uppercase tracking-wider">
              {dateRangeLabel}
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