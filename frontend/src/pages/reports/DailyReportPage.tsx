import { api, extractErrorMessage } from "@/lib/api";
import { useAuthStore } from "@/lib/auth";
import { format } from "date-fns";
import {
    AlertTriangle,
    ArrowLeftRight,
    CheckCircle2,
    Loader2,
    Lock,
    LogOut,
    PlusCircle,
    RefreshCw,
    ShieldCheck,
    TrendingUp,
    Users,
    Wallet
} from "lucide-react";
import { useCallback, useEffect, useState } from "react";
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

// ==========================================
// TYPES
// ==========================================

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
// COMPONENT
// ==========================================

export default function DailyReportPage() {
    const { user } = useAuthStore();

    // Session data
    const [sessions, setSessions] = useState<DailySession[]>([]);
    const [activeSession, setActiveSession] = useState<DailySession | null>(null);
    const [todayClosedSession, setTodayClosedSession] = useState<DailySession | null>(null);
    const [liveSummary, setLiveSummary] = useState<LiveSessionSummary | null>(null);
    const [summary, setSummary] = useState<DailySummary | null>(null);

    // Loading
    const [isLoading, setIsLoading] = useState(true);
    const [isRefreshing, setIsRefreshing] = useState(false);
    const [refreshNonce, setRefreshNonce] = useState(0);

    // Shifts
    const [activeShifts, setActiveShifts] = useState<CashierShift[]>([]);
    const [unreconciledShifts, setUnreconciledShifts] = useState<CashierShift[]>([]);
    const [pendingApprovalShifts, setPendingApprovalShifts] = useState<CashierShift[]>([]);
    const [pendingTransfers, setPendingTransfers] = useState<CashTransfer[]>([]);

    // Modals
    const [closingShift, setClosingShift] = useState<{
        shift: CashierShift;
        expected: string;
        mode: "self" | "force";
    } | null>(null);
    const [reconcilingShift, setReconcilingShift] = useState<CashierShift | null>(null);
    const [approvingShift, setApprovingShift] = useState<CashierShift | null>(null);
    const [transferModalOpen, setTransferModalOpen] = useState(false);
    const [adjustingShift, setAdjustingShift] = useState<CashierShift | null>(null);

    // Branch channel config
    const { channels: allBranchChannels } = useBranchMpesaChannels(user?.branch_id);
    const activeChannels = allBranchChannels.filter((c) => c.enabled);
    const displayChannels = [
        { method: "CASH", detail: null, display_name: "Cash", id: "cash" },
        ...activeChannels.map((c) => ({
            method: c.method,
            detail: c.detail,
            display_name: c.display_name,
            id: c.id,
        })),
    ];

    // Session open/close form
    const [openingBalances, setOpeningBalances] = useState<Record<string, string>>({});
    const [actualBalances, setActualBalances] = useState<Record<string, string>>({});
    const [notes, setNotes] = useState("");
    const [isSubmitting, setIsSubmitting] = useState(false);
    const [error, setError] = useState<string | null>(null);

    const today = format(new Date(), "yyyy-MM-dd");

    // ==========================================
    // DATA FETCHING
    // ==========================================

    const fetchData = useCallback(
        async (showLoader = true) => {
            if (showLoader) setIsLoading(true);
            else setIsRefreshing(true);

            try {
                // 1. Sessions
                const sessionsRes = await api.get("/daily-sessions");
                setSessions(sessionsRes.data);
                const openSession = sessionsRes.data.find(
                    (s: DailySession) => s.status === "OPEN" && s.session_date === today
                );
                setActiveSession(openSession || null);

                const closedToday = sessionsRes.data.find(
                    (s: DailySession) =>
                        s.session_date === today &&
                        s.status === "CLOSED" &&
                        s.close_type !== "AUTO"
                );
                setTodayClosedSession(openSession ? null : closedToday || null);

                // 2. Live summary
                if (openSession) {
                    const liveRes = await api.get(`/daily-sessions/${openSession.id}/live-summary`);
                    setLiveSummary(liveRes.data);
                } else {
                    setLiveSummary(null);
                }

                // 3. Shifts & Transfers
                if (user?.branch_id) {
                    const [activeRes, unreconciledRes, pendingRes, transfersRes] =
                        await Promise.allSettled([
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

                    // Active: enrich with expected_cash in parallel
                    if (activeRes.status === "fulfilled") {
                        const shifts = activeRes.value;
                        const enriched = await Promise.all(
                            shifts.map(async (s) => {
                                try {
                                    const detail = await getShiftDetail(s.id);
                                    return { ...s, expected_cash: detail.expected_cash };
                                } catch {
                                    return s;
                                }
                            })
                        );
                        setActiveShifts(enriched);
                    } else {
                        setActiveShifts([]);
                    }

                    // Unreconciled
                    if (unreconciledRes.status === "fulfilled") {
                        setUnreconciledShifts(unreconciledRes.value.data);
                    } else {
                        setUnreconciledShifts([]);
                        console.warn("Failed to load unreconciled shifts:", unreconciledRes.reason);
                    }

                    // Pending approval
                    if (pendingRes.status === "fulfilled") {
                        setPendingApprovalShifts(pendingRes.value.data);
                    } else {
                        setPendingApprovalShifts([]);
                        console.warn("Failed to load pending-approval shifts:", pendingRes.reason);
                    }

                    // Pending transfers
                    if (transfersRes.status === "fulfilled") {
                        setPendingTransfers(transfersRes.value.data);
                    } else {
                        setPendingTransfers([]);
                        console.warn("Failed to load pending transfers:", transfersRes.reason);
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
                } catch (err) {
                    console.warn("Could not load daily summary.", err);
                }
            } catch (err) {
                console.error("Failed to fetch data", err);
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
        setRefreshNonce((n) => n + 1);
    }, []);

    // ==========================================
    // SESSION OPEN / CLOSE
    // ==========================================

    const handleOpen = async (e: React.FormEvent, isZero = false) => {
        e.preventDefault();
        if (!user?.branch_id) {
            setError("You must be assigned to a branch.");
            return;
        }
        setError(null);
        setIsSubmitting(true);
        try {
            if (isZero) {
                await api.post("/daily-sessions/open", {
                    branch_id: user.branch_id,
                    open_with_zero_balances: true,
                });
            } else {
                const channelsArray = displayChannels.map((ch) => ({
                    method: ch.method,
                    detail: ch.detail,
                    opening_balance: Number(openingBalances[ch.id] || 0),
                }));
                await api.post("/daily-sessions/open", {
                    branch_id: user.branch_id,
                    channels: channelsArray,
                });
            }
            setOpeningBalances({});
            await fetchData();
        } catch (err) {
            setError(extractErrorMessage(err, "Failed to open session"));
        } finally {
            setIsSubmitting(false);
        }
    };

    const handleClose = async (e: React.FormEvent) => {
        e.preventDefault();
        if (!activeSession || !liveSummary) return;
        setError(null);
        setIsSubmitting(true);
        try {
            const closingChannels = liveSummary.channel_summaries.map((cs) => ({
                method: cs.method,
                detail: cs.detail,
                actual_balance: Number(actualBalances[`${cs.method}-${cs.detail_key}`] || 0),
            }));
            await api.post(`/daily-sessions/${activeSession.id}/close`, {
                closing_channels: closingChannels,
                notes,
            });
            setActualBalances({});
            setNotes("");
            await fetchData();
        } catch (err) {
            setError(extractErrorMessage(err, "Failed to close session"));
        } finally {
            setIsSubmitting(false);
        }
    };

    const handleResume = async () => {
        if (!todayClosedSession) return;
        setError(null);
        setIsSubmitting(true);
        try {
            await api.post(`/daily-sessions/${todayClosedSession.id}/resume`);
            await fetchData();
        } catch (err) {
            setError(extractErrorMessage(err, "Failed to resume session"));
        } finally {
            setIsSubmitting(false);
        }
    };

    const handleBalanceChange = (id: string, value: string) => {
        setOpeningBalances((prev) => ({ ...prev, [id]: value }));
    };

    // ==========================================
    // RENDER HELPERS
    // ==========================================

    const isManager =
        user?.role === "OWNER" ||
        user?.role === "MANAGER" ||
        user?.role === "SUPER_ADMIN";

    // A cashier can record PETTY_CASH; managers can do all types
    const allowedAdjustmentTypes: AdjustmentType[] = isManager
        ? ["PETTY_CASH", "BANK_DEPOSIT", "OWNER_DRAW", "CASH_INJECTION", "OTHER"]
        : ["PETTY_CASH"];

    if (isLoading) {
        return (
            <div style={{ display: "flex", justifyContent: "center", padding: "3rem" }}>
                <Loader2 className="animate-spin" color="#2563eb" />
            </div>
        );
    }

    return (
        <div className="daily-page-container">
            {/* HEADER */}
            <div
                className="page-header"
                style={{ display: "flex", justifyContent: "space-between", alignItems: "flex-end" }}
            >
                <div>
                    <h1>Daily Financial Intelligence</h1>
                    <p>Reconcile your payment channels and view the day's financial breakdown.</p>
                </div>
                <button
                    onClick={() => fetchData(false)}
                    disabled={isRefreshing}
                    className="flex items-center gap-2 px-3 py-2 text-sm bg-white border border-slate-300 rounded shadow-sm hover:bg-slate-50 text-slate-700"
                >
                    <RefreshCw size={16} className={isRefreshing ? "animate-spin" : ""} />
                    {isRefreshing ? "Refreshing..." : "Refresh Dashboard"}
                </button>
            </div>

            {error && (
                <div className="error-banner">
                    <AlertTriangle size={16} />
                    {error}
                </div>
            )}

            {/* ============================================
          UNRECONCILED AUTO-CLOSED SHIFTS
          ============================================ */}
            {unreconciledShifts.length > 0 && (
                <div className="fin-card" style={{ marginBottom: "1.5rem", border: "2px solid #fbbf24" }}>
                    <div className="flex items-center gap-2 mb-3">
                        <AlertTriangle size={20} className="text-amber-600" />
                        <h3 style={{ margin: 0, color: "#b45309", textTransform: "none" }}>
                            Unreconciled Shifts ({unreconciledShifts.length})
                        </h3>
                    </div>
                    <p className="text-sm text-amber-800 mb-4">
                        These shifts were auto-closed by the midnight scheduler without a physical count. Reconcile them to complete the audit trail.
                    </p>
                    <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-3">
                        {unreconciledShifts.map((s) => (
                            <div key={s.id} className="p-3 border border-amber-200 rounded-lg bg-amber-50">
                                <div className="flex justify-between text-xs text-amber-900 mb-2">
                                    <span>Auto-closed</span>
                                    <span>{s.closed_at ? format(new Date(s.closed_at), "MMM d, hh:mm a") : "—"}</span>
                                </div>
                                <div className="flex justify-between text-sm mb-3">
                                    <span className="text-slate-700">Expected</span>
                                    <span className="font-bold text-amber-900">
                                        KES {Number(s.expected_cash || 0).toLocaleString()}
                                    </span>
                                </div>
                                <button
                                    onClick={() => setReconcilingShift(s)}
                                    className="w-full text-xs font-bold text-amber-700 border border-amber-300 rounded py-1.5 hover:bg-amber-100"
                                >
                                    Reconcile Now
                                </button>
                            </div>
                        ))}
                    </div>
                </div>
            )}

            {/* ============================================
          PENDING APPROVALS
          ============================================ */}
            {pendingApprovalShifts.length > 0 && (
                <div className="fin-card" style={{ marginBottom: "1.5rem", border: "2px solid #93c5fd" }}>
                    <div className="flex items-center gap-2 mb-3">
                        <ShieldCheck size={20} className="text-blue-600" />
                        <h3 style={{ margin: 0, color: "#1e40af", textTransform: "none" }}>
                            Pending Approvals ({pendingApprovalShifts.length})
                        </h3>
                    </div>
                    <p className="text-sm text-blue-800 mb-4">
                        These shifts closed with a discrepancy. Review and approve or flag for investigation.
                    </p>
                    <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-3">
                        {pendingApprovalShifts.map((s) => {
                            const variance = Number(s.variance || 0);
                            return (
                                <div key={s.id} className="p-3 border border-blue-200 rounded-lg bg-blue-50">
                                    <div className="flex justify-between text-xs text-blue-900 mb-2">
                                        <span>Variance</span>
                                        <span className={variance < 0 ? "text-red-700 font-bold" : "text-blue-700 font-bold"}>
                                            {variance > 0 ? "+" : ""}KES {variance.toLocaleString()}
                                        </span>
                                    </div>
                                    <div className="flex justify-between text-sm mb-3">
                                        <span className="text-slate-700">Closed by</span>
                                        <span className="font-medium text-slate-800">
                                            {s.closed_at ? format(new Date(s.closed_at), "MMM d, hh:mm a") : "—"}
                                        </span>
                                    </div>
                                    <button
                                        onClick={() => setApprovingShift(s)}
                                        className="w-full text-xs font-bold text-blue-700 border border-blue-300 rounded py-1.5 hover:bg-blue-100"
                                    >
                                        Review & Approve
                                    </button>
                                </div>
                            );
                        })}
                    </div>
                </div>
            )}

            {/* RESUME SESSION CARD */}
            {!activeSession && todayClosedSession && (
                <div className="fin-card" style={{ marginBottom: "2rem", border: "2px solid #fbbf24" }}>
                    <h3 style={{ margin: 0, color: "#b45309", textTransform: "none", marginBottom: "1rem" }}>
                        Session Closed Earlier Today
                    </h3>
                    <p style={{ color: "#78350f", marginBottom: "1rem", fontSize: "0.9rem" }}>
                        Your session was closed at{" "}
                        {todayClosedSession.closed_at
                            ? format(new Date(todayClosedSession.closed_at), "hh:mm a")
                            : "an unknown time"}
                        . If the business is still operating, you can resume it instead of opening a new one.
                    </p>
                    <button
                        onClick={handleResume}
                        disabled={isSubmitting}
                        className="btn btn-green"
                        style={{
                            padding: "0.6rem 1.2rem",
                            background: "#16a34a",
                            color: "white",
                            borderRadius: "8px",
                            fontWeight: 600,
                            border: "none",
                            cursor: "pointer",
                        }}
                    >
                        {isSubmitting ? "Resuming..." : "Resume Session"}
                    </button>
                </div>
            )}

            {/* ============================================
          ACTIVE SESSION
          ============================================ */}
            {activeSession && liveSummary ? (
                <div className="fin-card" style={{ marginBottom: "2rem", border: "2px solid #bfdbfe" }}>
                    <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: "1.5rem" }}>
                        <h3 style={{ margin: 0, color: "#1e40af", textTransform: "none", display: "flex", alignItems: "center", gap: "8px" }}>
                            <Lock size={20} /> Session Active for {format(new Date(), "MMMM d, yyyy")}
                        </h3>
                        {(activeSession.resumed_count ?? 0) > 0 && (
                            <span className="text-xs font-bold text-amber-600">
                                Resumed ×{activeSession.resumed_count}
                            </span>
                        )}
                    </div>

                    {/* LIVE SUMMARY GRID */}
                    <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-4 mb-6">
                        {liveSummary.channel_summaries.map((ch) => (
                            <div key={`${ch.method}-${ch.detail_key}`} className="p-4 border border-slate-200 rounded-lg bg-slate-50">
                                <div className="flex justify-between items-center mb-3">
                                    <span className="font-semibold text-slate-800">
                                        {ch.method} {ch.detail && `(${ch.detail})`}
                                    </span>
                                    <span className="text-xs text-slate-500 font-mono">
                                        Exp: KES {Number(ch.expected_balance).toLocaleString()}
                                    </span>
                                </div>
                                <div className="space-y-1 text-sm text-slate-600">
                                    <div className="flex justify-between"><span>Opening</span><span>KES {Number(ch.opening_balance).toLocaleString()}</span></div>
                                    <div className="flex justify-between text-green-700"><span>+ Received</span><span>KES {Number(ch.total_received).toLocaleString()}</span></div>
                                    <div className="flex justify-between text-red-700"><span>- Refunds</span><span>KES {Number(ch.total_refunds).toLocaleString()}</span></div>
                                    {Number(ch.total_expenses) > 0 && (
                                        <div className="flex justify-between text-red-700"><span>- Expenses</span><span>KES {Number(ch.total_expenses).toLocaleString()}</span></div>
                                    )}
                                </div>
                                <div className="mt-3 pt-3 border-t border-slate-300 flex justify-between items-center">
                                    <span className="font-bold text-slate-800">Expected</span>
                                    <span className="font-bold text-blue-700 text-lg">KES {Number(ch.expected_balance).toLocaleString()}</span>
                                </div>
                            </div>
                        ))}
                    </div>

                    {/* PENDING TRANSFERS */}
                    {pendingTransfers.length > 0 && (
                        <div className="border-t border-slate-200 pt-6 mb-6">
                            <div className="flex items-center gap-2 mb-3">
                                <ArrowLeftRight size={18} className="text-indigo-600" />
                                <h4 className="font-semibold text-slate-800">
                                    Pending Cash Transfers ({pendingTransfers.length})
                                </h4>
                            </div>
                            <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-3">
                                {pendingTransfers.map((t) => (
                                    <div key={t.id} className="p-3 border border-indigo-200 rounded-lg bg-indigo-50 flex flex-col gap-2">
                                        <div className="flex justify-between items-center text-xs font-bold text-indigo-900">
                                            <span>Pending Transfer</span>
                                            <span className="text-sm">KES {Number(t.amount).toLocaleString()}</span>
                                        </div>
                                        <div className="text-xs text-indigo-700">
                                            {t.reason || "No reason provided"}
                                        </div>
                                        {(activeShifts.find(s => s.id === t.target_shift_id)?.user_id === user?.id || isManager) ? (
                                            <button
                                                onClick={async () => {
                                                    if (window.confirm(`Confirm receipt of KES ${Number(t.amount).toLocaleString()}?`)) {
                                                        try {
                                                            await confirmTransfer(t.id);
                                                            await fetchData(false);
                                                        } catch (err) {
                                                            alert(extractErrorMessage(err, "Failed to confirm transfer"));
                                                        }
                                                    }
                                                }}
                                                className="w-full mt-1 text-xs font-bold text-white bg-indigo-600 rounded py-1.5 hover:bg-indigo-700"
                                            >
                                                Confirm Receipt
                                            </button>
                                        ) : (
                                            <div className="text-[10px] text-indigo-500 italic mt-1 text-center">
                                                Waiting for target cashier to confirm...
                                            </div>
                                        )}
                                    </div>
                                ))}
                            </div>
                        </div>
                    )}

                    {/* ACTIVE SHIFTS */}
                    <div className="border-t border-slate-200 pt-6 mb-6">
                        <div className="flex items-center justify-between mb-3">
                            <div className="flex items-center gap-2">
                                <Users size={18} className="text-blue-600" />
                                <h4 className="font-semibold text-slate-800">
                                    Cashiers On Shift {activeShifts.length > 0 && `(${activeShifts.length})`}
                                </h4>
                            </div>
                            {activeShifts.length >= 2 && (
                                <button
                                    onClick={() => setTransferModalOpen(true)}
                                    className="flex items-center gap-1.5 text-xs font-bold text-indigo-700 border border-indigo-300 bg-indigo-50 rounded px-2.5 py-1.5 hover:bg-indigo-100"
                                >
                                    <ArrowLeftRight size={14} />
                                    Transfer Cash
                                </button>
                            )}
                        </div>

                        {activeShifts.length === 0 ? (
                            <div className="rounded-lg border border-dashed border-slate-300 bg-slate-50 px-4 py-6 text-center text-sm text-slate-500">
                                No cashiers currently on shift for this branch.
                            </div>
                        ) : (
                            <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-3">
                                {activeShifts.map((s) => (
                                    <div key={s.id} className="p-3 border border-slate-200 rounded-lg bg-white flex flex-col gap-2">
                                        <div className="flex items-center justify-between">
                                            <span className="text-xs font-bold text-slate-700">
                                                {getShiftCashierName(s)}
                                            </span>
                                            <span className="w-2 h-2 rounded-full bg-green-500 animate-pulse" />
                                        </div>
                                        <div className="text-sm text-slate-600">
                                            <div className="flex justify-between">
                                                <span>Opening</span>
                                                <span className="font-mono">KES {Number(s.opening_cash).toLocaleString()}</span>
                                            </div>
                                            <div className="flex justify-between">
                                                <span>Expected</span>
                                                <span className="font-mono font-bold text-blue-700">
                                                    {s.expected_cash ? `KES ${Number(s.expected_cash).toLocaleString()}` : "—"}
                                                </span>
                                            </div>
                                            <div className="flex justify-between text-xs text-slate-400 mt-1">
                                                <span>Opened</span>
                                                <span>{format(new Date(s.opened_at), "hh:mm a")}</span>
                                            </div>
                                        </div>
                                        <div className="flex flex-col gap-1.5">
                                            <button
                                                onClick={() =>
                                                    setAdjustingShift(s)
                                                }
                                                className="w-full text-xs font-bold text-blue-700 border border-blue-200 rounded py-1 hover:bg-blue-50 flex items-center justify-center gap-1"
                                            >
                                                <PlusCircle size={12} /> Record Adjustment
                                            </button>
                                            <button
                                                onClick={() =>
                                                    setClosingShift({
                                                        shift: s,
                                                        expected: s.expected_cash || "0",
                                                        mode: "force",
                                                    })
                                                }
                                                className="w-full text-xs font-bold text-red-600 border border-red-200 rounded py-1 hover:bg-red-50 flex items-center justify-center gap-1"
                                            >
                                                <LogOut size={12} /> Force Close
                                            </button>
                                        </div>
                                    </div>
                                ))}
                            </div>
                        )}
                    </div>

                    {/* CLOSE SESSION FORM */}
                    <form onSubmit={handleClose} className="grid grid-cols-1 md:grid-cols-2 gap-6 border-t border-slate-200 pt-6">
                        <div className="space-y-4">
                            <h4 className="font-semibold text-slate-800">Enter Actual Closing Balances</h4>
                            {liveSummary.channel_summaries.map((ch) => {
                                const key = `${ch.method}-${ch.detail_key}`;
                                return (
                                    <div key={key}>
                                        <label className="block text-sm font-medium text-slate-700 mb-1">
                                            {ch.method} {ch.detail && `(${ch.detail})`} Counted
                                        </label>
                                        <input
                                            required
                                            type="number"
                                            step="0.01"
                                            value={actualBalances[key] || ""}
                                            onChange={(e) => setActualBalances({ ...actualBalances, [key]: e.target.value })}
                                            placeholder={`Expected: ${ch.expected_balance}`}
                                            className="w-full rounded-md border border-slate-300 px-3 py-2 text-sm focus:ring-2 focus:ring-blue-500"
                                        />
                                    </div>
                                );
                            })}
                            <div>
                                <label className="block text-sm font-medium text-slate-700 mb-1">Notes (optional)</label>
                                <input
                                    type="text"
                                    value={notes}
                                    onChange={(e) => setNotes(e.target.value)}
                                    placeholder="e.g. KES 500 left for change"
                                    className="w-full rounded-md border border-slate-300 px-3 py-2 text-sm focus:ring-2 focus:ring-blue-500"
                                />
                            </div>
                        </div>
                        <div className="flex flex-col justify-end">
                            <button
                                type="submit"
                                disabled={isSubmitting}
                                className="w-full py-3 bg-blue-600 hover:bg-blue-700 text-white rounded-lg font-semibold flex items-center justify-center gap-2 transition-colors disabled:opacity-50"
                            >
                                {isSubmitting ? <Loader2 size={18} className="animate-spin" /> : <CheckCircle2 size={18} />}
                                {isSubmitting ? "Processing..." : "Close Session & Reconcile"}
                            </button>
                        </div>
                    </form>
                </div>
            ) : !activeSession && !todayClosedSession ? (
                // OPEN SESSION FORM
                <div className="fin-card" style={{ marginBottom: "2rem", border: "2px solid #bbf7d0" }}>
                    <h3 style={{ margin: 0, color: "#166534", textTransform: "none", marginBottom: "1.5rem" }}>
                        Start Your Day
                    </h3>
                    <form onSubmit={(e) => handleOpen(e, false)} className="space-y-4">
                        <div className="grid grid-cols-1 sm:grid-cols-2 md:grid-cols-3 gap-4">
                            {displayChannels.map((ch) => (
                                <div key={ch.id}>
                                    <label className="block text-sm font-medium text-slate-700 mb-1">
                                        {ch.method} {ch.detail && `(${ch.detail})`} Opening
                                    </label>
                                    <input
                                        type="number"
                                        step="0.01"
                                        value={openingBalances[ch.id] || ""}
                                        onChange={(e) => handleBalanceChange(ch.id, e.target.value)}
                                        placeholder="0.00"
                                        className="w-full rounded-md border border-slate-300 px-3 py-2 text-sm focus:ring-2 focus:ring-green-500"
                                    />
                                </div>
                            ))}
                        </div>
                        <div className="flex flex-col sm:flex-row gap-3 pt-2">
                            <button
                                type="submit"
                                disabled={isSubmitting}
                                className="px-6 py-2.5 bg-green-600 hover:bg-green-700 text-white rounded-lg font-semibold transition-colors disabled:opacity-50"
                            >
                                {isSubmitting ? "Opening..." : "Open Session with Balances"}
                            </button>
                            <button
                                type="button"
                                onClick={(e) => handleOpen(e, true)}
                                disabled={isSubmitting}
                                className="px-6 py-2.5 bg-white border border-slate-300 text-slate-700 hover:bg-slate-50 rounded-lg font-semibold transition-colors disabled:opacity-50"
                            >
                                Open with Zero Balances
                            </button>
                        </div>
                    </form>
                </div>
            ) : null}

            {/* ============================================
          FINANCIAL INTELLIGENCE GRID
          ============================================ */}
            {summary && (
                <div className="financial-grid">
                    <div className="fin-hero">
                        <div>
                            <h2>Total Revenue Today</h2>
                            <div className="hero-amount">
                                KES {Number(summary.total_revenue).toLocaleString(undefined, { minimumFractionDigits: 2 })}
                            </div>
                        </div>
                        <div className="hero-stats">
                            <div className="stat-item">
                                <p>Gross Profit</p>
                                <strong>KES {Number(summary.gross_profit).toLocaleString()}</strong>
                            </div>
                            <div className="stat-item">
                                <p>Total Discounts</p>
                                <strong>KES {Number(summary.total_discounts).toLocaleString()}</strong>
                            </div>
                        </div>
                    </div>

                    <div className="fin-card">
                        <h3><Wallet size={16} /> Tender Breakdown</h3>
                        <div className="fin-row">
                            <span className="fin-label">Cash Collected</span>
                            <span className="fin-value success">KES {Number(summary.cash_collected).toLocaleString()}</span>
                        </div>
                        <div className="fin-row">
                            <span className="fin-label">M-Pesa Collected</span>
                            <span className="fin-value primary">KES {Number(summary.mpesa_collected).toLocaleString()}</span>
                        </div>
                        <div className="fin-row">
                            <span className="fin-label">Credit Issued (On Account)</span>
                            <span className="fin-value danger">KES {Number(summary.credit_issued).toLocaleString()}</span>
                        </div>
                    </div>

                    <div className="fin-card">
                        <h3><TrendingUp size={16} /> Adjustments</h3>
                        <div className="fin-row">
                            <span className="fin-label">Total Returns / Refunds</span>
                            <span className="fin-value danger">KES {Number(summary.total_returns).toLocaleString()}</span>
                        </div>
                        <div className="fin-row">
                            <span className="fin-label">Total Expenses</span>
                            <span className="fin-value danger">KES {Number(summary.total_expenses).toLocaleString()}</span>
                        </div>
                        <div className="fin-row" style={{ borderTop: "2px solid #e2e8f0", marginTop: "0.5rem", paddingTop: "1rem" }}>
                            <span className="fin-label" style={{ fontWeight: 600 }}>Expected Cash in Drawer</span>
                            <span className="fin-value primary" style={{ fontSize: "1.2rem" }}>
                                KES {Number(summary.expected_cash_in_drawer).toLocaleString()}
                            </span>
                        </div>
                    </div>
                </div>
            )}

            {/* SESSION HISTORY */}
            <div className="sessions-panel">
                <div className="sessions-header">
                    <h3>Session History</h3>
                </div>
                <table className="sessions-table">
                    <thead>
                        <tr>
                            <th>Date</th>
                            <th>Status</th>
                            <th>Opening</th>
                            <th>Expected</th>
                            <th>Counted</th>
                            <th>Variance</th>
                        </tr>
                    </thead>
                    <tbody>
                        {sessions.length === 0 ? (
                            <tr>
                                <td colSpan={6} style={{ textAlign: "center", padding: "2rem", color: "#94a3b8" }}>
                                    No sessions recorded yet.
                                </td>
                            </tr>
                        ) : (
                            sessions.map((s) => (
                                <tr key={s.id}>
                                    <td style={{ fontWeight: 500 }}>{format(new Date(s.session_date), "MMM d, yyyy")}</td>
                                    <td>
                                        <span className={`status-badge ${s.status.toLowerCase()}`}>{s.status}</span>
                                        {s.close_type === "AUTO" && (
                                            <span
                                                className="status-badge ml-1"
                                                style={{
                                                    background: "#fef3c7",
                                                    color: "#92400e",
                                                    padding: "2px 8px",
                                                    borderRadius: "9999px",
                                                    fontSize: "0.7rem",
                                                    fontWeight: 600,
                                                    marginLeft: "4px",
                                                }}
                                            >
                                                AUTO
                                            </span>
                                        )}
                                        {(s.resumed_count ?? 0) > 0 && (
                                            <span style={{ marginLeft: "6px", fontSize: "0.7rem", color: "#b45309", fontWeight: 600 }}>
                                                ×{s.resumed_count}
                                            </span>
                                        )}
                                    </td>
                                    <td>KES {Number(s.opening_cash).toLocaleString()}</td>
                                    <td>{s.expected_cash ? `KES ${Number(s.expected_cash).toLocaleString()}` : "—"}</td>
                                    <td>{s.actual_cash ? `KES ${Number(s.actual_cash).toLocaleString()}` : "—"}</td>
                                    <td>
                                        {s.variance ? (
                                            <span
                                                style={{
                                                    fontWeight: 600,
                                                    color:
                                                        Number(s.variance) === 0
                                                            ? "#16a34a"
                                                            : Number(s.variance) > 0
                                                                ? "#2563eb"
                                                                : "#dc2626",
                                                }}
                                            >
                                                {Number(s.variance) > 0 ? "+" : ""}
                                                {Number(s.variance).toLocaleString()}
                                            </span>
                                        ) : (
                                            "—"
                                        )}
                                    </td>
                                </tr>
                            ))
                        )}
                    </tbody>
                </table>
            </div>

            {/* ============================================
          MODALS
          ============================================ */}

            {/* Close shift (self or force) */}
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

            {/* Reconcile auto-closed */}
            {reconcilingShift && (
                <ReconcileShiftModal
                    isOpen={!!reconcilingShift}
                    onClose={() => setReconcilingShift(null)}
                    shift={reconcilingShift}
                    onSuccess={afterMutation}
                />
            )}

            {/* Approve pending */}
            {approvingShift && (
                <ApproveShiftModal
                    isOpen={!!approvingShift}
                    onClose={() => setApprovingShift(null)}
                    shift={approvingShift}
                    onSuccess={afterMutation}
                />
            )}

            {/* Transfer between drawers */}
            {transferModalOpen && user?.branch_id && (
                <CashTransferModal
                    isOpen={transferModalOpen}
                    onClose={() => setTransferModalOpen(false)}
                    branchId={user.branch_id}
                    activeShifts={activeShifts}
                    currentUserId={user.id}
                    onSuccess={(t: CashTransfer) => {
                        afterMutation();
                        console.info("Transfer created", t.id, "— awaiting confirmation");
                    }}
                />
            )}

            {/* Cash adjustment */}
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