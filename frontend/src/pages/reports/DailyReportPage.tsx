
import { api, extractErrorMessage } from "@/lib/api";
import { useAuthStore } from "@/lib/auth";
import { format } from "date-fns";
import {
    Activity,
    AlertTriangle,
    ArrowLeftRight,
    Banknote,
    Building2,
    CalendarDays,
    CheckCircle2,
    Clock3,
    CreditCard,
    Loader2,
    Lock,
    LogOut,
    PlusCircle,
    RefreshCw,
    RotateCcw,
    ShieldCheck,
    Smartphone,
    TrendingUp,
    Users,
    Wallet,
} from "lucide-react";
import { useCallback, useEffect, useState, type FormEvent } from "react";

import ApproveShiftModal from "../../components/ApproveShiftModal";
import CashAdjustmentModal from "../../components/CashAdjustmentModal";
import CashTransferModal from "../../components/CashTransferModal";
import CloseShiftModal from "../../components/CloseShiftModal";
import ReconcileShiftModal from "../../components/ReconcileShiftModal";

import { useBranchMpesaChannels } from "../../lib/branchPaymentChannels";
import type { AdjustmentType } from "../../lib/cashAdjustments";
import { confirmTransfer, type CashTransfer } from "../../lib/cashTransfers";
import {
    getShiftDetail,
    listActiveShifts,
    type CashierShift,
} from "../../lib/cashierShifts";

import "./DailyReportPage.css";

// ======================================================
// TYPES
// ======================================================

type DailySession = {
    id: string;
    session_date: string;
    status: string;
    close_type?: "MANUAL" | "AUTO";
    resumed_count?: number;
    opening_cash: string;
    expected_cash: string | null;
    actual_cash: string | null;
    variance: string | null;
    opened_at: string;
    closed_at: string | null;
    notes: string | null;
};

type ChannelSummary = {
    method: string;
    detail: string | null;
    detail_key: string;
    opening_balance: string;
    total_received: string;
    total_refunds: string;
    total_expenses: string;
    total_change_given?: string;
    expected_balance: string;
    actual_balance: string | null;
    variance: string | null;
};

type LiveSessionSummary = {
    session_id: string;
    session_date: string;
    status: string;
    channel_summaries: ChannelSummary[];
};

type DailySummary = {
    date: string;
    total_revenue: string;
    gross_profit: string;
    cash_collected: string;
    mpesa_collected: string;
    card_collected: string;
    bank_collected: string;
    credit_issued: string;
    total_discounts: string;
    total_returns: string;
    total_expenses: string;
    expected_cash_in_drawer: string;
};

type ClosingShiftState = {
    shift: CashierShift;
    expected: string;
    mode: "self" | "force";
};

type DisplayChannel = {
    method: string;
    detail: string | null;
    display_name: string;
    id: string;
};

// ======================================================
// HELPERS
// ======================================================

const money = (value: unknown, decimals = 2): string => {
    const amount = Number(value ?? 0);

    return (Number.isFinite(amount) ? amount : 0).toLocaleString(
        "en-KE",
        {
            minimumFractionDigits: decimals,
            maximumFractionDigits: decimals,
        }
    );
};

const currency = (value: unknown, decimals = 2): string =>
    `KES ${money(value, decimals)}`;

const safeDate = (value?: string | null): Date | null => {
    if (!value) return null;

    const parsed = new Date(value);
    return Number.isNaN(parsed.getTime()) ? null : parsed;
};

const formatDateTime = (
    value?: string | null,
    pattern = "MMM d, yyyy • hh:mm a"
): string => {
    const date = safeDate(value);
    return date ? format(date, pattern) : "—";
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

    const name = candidates.find(
        (value) => typeof value === "string" && value.trim()
    );

    return name ? String(name).trim() : "Cashier";
};

const channelTitle = (channel: {
    method: string;
    detail?: string | null;
}) => {
    const method = channel.method.replace(/_/g, " ");
    return channel.detail ? `${method} • ${channel.detail}` : method;
};

const getVarianceClass = (value: unknown) => {
    const variance = Number(value ?? 0);

    if (variance === 0) return "variance-neutral";
    return variance > 0 ? "variance-positive" : "variance-negative";
};

// ======================================================
// COMPONENT
// ======================================================

