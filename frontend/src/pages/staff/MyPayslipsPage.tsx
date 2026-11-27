import { api } from "@/lib/api";
import { useAuthStore } from "@/lib/auth";
import { format } from "date-fns";
import { Wallet } from "lucide-react";
import { useEffect, useState } from "react";

export default function MyPayslipsPage() {
    const { user } = useAuthStore();
    const [slips, setSlips] = useState<any[]>([]);
    const [loading, setLoading] = useState(true);

    useEffect(() => {
        if (!user) return;
        api.get(`/payroll/staff/${user.id}/payroll-history`)
            .then(res => setSlips(res.data))
            .catch(() => setSlips([]))
            .finally(() => setLoading(false));
    }, [user]);

    return (
        <div className="space-y-6">
            <div>
                <h1 className="text-2xl font-bold text-slate-900">My Payslips</h1>
                <p className="text-sm text-slate-500">Your salary history and outstanding balances.</p>
            </div>

            {loading ? (
                <div className="text-center py-20 text-slate-500">Loading...</div>
            ) : slips.length === 0 ? (
                <div className="bg-white rounded-xl border border-slate-200 p-12 text-center">
                    <Wallet className="h-12 w-12 mx-auto text-slate-300 mb-3" />
                    <p className="text-slate-500">No payslips yet.</p>
                </div>
            ) : (
                <div className="bg-white rounded-xl border border-slate-200 overflow-hidden shadow-sm">
                    <table className="w-full text-sm text-left">
                        <thead className="bg-slate-50 text-slate-500 border-b border-slate-200">
                            <tr>
                                <th className="px-6 py-4">Period</th>
                                <th className="px-6 py-4">Net Pay</th>
                                <th className="px-6 py-4">Paid</th>
                                <th className="px-6 py-4">Outstanding</th>
                                <th className="px-6 py-4">Status</th>
                            </tr>
                        </thead>
                        <tbody className="divide-y divide-slate-100">
                            {slips.map((s, i) => (
                                <tr key={i} className="hover:bg-slate-50">
                                    <td className="px-6 py-4 font-medium">{format(new Date(s.period_start), "MMM d")} - {format(new Date(s.period_end), "MMM d, yyyy")}</td>
                                    <td className="px-6 py-4">KES {Number(s.net_pay).toLocaleString()}</td>
                                    <td className="px-6 py-4 text-green-600 font-medium">KES {Number(s.amount_paid).toLocaleString()}</td>
                                    <td className="px-6 py-4 text-red-500 font-medium">KES {Number(s.outstanding).toLocaleString()}</td>
                                    <td className="px-6 py-4">
                                        <span className={`inline-flex items-center px-2.5 py-1 rounded-full text-xs font-medium ${s.status === "PAID" ? "bg-green-100 text-green-700" :
                                                s.status === "APPROVED" ? "bg-emerald-100 text-emerald-700" :
                                                    "bg-slate-100 text-slate-700"
                                            }`}>{s.status}</span>
                                    </td>
                                </tr>
                            ))}
                        </tbody>
                    </table>
                </div>
            )}
        </div>
    );
}