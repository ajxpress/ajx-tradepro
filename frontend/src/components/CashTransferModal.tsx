import { AlertTriangle, ArrowRight, Loader2, X } from "lucide-react";
import { useEffect, useState } from "react";
import { extractErrorMessage } from "../lib/api";
import { useAuthStore } from "../lib/auth";
import { createTransfer, type CashTransfer } from "../lib/cashTransfers";
import type { CashierShift } from "../lib/cashierShifts";

interface Props {
    isOpen: boolean;
    onClose: () => void;
    branchId: string;
    activeShifts: CashierShift[];
    currentUserId?: string;
    onSuccess: (transfer: CashTransfer) => void;
}

export default function CashTransferModal({
    isOpen,
    onClose,
    branchId,
    activeShifts,
    currentUserId,
    onSuccess,
}: Props) {
    const { user } = useAuthStore();
    const effectiveUserId = currentUserId || user?.id;

    // Default the source to the current user's shift if they have one
    const myShift = activeShifts.find((s) => s.user_id === effectiveUserId);
    const otherShifts = activeShifts.filter((s) => s.id !== myShift?.id);

    const [sourceShiftId, setSourceShiftId] = useState(myShift?.id || "");
    const [targetShiftId, setTargetShiftId] = useState("");
    const [amount, setAmount] = useState("");
    const [reason, setReason] = useState("");
    const [submitting, setSubmitting] = useState(false);
    const [error, setError] = useState<string | null>(null);

    useEffect(() => {
        if (isOpen) {
            setSourceShiftId(myShift?.id || "");
            setTargetShiftId("");
            setAmount("");
            setReason("");
            setError(null);
        }
        // eslint-disable-next-line react-hooks/exhaustive-deps
    }, [isOpen]);

    if (!isOpen) return null;

    const sourceShift = activeShifts.find((s) => s.id === sourceShiftId);
    const targetShift = activeShifts.find((s) => s.id === targetShiftId);
    const available = Number(sourceShift?.expected_cash || 0);

    const handleSubmit = async (e: React.FormEvent) => {
        e.preventDefault();
        setError(null);

        if (!sourceShiftId || !targetShiftId) {
            setError("Select both source and target shifts");
            return;
        }
        if (sourceShiftId === targetShiftId) {
            setError("Source and target must be different");
            return;
        }
        const amt = Number(amount);
        if (!amt || amt <= 0) {
            setError("Enter a positive amount");
            return;
        }
        if (amt > available) {
            setError(`Amount exceeds source drawer (available: KES ${available.toLocaleString()})`);
            return;
        }

        setSubmitting(true);
        try {
            const transfer = await createTransfer({
                branch_id: branchId,
                source_shift_id: sourceShiftId,
                target_shift_id: targetShiftId,
                amount: amt,
                reason: reason.trim() || undefined,
            });
            onSuccess(transfer);
            onClose();
        } catch (err) {
            setError(extractErrorMessage(err, "Failed to create transfer"));
        } finally {
            setSubmitting(false);
        }
    };

    return (
        <div className="fixed inset-0 z-[999] flex items-center justify-center bg-black/50 p-4">
            <div className="bg-white rounded-xl shadow-xl w-full max-w-md">
                <div className="p-5 border-b border-slate-200 flex items-center justify-between">
                    <div>
                        <h2 className="text-lg font-bold text-slate-900">Transfer Cash Between Drawers</h2>
                        <p className="text-xs text-slate-500">
                            Move cash from one open drawer to another. Both must be in this session.
                        </p>
                    </div>
                    <button onClick={onClose} className="p-2 hover:bg-slate-100 rounded-full" aria-label="Close">
                        <X size={20} />
                    </button>
                </div>

                <form onSubmit={handleSubmit} className="p-5 space-y-4">
                    {error && (
                        <div className="px-3 py-2 rounded bg-red-50 border border-red-200 text-red-700 text-sm flex items-start gap-2">
                            <AlertTriangle size={16} className="shrink-0 mt-0.5" />
                            <span>{error}</span>
                        </div>
                    )}

                    <div>
                        <label className="block text-sm font-medium text-slate-700 mb-1">From</label>
                        <select
                            value={sourceShiftId}
                            onChange={(e) => {
                                setSourceShiftId(e.target.value);
                                if (e.target.value === targetShiftId) setTargetShiftId("");
                            }}
                            className="w-full rounded-md border border-slate-300 px-3 py-2 text-sm focus:ring-2 focus:ring-blue-500 outline-none bg-white"
                        >
                            <option value="">Select source shift…</option>
                            {activeShifts.map((s) => (
                                <option key={s.id} value={s.id}>
                                    {s.user_id === effectiveUserId ? "(You) " : ""}
                                    {/* Show cashier name if available, else fallback to shift ID */}
                                    {s.cashier_name || `Shift ${s.id.slice(0, 8)}`} — Expected KES {Number(s.expected_cash || 0).toLocaleString()}
                                </option>
                            ))}
                        </select>
                    </div>

                    <div className="flex justify-center">
                        <ArrowRight className="text-slate-400" size={20} />
                    </div>

                    <div>
                        <label className="block text-sm font-medium text-slate-700 mb-1">To</label>
                        <select
                            value={targetShiftId}
                            onChange={(e) => setTargetShiftId(e.target.value)}
                            className="w-full rounded-md border border-slate-300 px-3 py-2 text-sm focus:ring-2 focus:ring-blue-500 outline-none bg-white"
                        >
                            <option value="">Select target shift…</option>
                            {activeShifts
                                .filter((s) => s.id !== sourceShiftId)
                                .map((s) => (
                                    <option key={s.id} value={s.id}>
                                        {s.cashier_name || `Shift ${s.id.slice(0, 8)}`} — Expected KES {Number(s.expected_cash || 0).toLocaleString()}
                                    </option>
                                ))}
                        </select>
                    </div>

                    {sourceShift && (
                        <div className="rounded bg-slate-50 border border-slate-200 p-2 text-xs text-slate-600">
                            Available in source: <span className="font-bold text-slate-900">KES {available.toLocaleString()}</span>
                        </div>
                    )}

                    <div>
                        <label className="block text-sm font-medium text-slate-700 mb-1">
                            Amount (KES)
                        </label>
                        <input
                            required
                            type="number"
                            min="1"
                            step="any"
                            value={amount}
                            onChange={(e) => setAmount(e.target.value)}
                            placeholder="e.g. 5000"
                            className="w-full rounded-md border border-slate-300 px-3 py-2 text-lg focus:ring-2 focus:ring-blue-500 outline-none"
                            disabled={!sourceShiftId || !targetShiftId}
                        />
                    </div>

                    <div>
                        <label className="block text-sm font-medium text-slate-700 mb-1">
                            Reason (optional)
                        </label>
                        <input
                            type="text"
                            maxLength={500}
                            value={reason}
                            onChange={(e) => setReason(e.target.value)}
                            placeholder="e.g. Change for afternoon rush"
                            className="w-full rounded-md border border-slate-300 px-3 py-2 text-sm focus:ring-2 focus:ring-blue-500 outline-none"
                        />
                    </div>

                    {sourceShift && targetShift && amount && Number(amount) > 0 && (
                        <div className="rounded-lg bg-blue-50 border border-blue-200 p-3 text-xs text-blue-800">
                            After confirmation: source expected ↓ by KES {Number(amount).toLocaleString()}, target expected ↑ by KES {Number(amount).toLocaleString()}. Cash doesn't move until the target cashier confirms.
                        </div>
                    )}
                </form>

                <div className="p-4 border-t border-slate-200 flex justify-end gap-2 bg-slate-50 rounded-b-xl">
                    <button
                        type="button"
                        onClick={onClose}
                        className="px-4 py-2 text-sm font-medium text-slate-600 hover:bg-slate-200 rounded-lg"
                        disabled={submitting}
                    >
                        Cancel
                    </button>
                    <button
                        type="button"
                        onClick={handleSubmit}
                        disabled={submitting || !sourceShiftId || !targetShiftId || !amount}
                        className="px-4 py-2 text-sm font-medium text-white bg-blue-600 hover:bg-blue-700 rounded-lg disabled:opacity-50 flex items-center gap-2"
                    >
                        {submitting ? <Loader2 size={16} className="animate-spin" /> : <ArrowRight size={16} />}
                        {submitting ? "Creating…" : "Create Transfer"}
                    </button>
                </div>
            </div>
        </div>
    );
}