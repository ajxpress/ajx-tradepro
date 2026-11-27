import { api } from "@/lib/api";
import { invalidateCache } from "@/lib/useCache";
import {
    ArrowRight,
    Ban,
    CheckCircle,
    Clock,
    Loader2,
    Plus,
    Search,
    Trash2,
    Truck,
    X,
    XCircle,
} from "lucide-react";
import { useEffect, useState } from "react";

type Branch = { id: string; name: string; code: string };
type Product = { id: string; name: string; sku: string; base_unit: string; price_tiers: any[] };
type TransferItem = {
    id: string;
    product_id: string;
    product_name: string;
    sku: string | null;
    base_unit: string;
    quantity: string;
};
type Transfer = {
    id: string;
    transfer_number: string;
    status: string;
    from_branch_id: string;
    from_branch_name: string;
    to_branch_id: string;
    to_branch_name: string;
    created_by_name: string | null;
    received_by_name: string | null;
    dispatched_at: string | null;
    received_at: string | null;
    cancelled_at: string | null;
    rejection_reason: string | null;
    notes: string | null;
    created_at: string;
    items: TransferItem[];
};

const STATUS_META: Record<string, { label: string; color: string; icon: any }> = {
    PENDING: { label: "Pending", color: "bg-slate-500/20 text-slate-300", icon: Clock },
    IN_TRANSIT: { label: "In Transit", color: "bg-blue-500/20 text-blue-400", icon: Truck },
    RECEIVED: { label: "Received", color: "bg-emerald-500/20 text-emerald-400", icon: CheckCircle },
    CANCELLED: { label: "Cancelled", color: "bg-red-500/20 text-red-400", icon: XCircle },
};

