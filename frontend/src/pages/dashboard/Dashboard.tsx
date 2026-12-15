
import { format } from "date-fns";
import {
  AlertTriangle,
  ArrowRight,
  Banknote,
  Building2,
  CalendarDays,
  CheckCircle2,
  Clock3,
  CreditCard,
  Globe,
  Lock,
  Package,
  PieChart,
  RefreshCw,
  ShieldCheck,
  ShoppingBag,
  Smartphone,
  Sparkles,
  TrendingUp,
  Users,
  Wallet,
} from "lucide-react";
import { useCallback, useEffect, useMemo, useState } from "react";
import { Link } from "react-router-dom";

import { useAuthStore } from "@/lib/auth";
import { useCachedFetch } from "@/lib/useCache";
import { api } from "../../lib/api";
import type { CashierShift } from "../../lib/cashierShifts";
import "./Dashboard.css";

type DateRange = "today" | "7days" | "30days" | "year";

type SalesSummary = {
  total_orders: number;
  total_sales: string | number;
  gross_profit: string | number;
  average_order_value: string | number;
};

type LowStockItem = {
  product_id: string;
  product_name: string;
  current_stock: string | number;
  reorder_level: string | number;
};

type TopProduct = {
  product_id: string;
  product_name: string;
  units_sold: string | number;
  total_revenue: string | number;
  gross_profit: string | number;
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

type DailySession = {
  id: string;
  status: string;
  opening_cash?: string | number;
  session_date?: string;
  opened_at?: string | null;
  created_at?: string | null;
};

type FinancialSummary = {
  revenue?: string | number;
  cogs?: string | number;
  operating_expenses?: string | number;
  net_profit?: string | number;
};

const money = (value: unknown): string => {
  const amount = Number(value ?? 0);
  return Number.isFinite(amount)
    ? amount.toLocaleString("en-KE", {
      minimumFractionDigits: 0,
      maximumFractionDigits: 2,
    })
    : "0";
};

const number = (value: unknown): string => {
  const amount = Number(value ?? 0);
  return Number.isFinite(amount)
    ? amount.toLocaleString("en-KE", {
      maximumFractionDigits: 2,
    })
    : "0";
};

const getGreeting = (date: Date): string => {
  const hour = date.getHours();

  if (hour < 12) return "Good morning";
  if (hour < 17) return "Good afternoon";
  if (hour < 20) return "Good evening";
  return "Good night";
};

const getText = (...values: unknown[]): string | null => {
  for (const value of values) {
    if (typeof value === "string" && value.trim()) {
      return value.trim();
    }
  }

  return null;
};

const getCashierName = (shift: CashierShift): string => {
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

  const name = candidates.find(
    (value) => typeof value === "string" && value.trim()
  );

  return name ? String(name).trim() : "Cashier";
};

const getSessionOpeningTime = (session: DailySession | null): string | null => {
  if (!session) return null;

  const rawDate = session.opened_at || session.created_at;

  if (!rawDate) return null;

  const parsed = new Date(rawDate);

  if (Number.isNaN(parsed.getTime())) return null;

  return format(parsed, "hh:mm a");
};

function MetricCard({
  label,
  value,
  detail,
  icon: Icon,
  tone = "blue",
  dark = false,
}: {
  label: string;
  value: string;
  detail?: string;
  icon: typeof TrendingUp;
  tone?: "blue" | "green" | "purple" | "gold";
  dark?: boolean;
}) {
  return (
    <article className={`dashboard-metric dashboard-metric-${tone}${dark ? " dashboard-metric-dark" : ""}`}>
      <div className="dashboard-metric-top">
        <span className="dashboard-metric-label">{label}</span>
        <span className="dashboard-metric-icon">
          <Icon size={20} />
        </span>
      </div>

      <div className="dashboard-metric-value">{value}</div>

      {detail && <div className="dashboard-metric-detail">{detail}</div>}
    </article>
  );
}

function SectionHeading({
  eyebrow,
  title,
  description,
  action,
}: {
  eyebrow?: string;
  title: string;
  description?: string;
  action?: React.ReactNode;
}) {
  return (
    <div className="dashboard-section-heading">
      <div>
        {eyebrow && <div className="dashboard-eyebrow">{eyebrow}</div>}
        <h2>{title}</h2>
        {description && <p>{description}</p>}
      </div>

      {action && <div className="dashboard-section-action">{action}</div>}
    </div>
  );
}

export default function Dashboard() {
  const { user } = useAuthStore();

  const profile = (user ?? {}) as Record<string, any>;
  const role = String(user?.role ?? "").toUpperCase();

  const canViewAllBranches = role === "OWNER";
  const canViewFinancials = ["OWNER", "MANAGER", "ACCOUNTANT"].includes(role);
  const canManageOperations = ["OWNER", "MANAGER"].includes(role);
  const canMakeSales = ["OWNER", "MANAGER", "CASHIER"].includes(role);

  const fullName = getText(
    profile.first_name,
    profile.full_name,
    profile.name,
    profile.username
  );

  const displayName = fullName ? fullName.split(/\s+/)[0] : "there";

  const businessName =
    getText(
      profile.business?.name,
      profile.organization?.name,
      profile.company?.name,
      profile.tenant?.name,
      profile.business_name,
      profile.organization_name,
      profile.company_name
    ) ?? "Your business";

  const branchName =
    getText(
      profile.branch?.name,
      profile.current_branch?.name,
      profile.active_branch?.name,
      profile.branch_name,
      profile.current_branch_name
    ) ?? "Current branch";

  const [currentTime, setCurrentTime] = useState(() => new Date());
  const [dateRange, setDateRange] = useState<DateRange>("30days");
  const [viewCurrentBranchOnly, setViewCurrentBranchOnly] = useState(
    !canViewAllBranches
  );
  const [refreshKey, setRefreshKey] = useState(0);

  useEffect(() => {
    const interval = window.setInterval(() => {
      setCurrentTime(new Date());
    }, 1000);

    return () => window.clearInterval(interval);
  }, []);

  const dateBounds = useMemo(() => {
    const today = new Date();
    const start = new Date(today);

    if (dateRange === "7days") {
      start.setDate(today.getDate() - 6);
    } else if (dateRange === "30days") {
      start.setDate(today.getDate() - 29);
    } else if (dateRange === "year") {
      start.setMonth(0, 1);
    }

    return {
      fromDate: format(start, "yyyy-MM-dd"),
      toDate: format(today, "yyyy-MM-dd"),
    };
  }, [dateRange, refreshKey]);

  const dateRangeLabel =
    dateRange === "today"
      ? "Today"
      : dateRange === "7days"
        ? "Last 7 days"
        : dateRange === "year"
          ? "This year"
          : "Last 30 days";

  const activeBranchId = viewCurrentBranchOnly ? user?.branch_id : null;
  const branchQuery = activeBranchId
    ? `&branch_id=${activeBranchId}`
    : "";
  const cacheSuffix = activeBranchId || "all";

  const [todaySession, setTodaySession] = useState<DailySession | null>(null);
  const [liveSummary, setLiveSummary] =
    useState<LiveSessionSummary | null>(null);
  const [activeShifts, setActiveShifts] = useState<CashierShift[]>([]);
  const [pendingApprovals, setPendingApprovals] = useState<CashierShift[]>([]);
  const [sessionLoading, setSessionLoading] = useState(true);
  const [sessionError, setSessionError] = useState(false);

  const fetchSessionData = useCallback(async () => {
    if (!user?.branch_id) {
      setTodaySession(null);
      setLiveSummary(null);
      setActiveShifts([]);
      setPendingApprovals([]);
      setSessionLoading(false);
      return;
    }

    setSessionLoading(true);
    setSessionError(false);

    try {
      const sessionResponse = await api.get(
        `/daily-sessions/current?branch_id=${user.branch_id}`
      );

      const session = sessionResponse.data as DailySession | null;
      setTodaySession(session);

      if (session?.id) {
        try {
          const liveResponse = await api.get(
            `/daily-sessions/${session.id}/live-summary`
          );
          setLiveSummary(liveResponse.data);
        } catch {
          setLiveSummary(null);
        }
      } else {
        setLiveSummary(null);
      }

      if (canManageOperations) {
        const [shiftsResult, approvalsResult] = await Promise.allSettled([
          api.get(`/cashier-shifts/active?branch_id=${user.branch_id}`),
          api.get(
            `/cashier-shifts/list?branch_id=${user.branch_id}&status=PENDING_APPROVAL`
          ),
        ]);

        setActiveShifts(
          shiftsResult.status === "fulfilled" &&
            Array.isArray(shiftsResult.value.data)
            ? shiftsResult.value.data
            : []
        );

        setPendingApprovals(
          approvalsResult.status === "fulfilled" &&
            Array.isArray(approvalsResult.value.data)
            ? approvalsResult.value.data
            : []
        );
      } else {
        setActiveShifts([]);
        setPendingApprovals([]);
      }
    } catch {
      setTodaySession(null);
      setLiveSummary(null);
      setActiveShifts([]);
      setPendingApprovals([]);
      setSessionError(true);
    } finally {
      setSessionLoading(false);
    }
  }, [user?.branch_id, canManageOperations]);

  useEffect(() => {
    fetchSessionData();
  }, [fetchSessionData, refreshKey]);

  const { data: summary, isLoading: summaryLoading } =
    useCachedFetch<SalesSummary>(
      `dashboard-sales-${cacheSuffix}-${dateBounds.fromDate}-${dateBounds.toDate}-${refreshKey}`,
      `/reports/sales-summary?from_date=${dateBounds.fromDate}&to_date=${dateBounds.toDate}${branchQuery}`
    );

  const { data: lowStockData, isLoading: lowStockLoading } =
    useCachedFetch<LowStockItem[]>(
      `dashboard-low-stock-${cacheSuffix}-${refreshKey}`,
      `/reports/low-stock${activeBranchId ? `?branch_id=${activeBranchId}` : ""}`
    );

  const { data: financialData, isLoading: financialLoading } =
    useCachedFetch<FinancialSummary>(
      `dashboard-financial-${cacheSuffix}-${dateBounds.fromDate}-${dateBounds.toDate}-${refreshKey}`,
      `/reports/profit-and-loss?from_date=${dateBounds.fromDate}&to_date=${dateBounds.toDate}${branchQuery}`
    );

  const { data: topProductsData, isLoading: topProductsLoading } =
    useCachedFetch<TopProduct[]>(
      `dashboard-top-products-${cacheSuffix}-${dateBounds.fromDate}-${dateBounds.toDate}-${refreshKey}`,
      `/reports/profit-per-product?from_date=${dateBounds.fromDate}&to_date=${dateBounds.toDate}${branchQuery}`
    );

  const lowStock = Array.isArray(lowStockData) ? lowStockData : [];
  const topProducts = Array.isArray(topProductsData)
    ? topProductsData.slice(0, 5)
    : [];

  const channelData = useMemo(() => {
    if (!liveSummary?.channel_summaries) return [];

    return liveSummary.channel_summaries
      .map((channel) => ({
        label: `${channel.method}${channel.detail ? ` · ${channel.detail}` : ""}`,
        value: Math.max(0, Number(channel.total_received) || 0),
      }))
      .filter((channel) => channel.value > 0)
      .sort((a, b) => b.value - a.value);
  }, [liveSummary]);

  const channelTotal = channelData.reduce(
    (total, channel) => total + channel.value,
    0
  );

  const openingTime = getSessionOpeningTime(todaySession);
  const sessionIsOpen = todaySession?.status?.toUpperCase() === "OPEN";

  const handleRefresh = () => {
    setRefreshKey((current) => current + 1);
    fetchSessionData();
  };

  const formattedTime = format(currentTime, "hh:mm:ss a");
  const formattedDate = format(currentTime, "EEEE, d MMMM yyyy");

  return (
    <main className="dashboard-page">
      <section className="dashboard-hero">
        <div className="dashboard-hero-glow dashboard-hero-glow-one" />
        <div className="dashboard-hero-glow dashboard-hero-glow-two" />

        <div className="dashboard-hero-main">
          <div className="dashboard-hero-copy">
            <div className="dashboard-hero-kicker">
              <Sparkles size={15} />
              <span>AJX TRADEPRO BUSINESS OVERVIEW</span>
            </div>

            <h1>
              {getGreeting(currentTime)}, <span>{displayName}</span>
            </h1>

            <p>
              Here's your business at a glance. Monitor performance, manage
              operations and stay ahead of what needs attention.
            </p>

            <div className="dashboard-hero-meta">
              <span>
                <Building2 size={15} />
                {businessName}
              </span>
              <span className="dashboard-meta-divider" />
              <span>
                <Globe size={15} />
                {viewCurrentBranchOnly ? branchName : "All branches"}
              </span>
            </div>
          </div>

          <div className="dashboard-hero-side">
            <div className="dashboard-live-clock">
              <div className="dashboard-clock-icon">
                <Clock3 size={19} />
              </div>
              <div>
                <strong>{formattedTime}</strong>
                <span>{formattedDate}</span>
              </div>
            </div>

            <button
              type="button"
              className="dashboard-refresh-button"
              onClick={handleRefresh}
            >
              <RefreshCw size={15} />
              Refresh dashboard
            </button>
          </div>
        </div>

        <div className="dashboard-hero-footer">
          <span>SMARTER BUSINESS MANAGEMENT.</span>
          <span>BETTER BUSINESS DECISIONS.</span>
        </div>
      </section>

      <section className="dashboard-toolbar">
        <div className="dashboard-toolbar-heading">
          <span className="dashboard-eyebrow">COMMAND CENTRE</span>
          <h2>Business performance</h2>
          <p>Performance overview for {dateRangeLabel.toLowerCase()}.</p>
        </div>

        <div className="dashboard-toolbar-controls">
          <label className="dashboard-range-control">
            <CalendarDays size={16} />
            <select
              value={dateRange}
              onChange={(event) =>
                setDateRange(event.target.value as DateRange)
              }
              aria-label="Select dashboard date range"
            >
              <option value="today">Today</option>
              <option value="7days">Last 7 days</option>
              <option value="30days">Last 30 days</option>
              <option value="year">This year</option>
            </select>
          </label>

          {canViewAllBranches && (
            <div className="dashboard-branch-switch">
              <button
                type="button"
                className={!viewCurrentBranchOnly ? "active" : ""}
                onClick={() => setViewCurrentBranchOnly(false)}
              >
                <Globe size={15} />
                All branches
              </button>
              <button
                type="button"
                className={viewCurrentBranchOnly ? "active" : ""}
                onClick={() => setViewCurrentBranchOnly(true)}
              >
                <Building2 size={15} />
                Current branch
              </button>
            </div>
          )}
        </div>
      </section>

      {canMakeSales && (
        <section className="dashboard-quick-actions">
          <Link to="/pos" className="dashboard-action-primary">
            <ShoppingBag size={17} />
            <span>New sale</span>
            <ArrowRight size={15} />
          </Link>

          <Link to="/daily-sessions" className="dashboard-action-secondary">
            <Wallet size={17} />
            <span>{sessionIsOpen ? "Manage daily session" : "Daily session"}</span>
          </Link>

          <Link to="/products" className="dashboard-action-secondary">
            <Package size={17} />
            <span>Products & stock</span>
          </Link>

          {canViewFinancials && (
            <Link to="/reports" className="dashboard-action-secondary">
              <TrendingUp size={17} />
              <span>View reports</span>
            </Link>
          )}
        </section>
      )}

      {canManageOperations && (
        <section className="dashboard-alerts">
          {sessionError && (
            <div className="dashboard-alert dashboard-alert-warning">
              <AlertTriangle size={18} />
              <div>
                <strong>Session information unavailable</strong>
                <span>
                  We couldn't load the current branch's session information.
                  Refresh the dashboard or check your connection.
                </span>
              </div>
              <button type="button" onClick={fetchSessionData}>
                Retry
              </button>
            </div>
          )}

          {!sessionLoading && !sessionError && !todaySession && (
            <div className="dashboard-alert dashboard-alert-warning">
              <Lock size={18} />
              <div>
                <strong>No daily session found for this branch</strong>
                <span>
                  Check the daily session before starting branch operations.
                </span>
              </div>
              <Link to="/daily-sessions">Open session</Link>
            </div>
          )}

          {pendingApprovals.length > 0 && (
            <div className="dashboard-alert dashboard-alert-info">
              <ShieldCheck size={18} />
              <div>
                <strong>
                  {pendingApprovals.length} shift
                  {pendingApprovals.length === 1 ? "" : "s"} awaiting approval
                </strong>
                <span>Review cashier shift reconciliation requests.</span>
              </div>
              <Link to="/daily-sessions">Review shifts</Link>
            </div>
          )}
        </section>
      )}

      {canViewFinancials && (
        <section className="dashboard-metrics-grid">
          <MetricCard
            label="Total sales"
            value={
              summaryLoading
                ? "Loading..."
                : `KES ${money(summary?.total_sales)}`
            }
            detail={`${viewCurrentBranchOnly ? "Selected branch" : "All branches"} · ${dateRangeLabel}`}
            icon={Banknote}
            tone="blue"
            dark
          />

          <MetricCard
            label="Gross profit"
            value={
              summaryLoading
                ? "Loading..."
                : `KES ${money(summary?.gross_profit)}`
            }
            detail="Before operating expenses"
            icon={TrendingUp}
            tone="green"
          />

          <MetricCard
            label="Completed orders"
            value={summaryLoading ? "Loading..." : number(summary?.total_orders)}
            detail={`Average order value: KES ${money(summary?.average_order_value)}`}
            icon={ShoppingBag}
            tone="purple"
          />

          <MetricCard
            label="Net profit"
            value={
              financialLoading
                ? "Loading..."
                : `KES ${money(financialData?.net_profit)}`
            }
            detail="After recorded operating expenses"
            icon={PieChart}
            tone="gold"
          />
        </section>
      )}

      <section className="dashboard-operations-grid">
        <article className="dashboard-panel dashboard-session-panel">
          <div className="dashboard-panel-header">
            <div className="dashboard-panel-title">
              <span className="dashboard-panel-icon blue">
                <Wallet size={19} />
              </span>
              <div>
                <h2>Daily operations</h2>
                <p>Current branch session status</p>
              </div>
            </div>

            <Link to="/daily-sessions" className="dashboard-text-link">
              Manage <ArrowRight size={14} />
            </Link>
          </div>

          {sessionLoading ? (
            <div className="dashboard-empty-state">Loading session status...</div>
          ) : sessionError ? (
            <div className="dashboard-empty-state">
              Session information could not be loaded.
            </div>
          ) : !todaySession ? (
            <div className="dashboard-session-state dashboard-session-closed">
              <span className="dashboard-session-state-icon">
                <Lock size={20} />
              </span>
              <div>
                <strong>No session available</strong>
                <p>There is no current daily session for this branch.</p>
              </div>
            </div>
          ) : (
            <div className="dashboard-session-state dashboard-session-open">
              <span className="dashboard-session-state-icon">
                <CheckCircle2 size={20} />
              </span>
              <div>
                <strong>
                  {sessionIsOpen ? "Session is open" : `Session ${todaySession.status.toLowerCase()}`}
                </strong>
                <p>
                  {openingTime
                    ? `Opened at ${openingTime}`
                    : "Session opening time is not available."}
                </p>
              </div>
              <span className="dashboard-status-pill">
                {todaySession.status}
              </span>
            </div>
          )}

          {canViewFinancials && liveSummary && (
            <div className="dashboard-channel-list">
              <div className="dashboard-subheading">
                <span>Payment channels</span>
                <span>Expected balances</span>
              </div>

              {liveSummary.channel_summaries.map((channel) => (
                <div
                  className="dashboard-channel-row"
                  key={`${channel.method}-${channel.detail_key}`}
                >
                  <div>
                    <strong>
                      {channel.method}
                      {channel.detail ? ` · ${channel.detail}` : ""}
                    </strong>
                    <span>
                      Received: KES {money(channel.total_received)}
                    </span>
                  </div>
                  <strong className="dashboard-channel-amount">
                    KES {money(channel.expected_balance)}
                  </strong>
                </div>
              ))}
            </div>
          )}

          {canViewFinancials && !liveSummary && !sessionLoading && (
            <div className="dashboard-inline-note">
              Live payment-channel balances are not currently available.
            </div>
          )}
        </article>

        {canManageOperations && (
          <article className="dashboard-panel">
            <div className="dashboard-panel-header">
              <div className="dashboard-panel-title">
                <span className="dashboard-panel-icon green">
                  <Users size={19} />
                </span>
                <div>
                  <h2>Cashiers on shift</h2>
                  <p>Current branch staff activity</p>
                </div>
              </div>

              <Link to="/daily-sessions" className="dashboard-text-link">
                Manage <ArrowRight size={14} />
              </Link>
            </div>

            {sessionLoading ? (
              <div className="dashboard-empty-state">Loading active shifts...</div>
            ) : activeShifts.length === 0 ? (
              <div className="dashboard-empty-state">
                <Users size={27} />
                <strong>No active cashier shifts</strong>
                <span>Active cashier shifts will appear here.</span>
              </div>
            ) : (
              <div className="dashboard-cashier-list">
                {activeShifts.map((shift) => (
                  <div className="dashboard-cashier-row" key={shift.id}>
                    <span className="dashboard-cashier-avatar">
                      {getCashierName(shift).charAt(0).toUpperCase()}
                    </span>
                    <div className="dashboard-cashier-info">
                      <strong>{getCashierName(shift)}</strong>
                      <span>
                        Expected cash: KES {money(shift.expected_cash)}
                      </span>
                    </div>
                    <span className="dashboard-online-dot" title="Active" />
                  </div>
                ))}
              </div>
            )}
          </article>
        )}

        {canViewFinancials && (
          <article className="dashboard-panel">
            <div className="dashboard-panel-header">
              <div className="dashboard-panel-title">
                <span className="dashboard-panel-icon purple">
                  <CreditCard size={19} />
                </span>
                <div>
                  <h2>Payment collection mix</h2>
                  <p>Payments received in the current session</p>
                </div>
              </div>
            </div>

            {channelData.length === 0 ? (
              <div className="dashboard-empty-state">
                <Smartphone size={27} />
                <strong>No payment receipts to display</strong>
                <span>Channel distribution appears when payments are received.</span>
              </div>
            ) : (
              <div className="dashboard-channel-mix">
                <div className="dashboard-channel-total">
                  <span>Total received</span>
                  <strong>KES {money(channelTotal)}</strong>
                </div>

                {channelData.map((channel, index) => {
                  const percentage =
                    channelTotal > 0
                      ? (channel.value / channelTotal) * 100
                      : 0;

                  return (
                    <div className="dashboard-mix-item" key={channel.label}>
                      <div className="dashboard-mix-label">
                        <span>{channel.label}</span>
                        <strong>{percentage.toFixed(1)}%</strong>
                      </div>
                      <div className="dashboard-mix-track">
                        <div
                          className={`dashboard-mix-fill dashboard-mix-fill-${index % 5}`}
                          style={{ width: `${percentage}%` }}
                        />
                      </div>
                      <div className="dashboard-mix-amount">
                        KES {money(channel.value)}
                      </div>
                    </div>
                  );
                })}
              </div>
            )}
          </article>
        )}
      </section>

      {canViewFinancials && (
        <section className="dashboard-financial-section">
          <div className="dashboard-panel">
            <SectionHeading
              eyebrow="FINANCIAL SNAPSHOT"
              title="Where your money is going"
              description={`Financial breakdown for ${dateRangeLabel.toLowerCase()}.`}
            />

            {financialLoading ? (
              <div className="dashboard-empty-state">
                Loading financial breakdown...
              </div>
            ) : (
              <div className="dashboard-financial-list">
                <div className="dashboard-financial-row">
                  <div>
                    <span className="dashboard-financial-dot revenue" />
                    <span>Revenue</span>
                  </div>
                  <strong>KES {money(financialData?.revenue)}</strong>
                </div>

                <div className="dashboard-financial-row">
                  <div>
                    <span className="dashboard-financial-dot cost" />
                    <span>Cost of goods sold</span>
                  </div>
                  <strong className="negative">
                    − KES {money(financialData?.cogs)}
                  </strong>
                </div>

                <div className="dashboard-financial-row">
                  <div>
                    <span className="dashboard-financial-dot expense" />
                    <span>Operating expenses</span>
                  </div>
                  <strong className="negative">
                    − KES {money(financialData?.operating_expenses)}
                  </strong>
                </div>

                <div className="dashboard-financial-row dashboard-financial-total">
                  <div>
                    <TrendingUp size={18} />
                    <strong>Net profit</strong>
                  </div>
                  <strong>KES {money(financialData?.net_profit)}</strong>
                </div>
              </div>
            )}
          </div>
        </section>
      )}

      <section className="dashboard-lower-grid">
        <article className="dashboard-panel">
          <div className="dashboard-panel-header">
            <div className="dashboard-panel-title">
              <span className="dashboard-panel-icon blue">
                <Package size={19} />
              </span>
              <div>
                <h2>Top-selling products</h2>
                <p>Best performers for {dateRangeLabel.toLowerCase()}</p>
              </div>
            </div>
          </div>

          {topProductsLoading ? (
            <div className="dashboard-empty-state">Loading products...</div>
          ) : topProducts.length === 0 ? (
            <div className="dashboard-empty-state">
              <Package size={27} />
              <strong>No product sales yet</strong>
              <span>Product performance will appear here.</span>
            </div>
          ) : (
            <div className="dashboard-product-list">
              {topProducts.map((product, index) => (
                <div className="dashboard-product-row" key={product.product_id}>
                  <span className={`dashboard-product-rank rank-${index + 1}`}>
                    {index + 1}
                  </span>

                  <div className="dashboard-product-info">
                    <strong>{product.product_name}</strong>
                    <span>{number(product.units_sold)} units sold</span>
                  </div>

                  <div className="dashboard-product-values">
                    <strong>KES {money(product.total_revenue)}</strong>
                    {canViewFinancials && (
                      <span>
                        Profit: KES {money(product.gross_profit)}
                      </span>
                    )}
                  </div>
                </div>
              ))}
            </div>
          )}

          <Link to="/reports" className="dashboard-panel-footer-link">
            Explore product reports <ArrowRight size={15} />
          </Link>
        </article>

        <article className="dashboard-panel">
          <div className="dashboard-panel-header">
            <div className="dashboard-panel-title">
              <span className="dashboard-panel-icon gold">
                <AlertTriangle size={19} />
              </span>
              <div>
                <h2>Stock requiring attention</h2>
                <p>Products at or below reorder levels</p>
              </div>
            </div>

            <span className="dashboard-count-pill">{lowStock.length}</span>
          </div>

          {lowStockLoading ? (
            <div className="dashboard-empty-state">Checking stock levels...</div>
          ) : lowStock.length === 0 ? (
            <div className="dashboard-empty-state dashboard-stock-clear">
              <CheckCircle2 size={29} />
              <strong>No low-stock alerts</strong>
              <span>Your stock report has no products requiring attention.</span>
            </div>
          ) : (
            <div className="dashboard-stock-list">
              {lowStock.slice(0, 6).map((item) => (
                <div className="dashboard-stock-row" key={item.product_id}>
                  <div className="dashboard-stock-indicator">
                    <AlertTriangle size={16} />
                  </div>
                  <div className="dashboard-stock-info">
                    <strong>{item.product_name}</strong>
                    <span>
                      {number(item.current_stock)} remaining · Reorder at{" "}
                      {number(item.reorder_level)}
                    </span>
                  </div>
                  <span className="dashboard-stock-status">Low</span>
                </div>
              ))}
            </div>
          )}

          <Link to="/products" className="dashboard-panel-footer-link">
            Manage inventory <ArrowRight size={15} />
          </Link>
        </article>
      </section>

      <footer className="dashboard-footer">
        <div>
          <span className="dashboard-footer-brand">AJX TRADEPRO</span>
          <span>Smarter business management. Better business decisions.</span>
        </div>
        <span>Business command centre</span>
      </footer>
    </main>
  );
}
