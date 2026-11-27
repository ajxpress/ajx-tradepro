import { api } from "@/lib/api";
import { Calendar, Info, RefreshCw, ShieldCheck } from "lucide-react";
import { useEffect, useState } from "react";

type AuditRow = {
    id: string;
    action: string;
    actor_name: string | null;
    entity_type: string | null;
    entity_id: string | null;
    description: string | null;
    created_at: string;
};

export default function OrgAuditPage() {
    const [rows, setRows] = useState<AuditRow[]>([]);
    const [total, setTotal] = useState(0);
    const [retention, setRetention] = useState(30);
    const [loading, setLoading] = useState(true);
    const [page, setPage] = useState(0);
    const [actionFilter, setActionFilter] = useState("");
    const [datePreset, setDatePreset] = useState<"all" | "today" | "month" | "custom">("all");
    const [customStart, setCustomStart] = useState("");
    const [customEnd, setCustomEnd] = useState("");
    const [actions, setActions] = useState<string[]>([]);
    const PAGE_SIZE = 50;

    const getDateRange = () => {
        const today = new Date();
        const iso = (d: Date) => d.toISOString().slice(0, 10);
        if (datePreset === "today") return { start: iso(today), end: iso(today) };
        if (datePreset === "month") {
            return {
                start: iso(new Date(today.getFullYear(), today.getMonth(), 1)),
                end: iso(new Date(today.getFullYear(), today.getMonth() + 1, 0)),
            };
        }
        if (datePreset === "custom") return { start: customStart, end: customEnd };
        return { start: "", end: "" };
    };

    const load = async () => {
        setLoading(true);
        try {
            const params = new URLSearchParams();
            params.set("limit", String(PAGE_SIZE));
            params.set("offset", String(page * PAGE_SIZE));
            if (actionFilter) params.set("action", actionFilter);
            const { start, end } = getDateRange();
            if (start) params.set("start_date", start);
            if (end) params.set("end_date", end);
            const res = await api.get(`/audit?${params}`);
            setRows(res.data.rows);
            setTotal(res.data.total);
            setRetention(res.data.retention_days);
        } finally {
            setLoading(false);
        }
    };

    useEffect(() => { load(); }, [page, actionFilter, datePreset, customStart, customEnd]);

    useEffect(() => {
        api.get("/audit/actions").then(r => setActions(r.data)).catch(() => { });
    }, []);

    const totalPages = Math.ceil(total / PAGE_SIZE);

    return (
        <div className="space-y-6">
            <div className="flex justify-between items-start">
                <div>
                    <h1 className="text-2xl font-bold text-slate-900">Audit Log</h1>
                    <p className="text-sm text-slate-500 mt-1">
                        Every action in your organization over the last {retention} days.
                    </p>
                </div>
                <button
                    onClick={load}
                    disabled={loading}
                    className="flex items-center gap-2 px-4 py-2 bg-white border border-slate-300 rounded-lg text-sm font-medium text-slate-700 hover:bg-slate-50"
                >
                    <RefreshCw size={14} className={loading ? "animate-spin" : ""} /> Refresh
                </button>
            </div>

            <div className="bg-blue-50 border border-blue-200 rounded-lg p-3 flex gap-2 items-start">
                <Info size={16} className="text-blue-600 flex-shrink-0 mt-0.5" />
                <p className="text-xs text-blue-800">
                    Records older than {retention} days are automatically purged from the tenant view.
                    Contact platform support to retrieve older history.
                </p>
            </div>

            <div className="bg-white border border-slate-200 rounded-xl shadow-sm overflow-hidden">
                <div className="p-4 border-b border-slate-200 flex flex-wrap gap-3 items-center">
                    <select
                        value={actionFilter}
                        onChange={(e) => { setActionFilter(e.target.value); setPage(0); }}
                        className="border border-slate-300 rounded-lg px-3 py-2 text-sm"
                    >
                        <option value="">All actions</option>
                        {actions.map((a) => <option key={a} value={a}>{a}</option>)}
                    </select>

                    <div className="flex items-center gap-2">
                        <Calendar size={14} className="text-slate-500" />
                        <select
                            value={datePreset}
                            onChange={(e) => { setDatePreset(e.target.value as any); setPage(0); }}
                            className="border border-slate-300 rounded-lg px-3 py-2 text-sm"
                        >
                            <option value="all">All time</option>
                            <option value="today">Today</option>
                            <option value="month">This month</option>
                            <option value="custom">Custom range</option>
                        </select>
                    </div>

                    {datePreset === "custom" && (
                        <>
                            <input
                                type="date"
                                value={customStart}
                                onChange={(e) => setCustomStart(e.target.value)}
                                className="border border-slate-300 rounded-lg px-3 py-2 text-sm"
                            />
                            <span className="text-slate-500 text-sm">to</span>
                            <input
                                type="date"
                                value={customEnd}
                                onChange={(e) => setCustomEnd(e.target.value)}
                                className="border border-slate-300 rounded-lg px-3 py-2 text-sm"
                            />
                        </>
                    )}

                    <span className="text-xs text-slate-500 ml-auto">{total} records</span>
                </div>

                <div className="overflow-x-auto">
                    <table className="w-full text-sm">
                        <thead className="bg-slate-50 text-slate-500 text-[10px] uppercase tracking-widest border-b border-slate-200">
                            <tr>
                                <th className="text-left px-6 py-3 font-bold">Time</th>
                                <th className="text-left px-6 py-3 font-bold">Action</th>
                                <th className="text-left px-6 py-3 font-bold">Actor</th>
                                <th className="text-left px-6 py-3 font-bold">Description</th>
                            </tr>
                        </thead>
                        <tbody className="divide-y divide-slate-100">
                            {loading ? (
                                <tr><td colSpan={4} className="px-6 py-8 text-center text-slate-500">Loading...</td></tr>
                            ) : rows.length === 0 ? (
                                <tr><td colSpan={4} className="px-6 py-8 text-center text-slate-500">No audit records match your filters.</td></tr>
                            ) : rows.map((r) => (
                                <tr key={r.id} className="hover:bg-slate-50">
                                    <td className="px-6 py-3 text-xs text-slate-500 font-mono whitespace-nowrap">
                                        {new Date(r.created_at).toLocaleString()}
                                    </td>
                                    <td className="px-6 py-3">
                                        <span className="inline-flex items-center gap-1.5 px-2 py-1 rounded-full text-[10px] font-bold uppercase tracking-widest bg-slate-100 text-slate-700">
                                            <ShieldCheck size={10} /> {r.action}
                                        </span>
                                    </td>
                                    <td className="px-6 py-3 text-xs text-slate-600 whitespace-nowrap">{r.actor_name || "—"}</td>
                                    <td className="px-6 py-3 text-xs text-slate-700 max-w-md">
                                        <div className="truncate" title={r.description || ""}>
                                            {r.description || "—"}
                                        </div>
                                    </td>
                                </tr>
                            ))}
                        </tbody>
                    </table>
                </div>

                {totalPages > 1 && (
                    <div className="px-6 py-3 border-t border-slate-200 flex justify-between items-center">
                        <button
                            onClick={() => setPage(Math.max(0, page - 1))}
                            disabled={page === 0}
                            className="text-xs font-bold uppercase tracking-widest text-blue-600 hover:text-blue-800 disabled:text-slate-300"
                        >
                            ← Previous
                        </button>
                        <span className="text-xs text-slate-500">Page {page + 1} of {totalPages}</span>
                        <button
                            onClick={() => setPage(Math.min(totalPages - 1, page + 1))}
                            disabled={page >= totalPages - 1}
                            className="text-xs font-bold uppercase tracking-widest text-blue-600 hover:text-blue-800 disabled:text-slate-300"
                        >
                            Next →
                        </button>
                    </div>
                )}
            </div>
        </div>
    );
}