export default function TransfersPage() {
    const [transfers, setTransfers] = useState<Transfer[]>([]);
    const [loading, setLoading] = useState(true);
    const [search, setSearch] = useState("");
    const [statusFilter, setStatusFilter] = useState("");
    const [selected, setSelected] = useState<Transfer | null>(null);
    const [createOpen, setCreateOpen] = useState(false);
    const [actionLoading, setActionLoading] = useState(false);

    const load = async () => {
        setLoading(true);
        try {
            const params = new URLSearchParams();
            if (statusFilter) params.set("status_filter", statusFilter);
            const res = await api.get(`/transfers?${params}`);
            setTransfers(res.data);
        } finally {
            setLoading(false);
        }
    };

    useEffect(() => {
        load();
    }, [statusFilter]);

    const filtered = transfers.filter((t) => {
        if (!search) return true;
        const term = search.toLowerCase();
        return (
            t.transfer_number.toLowerCase().includes(term) ||
            t.from_branch_name.toLowerCase().includes(term) ||
            t.to_branch_name.toLowerCase().includes(term)
        );
    });

    const refreshSelected = async () => {
        if (!selected) return;
        try {
            const res = await api.get(`/transfers/${selected.id}`);
            setSelected(res.data);
        } catch { }
    };

    const handleAction = async (action: "dispatch" | "receive" | "cancel" | "reject") => {
        if (!selected) return;

        if (action === "cancel") {
            if (!confirm(`Cancel ${selected.transfer_number}?`)) return;
        }

        let body: any = {};
        if (action === "reject") {
            const reason = prompt("Reason for rejection (min 10 chars):");
            if (!reason || reason.length < 10) {
                alert("Rejection reason must be at least 10 characters");
                return;
            }
            body = { reason };
        }

        setActionLoading(true);
        try {
            await api.post(
                `/transfers/${selected.id}/${action}`,
                action === "reject" ? body : undefined
            );
            await refreshSelected();
            // Invalidate the products cache so the stock quantities refresh
            invalidateCache("products");
            await load();
        } catch (err: any) {
            alert(err.response?.data?.detail || `Failed to ${action}`);
        } finally {
            setActionLoading(false);
        }
    };

    return (
        <div className="space-y-6">
            <div className="flex justify-between items-start">
                <div>
                    <h1 className="text-2xl font-bold text-slate-900">Stock Transfers</h1>
                    <p className="text-sm text-slate-500 mt-1">Move inventory between branches.</p>
                </div>
                <button
                    onClick={() => setCreateOpen(true)}
                    className="flex items-center gap-2 px-4 py-2 bg-blue-600 hover:bg-blue-700 text-white rounded-lg text-sm font-bold"
                >
                    <Plus size={14} /> New Transfer
                </button>
            </div>

            <div className="bg-white border border-slate-200 rounded-xl shadow-sm overflow-hidden">
                <div className="p-4 border-b border-slate-200 flex flex-wrap gap-3">
                    <div className="relative flex-1 min-w-[240px]">
                        <Search size={16} className="absolute left-3 top-3 text-slate-400" />
                        <input
                            value={search}
                            onChange={(e) => setSearch(e.target.value)}
                            placeholder="Search by transfer #, branch..."
                            className="w-full border border-slate-300 rounded-lg pl-10 pr-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-blue-500"
                        />
                    </div>
                    <select
                        value={statusFilter}
                        onChange={(e) => setStatusFilter(e.target.value)}
                        className="border border-slate-300 rounded-lg px-3 py-2 text-sm focus:outline-none"
                    >
                        <option value="">All statuses</option>
                        <option value="PENDING">Pending</option>
                        <option value="IN_TRANSIT">In Transit</option>
                        <option value="RECEIVED">Received</option>
                        <option value="CANCELLED">Cancelled</option>
                    </select>
                </div>

                <table className="w-full text-sm">
                    <thead className="bg-slate-50 text-slate-500 text-[10px] uppercase tracking-widest border-b border-slate-200">
                        <tr>
                            <th className="text-left px-6 py-3 font-bold">Transfer</th>
                            <th className="text-left px-6 py-3 font-bold">Route</th>
                            <th className="text-left px-6 py-3 font-bold">Items</th>
                            <th className="text-left px-6 py-3 font-bold">Status</th>
                            <th className="text-left px-6 py-3 font-bold">Created</th>
                        </tr>
                    </thead>
                    <tbody className="divide-y divide-slate-100">
                        {loading ? (
                            <tr>
                                <td colSpan={5} className="px-6 py-8 text-center text-slate-500">
                                    Loading...
                                </td>
                            </tr>
                        ) : filtered.length === 0 ? (
                            <tr>
                                <td colSpan={5} className="px-6 py-8 text-center text-slate-500">
                                    No transfers found.
                                </td>
                            </tr>
                        ) : (
                            filtered.map((t) => {
                                const meta = STATUS_META[t.status] || STATUS_META.PENDING;
                                const Icon = meta.icon;
                                return (
                                    <tr
                                        key={t.id}
                                        className="hover:bg-slate-50 cursor-pointer"
                                        onClick={() => setSelected(t)}
                                    >
                                        <td className="px-6 py-3 font-mono text-xs text-slate-900">{t.transfer_number}</td>
                                        <td className="px-6 py-3">
                                            <div className="flex items-center gap-2 text-xs">
                                                <span className="text-slate-900 font-medium">{t.from_branch_name}</span>
                                                <ArrowRight size={12} className="text-slate-400" />
                                                <span className="text-slate-900 font-medium">{t.to_branch_name}</span>
                                            </div>
                                        </td>
                                        <td className="px-6 py-3 text-xs text-slate-600">
                                            {t.items.length} line{t.items.length !== 1 ? "s" : ""}
                                        </td>
                                        <td className="px-6 py-3">
                                            <span
                                                className={`inline-flex items-center gap-1.5 px-2 py-1 rounded-full text-[10px] font-bold uppercase tracking-widest ${meta.color}`}
                                            >
                                                <Icon size={10} /> {meta.label}
                                            </span>
                                        </td>
                                        <td className="px-6 py-3 text-xs text-slate-500">
                                            {new Date(t.created_at).toLocaleDateString()}
                                        </td>
                                    </tr>
                                );
                            })
                        )}
                    </tbody>
                </table>
            </div>

            {selected && (
                <TransferDrawer
                    transfer={selected}
                    onClose={() => setSelected(null)}
                    onAction={handleAction}
                    actionLoading={actionLoading}
                />
            )}

            {createOpen && (
                <CreateTransferModal
                    onClose={() => setCreateOpen(false)}
                    onSuccess={() => {
                        setCreateOpen(false);
                        load();
                    }}
                />
            )}
        </div>
    );
}