export default function DailyReportPage() {
    const { user } = useAuthStore();

    // --------------------------------------------------
    // SESSION AND FINANCIAL DATA
    // --------------------------------------------------

    const [sessions, setSessions] = useState<DailySession[]>([]);
    const [activeSession, setActiveSession] = useState<DailySession | null>(null);
    const [todayClosedSession, setTodayClosedSession] =
        useState<DailySession | null>(null);

    const [liveSummary, setLiveSummary] =
        useState<LiveSessionSummary | null>(null);

    const [summary, setSummary] = useState<DailySummary | null>(null);

    // --------------------------------------------------
    // LOADING AND FEEDBACK
    // --------------------------------------------------

    const [isLoading, setIsLoading] = useState(true);
    const [isRefreshing, setIsRefreshing] = useState(false);
    const [refreshNonce, setRefreshNonce] = useState(0);
    const [isSubmitting, setIsSubmitting] = useState(false);

    const [error, setError] = useState<string | null>(null);
    const [summaryError, setSummaryError] = useState<string | null>(null);
    const [shiftWarning, setShiftWarning] = useState<string | null>(null);

    // --------------------------------------------------
    // CASHIER SHIFTS AND TRANSFERS
    // --------------------------------------------------

    const [activeShifts, setActiveShifts] = useState<CashierShift[]>([]);
    const [unreconciledShifts, setUnreconciledShifts] =
        useState<CashierShift[]>([]);
    const [pendingApprovalShifts, setPendingApprovalShifts] =
        useState<CashierShift[]>([]);
    const [pendingTransfers, setPendingTransfers] =
        useState<CashTransfer[]>([]);

    // --------------------------------------------------
    // MODALS
    // --------------------------------------------------

    const [closingShift, setClosingShift] =
        useState<ClosingShiftState | null>(null);

    const [reconcilingShift, setReconcilingShift] =
        useState<CashierShift | null>(null);

    const [approvingShift, setApprovingShift] =
        useState<CashierShift | null>(null);

    const [transferModalOpen, setTransferModalOpen] = useState(false);

    const [adjustingShift, setAdjustingShift] =
        useState<CashierShift | null>(null);

    // --------------------------------------------------
    // BRANCH PAYMENT CHANNELS
    // --------------------------------------------------

    const { channels: allBranchChannels } =
        useBranchMpesaChannels(user?.branch_id);

    const activeChannels = allBranchChannels.filter((channel) => channel.enabled);

    const displayChannels: DisplayChannel[] = [
        {
            method: "CASH",
            detail: null,
            display_name: "Cash",
            id: "cash",
        },
        ...activeChannels.map((channel) => ({
            method: channel.method,
            detail: channel.detail,
            display_name: channel.display_name,
            id: channel.id,
        })),
    ];

    // --------------------------------------------------
    // SESSION FORMS
    // --------------------------------------------------

    const [openingBalances, setOpeningBalances] =
        useState<Record<string, string>>({});

    const [actualBalances, setActualBalances] =
        useState<Record<string, string>>({});

    const [notes, setNotes] = useState("");

    const today = format(new Date(), "yyyy-MM-dd");

    // ==================================================
    // FETCH DATA
    // ==================================================

    const fetchData = useCallback(
        async (showLoader = true) => {
            if (showLoader) {
                setIsLoading(true);
            } else {
                setIsRefreshing(true);
            }

            setError(null);
            setShiftWarning(null);

            try {
                // 1. Daily sessions
                const sessionsRes = await api.get("/daily-sessions");

                const sessionRows: DailySession[] = Array.isArray(
                    sessionsRes.data
                )
                    ? sessionsRes.data
                    : [];

                setSessions(sessionRows);

                const openSession =
                    sessionRows.find(
                        (session) =>
                            session.status === "OPEN" &&
                            session.session_date === today
                    ) || null;

                setActiveSession(openSession);

                const closedToday =
                    sessionRows.find(
                        (session) =>
                            session.session_date === today &&
                            session.status === "CLOSED" &&
                            session.close_type !== "AUTO"
                    ) || null;

                setTodayClosedSession(openSession ? null : closedToday);

                // 2. Live session summary
                if (openSession) {
                    try {
                        const liveRes = await api.get(
                            `/daily-sessions/${openSession.id}/live-summary`
                        );

                        setLiveSummary(liveRes.data);
                    } catch (liveError) {
                        console.error(
                            "Could not load live session summary:",
                            liveError
                        );

                        setLiveSummary(null);
                    }
                } else {
                    setLiveSummary(null);
                }

                // 3. Cashier shifts and transfers
                if (user?.branch_id) {
                    const results = await Promise.allSettled([
                        openSession
                            ? listActiveShifts(user.branch_id)
                            : Promise.resolve([] as CashierShift[]),

                        api.get(
                            `/cashier-shifts/list?branch_id=${user.branch_id}&status=CLOSED_AUTO_UNRECONCILED`
                        ),

                        api.get(
                            `/cashier-shifts/list?branch_id=${user.branch_id}&status=PENDING_APPROVAL`
                        ),

                        api.get(
                            `/cashier-transfers?branch_id=${user.branch_id}&status=PENDING`
                        ),
                    ]);

                    const [
                        activeResult,
                        unreconciledResult,
                        approvalResult,
                        transferResult,
                    ] = results;

                    const warnings: string[] = [];

                    // Active shifts
                    if (activeResult.status === "fulfilled") {
                        const enriched = await Promise.all(
                            activeResult.value.map(async (shift) => {
                                try {
                                    const detail = await getShiftDetail(shift.id);

                                    return {
                                        ...shift,
                                        expected_cash: detail.expected_cash,
                                    };
                                } catch {
                                    return shift;
                                }
                            })
                        );

                        setActiveShifts(enriched);
                    } else {
                        setActiveShifts([]);
                        warnings.push("Active cashier shifts could not be loaded.");
                    }

                    // Auto-closed shifts awaiting reconciliation
                    if (unreconciledResult.status === "fulfilled") {
                        setUnreconciledShifts(
                            unreconciledResult.value.data || []
                        );
                    } else {
                        setUnreconciledShifts([]);
                        warnings.push("Unreconciled shifts could not be loaded.");
                    }

                    // Pending approvals
                    if (approvalResult.status === "fulfilled") {
                        setPendingApprovalShifts(
                            approvalResult.value.data || []
                        );
                    } else {
                        setPendingApprovalShifts([]);
                        warnings.push("Pending approvals could not be loaded.");
                    }

                    // Pending transfers
                    if (transferResult.status === "fulfilled") {
                        setPendingTransfers(
                            transferResult.value.data || []
                        );
                    } else {
                        setPendingTransfers([]);
                        warnings.push("Pending transfers could not be loaded.");
                    }

                    if (warnings.length) {
                        setShiftWarning(warnings.join(" "));
                    }
                } else {
                    setActiveShifts([]);
                    setUnreconciledShifts([]);
                    setPendingApprovalShifts([]);
                    setPendingTransfers([]);
                }

                // 4. Daily financial summary
                try {
                    const summaryRes = await api.get(
                        `/reports/daily-summary?target_date=${today}`
                    );

                    setSummary(summaryRes.data);
                    setSummaryError(null);
                } catch (summaryErr) {
                    console.warn("Could not load daily financial summary.", summaryErr);
                    setSummaryError(
                        "The financial summary could not be loaded. Your session and cashier controls are still available."
                    );
                }
            } catch (fetchError) {
                console.error("Failed to fetch daily report data:", fetchError);

                setError(
                    extractErrorMessage(
                        fetchError,
                        "Unable to load the daily report. Please refresh and try again."
                    )
                );
            } finally {
                setIsLoading(false);
                setIsRefreshing(false);
            }
        },
        [user?.branch_id, today]
    );

    useEffect(() => {
        fetchData();
    }, [fetchData, refreshNonce]);

    const afterMutation = useCallback(() => {
        setRefreshNonce((value) => value + 1);
    }, []);

    // ==================================================
    // OPEN DAILY SESSION
    // ==================================================

    const handleOpen = async (
        event: FormEvent | undefined,
        useZeroBalances = false
    ) => {
        event?.preventDefault();

        if (!user?.branch_id) {
            setError("You must be assigned to a branch before opening a session.");
            return;
        }

        setError(null);
        setIsSubmitting(true);

        try {
            if (useZeroBalances) {
                await api.post("/daily-sessions/open", {
                    branch_id: user.branch_id,
                    open_with_zero_balances: true,
                });
            } else {
                const channelsArray = displayChannels.map((channel) => ({
                    method: channel.method,
                    detail: channel.detail,
                    opening_balance: Number(
                        openingBalances[channel.id] || 0
                    ),
                }));

                await api.post("/daily-sessions/open", {
                    branch_id: user.branch_id,
                    channels: channelsArray,
                });
            }

            setOpeningBalances({});
            await fetchData(false);
        } catch (openError) {
            setError(
                extractErrorMessage(openError, "Failed to open the daily session.")
            );
        } finally {
            setIsSubmitting(false);
        }
    };

    // ==================================================
    // CLOSE DAILY SESSION
    // ==================================================

    const handleClose = async (event: FormEvent) => {
        event.preventDefault();

        if (!activeSession || !liveSummary) return;

        setError(null);
        setIsSubmitting(true);

        try {
            const closingChannels = liveSummary.channel_summaries.map(
                (channel) => {
                    const key = `${channel.method}-${channel.detail_key}`;

                    return {
                        method: channel.method,
                        detail: channel.detail,
                        actual_balance: Number(actualBalances[key] || 0),
                    };
                }
            );

            await api.post(
                `/daily-sessions/${activeSession.id}/close`,
                {
                    closing_channels: closingChannels,
                    notes,
                }
            );

            setActualBalances({});
            setNotes("");

            await fetchData(false);
        } catch (closeError) {
            setError(
                extractErrorMessage(closeError, "Failed to close the daily session.")
            );
        } finally {
            setIsSubmitting(false);
        }
    };

    // ==================================================
    // RESUME SESSION
    // ==================================================

    const handleResume = async () => {
        if (!todayClosedSession) return;

        setError(null);
        setIsSubmitting(true);

        try {
            await api.post(
                `/daily-sessions/${todayClosedSession.id}/resume`
            );

            await fetchData(false);
        } catch (resumeError) {
            setError(
                extractErrorMessage(resumeError, "Failed to resume the session.")
            );
        } finally {
            setIsSubmitting(false);
        }
    };

    const handleOpeningBalanceChange = (id: string, value: string) => {
        setOpeningBalances((previous) => ({
            ...previous,
            [id]: value,
        }));
    };

    const handleActualBalanceChange = (id: string, value: string) => {
        setActualBalances((previous) => ({
            ...previous,
            [id]: value,
        }));
    };

    // ==================================================
    // PERMISSIONS / DISPLAY HELPERS
    // ==================================================

    const role = String(user?.role || "").toUpperCase();

    const isManager =
        role === "OWNER" ||
        role === "MANAGER" ||
        role === "SUPER_ADMIN";

    const allowedAdjustmentTypes: AdjustmentType[] = isManager
        ? [
            "PETTY_CASH",
            "BANK_DEPOSIT",
            "OWNER_DRAW",
            "CASH_INJECTION",
            "OTHER",
        ]
        : ["PETTY_CASH"];

    const pendingWorkCount =
        unreconciledShifts.length +
        pendingApprovalShifts.length +
        pendingTransfers.length;

    // ==================================================
    // LOADING STATE
    // ==================================================

    if (isLoading) {
        return (
            <div className="daily-report-loading">
                <div className="daily-report-loading-icon">
                    <Loader2 size={30} className="daily-spin" />
                </div>
                <strong>Preparing your daily report</strong>
                <span>Loading sessions, cashier activity and financial figures...</span>
            </div>
        );
    }

    // ==================================================
    // PAGE
    // ==================================================

    return (
        <div className="daily-page-container">
            {/* PAGE HEADER */}
            <header className="daily-report-header">
                <div className="daily-report-heading">
                    <div className="daily-report-eyebrow">
                        <Activity size={14} />
                        BUSINESS CONTROL CENTRE
                    </div>

                    <h1>Daily Financial Intelligence</h1>

                    <p>
                        Monitor today's business performance, payment channels,
                        cashier activity and daily reconciliation.
                    </p>

                    <div className="daily-report-date">
                        <CalendarDays size={15} />
                        {format(new Date(), "EEEE, MMMM d, yyyy")}
                    </div>
                </div>

                <button
                    type="button"
                    onClick={() => fetchData(false)}
                    disabled={isRefreshing}
                    className="daily-refresh-button"
                >
                    <RefreshCw
                        size={16}
                        className={isRefreshing ? "daily-spin" : ""}
                    />
                    {isRefreshing ? "Refreshing..." : "Refresh dashboard"}
                </button>
            </header>

            {/* MAIN ERROR */}
            {error && (
                <div className="daily-alert daily-alert-error">
                    <AlertTriangle size={19} />
                    <div>
                        <strong>Something needs attention</strong>
                        <p>{error}</p>
                    </div>
                    <button
                        type="button"
                        onClick={() => fetchData(false)}
                        className="daily-alert-action"
                    >
                        Retry
                    </button>
                </div>
            )}

            {/* PARTIAL DATA WARNING */}
            {shiftWarning && (
                <div className="daily-alert daily-alert-warning">
                    <AlertTriangle size={18} />
                    <p>{shiftWarning}</p>
                </div>
            )}

            {/* WORK QUEUE OVERVIEW */}
            {pendingWorkCount > 0 && (
                <section className="daily-work-overview">
                    <div className="daily-work-overview-icon">
                        <ShieldCheck size={21} />
                    </div>

                    <div className="daily-work-overview-copy">
                        <strong>{pendingWorkCount} item(s) need attention</strong>
                        <span>
                            Review outstanding reconciliations, approvals and
                            cash transfers below.
                        </span>
                    </div>

                    <div className="daily-work-overview-count">
                        {pendingWorkCount}
                    </div>
                </section>
            )}

            {/* ==================================================
                UNRECONCILED SHIFTS
            ================================================== */}
            {unreconciledShifts.length > 0 && (
                <section className="daily-panel daily-attention-panel attention-amber">
                    <div className="daily-section-heading">
                        <div className="daily-section-icon amber-icon">
                            <AlertTriangle size={19} />
                        </div>

                        <div>
                            <h2>Unreconciled Shifts</h2>
                            <p>
                                These shifts were automatically closed without
                                a physical cash count.
                            </p>
                        </div>

                        <span className="daily-count-badge amber-badge">
                            {unreconciledShifts.length}
                        </span>
                    </div>

                    <div className="daily-action-grid">
                        {unreconciledShifts.map((shift) => (
                            <article
                                key={shift.id}
                                className="daily-action-card amber-card"
                            >
                                <div className="daily-action-card-top">
                                    <span>Auto-closed shift</span>
                                    <Clock3 size={15} />
                                </div>

                                <strong className="daily-action-amount">
                                    {currency(shift.expected_cash)}
                                </strong>

                                <span className="daily-action-meta">
                                    {formatDateTime(shift.closed_at)}
                                </span>

                                <button
                                    type="button"
                                    onClick={() => setReconcilingShift(shift)}
                                    className="daily-action-button amber-button"
                                >
                                    Reconcile shift
                                </button>
                            </article>
                        ))}
                    </div>
                </section>
            )}

            {/* ==================================================
                PENDING APPROVALS
            ================================================== */}
            {pendingApprovalShifts.length > 0 && (
                <section className="daily-panel daily-attention-panel attention-blue">
                    <div className="daily-section-heading">
                        <div className="daily-section-icon blue-icon">
                            <ShieldCheck size={19} />
                        </div>

                        <div>
                            <h2>Pending Shift Approvals</h2>
                            <p>
                                Review shifts that closed with a cash
                                discrepancy before approving them.
                            </p>
                        </div>

                        <span className="daily-count-badge blue-badge">
                            {pendingApprovalShifts.length}
                        </span>
                    </div>

                    <div className="daily-action-grid">
                        {pendingApprovalShifts.map((shift) => {
                            const variance = Number(shift.variance || 0);

                            return (
                                <article
                                    key={shift.id}
                                    className="daily-action-card blue-card"
                                >
                                    <div className="daily-action-card-top">
                                        <span>Cash variance</span>
                                        <ShieldCheck size={15} />
                                    </div>

                                    <strong
                                        className={`daily-action-amount ${variance < 0
                                            ? "text-danger"
                                            : "text-success"
                                            }`}
                                    >
                                        {variance > 0 ? "+" : ""}
                                        {currency(variance)}
                                    </strong>

                                    <span className="daily-action-meta">
                                        Closed {formatDateTime(shift.closed_at)}
                                    </span>

                                    <button
                                        type="button"
                                        onClick={() => setApprovingShift(shift)}
                                        className="daily-action-button blue-button"
                                    >
                                        Review and approve
                                    </button>
                                </article>
                            );
                        })}
                    </div>
                </section>
            )}

            {/* ==================================================
                RESUME SESSION
            ================================================== */}
            {!activeSession && todayClosedSession && (
                <section className="daily-panel daily-resume-panel">
                    <div className="daily-resume-icon">
                        <RotateCcw size={23} />
                    </div>

                    <div className="daily-resume-content">
                        <span className="daily-resume-label">
                            DAILY SESSION CLOSED
                        </span>

                        <h2>Today's session was closed earlier</h2>

                        <p>
                            Closed at{" "}
                            <strong>
                                {formatDateTime(
                                    todayClosedSession.closed_at,
                                    "hh:mm a"
                                )}
                            </strong>
                            . If the business is still operating, resume the
                            same session rather than starting another one.
                        </p>
                    </div>

                    <button
                        type="button"
                        onClick={handleResume}
                        disabled={isSubmitting}
                        className="daily-primary-button resume-button"
                    >
                        {isSubmitting ? (
                            <Loader2 size={17} className="daily-spin" />
                        ) : (
                            <RotateCcw size={17} />
                        )}
                        {isSubmitting ? "Resuming..." : "Resume session"}
                    </button>
                </section>
            )}

            {/* ==================================================
                ACTIVE SESSION
            ================================================== */}
            {activeSession && (
                <section className="daily-panel daily-session-panel">
                    <div className="daily-session-heading">
                        <div className="daily-session-title">
                            <div className="daily-session-lock">
                                <Lock size={19} />
                            </div>

                            <div>
                                <div className="daily-live-label">
                                    <span className="daily-live-dot" />
                                    SESSION ACTIVE
                                </div>

                                <h2>Today's payment reconciliation</h2>

                                <p>
                                    {formatDateTime(
                                        activeSession.opened_at,
                                        "MMMM d, yyyy • hh:mm a"
                                    )}
                                    {activeSession.resumed_count
                                        ? ` • Resumed ${activeSession.resumed_count} time(s)`
                                        : ""}
                                </p>
                            </div>
                        </div>

                        <span className="daily-status-pill status-open">
                            OPEN
                        </span>
                    </div>

                    {/* LIVE SUMMARY FAILURE */}
                    {!liveSummary && (
                        <div className="daily-alert daily-alert-warning">
                            <AlertTriangle size={18} />
                            <div>
                                <strong>Live session figures unavailable</strong>
                                <p>
                                    The session is still open, but its channel
                                    summary could not be retrieved. Refresh to
                                    try again before closing the session.
                                </p>
                            </div>

                            <button
                                type="button"
                                onClick={() => fetchData(false)}
                                className="daily-alert-action"
                            >
                                Retry
                            </button>
                        </div>
                    )}

                    {liveSummary && (
                        <>
                            {/* PAYMENT CHANNELS */}
                            <div className="daily-subsection-heading">
                                <div>
                                    <h3>Payment channel balances</h3>
                                    <p>
                                        Expected balances calculated from
                                        opening funds, receipts, refunds and
                                        recorded expenses.
                                    </p>
                                </div>
                            </div>

                            <div className="daily-channel-grid">
                                {liveSummary.channel_summaries.map((channel) => (
                                    <article
                                        key={`${channel.method}-${channel.detail_key}`}
                                        className="daily-channel-card"
                                    >
                                        <div className="daily-channel-top">
                                            <div className="daily-channel-icon">
                                                {channel.method === "CASH" ? (
                                                    <Banknote size={19} />
                                                ) : channel.method === "MPESA" ? (
                                                    <Smartphone size={19} />
                                                ) : channel.method === "CARD" ? (
                                                    <CreditCard size={19} />
                                                ) : (
                                                    <Wallet size={19} />
                                                )}
                                            </div>

                                            <div className="daily-channel-name">
                                                <strong>
                                                    {channelTitle(channel)}
                                                </strong>
                                                <span>Payment channel</span>
                                            </div>
                                        </div>

                                        <div className="daily-channel-lines">
                                            <div>
                                                <span>Opening balance</span>
                                                <strong>
                                                    {currency(channel.opening_balance)}
                                                </strong>
                                            </div>

                                            <div className="channel-positive">
                                                <span>Received</span>
                                                <strong>
                                                    +{currency(channel.total_received)}
                                                </strong>
                                            </div>

                                            <div className="channel-negative">
                                                <span>Refunds</span>
                                                <strong>
                                                    -{currency(channel.total_refunds)}
                                                </strong>
                                            </div>

                                            {Number(channel.total_expenses || 0) > 0 && (
                                                <div className="channel-negative">
                                                    <span>Expenses</span>
                                                    <strong>
                                                        -{currency(channel.total_expenses)}
                                                    </strong>
                                                </div>
                                            )}

                                            {Number(channel.total_change_given || 0) > 0 && (
                                                <div>
                                                    <span>Change given</span>
                                                    <strong>
                                                        {currency(channel.total_change_given)}
                                                    </strong>
                                                </div>
                                            )}
                                        </div>

                                        <div className="daily-channel-expected">
                                            <span>Expected balance</span>
                                            <strong>
                                                {currency(channel.expected_balance)}
                                            </strong>
                                        </div>
                                    </article>
                                ))}
                            </div>

                            {/* PENDING TRANSFERS */}
                            {pendingTransfers.length > 0 && (
                                <div className="daily-subsection">
                                    <div className="daily-subsection-heading">
                                        <div>
                                            <h3>Pending cash transfers</h3>
                                            <p>
                                                Transfers awaiting confirmation
                                                by the receiving cashier.
                                            </p>
                                        </div>

                                        <span className="daily-count-badge indigo-badge">
                                            {pendingTransfers.length}
                                        </span>
                                    </div>

                                    <div className="daily-action-grid">
                                        {pendingTransfers.map((transfer) => {
                                            const targetShift = activeShifts.find(
                                                (shift) =>
                                                    shift.id === transfer.target_shift_id
                                            );

                                            const canConfirm =
                                                targetShift?.user_id === user?.id ||
                                                isManager;

                                            return (
                                                <article
                                                    key={transfer.id}
                                                    className="daily-transfer-card"
                                                >
                                                    <div className="daily-transfer-top">
                                                        <ArrowLeftRight size={17} />
                                                        <span>Awaiting receipt</span>
                                                    </div>

                                                    <strong>
                                                        {currency(transfer.amount)}
                                                    </strong>

                                                    <p>
                                                        {transfer.reason ||
                                                            "No transfer reason provided"}
                                                    </p>

                                                    {canConfirm ? (
                                                        <button
                                                            type="button"
                                                            onClick={async () => {
                                                                const confirmed = window.confirm(
                                                                    `Confirm receipt of ${currency(
                                                                        transfer.amount
                                                                    )}?`
                                                                );

                                                                if (!confirmed) return;

                                                                try {
                                                                    await confirmTransfer(
                                                                        transfer.id
                                                                    );
                                                                    await fetchData(false);
                                                                } catch (transferError) {
                                                                    setError(
                                                                        extractErrorMessage(
                                                                            transferError,
                                                                            "Failed to confirm transfer."
                                                                        )
                                                                    );
                                                                }
                                                            }}
                                                            className="daily-action-button transfer-confirm-button"
                                                        >
                                                            Confirm receipt
                                                        </button>
                                                    ) : (
                                                        <span className="daily-waiting-text">
                                                            Waiting for receiving cashier
                                                        </span>
                                                    )}
                                                </article>
                                            );
                                        })}
                                    </div>
                                </div>
                            )}

                            {/* ACTIVE CASHIERS */}
                            <div className="daily-subsection">
                                <div className="daily-subsection-heading daily-cashier-heading">
                                    <div>
                                        <h3>Cashiers currently on shift</h3>
                                        <p>
                                            Individual cashier drawers operating
                                            under this branch's daily session.
                                        </p>
                                    </div>

                                    <div className="daily-cashier-heading-actions">
                                        <span className="daily-count-badge neutral-badge">
                                            {activeShifts.length}
                                        </span>

                                        {activeShifts.length >= 2 && (
                                            <button
                                                type="button"
                                                onClick={() =>
                                                    setTransferModalOpen(true)
                                                }
                                                className="daily-secondary-button"
                                            >
                                                <ArrowLeftRight size={15} />
                                                Transfer cash
                                            </button>
                                        )}
                                    </div>
                                </div>

                                {activeShifts.length === 0 ? (
                                    <div className="daily-empty-state">
                                        <Users size={25} />
                                        <strong>No active cashier shifts</strong>
                                        <span>
                                            Cashier shifts will appear here when
                                            staff start their shifts.
                                        </span>
                                    </div>
                                ) : (
                                    <div className="daily-cashier-grid">
                                        {activeShifts.map((shift) => (
                                            <article
                                                key={shift.id}
                                                className="daily-cashier-card"
                                            >
                                                <div className="daily-cashier-top">
                                                    <div className="daily-cashier-avatar">
                                                        {getShiftCashierName(shift)
                                                            .charAt(0)
                                                            .toUpperCase()}
                                                    </div>

                                                    <div className="daily-cashier-identity">
                                                        <strong>
                                                            {getShiftCashierName(shift)}
                                                        </strong>
                                                        <span>
                                                            <i />
                                                            On shift
                                                        </span>
                                                    </div>
                                                </div>

                                                <div className="daily-cashier-figures">
                                                    <div>
                                                        <span>Opening cash</span>
                                                        <strong>
                                                            {currency(shift.opening_cash)}
                                                        </strong>
                                                    </div>

                                                    <div>
                                                        <span>Expected cash</span>
                                                        <strong className="cashier-expected">
                                                            {shift.expected_cash !== null &&
                                                                shift.expected_cash !== undefined
                                                                ? currency(shift.expected_cash)
                                                                : "Not available"}
                                                        </strong>
                                                    </div>

                                                    <div>
                                                        <span>Started</span>
                                                        <strong>
                                                            {formatDateTime(
                                                                shift.opened_at,
                                                                "hh:mm a"
                                                            )}
                                                        </strong>
                                                    </div>
                                                </div>

                                                <div className="daily-cashier-actions">
                                                    <button
                                                        type="button"
                                                        onClick={() =>
                                                            setAdjustingShift(shift)
                                                        }
                                                        className="daily-cashier-adjust"
                                                    >
                                                        <PlusCircle size={14} />
                                                        Adjustment
                                                    </button>

                                                    <button
                                                        type="button"
                                                        onClick={() =>
                                                            setClosingShift({
                                                                shift,
                                                                expected:
                                                                    shift.expected_cash || "0",
                                                                mode: "force",
                                                            })
                                                        }
                                                        className="daily-cashier-close"
                                                    >
                                                        <LogOut size={14} />
                                                        Force close
                                                    </button>
                                                </div>
                                            </article>
                                        ))}
                                    </div>
                                )}
                            </div>

                            {/* CLOSE DAILY SESSION */}
                            <form
                                onSubmit={handleClose}
                                className="daily-close-form"
                            >
                                <div className="daily-close-form-heading">
                                    <div className="daily-close-icon">
                                        <CheckCircle2 size={20} />
                                    </div>

                                    <div>
                                        <h3>Close and reconcile daily session</h3>
                                        <p>
                                            Enter the actual balance counted
                                            for each enabled payment channel.
                                        </p>
                                    </div>
                                </div>

                                <div className="daily-closing-grid">
                                    {liveSummary.channel_summaries.map((channel) => {
                                        const key =
                                            `${channel.method}-${channel.detail_key}`;

                                        return (
                                            <div
                                                key={key}
                                                className="daily-form-field"
                                            >
                                                <label htmlFor={`actual-${key}`}>
                                                    {channelTitle(channel)} counted
                                                    balance
                                                </label>

                                                <span className="daily-field-hint">
                                                    Expected:{" "}
                                                    {currency(channel.expected_balance)}
                                                </span>

                                                <div className="daily-input-wrap">
                                                    <span>KES</span>
                                                    <input
                                                        id={`actual-${key}`}
                                                        required
                                                        min="0"
                                                        type="number"
                                                        step="0.01"
                                                        inputMode="decimal"
                                                        value={actualBalances[key] || ""}
                                                        onChange={(event) =>
                                                            handleActualBalanceChange(
                                                                key,
                                                                event.target.value
                                                            )
                                                        }
                                                        placeholder="0.00"
                                                    />
                                                </div>
                                            </div>
                                        );
                                    })}
                                </div>

                                <div className="daily-close-bottom">
                                    <div className="daily-form-field daily-notes-field">
                                        <label htmlFor="daily-session-notes">
                                            Closing notes
                                            <span>Optional</span>
                                        </label>

                                        <input
                                            id="daily-session-notes"
                                            type="text"
                                            value={notes}
                                            onChange={(event) =>
                                                setNotes(event.target.value)
                                            }
                                            maxLength={500}
                                            placeholder="Add any explanation about today's closing..."
                                        />
                                    </div>

                                    <button
                                        type="submit"
                                        disabled={isSubmitting}
                                        className="daily-primary-button daily-close-submit"
                                    >
                                        {isSubmitting ? (
                                            <Loader2
                                                size={18}
                                                className="daily-spin"
                                            />
                                        ) : (
                                            <CheckCircle2 size={18} />
                                        )}

                                        {isSubmitting
                                            ? "Processing..."
                                            : "Close session and reconcile"}
                                    </button>
                                </div>
                            </form>
                        </>
                    )}
                </section>
            )}

            {/* ==================================================
                OPEN SESSION
            ================================================== */}
            {!activeSession && !todayClosedSession && (
                <section className="daily-panel daily-open-panel">
                    <div className="daily-open-heading">
                        <div className="daily-open-icon">
                            <Wallet size={23} />
                        </div>

                        <div>
                            <span className="daily-open-label">
                                START OF BUSINESS DAY
                            </span>
                            <h2>Open today's daily session</h2>
                            <p>
                                Enter the opening balances for the payment
                                channels your branch uses.
                            </p>
                        </div>
                    </div>

                    <form
                        onSubmit={(event) => handleOpen(event, false)}
                        className="daily-open-form"
                    >
                        <div className="daily-opening-grid">
                            {displayChannels.map((channel) => (
                                <div
                                    key={channel.id}
                                    className="daily-form-field"
                                >
                                    <label htmlFor={`opening-${channel.id}`}>
                                        {channel.display_name || channelTitle(channel)}
                                        <span>Opening balance</span>
                                    </label>

                                    <div className="daily-input-wrap">
                                        <span>KES</span>
                                        <input
                                            id={`opening-${channel.id}`}
                                            type="number"
                                            min="0"
                                            step="0.01"
                                            inputMode="decimal"
                                            value={
                                                openingBalances[channel.id] || ""
                                            }
                                            onChange={(event) =>
                                                handleOpeningBalanceChange(
                                                    channel.id,
                                                    event.target.value
                                                )
                                            }
                                            placeholder="0.00"
                                        />
                                    </div>
                                </div>
                            ))}
                        </div>

                        <div className="daily-open-actions">
                            <button
                                type="submit"
                                disabled={isSubmitting}
                                className="daily-primary-button"
                            >
                                {isSubmitting ? (
                                    <Loader2
                                        size={18}
                                        className="daily-spin"
                                    />
                                ) : (
                                    <CheckCircle2 size={18} />
                                )}

                                {isSubmitting
                                    ? "Opening session..."
                                    : "Open session with balances"}
                            </button>

                            <button
                                type="button"
                                onClick={() => handleOpen(undefined, true)}
                                disabled={isSubmitting}
                                className="daily-secondary-button"
                            >
                                Open with zero balances
                            </button>
                        </div>
                    </form>
                </section>
            )}

            {/* ==================================================
                DAILY FINANCIAL SUMMARY
            ================================================== */}
            <section className="daily-financial-section">
                <div className="daily-section-title-row">
                    <div>
                        <div className="daily-section-kicker">
                            <TrendingUp size={15} />
                            FINANCIAL PERFORMANCE
                        </div>

                        <h2>Today's financial overview</h2>

                        <p>
                            Sales and payment figures recorded for{" "}
                            {format(new Date(), "MMMM d, yyyy")}.
                        </p>
                    </div>
                </div>

                {summaryError && (
                    <div className="daily-alert daily-alert-warning">
                        <AlertTriangle size={18} />
                        <p>{summaryError}</p>
                        <button
                            type="button"
                            onClick={() => fetchData(false)}
                            className="daily-alert-action"
                        >
                            Retry
                        </button>
                    </div>
                )}

                {summary ? (
                    <>
                        <div className="daily-financial-hero">
                            <div className="daily-hero-main">
                                <span>Total revenue today</span>
                                <strong>{currency(summary.total_revenue)}</strong>
                                <small>
                                    Gross profit: {currency(summary.gross_profit)}
                                </small>
                            </div>

                            <div className="daily-hero-side">
                                <div>
                                    <span>Total discounts</span>
                                    <strong>
                                        {currency(summary.total_discounts)}
                                    </strong>
                                </div>

                                <div>
                                    <span>Credit issued</span>
                                    <strong>
                                        {currency(summary.credit_issued)}
                                    </strong>
                                </div>
                            </div>
                        </div>

                        <div className="daily-metric-grid">
                            <article className="daily-metric-card">
                                <div className="daily-metric-icon metric-cash">
                                    <Banknote size={19} />
                                </div>
                                <span>Cash collected</span>
                                <strong>{currency(summary.cash_collected)}</strong>
                                <small>Cash payments received</small>
                            </article>

                            <article className="daily-metric-card">
                                <div className="daily-metric-icon metric-mpesa">
                                    <Smartphone size={19} />
                                </div>
                                <span>M-Pesa collected</span>
                                <strong>{currency(summary.mpesa_collected)}</strong>
                                <small>Mobile money payments</small>
                            </article>

                            <article className="daily-metric-card">
                                <div className="daily-metric-icon metric-card">
                                    <CreditCard size={19} />
                                </div>
                                <span>Card collected</span>
                                <strong>{currency(summary.card_collected)}</strong>
                                <small>Card payments</small>
                            </article>

                            <article className="daily-metric-card">
                                <div className="daily-metric-icon metric-bank">
                                    <Building2 size={19} />
                                </div>
                                <span>Bank collected</span>
                                <strong>{currency(summary.bank_collected)}</strong>
                                <small>Bank payments</small>
                            </article>
                        </div>

                        <div className="daily-financial-bottom-grid">
                            <article className="daily-breakdown-card">
                                <div className="daily-breakdown-heading">
                                    <div className="daily-breakdown-icon expense-icon">
                                        <TrendingUp size={18} />
                                    </div>
                                    <div>
                                        <h3>Daily adjustments</h3>
                                        <p>Returns and expenses recorded today</p>
                                    </div>
                                </div>

                                <div className="daily-breakdown-line">
                                    <span>Returns / refunds</span>
                                    <strong className="text-danger">
                                        {currency(summary.total_returns)}
                                    </strong>
                                </div>

                                <div className="daily-breakdown-line">
                                    <span>Operating expenses</span>
                                    <strong className="text-danger">
                                        {currency(summary.total_expenses)}
                                    </strong>
                                </div>

                                <div className="daily-breakdown-line">
                                    <span>Discounts</span>
                                    <strong>
                                        {currency(summary.total_discounts)}
                                    </strong>
                                </div>
                            </article>

                            <article className="daily-breakdown-card daily-drawer-card">
                                <div className="daily-breakdown-heading">
                                    <div className="daily-breakdown-icon drawer-icon">
                                        <Wallet size={18} />
                                    </div>
                                    <div>
                                        <h3>Expected cash in drawer</h3>
                                        <p>
                                            Reported cash position for the day
                                        </p>
                                    </div>
                                </div>

                                <strong className="daily-drawer-amount">
                                    {currency(summary.expected_cash_in_drawer)}
                                </strong>

                                <span className="daily-drawer-caption">
                                    Compare this figure with the session's
                                    channel reconciliation.
                                </span>
                            </article>
                        </div>
                    </>
                ) : (
                    !summaryError && (
                        <div className="daily-empty-state">
                            <TrendingUp size={25} />
                            <strong>No financial summary available</strong>
                            <span>
                                Daily financial figures will appear here when
                                the report is available.
                            </span>
                        </div>
                    )
                )}
            </section>

            {/* ==================================================
                SESSION HISTORY
            ================================================== */}
            <section className="daily-panel daily-history-panel">
                <div className="daily-history-heading">
                    <div>
                        <div className="daily-section-kicker">
                            <CalendarDays size={15} />
                            AUDIT TRAIL
                        </div>

                        <h2>Daily session history</h2>

                        <p>
                            Review opening balances, expected cash, counted
                            amounts and reconciliation variances.
                        </p>
                    </div>

                    <span className="daily-count-badge neutral-badge">
                        {sessions.length} records
                    </span>
                </div>

                {sessions.length === 0 ? (
                    <div className="daily-empty-state">
                        <CalendarDays size={25} />
                        <strong>No sessions recorded yet</strong>
                        <span>
                            Your daily session history will appear here.
                        </span>
                    </div>
                ) : (
                    <div className="daily-table-scroll">
                        <table className="daily-sessions-table">
                            <thead>
                                <tr>
                                    <th>Business date</th>
                                    <th>Status</th>
                                    <th>Opening cash</th>
                                    <th>Expected</th>
                                    <th>Counted</th>
                                    <th>Variance</th>
                                    <th>Notes</th>
                                </tr>
                            </thead>

                            <tbody>
                                {sessions.map((session) => {
                                    const variance = session.variance;
                                    const hasVariance =
                                        variance !== null &&
                                        variance !== undefined;

                                    return (
                                        <tr key={session.id}>
                                            <td>
                                                <strong>
                                                    {formatDateTime(
                                                        session.session_date,
                                                        "MMM d, yyyy"
                                                    )}
                                                </strong>
                                            </td>

                                            <td>
                                                <div className="daily-history-statuses">
                                                    <span
                                                        className={`daily-status-pill ${session.status === "OPEN"
                                                            ? "status-open"
                                                            : "status-closed"
                                                            }`}
                                                    >
                                                        {session.status}
                                                    </span>

                                                    {session.close_type === "AUTO" && (
                                                        <span className="daily-status-pill status-auto">
                                                            AUTO
                                                        </span>
                                                    )}

                                                    {(session.resumed_count ?? 0) > 0 && (
                                                        <span className="daily-resumed-tag">
                                                            Resumed ×
                                                            {session.resumed_count}
                                                        </span>
                                                    )}
                                                </div>
                                            </td>

                                            <td>
                                                {currency(session.opening_cash)}
                                            </td>

                                            <td>
                                                {session.expected_cash !== null
                                                    ? currency(session.expected_cash)
                                                    : "—"}
                                            </td>

                                            <td>
                                                {session.actual_cash !== null
                                                    ? currency(session.actual_cash)
                                                    : "—"}
                                            </td>

                                            <td>
                                                {hasVariance ? (
                                                    <strong
                                                        className={getVarianceClass(
                                                            variance
                                                        )}
                                                    >
                                                        {Number(variance) > 0
                                                            ? "+"
                                                            : ""}
                                                        {currency(variance)}
                                                    </strong>
                                                ) : (
                                                    "—"
                                                )}
                                            </td>
                                            <td>
                                                {hasVariance ? (
                                                    <strong
                                                        className={getVarianceClass(
                                                            variance
                                                        )}
                                                    >
                                                        {Number(variance) > 0
                                                            ? "+"
                                                            : ""}
                                                        {currency(variance)}
                                                    </strong>
                                                ) : (
                                                    "—"
                                                )}
                                            </td>

                                            <td
                                                title={session.notes || undefined}
                                                style={{
                                                    maxWidth: "260px",
                                                    whiteSpace: "normal",
                                                    wordBreak: "break-word",
                                                }}
                                            >
                                                {session.notes?.trim() ? session.notes : "—"}
                                            </td>
                                        </tr>
                                    );
                                })}
                            </tbody>
                        </table>
                    </div>
                )}
            </section>

            {/* ==================================================
                MODALS
            ================================================== */}

            {closingShift && (
                <CloseShiftModal
                    isOpen={!!closingShift}
                    onClose={() => setClosingShift(null)}
                    shift={closingShift.shift}
                    expectedCash={closingShift.expected}
                    mode={closingShift.mode}
                    onSuccess={afterMutation}
                />
            )}

            {reconcilingShift && (
                <ReconcileShiftModal
                    isOpen={!!reconcilingShift}
                    onClose={() => setReconcilingShift(null)}
                    shift={reconcilingShift}
                    onSuccess={afterMutation}
                />
            )}

            {approvingShift && (
                <ApproveShiftModal
                    isOpen={!!approvingShift}
                    onClose={() => setApprovingShift(null)}
                    shift={approvingShift}
                    onSuccess={afterMutation}
                />
            )}

            {transferModalOpen && user?.branch_id && (
                <CashTransferModal
                    isOpen={transferModalOpen}
                    onClose={() => setTransferModalOpen(false)}
                    branchId={user.branch_id}
                    activeShifts={activeShifts}
                    currentUserId={user.id}
                    onSuccess={(transfer: CashTransfer) => {
                        afterMutation();
                        console.info(
                            "Transfer created",
                            transfer.id,
                            "— awaiting confirmation"
                        );
                    }}
                />
            )}

            {adjustingShift && user?.branch_id && activeSession && (
                <CashAdjustmentModal
                    isOpen={!!adjustingShift}
                    onClose={() => setAdjustingShift(null)}
                    branchId={user.branch_id}
                    sessionId={activeSession.id}
                    shiftId={adjustingShift.id}
                    shift={adjustingShift}
                    allowedTypes={allowedAdjustmentTypes}
                    onSuccess={afterMutation}
                />
            )}
        </div>
    );
}
