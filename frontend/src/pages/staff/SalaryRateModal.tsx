import { api } from "@/lib/api";
import { format } from "date-fns";
import { Loader2, Plus, X } from "lucide-react";
import { useEffect, useState } from "react";

interface SalaryRateModalProps {
    isOpen: boolean;
    onClose: () => void;
    employee: any | null;
    onSuccess: () => void;
}

export default function SalaryRateModal({ isOpen, onClose, employee, onSuccess }: SalaryRateModalProps) {
    const [rates, setRates] = useState<any[]>([]);
    const [loading, setLoading] = useState(false);
    const [submitting, setSubmitting] = useState(false);
    const [error, setError] = useState<string | null>(null);

    const [amount, setAmount] = useState("");
    const [effectiveFrom, setEffectiveFrom] = useState(format(new Date(), "yyyy-MM-dd"));
    const [reason, setReason] = useState("");

    useEffect(() => {
        if (isOpen && employee) {
            setLoading(true);
            api.get(`/payroll/employees/${employee.id}/salary-rates`)
                .then(res => setRates(res.data))
                .catch(() => setError("Failed to load salary history"))
                .finally(() => setLoading(false));
        }
    }, [isOpen, employee]);

    const handleSubmit = async (e: React.FormEvent) => {
        e.preventDefault();
        if (!employee) return;
        setError(null);
        setSubmitting(true);
        try {
            await api.post(`/payroll/employees/${employee.id}/salary-rates`, {
                amount: Number(amount),
                payment_frequency: "MONTHLY",
                effective_from: effectiveFrom,
                reason: reason || "Salary review"
            });
            // Reload
            const res = await api.get(`/payroll/employees/${employee.id}/salary-rates`);
            setRates(res.data);
            setAmount(""); setReason("");
            onSuccess();
        } catch (err: any) {
            setError(err.response?.data?.detail || "Failed to add salary rate");
        } finally {
            setSubmitting(false);
        }
    };

    if (!isOpen || !employee) return null;

    return (
        <div className="fixed inset-0 z-[60] flex items-center justify-center bg-black/50 p-4">
            <div className="bg-white rounded-xl shadow-xl w-full max-w-lg flex flex-col max-h-[90vh]">
                <div className="px-6 py-4 border-b border-slate-200 flex justify-between items-center">
                    <div>
                        <h2 className="text-lg font-bold text-slate-900">Salary History</h2>
                        <p className="text-sm text-slate-500">{employee.job_title} — {employee.employee_number}</p>
                    </div>
                    <button onClick={onClose} className="p-2 hover:bg-slate-100 rounded"><X size={20} /></button>
                </div>

                <div className="p-6 overflow-y-auto space-y-6">
                    {/* Current history */}
                    <div>
                        <h3 className="text-xs font-semibold text-slate-500 uppercase tracking-wider mb-3">Rate History</h3>
                        {loading ? <p className="text-sm text-slate-400">Loading...</p> : (
                            <div className="border border-slate-200 rounded-lg divide-y divide-slate-100">
                                {rates.length === 0 ? (
                                    <div className="p-4 text-center text-sm text-slate-500">No rates on file</div>
                                ) : rates.map((r) => (
                                    <div key={r.id} className="p-3 flex justify-between items-center text-sm">
                                        <div>
                                            <div className="font-semibold text-slate-900">KES {Number(r.amount).toLocaleString()} / {r.payment_frequency.toLowerCase()}</div>
                                            <div className="text-xs text-slate-500">{r.reason || "Salary"}</div>
                                        </div>
                                        <div className="text-xs text-slate-500">{format(new Date(r.effective_from), "MMM d, yyyy")}</div>
                                    </div>
                                ))}
                            </div>
                        )}
                    </div>

                    {/* Add new rate */}
                    <div>
                        <h3 className="text-xs font-semibold text-slate-500 uppercase tracking-wider mb-3">Add New Rate</h3>
                        {error && <div className="text-red-600 text-sm mb-2">{error}</div>}
                        <form onSubmit={handleSubmit} className="space-y-3">
                            <div className="grid grid-cols-2 gap-3">
                                <div>
                                    <label className="block text-xs font-medium text-slate-700 mb-1">Amount (KES)</label>
                                    <input required type="number" step="0.01" value={amount} onChange={e => setAmount(e.target.value)} className="w-full rounded-md border border-slate-300 px-3 py-2 text-sm" placeholder="e.g. 50000" />
                                </div>
                                <div>
                                    <label className="block text-xs font-medium text-slate-700 mb-1">Effective From</label>
                                    <input required type="date" value={effectiveFrom} onChange={e => setEffectiveFrom(e.target.value)} className="w-full rounded-md border border-slate-300 px-3 py-2 text-sm" />
                                </div>
                            </div>
                            <div>
                                <label className="block text-xs font-medium text-slate-700 mb-1">Reason</label>
                                <input value={reason} onChange={e => setReason(e.target.value)} className="w-full rounded-md border border-slate-300 px-3 py-2 text-sm" placeholder="e.g. Annual review, promotion" />
                            </div>
                            <button type="submit" disabled={submitting} className="w-full py-2 bg-blue-600 text-white rounded-md text-sm font-medium hover:bg-blue-700 disabled:opacity-50 flex justify-center items-center">
                                {submitting ? <Loader2 className="animate-spin" size={16} /> : <><Plus size={16} className="mr-1" /> Add Salary Rate</>}
                            </button>
                        </form>
                    </div>
                </div>
            </div>
        </div>
    );
}