// ===========================================================================
// Transfer Detail Drawer
// ===========================================================================
function TransferDrawer({
    transfer,
    onClose,
    onAction,
    actionLoading,
}: {
    transfer: Transfer;
    onClose: () => void;
    onAction: (action: "dispatch" | "receive" | "cancel" | "reject") => Promise<void>;
    actionLoading: boolean;
}) {
    const meta = STATUS_META[transfer.status] || STATUS_META.PENDING;
    const Icon = meta.icon;

    return (
        <div className="fixed inset-0 z-50 flex justify-end">
            <div className="absolute inset-0 bg-black/50" onClick={onClose} />
            <div className="relative w-[600px] h-full bg-white border-l border-slate-200 overflow-y-auto">
                <div className="p-6 border-b border-slate-200 flex justify-between items-start">
                    <div>
                        <p className="text-[10px] uppercase tracking-widest text-slate-500 font-bold mb-1">
                            Transfer Detail
                        </p>
                        <h2 className="text-2xl font-bold text-slate-900">{transfer.transfer_number}</h2>
                        <div className="flex items-center gap-2 mt-2">
                            <span
                                className={`inline-flex items-center gap-1.5 px-2 py-1 rounded-full text-[10px] font-bold uppercase tracking-widest ${meta.color}`}
                            >
                                <Icon size={10} /> {meta.label}
                            </span>
                        </div>
                    </div>
                    <button onClick={onClose} className="text-slate-400 hover:text-slate-900">
                        <X size={20} />
                    </button>
                </div>

                <div className="p-6 space-y-5">
                    <div className="bg-slate-50 border border-slate-200 rounded-lg p-4">
                        <div className="flex items-center justify-between text-sm">
                            <div>
                                <p className="text-[10px] uppercase tracking-widest text-slate-500 font-bold">From</p>
                                <p className="text-slate-900 font-semibold mt-1">{transfer.from_branch_name}</p>
                            </div>
                            <ArrowRight size={20} className="text-slate-400" />
                            <div className="text-right">
                                <p className="text-[10px] uppercase tracking-widest text-slate-500 font-bold">To</p>
                                <p className="text-slate-900 font-semibold mt-1">{transfer.to_branch_name}</p>
                            </div>
                        </div>
                    </div>

                    <div>
                        <h3 className="text-sm font-bold text-slate-900 mb-2">Items ({transfer.items.length})</h3>
                        <div className="border border-slate-200 rounded-lg overflow-hidden">
                            <table className="w-full text-sm">
                                <thead className="bg-slate-50 text-slate-500 text-[10px] uppercase tracking-widest">
                                    <tr>
                                        <th className="text-left px-4 py-2 font-bold">Product</th>
                                        <th className="text-right px-4 py-2 font-bold">Quantity</th>
                                    </tr>
                                </thead>
                                <tbody className="divide-y divide-slate-100">
                                    {transfer.items.map((item) => (
                                        <tr key={item.id}>
                                            <td className="px-4 py-2">
                                                <div className="font-medium text-slate-900">{item.product_name}</div>
                                                <div className="text-xs text-slate-500">{item.sku}</div>
                                            </td>
                                            <td className="px-4 py-2 text-right font-mono text-slate-700">
                                                {Number(item.quantity).toFixed(2)} {item.base_unit}
                                            </td>
                                        </tr>
                                    ))}
                                </tbody>
                            </table>
                        </div>
                    </div>

                    {transfer.rejection_reason && (
                        <div className="bg-red-50 border border-red-200 rounded-lg p-3">
                            <p className="text-[10px] uppercase tracking-widest text-red-600 font-bold mb-1">
                                Rejection reason
                            </p>
                            <p className="text-sm text-red-800">{transfer.rejection_reason}</p>
                        </div>
                    )}

                    {transfer.notes && (
                        <div>
                            <p className="text-[10px] uppercase tracking-widest text-slate-500 font-bold mb-1">
                                Notes
                            </p>
                            <p className="text-sm text-slate-700">{transfer.notes}</p>
                        </div>
                    )}

                    <div className="text-xs text-slate-500 space-y-1">
                        <p>
                            Created: {new Date(transfer.created_at).toLocaleString()}{" "}
                            {transfer.created_by_name && `by ${transfer.created_by_name}`}
                        </p>
                        {transfer.dispatched_at && (
                            <p>Dispatched: {new Date(transfer.dispatched_at).toLocaleString()}</p>
                        )}
                        {transfer.received_at && (
                            <p>
                                Received: {new Date(transfer.received_at).toLocaleString()}{" "}
                                {transfer.received_by_name && `by ${transfer.received_by_name}`}
                            </p>
                        )}
                        {transfer.cancelled_at && (
                            <p>Cancelled: {new Date(transfer.cancelled_at).toLocaleString()}</p>
                        )}
                    </div>

                    <div className="pt-4 border-t border-slate-200 space-y-2">
                        {transfer.status === "PENDING" && (
                            <>
                                <button
                                    onClick={() => onAction("dispatch")}
                                    disabled={actionLoading}
                                    className="w-full py-2 bg-blue-600 hover:bg-blue-700 text-white rounded-lg font-bold text-sm flex items-center justify-center gap-2 disabled:opacity-50"
                                >
                                    {actionLoading ? <Loader2 size={14} className="animate-spin" /> : <Truck size={14} />}
                                    {actionLoading ? "Dispatching..." : "Dispatch Transfer"}
                                </button>
                                <button
                                    onClick={() => onAction("cancel")}
                                    disabled={actionLoading}
                                    className="w-full py-2 bg-white border border-red-300 text-red-600 hover:bg-red-50 rounded-lg font-bold text-sm flex items-center justify-center gap-2 disabled:opacity-50"
                                >
                                    <Ban size={14} /> Cancel Transfer
                                </button>
                            </>
                        )}
                        {transfer.status === "IN_TRANSIT" && (
                            <>
                                <button
                                    onClick={() => onAction("receive")}
                                    disabled={actionLoading}
                                    className="w-full py-2 bg-emerald-600 hover:bg-emerald-700 text-white rounded-lg font-bold text-sm flex items-center justify-center gap-2 disabled:opacity-50"
                                >
                                    {actionLoading ? <Loader2 size={14} className="animate-spin" /> : <CheckCircle size={14} />}
                                    {actionLoading ? "Receiving..." : "Receive Transfer"}
                                </button>
                                <button
                                    onClick={() => onAction("reject")}
                                    disabled={actionLoading}
                                    className="w-full py-2 bg-white border border-red-300 text-red-600 hover:bg-red-50 rounded-lg font-bold text-sm flex items-center justify-center gap-2 disabled:opacity-50"
                                >
                                    <XCircle size={14} /> Reject Transfer
                                </button>
                            </>
                        )}
                    </div>
                </div>
            </div>
        </div>
    );
}

