import { AlertTriangle, CheckCircle2, Loader2, X } from "lucide-react";
import { useEffect, useState } from "react";
import { extractErrorMessage } from "../lib/api";
import {
    closeShift,
    forceCloseShift,
    type CashierShift,
} from "../lib/cashierShifts";

interface Props {
    isOpen: boolean;
    onClose: () => void;
    shift: CashierShift;
    expectedCash: string;
    mode?: "self" | "force";
    onSuccess: () => void;
}

export default function CloseShiftModal({
    isOpen,
    onClose,
    shift,
    expectedCash,
    mode = "self",
    onSuccess,
}: Props) {
    const [actualCash, setActualCash] = useState("");
    const [notes, setNotes] = useState("");
    const [reason, setReason] = useState("");
    const [submitting, setSubmitting] = useState(false);
    const [error, setError] = useState<string | null>(null);

    useEffect(() => {
        if (isOpen) {
            setActualCash("");
            setNotes("");
            setReason("");
            setError(null);
        }
    }, [isOpen]);

    if (!isOpen) return null;

    const expected = Number(expectedCash || 0);
    const actual = Number(actualCash || 0);
    const variance = actualCash === "" ? null : actual - expected;
    const isForce = mode === "force";

    const handleSubmit = async (e: React.FormEvent) => {
        e.preventDefault();
        setError(null);

        if (isForce && reason.trim().length < 3) {
            setError("Please provide a reason (at least 3 characters) for the force-close.");
            return;
        }

        setSubmitting(true);
        try {
            if (isForce) {
                await forceCloseShift(shift.id, actual, reason.trim(), notes || undefined);
            } else {
                await closeShift(shift.id, actual, notes || undefined);
            }
            onSuccess();
            onClose();
        } catch (err) {
            setError(extractErrorMessage(err, "Failed to close shift"));
        } finally {
            setSubmitting(false);
        }
    };

    return (
        <div className="fixed inset-0 z-[120] flex items-center justify-center bg-black/50 p-4">
            <div className="bg-white rounded-xl shadow-xl w-full max-w-md">
                <div className="p-5 border-b border-slate-200 flex items-center justify-between">
                    <div>
                        <h2 className="text-lg font-bold text-slate-900">
                            {isForce ? "Force-Close Cashier Shift" : "Close Shift"}
                        </h2>
                        <p className="text-xs text-slate-500">
                            {isForce
                                ? "Manager action — this will be logged in the audit trail"
                                : "Count your drawer and reconcile"}
                        </p>
                    </div>
                    <button
                        onClick={onClose}
                        className="p-2 hover:bg-slate-100 rounded-full"
                        aria-label="Close"
                    >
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

                    {isForce && (
                        <div className="px-3 py-2 rounded bg-amber-50 border border-amber-200 text-amber-800 text-xs">
                            ⚠️ You are closing another cashier's shift. The cashier will see
                            this in their shift history with your name attached.
                        </div>
                    )}

                    <div className="bg-slate-50 border border-slate-200 rounded-lg p-3 space-y-1">
                        <div className="flex justify-between text-sm">
                            <span className="text-slate-600">Opening Cash</span>
                            <span className="font-semibold text-slate-900">
                                KES {Number(shift.opening_cash).toLocaleString()}
                            </span>
                        </div>
                        <div className="flex justify-between text-sm">
                            <span className="text-slate-600">Expected in Drawer</span>
                            <span className="font-bold text-blue-700">
                                KES {expected.toLocaleString()}
                            </span>
                        </div>
                    </div>

                    <div>
                        <label className="block text-sm font-medium text-slate-700 mb-1">
                            Actual Cash Counted (KES)
                        </label>
                        <input
                            required
                            type="number"
                            min="0"
                            step="0.01"
                            value={actualCash}
                            onChange={(e) => setActualCash(e.target.value)}
                            placeholder="e.g. 15000"
                            className="w-full rounded-md border border-slate-300 px-3 py-2 text-lg focus:ring-2 focus:ring-blue-500 outline-none"
                            autoFocus
                        />
                    </div>

                    {variance !== null && (
                        <div
                            className={`rounded-lg p-3 text-sm font-medium flex items-center gap-2 ${variance === 0
                                    ? "bg-green-50 border border-green-200 text-green-700"
                                    : variance > 0
                                        ? "bg-blue-50 border border-blue-200 text-blue-700"
                                        : "bg-red-50 border border-red-200 text-red-700"
                                }`}
                        >
                            <CheckCircle2 size={16} />
                            {variance === 0 ? (
                                <span>Balanced — no variance.</span>
                            ) : variance > 0 ? (
                                <span>Overage: +KES {variance.toLocaleString()}</span>
                            ) : (
                                <span>Shortage: −KES {Math.abs(variance).toLocaleString()}</span>
                            )}
                        </div>
                    )}

                    {variance !== null && variance !== 0 && (
                        <div className="rounded-lg bg-amber-50 border border-amber-200 p-3 text-xs text-amber-800">
                            Non-zero variance will require manager approval before the shift
                            is fully closed.
                        </div>
                    )}

                    {isForce && (
                        <div>
                            <label className="block text-sm font-medium text-slate-700 mb-1">
                                Reason for force-close <span className="text-red-600">*</span>
                            </label>
                            <input
                                type="text"
                                required
                                minLength={3}
                                maxLength={500}
                                value={reason}
                                onChange={(e) => setReason(e.target.value)}
                                placeholder="e.g. Cashier left without closing shift"
                                className="w-full rounded-md border border-slate-300 px-3 py-2 text-sm focus:ring-2 focus:ring-blue-500 outline-none"
                            />
                        </div>
                    )}

                    <div>
                        <label className="block text-sm font-medium text-slate-700 mb-1">
                            Notes (optional)
                        </label>
                        <input
                            type="text"
                            value={notes}
                            onChange={(e) => setNotes(e.target.value)}
                            placeholder="e.g. Left KES 500 for change"
                            className="w-full rounded-md border border-slate-300 px-3 py-2 text-sm focus:ring-2 focus:ring-blue-500 outline-none"
                        />
                    </div>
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
                        disabled={submitting || actualCash === ""}
                        className={`px-4 py-2 text-sm font-medium text-white rounded-lg disabled:opacity-50 flex items-center gap-2 ${isForce
                                ? "bg-red-600 hover:bg-red-700"
                                : "bg-blue-600 hover:bg-blue-700"
                            }`}
                    >
                        {submitting ? (
                            <Loader2 size={16} className="animate-spin" />
                        ) : (
                            <CheckCircle2 size={16} />
                        )}
                        {submitting
                            ? isForce
                                ? "Force-closing…"
                                : "Closing…"
                            : isForce
                                ? "Force-Close Shift"
                                : "Close Shift"}
                    </button>
                </div>
            </div>
        </div>
    );
}