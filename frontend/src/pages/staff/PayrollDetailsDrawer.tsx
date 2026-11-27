import { api } from "@/lib/api";
import { format } from "date-fns";
import { CreditCard, Loader2, X } from "lucide-react";
import { useEffect, useState } from "react";

interface PayrollDetailsDrawerProps {
    isOpen: boolean;
    onClose: () => void;
    runId: string | null;
    onUpdate: () => void;
}

export default function PayrollDetailsDrawer({ isOpen, onClose, runId, onUpdate }: PayrollDetailsDrawerProps) {
    const [run, setRun] = useState<any>(null);
    const [loading, setLoading] = useState(false);
    const [actioning, setActioning] = useState(false);
    const [payModalItem, setPayModalItem] = useState<any>(null);

    // Payment form state
    const [payAmount, setPayAmount] = useState("");
    const [payMethod, setPayMethod] = useState("CASH");
    const [payRef, setPayRef] = useState("");

    const fetchRun = async () => {
        if (!runId) return;
        setLoading(true);
        try {
            const res = await api.get(`/payroll/runs/${runId}`);
            setRun(res.data);
        } catch (err) {
            console.error(err);
        } finally {
            setLoading(false);
        }
    };

    useEffect(() => {
        if (isOpen && runId) fetchRun();
    }, [isOpen, runId]);

    const handleLifecycle = async (action: "review" | "approve") => {
        if (!confirm(`Are you sure you want to ${action} this payroll run?`)) return;
        setActioning(true);
        try {
            await api.post(`/payroll/runs/${runId}/${action}`);
            await fetchRun();
            onUpdate();
        } catch (err: any) {
            alert(err.response?.data?.detail || `Failed to ${action}`);
        } finally {
            setActioning(false);
        }
    };

    const handlePay = async (e: React.FormEvent) => {
        e.preventDefault();
        if (!payModalItem) return;
        setActioning(true);
        try {
            await api.post(`/payroll/items/${payModalItem.id}/payments`, {
                amount: Number(payAmount),
                payment_date: format(new Date(), "yyyy-MM-dd"),
                payment_method: payMethod,
                reference: payRef || null,
                idempotency_key: crypto.randomUUID(),
            });
            setPayModalItem(null);
            setPayAmount("");
            setPayRef("");
            await fetchRun();
            onUpdate();
        } catch (err: any) {
            alert(err.response?.data?.detail || "Payment failed");
        } finally {
            setActioning(false);
        }
    };

    if (!isOpen) return null;

    return (
        <>
            <div className="drawer-backdrop" onClick={onClose} />
            <div className="drawer-panel">
                <div className="drawer-header">
                    <div>
                        <h2>Payroll Run Details</h2>
                        {run && (
                            <p className="text-sm text-slate-500">
                                {format(new Date(run.period_start), "MMM d")} - {format(new Date(run.period_end), "MMM d, yyyy")}
                            </p>
                        )}
                    </div>
                    <button className="close-btn" onClick={onClose}><X /></button>
                </div>

                <div className="drawer-body">
                    {loading || !run ? (
                        <div className="flex justify-center p-8"><Loader2 className="animate-spin text-blue-600" /></div>
                    ) : (
                        <>
                            {/* Lifecycle Controls */}
                            <div className="lifecycle-bar">
                                <div className="flex items-center gap-2">
                                    <span className={`status-badge ${run.status.toLowerCase()}`}>{run.status}</span>
                                    <span className="font-semibold text-slate-900 ml-2">Total: KES {Number(run.total_net_pay).toLocaleString()}</span>
                                </div>
                                <div className="flex gap-2">
                                    {run.status === "DRAFT" && (
                                        <button onClick={() => handleLifecycle("review")} disabled={actioning} className="btn btn-blue">
                                            {actioning ? "..." : "Mark as Reviewed"}
                                        </button>
                                    )}
                                    {run.status === "REVIEWED" && (
                                        <button onClick={() => handleLifecycle("approve")} disabled={actioning} className="btn btn-green">
                                            {actioning ? "..." : "Approve Run"}
                                        </button>
                                    )}
                                </div>
                            </div>

                            {/* Payslips Table */}
                            <table className="payslip-table">
                                <thead>
                                    <tr>
                                        <th>Employee</th>
                                        <th>Base</th>
                                        <th>Deductions</th>
                                        <th>Net Pay</th>
                                        <th>Paid</th>
                                        <th className="text-right">Action</th>
                                    </tr>
                                </thead>
                                <tbody>
                                    {run.items.map((item: any) => {
                                        const outstanding = Number(item.net_pay) - Number(item.amount_paid);
                                        return (
                                            <tr key={item.id}>
                                                <td>
                                                    <div className="font-medium text-slate-900">{item.employee_name}</div>
                                                    <div className="text-xs text-slate-500">{item.eligible_days} days</div>
                                                </td>
                                                <td>KES {Number(item.contractual_salary).toLocaleString()}</td>
                                                <td className="text-red-500">- KES {Number(item.deductions).toLocaleString()}</td>
                                                <td className="font-semibold">KES {Number(item.net_pay).toLocaleString()}</td>
                                                <td className="text-green-600">KES {Number(item.amount_paid).toLocaleString()}</td>
                                                <td className="text-right">
                                                    {run.status !== "DRAFT" && run.status !== "REVIEWED" && outstanding > 0 && (
                                                        <button
                                                            onClick={() => { setPayModalItem(item); setPayAmount(outstanding.toString()); }}
                                                            className="btn btn-sm btn-outline"
                                                        >
                                                            <CreditCard size={14} className="mr-1" /> Pay
                                                        </button>
                                                    )}
                                                    {outstanding <= 0 && <span className="text-xs text-green-600 font-medium">Paid</span>}
                                                </td>
                                            </tr>
                                        );
                                    })}
                                </tbody>
                            </table>
                        </>
                    )}
                </div>
            </div>

            {/* Payment Modal overlay */}
            {payModalItem && (
                <div className="fixed inset-0 z-[60] flex items-center justify-center bg-black/60 p-4">
                    <div className="bg-white rounded-xl shadow-xl w-full max-w-sm p-6 space-y-4">
                        <h3 className="font-bold text-lg text-slate-900">Record Payment</h3>
                        <p className="text-sm text-slate-500">Paying: <span className="font-medium text-slate-900">{payModalItem.employee_name}</span></p>

                        <form onSubmit={handlePay} className="space-y-4">
                            <div>
                                <label className="block text-sm font-medium text-slate-700 mb-1">Amount (KES)</label>
                                <input required type="number" step="0.01" value={payAmount} onChange={e => setPayAmount(e.target.value)} className="w-full rounded-md border border-slate-300 px-3 py-2 text-lg font-semibold" />
                            </div>
                            <div>
                                <label className="block text-sm font-medium text-slate-700 mb-1">Method</label>
                                <select value={payMethod} onChange={e => setPayMethod(e.target.value)} className="w-full rounded-md border border-slate-300 px-3 py-2">
                                    <option value="CASH">Cash</option>
                                    <option value="MPESA">M-Pesa</option>
                                    <option value="BANK">Bank Transfer</option>
                                </select>
                            </div>
                            {payMethod !== "CASH" && (
                                <div>
                                    <label className="block text-sm font-medium text-slate-700 mb-1">Reference</label>
                                    <input required value={payRef} onChange={e => setPayRef(e.target.value)} placeholder="e.g. QK123XYZ" className="w-full rounded-md border border-slate-300 px-3 py-2" />
                                </div>
                            )}
                            <div className="flex gap-2 justify-end pt-2">
                                <button type="button" onClick={() => setPayModalItem(null)} className="btn btn-outline">Cancel</button>
                                <button type="submit" disabled={actioning} className="btn btn-blue">{actioning ? "..." : "Confirm Payment"}</button>
                            </div>
                        </form>
                    </div>
                </div>
            )}

            {/* Reuse drawer CSS from POS */}
            <style>{`
                .drawer-backdrop { position: fixed; inset: 0; background: rgba(15,23,42,0.5); z-index: 40; }
                .drawer-panel { position: fixed; top: 0; right: 0; bottom: 0; width: 700px; background: white; z-index: 50; display: flex; flex-direction: column; box-shadow: -4px 0 15px rgba(0,0,0,0.1); }
                .drawer-header { padding: 16px 24px; border-bottom: 1px solid #e2e8f0; display: flex; justify-content: space-between; align-items: flex-start; }
                .drawer-header h2 { margin: 0; font-size: 1.25rem; font-weight: 700; color: #0f172a; }
                .close-btn { background: none; border: none; cursor: pointer; color: #94a3b8; }
                .drawer-body { padding: 24px; overflow-y: auto; flex: 1; }
                .lifecycle-bar { display: flex; justify-content: space-between; align-items: center; padding: 16px; background: #f8fafc; border-radius: 8px; margin-bottom: 24px; border: 1px solid #e2e8f0; }
                .status-badge { padding: 4px 12px; border-radius: 999px; font-size: 0.75rem; font-weight: 600; text-transform: uppercase; }
                .status-badge.draft { background: #f1f5f9; color: #475569; }
                .status-badge.reviewed { background: #dbeafe; color: #1e40af; }
                .status-badge.approved { background: #dcfce7; color: #166534; }
                .status-badge.partially_paid { background: #fef08a; color: #854d0e; }
                .status-badge.paid { background: #bbf7d0; color: #15803d; }
                .btn { padding: 8px 16px; border-radius: 6px; font-weight: 500; font-size: 0.875rem; cursor: pointer; border: none; }
                .btn-sm { padding: 4px 8px; font-size: 0.75rem; }
                .btn-blue { background: #2563eb; color: white; }
                .btn-green { background: #16a34a; color: white; }
                .btn-outline { background: white; border: 1px solid #cbd5e1; color: #334155; }
                .payslip-table { width: 100%; border-collapse: collapse; text-align: left; }
                .payslip-table th { padding: 12px; border-bottom: 1px solid #e2e8f0; font-size: 0.75rem; text-transform: uppercase; color: #64748b; }
                .payslip-table td { padding: 12px; border-bottom: 1px solid #f1f5f9; font-size: 0.875rem; }
            `}</style>
        </>
    );
}