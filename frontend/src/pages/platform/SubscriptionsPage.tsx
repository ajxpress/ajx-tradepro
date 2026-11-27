import { api } from "@/lib/api";
import { AlertTriangle, Building2, CheckCircle, Clock, Search, XCircle } from "lucide-react";
import { useEffect, useState } from "react";

type Payment = {
    id: string;
    organization_id: string;
    organization_name: string;
    organization_slug: string | null;
    owner_name: string | null;
    owner_email: string | null;
    plan_name: string | null;
    status: string;
    expected_amount: string;
    amount_submitted: string | null;
    duration_days: number | null;
    payment_method: string;
    payment_reference: string | null;
    submitted_at: string | null;
    reviewed_at: string | null;
    review_message: string | null;
    created_at: string;
};

const STATUS_META: Record<string, { label: string; color: string; icon: any }> = {
    AWAITING_PAYMENT: { label: "Awaiting Payment", color: "bg-slate-500/20 text-slate-300", icon: Clock },
    PENDING_REVIEW: { label: "Pending Review", color: "bg-amber-500/20 text-amber-400", icon: AlertTriangle },
    RECEIVED: { label: "Received", color: "bg-emerald-500/20 text-emerald-400", icon: CheckCircle },
    REJECTED: { label: "Rejected", color: "bg-red-500/20 text-red-400", icon: XCircle },
    CANCELLED: { label: "Cancelled", color: "bg-slate-500/20 text-slate-500", icon: XCircle },
};

export default function SubscriptionsPage() {
    const [payments, setPayments] = useState<Payment[]>([]);
    const [loading, setLoading] = useState(true);
    const [statusFilter, setStatusFilter] = useState<string>("");
    const [search, setSearch] = useState("");
    const [reviewing, setReviewing] = useState<Payment | null>(null);

    const load = async () => {
        setLoading(true);
        try {
            const url = statusFilter
                ? `/subscriptions/admin/payments?status=${statusFilter}`
                : `/subscriptions/admin/payments`;
            const res = await api.get(url);
            setPayments(res.data);
        } finally {
            setLoading(false);
        }
    };

    useEffect(() => { load(); }, [statusFilter]);

    const filtered = payments.filter((p) => {
        if (!search) return true;
        const term = search.toLowerCase();
        return (
            p.payment_reference?.toLowerCase().includes(term) ||
            p.organization_name?.toLowerCase().includes(term) ||
            p.organization_slug?.toLowerCase().includes(term) ||
            p.owner_name?.toLowerCase().includes(term) ||
            p.owner_email?.toLowerCase().includes(term)
        );
    });

    return (
        <div className="p-8">
            <div className="flex justify-between items-start mb-8">
                <div>
                    <h1 className="text-3xl font-extrabold text-white">Subscriptions & Payments</h1>
                    <p className="text-sm text-slate-500 mt-1">Review and manage tenant payment submissions.</p>
                </div>
            </div>

            <div className="bg-[#0f131c] border border-slate-800 rounded-xl overflow-hidden">
                <div className="p-4 border-b border-slate-800 flex gap-3 items-center">
                    <div className="relative max-w-md flex-1">
                        <Search size={16} className="absolute left-3 top-3 text-slate-500" />
                        <input
                            value={search}
                            onChange={(e) => setSearch(e.target.value)}
                            placeholder="Search by org, reference, or owner..."
                            className="w-full bg-slate-900 border border-slate-700 rounded-lg pl-10 pr-3 py-2 text-sm text-white placeholder-slate-500 focus:outline-none focus:border-amber-500"
                        />
                    </div>
                    <select
                        value={statusFilter}
                        onChange={(e) => setStatusFilter(e.target.value)}
                        className="bg-slate-900 border border-slate-700 rounded-lg px-3 py-2 text-sm text-white focus:outline-none focus:border-amber-500"
                    >
                        <option value="">All statuses</option>
                        <option value="AWAITING_PAYMENT">Awaiting Payment</option>
                        <option value="PENDING_REVIEW">Pending Review</option>
                        <option value="RECEIVED">Received</option>
                        <option value="REJECTED">Rejected</option>
                        <option value="CANCELLED">Cancelled</option>
                    </select>
                </div>

                <table className="w-full text-sm">
                    <thead className="bg-slate-900/50 text-slate-500 text-[10px] uppercase tracking-widest">
                        <tr>
                            <th className="text-left px-6 py-3 font-bold">Organization</th>
                            <th className="text-left px-6 py-3 font-bold">Reference</th>
                            <th className="text-left px-6 py-3 font-bold">Status</th>
                            <th className="text-right px-6 py-3 font-bold">Expected</th>
                            <th className="text-right px-6 py-3 font-bold">Submitted</th>
                            <th className="text-left px-6 py-3 font-bold">Submitted At</th>
                            <th className="text-right px-6 py-3 font-bold">Actions</th>
                        </tr>
                    </thead>
                    <tbody className="divide-y divide-slate-800">
                        {loading ? (
                            <tr><td colSpan={7} className="px-6 py-8 text-center text-slate-500">Loading...</td></tr>
                        ) : filtered.length === 0 ? (
                            <tr><td colSpan={7} className="px-6 py-8 text-center text-slate-500">No payments found.</td></tr>
                        ) : filtered.map((p) => {
                            const meta = STATUS_META[p.status] || STATUS_META.AWAITING_PAYMENT;
                            const Icon = meta.icon;
                            return (
                                <tr key={p.id} className="hover:bg-slate-800/30">
                                    <td className="px-6 py-3">
                                        <div className="flex items-center gap-3">
                                            <div className="h-8 w-8 rounded-lg bg-amber-500/20 text-amber-400 flex items-center justify-center flex-shrink-0">
                                                <Building2 size={14} />
                                            </div>
                                            <div className="min-w-0">
                                                <div className="font-semibold text-white truncate">{p.organization_name}</div>
                                                <div className="text-xs text-slate-500 truncate">
                                                    {p.owner_name || "—"}
                                                </div>
                                            </div>
                                        </div>
                                    </td>
                                    <td className="px-6 py-3 font-mono text-xs text-white">{p.payment_reference || "—"}</td>
                                    <td className="px-6 py-3">
                                        <span className={`inline-flex items-center gap-1.5 px-2 py-1 rounded-full text-[10px] font-bold uppercase tracking-widest ${meta.color}`}>
                                            <Icon size={10} /> {meta.label}
                                        </span>
                                    </td>
                                    <td className="px-6 py-3 text-right text-slate-300 font-mono">KSh {Number(p.expected_amount).toLocaleString()}</td>
                                    <td className="px-6 py-3 text-right text-slate-300 font-mono">
                                        {p.amount_submitted ? `KSh ${Number(p.amount_submitted).toLocaleString()}` : "—"}
                                    </td>
                                    <td className="px-6 py-3 text-xs text-slate-500">
                                        {p.submitted_at ? new Date(p.submitted_at).toLocaleDateString() : "—"}
                                    </td>
                                    <td className="px-6 py-3 text-right">
                                        {p.status === "PENDING_REVIEW" && (
                                            <button
                                                onClick={() => setReviewing(p)}
                                                className="text-amber-500 hover:text-amber-400 text-xs font-bold uppercase tracking-widest"
                                            >
                                                Review →
                                            </button>
                                        )}
                                    </td>
                                </tr>
                            );
                        })}
                    </tbody>
                </table>
            </div>

            {reviewing && (
                <ReviewModal payment={reviewing} onClose={() => { setReviewing(null); load(); }} />
            )}
        </div>
    );
}