// ===========================================================================
// Create Transfer Modal
// ===========================================================================
function CreateTransferModal({
    onClose,
    onSuccess,
}: {
    onClose: () => void;
    onSuccess: () => void;
}) {
    const [branches, setBranches] = useState<Branch[]>([]);
    const [products, setProducts] = useState<Product[]>([]);
    const [fromBranch, setFromBranch] = useState("");
    const [toBranch, setToBranch] = useState("");
    const [notes, setNotes] = useState("");
    const [items, setItems] = useState<{ product_id: string; quantity: string }[]>([
        { product_id: "", quantity: "" },
    ]);
    const [submitting, setSubmitting] = useState(false);
    const [error, setError] = useState<string | null>(null);

    useEffect(() => {
        // Load branches and products for the active branch
        Promise.all([api.get("/branches"), api.get("/products")]).then(([bRes, pRes]) => {
            setBranches(bRes.data);
            setProducts(pRes.data);
            if (bRes.data.length >= 2) {
                setFromBranch(bRes.data[0].id);
                setToBranch(bRes.data[1].id);
            }
        });
    }, []);

    const updateItem = (idx: number, field: "product_id" | "quantity", value: string) => {
        setItems((prev) => prev.map((it, i) => (i === idx ? { ...it, [field]: value } : it)));
    };

    const addItem = () => setItems((prev) => [...prev, { product_id: "", quantity: "" }]);
    const removeItem = (idx: number) => setItems((prev) => prev.filter((_, i) => i !== idx));

    const submit = async (e: React.FormEvent) => {
        e.preventDefault();
        setError(null);

        if (!fromBranch || !toBranch) {
            setError("Both From and To branches are required");
            return;
        }
        if (fromBranch === toBranch) {
            setError("From and To branches must be different");
            return;
        }
        const validItems = items.filter((it) => it.product_id && Number(it.quantity) > 0);
        if (validItems.length === 0) {
            setError("At least one product with a positive quantity is required");
            return;
        }

        setSubmitting(true);
        try {
            await api.post("/transfers", {
                from_branch_id: fromBranch,
                to_branch_id: toBranch,
                notes: notes || null,
                items: validItems.map((it) => ({
                    product_id: it.product_id,
                    base_unit_quantity: Number(it.quantity),
                })),
            });
            onSuccess();
        } catch (err: any) {
            setError(err.response?.data?.detail || "Failed to create transfer");
        } finally {
            setSubmitting(false);
        }
    };

    return (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/50 p-4">
            <div className="bg-white rounded-xl shadow-xl w-full max-w-2xl max-h-[90vh] flex flex-col">
                <div className="p-6 border-b border-slate-200 flex justify-between items-center">
                    <h2 className="text-lg font-bold text-slate-900">New Transfer</h2>
                    <button onClick={onClose} className="text-slate-500 hover:text-slate-900">
                        <X size={20} />
                    </button>
                </div>

                <form onSubmit={submit} className="p-6 space-y-4 overflow-y-auto flex-1">
                    {error && (
                        <div className="bg-red-50 border border-red-200 rounded-lg p-3 text-sm text-red-700">
                            {error}
                        </div>
                    )}

                    <div className="grid grid-cols-2 gap-4">
                        <div>
                            <label className="block text-sm font-medium text-slate-700 mb-1">From Branch</label>
                            <select
                                value={fromBranch}
                                onChange={(e) => setFromBranch(e.target.value)}
                                required
                                className="w-full border border-slate-300 rounded-lg px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-blue-500"
                            >
                                <option value="">Select...</option>
                                {branches.map((b) => (
                                    <option key={b.id} value={b.id} disabled={b.id === toBranch}>
                                        {b.name} ({b.code})
                                    </option>
                                ))}
                            </select>
                        </div>
                        <div>
                            <label className="block text-sm font-medium text-slate-700 mb-1">To Branch</label>
                            <select
                                value={toBranch}
                                onChange={(e) => setToBranch(e.target.value)}
                                required
                                className="w-full border border-slate-300 rounded-lg px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-blue-500"
                            >
                                <option value="">Select...</option>
                                {branches.map((b) => (
                                    <option key={b.id} value={b.id} disabled={b.id === fromBranch}>
                                        {b.name} ({b.code})
                                    </option>
                                ))}
                            </select>
                        </div>
                    </div>

                    <div>
                        <div className="flex items-center justify-between mb-2">
                            <label className="block text-sm font-medium text-slate-700">Items</label>
                            <button
                                type="button"
                                onClick={addItem}
                                className="text-xs text-blue-600 hover:text-blue-800 font-bold"
                            >
                                + Add line
                            </button>
                        </div>
                        <div className="space-y-2">
                            {items.map((it, idx) => (
                                <div key={idx} className="flex gap-2 items-start">
                                    <select
                                        value={it.product_id}
                                        onChange={(e) => updateItem(idx, "product_id", e.target.value)}
                                        className="flex-1 border border-slate-300 rounded-lg px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-blue-500"
                                    >
                                        <option value="">Select product...</option>
                                        {products.map((p) => (
                                            <option key={p.id} value={p.id}>
                                                {p.name} ({p.sku}) — {p.base_unit}
                                            </option>
                                        ))}
                                    </select>
                                    <input
                                        type="number"
                                        step="0.001"
                                        min="0"
                                        value={it.quantity}
                                        onChange={(e) => updateItem(idx, "quantity", e.target.value)}
                                        placeholder="Qty"
                                        className="w-32 border border-slate-300 rounded-lg px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-blue-500"
                                    />
                                    {items.length > 1 && (
                                        <button
                                            type="button"
                                            onClick={() => removeItem(idx)}
                                            className="p-2 text-red-500 hover:bg-red-50 rounded-lg"
                                        >
                                            <Trash2 size={16} />
                                        </button>
                                    )}
                                </div>
                            ))}
                        </div>
                    </div>

                    <div>
                        <label className="block text-sm font-medium text-slate-700 mb-1">Notes (optional)</label>
                        <textarea
                            value={notes}
                            onChange={(e) => setNotes(e.target.value)}
                            rows={2}
                            className="w-full border border-slate-300 rounded-lg px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-blue-500 resize-none"
                        />
                    </div>
                </form>

                <div className="p-6 border-t border-slate-200 flex gap-2">
                    <button
                        type="button"
                        onClick={onClose}
                        className="flex-1 py-2 bg-white border border-slate-300 rounded-lg text-sm text-slate-700 hover:bg-slate-50"
                    >
                        Cancel
                    </button>
                    <button
                        type="button"
                        onClick={submit}
                        disabled={submitting}
                        className="flex-1 py-2 bg-blue-600 hover:bg-blue-700 text-white rounded-lg text-sm font-bold flex items-center justify-center gap-2 disabled:opacity-50"
                    >
                        {submitting && <Loader2 size={14} className="animate-spin" />}
                        {submitting ? "Creating..." : "Create Transfer"}
                    </button>
                </div>
            </div>
        </div>
    );
}