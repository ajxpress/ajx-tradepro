import { AlertTriangle, CheckCircle2, Loader2, X } from "lucide-react";
import { useEffect, useState } from "react";
import { extractErrorMessage } from "../lib/api";
import { approveShift, type CashierShift } from "../lib/cashierShifts";

interface Props {
    isOpen: boolean;
    onClose: () => void;
    shift: CashierShift;
    onSuccess: () => void;
}

export default function ApproveShiftModal({
    isOpen,
    onClose,
    shift,
    onSuccess,
}: Props) {
    const [notes, setNotes] = useState("");
    const [submitting, setSubmitting] = useState(false);
    const [error, setError] = useState<string | null>(null);

    useEffect(() => {
        if (isOpen) {
            setNotes("");
            setError(null);
        }
    }, [isOpen]);

    if (!isOpen) return null;

    const variance = Number(shift.variance || 0);
    const expected = Number(shift.expected_cash || 0);
    const actual = Number(shift.actual_cash || 0);

    const handleSubmit = async (e: React.FormEvent) => {
        e.preventDefault();
        setError(null);
        setSubmitting(true);
        try {
            await approveShift(shift.id, notes || undefined);
            onSuccess();
            onClose();
        } catch (err) {
            setError(extractErrorMessage(err, "Failed to approve shift"));
        } finally {
            setSubmitting(false);
        }
    };

    return (
        <div className="fixed inset-0 z-[120] flex items-center justify-center bg-black/50 p-4">
            <div className="bg-white rounded-xl shadow-xl w-full max-w-md">
                <div className="p-5 border-b border-slate-200 flex items-center justify-between">
                    <div>
                        <h2 className="text-lg font-bold text-slate-900">Approve Variance</h2>
                        <p className="text-xs text-slate-500">
                            Review the discrepancy and approve or flag for investigation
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

                    <div className="bg-slate-50 border border-slate-200 rounded-lg p-3 space-y-1">
                        <div className="flex justify-between text-sm">
                            <span className="text-slate-600">Expected</span>
                            <span className="font-semibold text-slate-900">
                                KES {expected.toLocaleString()}
                            </span>
                        </div>
                        <div className="flex justify-between text-sm">
                            <span className="text-slate-600">Counted</span>
                            <span className="font-semibold text-slate-900">
                                KES {actual.toLocaleString()}
                            </span>
                        </div>
                        <div className="flex justify-between text-sm border-t border-slate-300 pt-2 mt-2">
                            <span className="font-medium">Variance</span>
                            <span
                                className={`font-bold ${variance === 0
                                        ? "text-green-700"
                                        : variance > 0
                                            ? "text-blue-700"
                                            : "text-red-700"
                                    }`}
                            >
                                {variance > 0 ? "+" : ""}KES {variance.toLocaleString()}
                            </span>
                        </div>
                    </div>

                    {shift.notes && (
                        <div className="rounded-lg bg-slate-50 border border-slate-200 p-3 text-xs text-slate-700">
                            <div className="font-semibold text-slate-600 mb-1">Cashier's notes:</div>
                            <div className="whitespace-pre-wrap">{shift.notes}</div>
                        </div>
                    )}

                    <div>
                        <label className="block text-sm font-medium text-slate-700 mb-1">
                            Approval notes (optional)
                        </label>
                        <textarea
                            value={notes}
                            onChange={(e) => setNotes(e.target.value)}
                            rows={3}
                            maxLength={500}
                            placeholder="e.g. Verified with cashier — change calculation error. Approved."
                            className="w-full rounded-md border border-slate-300 px-3 py-2 text-sm focus:ring-2 focus:ring-blue-500 outline-none resize-none"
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
                        disabled={submitting}
                        className="px-4 py-2 text-sm font-medium text-white bg-green-600 hover:bg-green-700 rounded-lg disabled:opacity-50 flex items-center gap-2"
                    >
                        {submitting ? <Loader2 size={16} className="animate-spin" /> : <CheckCircle2 size={16} />}
                        {submitting ? "Approving…" : "Approve"}
                    </button>
                </div>
            </div>
        </div>
    );
}