import { api } from "@/lib/api";
import {
    AlertTriangle,
    BadgeCheck,
    CalendarClock,
    CheckCircle2,
    Clock,
    Copy,
    CreditCard,
    History,
    Loader2,
    RefreshCw,
    RotateCcw,
    Send,
    ShieldAlert,
    X,
} from "lucide-react";
import { useCallback, useEffect, useState } from "react";
import "./BillingPage.css";

function money(value: number | string | null | undefined): string {
    return `Ksh ${Number(value || 0).toLocaleString("en-KE", {
        minimumFractionDigits: 0,
        maximumFractionDigits: 2,
    })}`;
}

function formatDate(value: string | null | undefined): string {
    if (!value) return "—";
    return new Date(value).toLocaleDateString("en-GB", {
        day: "2-digit",
        month: "short",
        year: "numeric",
    });
}

function stateLabel(state: string | undefined): string {
    const map: Record<string, string> = {
        ACTIVE: "Active",
        EXPIRING_SOON: "Expiring Soon",
        GRACE: "Grace Period",
        LOCKED: "Locked",
        TRIAL: "Trial",
        TRIAL_EXPIRING_SOON: "Trial Expiring Soon",
        TRIAL_EXPIRED: "Trial Expired",
        CANCELLED: "Cancelled",
    };
    return map[state || ""] || state || "Unknown";
}

function stateTone(state: string | undefined): string {
    if (state === "ACTIVE" || state === "TRIAL") return "good";
    if (state === "EXPIRING_SOON" || state === "TRIAL_EXPIRING_SOON" || state === "GRACE") return "warn";
    if (state === "CANCELLED" || state === "LOCKED") return "bad";
    return "neutral";
}

function paymentStatusLabel(status: string | undefined): string {
    const map: Record<string, string> = {
        AWAITING_PAYMENT: "Awaiting Payment",
        PENDING_REVIEW: "Under Review",
        RECEIVED: "Received",
        REJECTED: "Rejected",
    };
    return map[status || ""] || status || "—";
}

function paymentStatusTone(status: string | undefined): string {
    if (status === "RECEIVED") return "good";
    if (status === "PENDING_REVIEW") return "warn";
    if (status === "REJECTED") return "bad";
    return "neutral";
}

type BillingData = {
    status: any;
    current_subscription: any;
    pending_request: any;
    instructions: any;
    history: any[];
};

