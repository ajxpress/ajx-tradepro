import { AlertTriangle, CheckCircle2, Loader2, X } from "lucide-react";
import { useEffect, useState } from "react";
import { extractErrorMessage } from "../lib/api";
import {
    ADJUSTMENT_DIRECTION,
    ADJUSTMENT_LABELS,
    createAdjustment,
    type AdjustmentType,
    type CashAdjustment,
} from "../lib/cashAdjustments";
import type { CashierShift } from "../lib/cashierShifts";

interface Props {
    isOpen: boolean;
    onClose: () => void;
    branchId: string;
    sessionId: string;
    shiftId: string;
    shift: CashierShift;
    allowedTypes: AdjustmentType[];
    onSuccess: (adj: CashAdjustment) => void;
}

export default function CashAdjustmentModal({
    isOpen,
    onClose,
    branchId,
    sessionId,
    shiftId,
    shift,
    allowedTypes,
    onSuccess,
}: Props) {
    const [adjustmentType, setAdjustmentType] = useState<AdjustmentType>(
        allowedTypes[0] || "PETTY_CASH"
    );
    const [amount, setAmount] = useState("");
    const [reason, setReason] = useState("");
    const [submitting, setSubmitting] = useState(false);
    const [error, setError] = useState<string | null>(null);

    useEffect(() => {
        if (isOpen) {
            setAdjustmentType(allowedTypes[0] || "PETTY_CASH");
            setAmount("");
            setReason("");
            setError(null);
        }
        // eslint-disable-next-line react-hooks/exhaustive-deps
    }, [isOpen]);

    if (!isOpen) return null;

    const direction = ADJUSTMENT_DIRECTION[adjustmentType];
    const numericAmount = Number(amount || 0);
    const signedAmount =
        direction === "OUT"
            ? -numericAmount
            : direction === "IN"
                ? numericAmount
                : numericAmount; // BOTH (OTHER) — user enters signed
    const currentExpected = Number(shift.expected_cash || 0);

    const handleSubmit = async (e: React.FormEvent) => {
        e.preventDefault();
        setError(null);

        if (numericAmount === 0) {
            setError("Enter a non-zero amount");
            return;
        }
        if (!reason.trim()) {
            setError("Reason is required");
            return;
        }

        setSubmitting(true);
        try {
            const adj = await createAdjustment({
                branch_id: branchId,
                session_id: sessionId,
                shift_id: shiftId,
                adjustment_type: adjustmentType,
                amount: signedAmount,
                reason: reason.trim(),
            });
            onSuccess(adj);
            onClose();
        } catch (err) {
            setError(extractErrorMessage(err, "Failed to record adjustment"));
        } finally {
            setSubmitting(false);
        }
    };

    return (
        <div className="fixed inset-0 z-[120] flex items-center justify-center bg-black/50 p-4">
            <div className="bg-white rounded-xl shadow-xl w-full max-w-md">
                <div className="p-5 border-b border-slate-200 flex items-center justify-between">
                    <div>
                        <h2 className="text-lg font-bold text-slate-900">Record Cash Adjustment</h2>
                        <p className="text-xs text-slate-500">
                            Petty cash, deposits, owner draws, injections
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
                        <label className="block text-sm font-medium text-slate-700 mb-1">Type</label>
                        <select
                            value={adjustmentType}
                            onChange={(e) => setAdjustmentType(e.target.value as AdjustmentType)}
                            className="w-full rounded-md border border-slate-300 px-3 py-2 text-sm focus:ring-2 focus:ring-blue-500 outline-none bg-white"
                        >
                            {allowedTypes.map((t) => (
                                <option key={t} value={t}>
                                    {ADJUSTMENT_LABELS[t]} ({ADJUSTMENT_DIRECTION[t] === "OUT" ? "cash out" : ADJUSTMENT_DIRECTION[t] === "IN" ? "cash in" : "either"})
                                </option>
                            ))}
                        </select>
                    </div>

                    <div>
                        <label className="block text-sm font-medium text-slate-700 mb-1">
                            Amount (KES) {direction === "BOTH" && <span className="text-xs text-slate-400">— negative for cash out</span>}
                        </label>
                        <input
                            required
                            type="number"
                            step="0.01"
                            value={amount}
                            onChange={(e) => setAmount(e.target.value)}
                            placeholder={direction === "OUT" ? "e.g. 500" : direction === "IN" ? "e.g. 2000" : "e.g. -500 or 500"}
                            className="w-full rounded-md border border-slate-300 px-3 py-2 text-lg focus:ring-2 focus:ring-blue-500 outline-none"
                            autoFocus
                        />
                    </div>

                    <div>
                        <label className="block text-sm font-medium text-slate-700 mb-1">
                            Reason <span className="text-red-600">*</span>
                        </label>
                        <input
                            required
                            type="text"
                            maxLength={500}
                            value={reason}
                            onChange={(e) => setReason(e.target.value)}
                            placeholder="e.g. Bought cleaning supplies"
                            className="w-full rounded-md border border-slate-300 px-3 py-2 text-sm focus:ring-2 focus:ring-blue-500 outline-none"
                        />
                    </div>

                    {numericAmount > 0 && (
                        <div className="rounded-lg bg-slate-50 border border-slate-200 p-3 text-xs text-slate-700">
                            <div className="flex justify-between">
                                <span>Current expected</span>
                                <span className="font-semibold">KES {currentExpected.toLocaleString()}</span>
                            </div>
                            <div className="flex justify-between mt-1">
                                <span>After adjustment</span>
                                <span className="font-semibold text-blue-700">
                                    KES {(currentExpected + signedAmount).toLocaleString()}
                                </span>
                            </div>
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
                        disabled={submitting || !amount || !reason.trim()}
                        className="px-4 py-2 text-sm font-medium text-white bg-blue-600 hover:bg-blue-700 rounded-lg disabled:opacity-50 flex items-center gap-2"
                    >
                        {submitting ? <Loader2 size={16} className="animate-spin" /> : <CheckCircle2 size={16} />}
                        {submitting ? "Recording…" : "Record Adjustment"}
                    </button>
                </div>
            </div>
        </div>
    );
}