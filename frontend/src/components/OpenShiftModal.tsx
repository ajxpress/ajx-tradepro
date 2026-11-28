import { AlertTriangle, Loader2, Wallet, X } from "lucide-react";
import { useState } from "react";
import { extractErrorMessage } from "../lib/api";
import { openShift } from "../lib/cashierShifts";

interface Props {
    isOpen: boolean;
    onClose: () => void;
    branchId: string;
    onSuccess: () => void;
}

export default function OpenShiftModal({
    isOpen,
    onClose,
    branchId,
    onSuccess,
}: Props) {
    const [openingCash, setOpeningCash] = useState("");
    const [submitting, setSubmitting] = useState(false);
    const [error, setError] = useState<string | null>(null);

    if (!isOpen) return null;

    const handleSubmit = async (e: React.FormEvent) => {
        e.preventDefault();
        setError(null);
        setSubmitting(true);
        try {
            await openShift(branchId, Number(openingCash) || 0);
            setOpeningCash("");
            onSuccess();
            onClose();
        } catch (err) {
            setError(extractErrorMessage(err, "Failed to open shift"));
        } finally {
            setSubmitting(false);
        }
    };

    return (
        <div className="fixed inset-0 z-[120] flex items-center justify-center bg-black/50 p-4">
            <div className="bg-white rounded-xl shadow-xl w-full max-w-md">
                <div className="p-5 border-b border-slate-200 flex items-center justify-between">
                    <div className="flex items-center gap-2">
                        <div className="p-2 bg-blue-100 rounded-lg">
                            <Wallet size={20} className="text-blue-700" />
                        </div>
                        <div>
                            <h2 className="text-lg font-bold text-slate-900">
                                Open Your Shift
                            </h2>
                            <p className="text-xs text-slate-500">
                                Start your drawer for this session
                            </p>
                        </div>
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

                    <div>
                        <label className="block text-sm font-medium text-slate-700 mb-1">
                            Opening Cash in Drawer (KES)
                        </label>
                        <input
                            required
                            type="number"
                            min="0"
                            step="0.01"
                            value={openingCash}
                            onChange={(e) => setOpeningCash(e.target.value)}
                            placeholder="e.g. 2000"
                            className="w-full rounded-md border border-slate-300 px-3 py-2 text-lg focus:ring-2 focus:ring-blue-500 outline-none"
                            autoFocus
                        />
                        <p className="text-xs text-slate-500 mt-1">
                            Enter 0 if you're starting with no cash in your drawer.
                        </p>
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
                        disabled={submitting || openingCash === ""}
                        className="px-4 py-2 text-sm font-medium text-white bg-blue-600 hover:bg-blue-700 rounded-lg disabled:opacity-50 flex items-center gap-2"
                    >
                        {submitting ? (
                            <Loader2 size={16} className="animate-spin" />
                        ) : (
                            <Wallet size={16} />
                        )}
                        {submitting ? "Opening…" : "Open Shift"}
                    </button>
                </div>
            </div>
        </div>
    );
}