export default function BillingPage() {
    const [data, setData] = useState<BillingData | null>(null);
    const [loading, setLoading] = useState(true);
    const [error, setError] = useState<string | null>(null);
    const [success, setSuccess] = useState<string | null>(null);

    const [amountPaid, setAmountPaid] = useState("");
    const [paymentReference, setPaymentReference] = useState("");
    const [submitting, setSubmitting] = useState(false);

    const load = useCallback(async () => {
        setLoading(true);
        setError(null);
        try {
            const res = await api.get("/subscriptions/my/billing-page");
            setData(res.data);
            if (res.data?.pending_request?.expected_amount && !amountPaid) {
                setAmountPaid(String(res.data.pending_request.expected_amount));
            }
        } catch (err: any) {
            setError(err.response?.data?.detail || "Unable to load billing information.");
        } finally {
            setLoading(false);
        }
    }, []);

    useEffect(() => {
        load();
    }, [load]);

    useEffect(() => {
        if (!success) return;
        const t = setTimeout(() => setSuccess(null), 4000);
        return () => clearTimeout(t);
    }, [success]);

    const handleSubmit = async (e: React.FormEvent) => {
        e.preventDefault();
        setError(null);
        if (!amountPaid || Number(amountPaid) <= 0) {
            setError("Enter the amount you paid.");
            return;
        }
        if (!paymentReference.trim()) {
            setError("Enter the M-Pesa transaction code.");
            return;
        }
        setSubmitting(true);
        try {
            await api.post("/subscriptions/my/payment", {
                amount_submitted: Number(amountPaid),
                payment_reference: paymentReference.trim(),
            });
            setSuccess("Payment submitted. It's now under review.");
            setPaymentReference("");
            await load();
        } catch (err: any) {
            setError(err.response?.data?.detail || "Unable to submit payment.");
        } finally {
            setSubmitting(false);
        }
    };

    const handleResubmit = async (e: React.FormEvent) => {
        e.preventDefault();
        setError(null);
        if (!amountPaid || Number(amountPaid) <= 0) {
            setError("Enter the amount you paid.");
            return;
        }
        if (!paymentReference.trim()) {
            setError("Enter the new M-Pesa transaction code.");
            return;
        }
        setSubmitting(true);
        try {
            await api.post("/subscriptions/my/payment/resubmit", {
                amount_submitted: Number(amountPaid),
                payment_reference: paymentReference.trim(),
            });
            setSuccess("Corrected payment resubmitted. It's now under review.");
            setPaymentReference("");
            await load();
        } catch (err: any) {
            setError(err.response?.data?.detail || "Unable to resubmit payment.");
        } finally {
            setSubmitting(false);
        }
    };

    const copyToClipboard = (value: string | null | undefined) => {
        if (!value) return;
        navigator.clipboard.writeText(value).then(() => setSuccess("Copied to clipboard."));
    };

    if (loading) {
        return (
            <div className="billing-page">
                <div className="billing-loading">
                    <Loader2 className="billing-spin" size={28} />
                    <span>Loading billing information...</span>
                </div>
            </div>
        );
    }

    const status = data?.status;
    const sub = data?.current_subscription;
    const request = data?.pending_request;
    const instructions = data?.instructions;
    const history = data?.history || [];
    const state = status?.state;

    const hasAwaiting = request?.status === "AWAITING_PAYMENT";
    const hasPending = request?.status === "PENDING_REVIEW";
    const hasRejected = request?.status === "REJECTED";

    return (
        <div className="billing-page">
            <div className="billing-header">
                <div>
                    <div className="billing-eyebrow">
                        <CreditCard size={15} />
                        BILLING
                    </div>
                    <h1>Subscription & Billing</h1>
                    <p>Manage your AJX subscription, submit payments, and review your billing history.</p>
                </div>
                <button className="billing-refresh-button" onClick={load} disabled={loading}>
                    <RefreshCw size={17} /> Refresh
                </button>
            </div>

            {error && (
                <div className="billing-alert error">
                    <AlertTriangle size={18} />
                    <span>{error}</span>
                    <button onClick={() => setError(null)}><X size={16} /></button>
                </div>
            )}

            {success && (
                <div className="billing-alert success">
                    <CheckCircle2 size={18} />
                    <span>{success}</span>
                    <button onClick={() => setSuccess(null)}><X size={16} /></button>
                </div>
            )}

            {/* STATUS CARD */}
            <div className="billing-status-card">
                <div className="billing-status-head">
                    <div>
                        <span className="billing-status-label">Current Subscription</span>
                        <h2>{sub?.plan_id ? "Active Plan" : status?.plan_name || "No Plan"}</h2>
                    </div>
                    <span className={`billing-status-badge ${stateTone(state)}`}>
                        {stateLabel(state)}
                    </span>
                </div>

                <div className="billing-status-grid">
                    <div>
                        <span>Days Remaining</span>
                        <strong>{status?.days_remaining ?? "—"}</strong>
                    </div>
                    <div>
                        <span>Expires On</span>
                        <strong>{sub?.expiry_date ? formatDate(sub.expiry_date) : "—"}</strong>
                    </div>
                    <div>
                        <span>Grace Period</span>
                        <strong>{sub?.grace_period_days != null ? `${sub.grace_period_days} days` : "—"}</strong>
                    </div>
                    <div>
                        <span>Amount Paid</span>
                        <strong>{sub?.amount_paid ? money(sub.amount_paid) : "—"}</strong>
                    </div>
                </div>

                {sub?.is_trial && (
                    <div className="billing-notice">
                        <CalendarClock size={16} />
                        <span>You are on a free trial. Submit a payment to activate a full subscription.</span>
                    </div>
                )}
            </div>

            {/* PAYMENT INSTRUCTIONS */}
            {request && instructions && (
                <div className="billing-instructions-card">
                    <div className="billing-instructions-head">
                        <div>
                            <span className="billing-instructions-label">PAYMENT INSTRUCTIONS</span>
                            <h2>
                                {hasAwaiting
                                    ? "Awaiting your payment"
                                    : hasPending
                                        ? "Payment under review"
                                        : hasRejected
                                            ? "Payment was rejected"
                                            : "Latest payment request"}
                            </h2>
                        </div>
                        <span className={`billing-pill ${paymentStatusTone(request.status)}`}>
                            {paymentStatusLabel(request.status)}
                        </span>
                    </div>

                    {hasRejected && request.review_message && (
                        <div className="billing-reject-note">
                            <ShieldAlert size={16} />
                            <div>
                                <strong>Rejection reason</strong>
                                <span>{request.review_message}</span>
                            </div>
                        </div>
                    )}

                    <div className="billing-amount-card">
                        <span>Amount to pay</span>
                        <strong>{money(request.expected_amount)}</strong>
                        <span className="billing-amount-sub">for {request.duration_days} days</span>
                    </div>

                    <div className="billing-pay-grid">
                        <div>
                            <span>Method</span>
                            <strong>{instructions.method_label}</strong>
                        </div>
                        <div>
                            <span>M-Pesa Menu</span>
                            <strong>{instructions.method_menu}</strong>
                        </div>
                        <div>
                            <span>Pay to</span>
                            <strong>{instructions.name}</strong>
                        </div>
                        <div>
                            <span>
                                {instructions.method === "PAYBILL"
                                    ? "Paybill Number"
                                    : instructions.method === "POCHI"
                                        ? "Phone Number"
                                        : "Till Number"}
                            </span>
                            <div className="billing-copy-row">
                                <strong>{instructions.number}</strong>
                                <button
                                    type="button"
                                    className="billing-copy-button"
                                    onClick={() => copyToClipboard(instructions.number)}
                                >
                                    <Copy size={14} />
                                </button>
                            </div>
                        </div>
                        {instructions.method === "PAYBILL" && instructions.account_number && (
                            <div>
                                <span>Account Number</span>
                                <div className="billing-copy-row">
                                    <strong>{instructions.account_number}</strong>
                                    <button
                                        type="button"
                                        className="billing-copy-button"
                                        onClick={() => copyToClipboard(instructions.account_number)}
                                    >
                                        <Copy size={14} />
                                    </button>
                                </div>
                            </div>
                        )}
                    </div>

                    <div className="billing-instruction-text">{instructions.instruction}</div>

                    {/* SUBMIT */}
                    {hasAwaiting && (
                        <form className="billing-submit-form" onSubmit={handleSubmit}>
                            <div className="billing-submit-header">
                                <Send size={16} />
                                <span>After paying, submit your M-Pesa transaction code</span>
                            </div>
                            <div className="billing-submit-grid">
                                <label>
                                    Amount Paid
                                    <input
                                        type="number"
                                        min="0.01"
                                        step="0.01"
                                        value={amountPaid}
                                        onChange={(e) => setAmountPaid(e.target.value)}
                                        placeholder="0.00"
                                        required
                                    />
                                </label>
                                <label>
                                    M-Pesa Transaction Code
                                    <input
                                        value={paymentReference}
                                        onChange={(e) => setPaymentReference(e.target.value.toUpperCase())}
                                        placeholder="e.g. SFE4G7K9LP"
                                        required
                                    />
                                </label>
                            </div>
                            <button type="submit" className="billing-primary-button" disabled={submitting}>
                                {submitting ? (
                                    <>
                                        <Loader2 size={17} className="billing-spin" /> Submitting...
                                    </>
                                ) : (
                                    <>
                                        <Send size={17} /> Submit Payment
                                    </>
                                )}
                            </button>
                        </form>
                    )}

                    {/* RESUBMIT */}
                    {hasRejected && (
                        <form className="billing-submit-form" onSubmit={handleResubmit}>
                            <div className="billing-submit-header">
                                <RotateCcw size={16} />
                                <span>Resubmit your corrected M-Pesa transaction</span>
                            </div>
                            <div className="billing-submit-grid">
                                <label>
                                    Amount Paid
                                    <input
                                        type="number"
                                        min="0.01"
                                        step="0.01"
                                        value={amountPaid}
                                        onChange={(e) => setAmountPaid(e.target.value)}
                                        placeholder="0.00"
                                        required
                                    />
                                </label>
                                <label>
                                    New M-Pesa Transaction Code
                                    <input
                                        value={paymentReference}
                                        onChange={(e) => setPaymentReference(e.target.value.toUpperCase())}
                                        placeholder="e.g. SFE4G7K9LP"
                                        required
                                    />
                                </label>
                            </div>
                            <button type="submit" className="billing-primary-button" disabled={submitting}>
                                {submitting ? (
                                    <>
                                        <Loader2 size={17} className="billing-spin" /> Resubmitting...
                                    </>
                                ) : (
                                    <>
                                        <RotateCcw size={17} /> Resubmit Payment
                                    </>
                                )}
                            </button>
                        </form>
                    )}

                    {hasPending && (
                        <div className="billing-notice info">
                            <Clock size={16} />
                            <span>Your payment is being reviewed. You'll see the update once approved.</span>
                        </div>
                    )}
                </div>
            )}

            {/* NO ACTIVE REQUEST */}
            {!request && (
                <div className="billing-empty-card">
                    <BadgeCheck size={36} />
                    <h3>No active payment request</h3>
                    <p>Your subscription is up to date. AJX Support will send a new payment request when it's time to renew.</p>
                </div>
            )}

            {/* HISTORY */}
            <div className="billing-history-card">
                <div className="billing-history-head">
                    <div>
                        <History size={17} />
                        <h3>Payment History</h3>
                    </div>
                    <span>{history.length} records</span>
                </div>

                {history.length === 0 ? (
                    <div className="billing-history-empty">No payment history yet.</div>
                ) : (
                    <div>
                        {history.map((p: any) => (
                            <div className="billing-history-row" key={p.id}>
                                <div className="billing-history-left">
                                    <span className={`billing-pill ${paymentStatusTone(p.status)}`}>
                                        {paymentStatusLabel(p.status)}
                                    </span>
                                    <div>
                                        <strong>{money(p.amount_submitted || p.expected_amount)}</strong>
                                        <span>
                                            {p.payment_reference
                                                ? `Ref: ${p.payment_reference}`
                                                : `Requested: ${money(p.expected_amount)}`}
                                        </span>
                                    </div>
                                </div>
                                <div className="billing-history-right">
                                    <span>{p.duration_days} days</span>
                                    <strong>{formatDate(p.created_at)}</strong>
                                </div>
                            </div>
                        ))}
                    </div>
                )}
            </div>
        </div>
    );
}