function ReviewModal({ payment, onClose }: { payment: Payment; onClose: () => void }) {
    const [action, setAction] = useState<"approve" | "reject">("approve");
    const [message, setMessage] = useState("");
    const [submitting, setSubmitting] = useState(false);
    const [error, setError] = useState<string | null>(null);

    const submit = async () => {
        setSubmitting(true);
        setError(null);
        try {
            await api.post(`/subscriptions/admin/payments/${payment.id}/approve`, {
                action,
                review_message: message || null,
            });
            onClose();
        } catch (err: any) {
            setError(err.response?.data?.detail || "Failed to process review");
        } finally {
            setSubmitting(false);
        }
    };

    return (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/70 p-4">
            <div className="bg-[#0f131c] border border-slate-800 rounded-xl w-full max-w-md p-6">
                <h2 className="text-xl font-bold text-white mb-1">Review Payment</h2>
                <p className="text-xs text-slate-500 mb-4">
                    <strong className="text-white">{payment.organization_name}</strong>
                    {payment.owner_name && ` · ${payment.owner_name}`}
                    {payment.plan_name && ` · ${payment.plan_name}`}
                </p>

                <div className="bg-slate-900 border border-slate-800 rounded-lg p-4 mb-4 space-y-2">
                    <div className="flex justify-between text-sm">
                        <span className="text-slate-500">Reference</span>
                        <span className="text-white font-mono">{payment.payment_reference}</span>
                    </div>
                    <div className="flex justify-between text-sm">
                        <span className="text-slate-500">Expected</span>
                        <span className="text-white font-mono">KSh {Number(payment.expected_amount).toLocaleString()}</span>
                    </div>
                    <div className="flex justify-between text-sm">
                        <span className="text-slate-500">Submitted</span>
                        <span className="text-white font-mono">KSh {Number(payment.amount_submitted).toLocaleString()}</span>
                    </div>
                    <div className="flex justify-between text-sm">
                        <span className="text-slate-500">Duration</span>
                        <span className="text-white font-mono">{payment.duration_days} days</span>
                    </div>
                </div>

                {error && <p className="text-red-400 text-xs mb-3">{error}</p>}

                <div className="flex gap-2 mb-3">
                    <button
                        onClick={() => setAction("approve")}
                        className={`flex-1 py-2 rounded-lg text-sm font-bold ${action === "approve" ? "bg-emerald-500 text-black" : "bg-slate-800 text-slate-400"}`}
                    >
                        Approve
                    </button>
                    <button
                        onClick={() => setAction("reject")}
                        className={`flex-1 py-2 rounded-lg text-sm font-bold ${action === "reject" ? "bg-red-500 text-white" : "bg-slate-800 text-slate-400"}`}
                    >
                        Reject
                    </button>
                </div>

                <textarea
                    value={message}
                    onChange={(e) => setMessage(e.target.value)}
                    placeholder={action === "reject" ? "Reason for rejection (visible to owner)" : "Optional note"}
                    className="w-full bg-slate-900 border border-slate-700 rounded-lg p-3 text-sm text-white placeholder-slate-500 focus:outline-none focus:border-amber-500 resize-none"
                    rows={3}
                />

                <div className="flex gap-2 mt-4">
                    <button onClick={onClose} className="flex-1 py-2 bg-slate-800 hover:bg-slate-700 rounded-lg text-sm font-medium text-slate-300">Cancel</button>
                    <button
                        onClick={submit}
                        disabled={submitting}
                        className={`flex-1 py-2 rounded-lg text-sm font-bold ${action === "approve" ? "bg-emerald-500 hover:bg-emerald-400 text-black" : "bg-red-500 hover:bg-red-400 text-white"} disabled:opacity-50`}
                    >
                        {submitting ? "Processing..." : action === "approve" ? "Approve Payment" : "Reject Payment"}
                    </button>
                </div>
            </div>
        </div>
    );
}