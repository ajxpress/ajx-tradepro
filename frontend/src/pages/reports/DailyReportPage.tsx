import { api } from "@/lib/api";
import { useAuthStore } from "@/lib/auth";
import { format } from "date-fns";
import { AlertTriangle, Loader2, Wallet } from "lucide-react";
import { useEffect, useState } from "react";

type DailySession = {
    id: string;
    session_date: string;
    status: string;
    opening_cash: string;
    expected_cash: string | null;
    actual_cash: string | null;
    variance: string | null;
    opened_at: string;
    closed_at: string | null;
    notes: string | null;
};

export default function DailyReportPage() {
    const { user } = useAuthStore();
    const [sessions, setSessions] = useState<DailySession[]>([]);
    const [activeSession, setActiveSession] = useState<DailySession | null>(null);
    const [isLoading, setIsLoading] = useState(true);

    // Form states
    const [openingCash, setOpeningCash] = useState("");
    const [actualCash, setActualCash] = useState("");
    const [notes, setNotes] = useState("");
    const [isSubmitting, setIsSubmitting] = useState(false);
    const [error, setError] = useState<string | null>(null);

    const fetchSessions = async () => {
        try {
            setIsLoading(true);
            const res = await api.get("/daily-sessions");
            setSessions(res.data);

            // Find if there's an open session today for this user's branch
            const today = format(new Date(), "yyyy-MM-dd");
            const openSession = res.data.find(
                (s: DailySession) => s.status === "OPEN" && s.session_date === today
            );
            setActiveSession(openSession || null);
        } catch (err) {
            console.error("Failed to fetch sessions", err);
        } finally {
            setIsLoading(false);
        }
    };

    useEffect(() => {
        fetchSessions();
    }, []);

    const handleOpen = async (e: React.FormEvent) => {
        e.preventDefault();
        if (!user?.branch_id) {
            setError("You must be assigned to a branch to open a session.");
            return;
        }

        setError(null);
        setIsSubmitting(true);
        try {
            await api.post("/daily-sessions/open", {
                branch_id: user.branch_id,
                opening_cash: openingCash,
            });
            setOpeningCash("");
            await fetchSessions();
        } catch (err: any) {
            setError(err.response?.data?.detail || "Failed to open session");
        } finally {
            setIsSubmitting(false);
        }
    };

    const handleClose = async (e: React.FormEvent) => {
        e.preventDefault();
        if (!activeSession) return;

        setError(null);
        setIsSubmitting(true);
        try {
            await api.post(`/daily-sessions/${activeSession.id}/close`, {
                actual_cash: actualCash,
                notes: notes,
            });
            setActualCash("");
            setNotes("");
            await fetchSessions();
        } catch (err: any) {
            setError(err.response?.data?.detail || "Failed to close session");
        } finally {
            setIsSubmitting(false);
        }
    };

    if (isLoading) return <div className="text-center py-20 text-slate-500">Loading sessions...</div>;

    return (
        <div className="space-y-6">
            <div>
                <h1 className="text-2xl font-bold text-slate-900">Daily Z-Report</h1>
                <p className="text-sm text-slate-500">Reconcile your cash drawer at the start and end of the day.</p>
            </div>

            {error && (
                <div className="bg-red-50 text-red-600 p-3 rounded-md text-sm border border-red-100 flex items-center">
                    <AlertTriangle className="h-4 w-4 mr-2" />
                    {error}
                </div>
            )}

            {/* ACTIVE SESSION VIEW (Cashier closing the day) */}
            {activeSession ? (
                <div className="bg-white rounded-xl border border-slate-200 shadow-sm overflow-hidden">
                    <div className="bg-blue-50 px-6 py-4 border-b border-blue-100 flex items-center justify-between">
                        <div className="flex items-center text-blue-800 font-medium">
                            <Wallet className="h-5 w-5 mr-2" />
                            Session Open for {format(new Date(), "MMMM d, yyyy")}
                        </div>
                        <span className="text-sm text-blue-600">Opening Cash: KES {Number(activeSession.opening_cash).toLocaleString()}</span>
                    </div>

                    <div className="p-6">
                        <h3 className="font-semibold text-slate-900 mb-4">Close Till (Cash Up)</h3>
                        <form onSubmit={handleClose} className="space-y-4 max-w-md">
                            <div>
                                <label className="block text-sm font-medium text-slate-700 mb-1">Actual Cash Counted (KES)</label>
                                <input
                                    required
                                    type="number"
                                    step="0.01"
                                    value={actualCash}
                                    onChange={(e) => setActualCash(e.target.value)}
                                    placeholder="e.g. 15000"
                                    className="w-full text-lg rounded-md border border-slate-300 px-3 py-2 focus:ring-2 focus:ring-blue-500 focus:outline-none"
                                />
                                <p className="text-xs text-slate-500 mt-1">Enter the total cash physically in the drawer right now.</p>
                            </div>
                            <div>
                                <label className="block text-sm font-medium text-slate-700 mb-1">Notes (optional)</label>
                                <input
                                    type="text"
                                    value={notes}
                                    onChange={(e) => setNotes(e.target.value)}
                                    placeholder="e.g. Left KES 500 for change"
                                    className="w-full rounded-md border border-slate-300 px-3 py-2 text-sm focus:ring-2 focus:ring-blue-500 focus:outline-none"
                                />
                            </div>
                            <button
                                type="submit"
                                disabled={isSubmitting}
                                className="w-full py-3 bg-blue-600 text-white rounded-lg font-semibold hover:bg-blue-700 disabled:opacity-50 flex justify-center items-center"
                            >
                                {isSubmitting ? <Loader2 className="h-5 w-5 animate-spin" /> : "Close Session & Calculate Variance"}
                            </button>
                        </form>
                    </div>
                </div>
            ) : (
                /* NO ACTIVE SESSION (Start the day) */
                <div className="bg-white rounded-xl border border-slate-200 shadow-sm p-6 max-w-md">
                    <h3 className="font-semibold text-slate-900 mb-4">Start Your Day</h3>
                    <form onSubmit={handleOpen} className="space-y-4">
                        <div>
                            <label className="block text-sm font-medium text-slate-700 mb-1">Opening Cash (KES)</label>
                            <input
                                required
                                type="number"
                                step="0.01"
                                value={openingCash}
                                onChange={(e) => setOpeningCash(e.target.value)}
                                placeholder="e.g. 2000"
                                className="w-full text-lg rounded-md border border-slate-300 px-3 py-2 focus:ring-2 focus:ring-blue-500 focus:outline-none"
                            />
                            <p className="text-xs text-slate-500 mt-1">How much cash is already in the drawer to start?</p>
                        </div>
                        <button
                            type="submit"
                            disabled={isSubmitting}
                            className="w-full py-3 bg-green-600 text-white rounded-lg font-semibold hover:bg-green-700 disabled:opacity-50 flex justify-center items-center"
                        >
                            {isSubmitting ? <Loader2 className="h-5 w-5 animate-spin" /> : "Open Session"}
                        </button>
                    </form>
                </div>
            )}

            {/* SESSION HISTORY */}
            <div className="bg-white rounded-xl border border-slate-200 shadow-sm overflow-hidden">
                <div className="px-6 py-4 border-b border-slate-200">
                    <h3 className="font-semibold text-slate-900">Session History</h3>
                </div>
                <table className="w-full text-sm text-left">
                    <thead className="bg-slate-50 text-slate-500 font-medium border-b border-slate-200">
                        <tr>
                            <th className="px-6 py-4">Date</th>
                            <th className="px-6 py-4">Status</th>
                            <th className="px-6 py-4">Opening</th>
                            <th className="px-6 py-4">Expected</th>
                            <th className="px-6 py-4">Counted</th>
                            <th className="px-6 py-4">Variance</th>
                        </tr>
                    </thead>
                    <tbody className="divide-y divide-slate-100">
                        {sessions.length === 0 ? (
                            <tr>
                                <td colSpan={6} className="px-6 py-12 text-center text-slate-500">
                                    No sessions recorded yet.
                                </td>
                            </tr>
                        ) : (
                            sessions.map((s) => (
                                <tr key={s.id} className="hover:bg-slate-50">
                                    <td className="px-6 py-4 font-medium text-slate-900">{format(new Date(s.session_date), "MMM d, yyyy")}</td>
                                    <td className="px-6 py-4">
                                        <span className={`inline-flex items-center px-2.5 py-1 rounded-full text-xs font-medium ${s.status === "OPEN" ? "bg-blue-100 text-blue-700" : "bg-slate-100 text-slate-700"}`}>
                                            {s.status}
                                        </span>
                                    </td>
                                    <td className="px-6 py-4 text-slate-600">KES {Number(s.opening_cash).toLocaleString()}</td>
                                    <td className="px-6 py-4 text-slate-600">{s.expected_cash ? `KES ${Number(s.expected_cash).toLocaleString()}` : "—"}</td>
                                    <td className="px-6 py-4 text-slate-600">{s.actual_cash ? `KES ${Number(s.actual_cash).toLocaleString()}` : "—"}</td>
                                    <td className="px-6 py-4">
                                        {s.variance ? (
                                            <span className={`font-medium ${Number(s.variance) === 0 ? "text-green-600" : Number(s.variance) > 0 ? "text-blue-600" : "text-red-600"}`}>
                                                {Number(s.variance) > 0 ? "+" : ""}{Number(s.variance).toLocaleString()}
                                            </span>
                                        ) : "—"}
                                    </td>
                                </tr>
                            ))
                        )}
                    </tbody>
                </table>
            </div>
        </div>
    );
}