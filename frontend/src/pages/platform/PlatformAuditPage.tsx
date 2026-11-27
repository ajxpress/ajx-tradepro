import { api } from "@/lib/api";
import { Building2, Calendar, RefreshCw, ShieldCheck } from "lucide-react";
import { useEffect, useState } from "react";

type AuditRow = {
    id: string;
    action: string;
    organization_name: string | null;
    actor_name: string | null;
    entity_type: string | null;
    entity_id: string | null;
    description: string | null;
    created_at: string;
};

type Org = { id: string; name: string };

export default function PlatformAuditPage() {
    const [rows, setRows] = useState<AuditRow[]>([]);
    const [total, setTotal] = useState(0);
    const [loading, setLoading] = useState(true);
    const [page, setPage] = useState(0);
    const [actionFilter, setActionFilter] = useState("");
    const [orgFilter, setOrgFilter] = useState("");
    const [datePreset, setDatePreset] = useState<"all" | "today" | "month" | "custom">("all");
    const [customStart, setCustomStart] = useState("");
    const [customEnd, setCustomEnd] = useState("");
    const [actions, setActions] = useState<string[]>([]);
    const [orgs, setOrgs] = useState<Org[]>([]);
    const PAGE_SIZE = 50;

    const getDateRange = (): { start: string; end: string } => {
        const today = new Date();
        const iso = (d: Date) => d.toISOString().slice(0, 10);
        if (datePreset === "today") {
            return { start: iso(today), end: iso(today) };
        }
        if (datePreset === "month") {
            const start = new Date(today.getFullYear(), today.getMonth(), 1);
            const end = new Date(today.getFullYear(), today.getMonth() + 1, 0);
            return { start: iso(start), end: iso(end) };
        }
        if (datePreset === "custom") {
            return { start: customStart, end: customEnd };
        }
        return { start: "", end: "" };
    };

    const load = async () => {
        setLoading(true);
        try {
            const params = new URLSearchParams();
            params.set("limit", String(PAGE_SIZE));
            params.set("offset", String(page * PAGE_SIZE));
            if (actionFilter) params.set("action", actionFilter);
            if (orgFilter) params.set("organization_id", orgFilter);
            const { start, end } = getDateRange();
            if (start) params.set("start_date", start);
            if (end) params.set("end_date", end);
            const res = await api.get(`/platform/audit?${params}`);
            setRows(res.data.rows);
            setTotal(res.data.total);
        } finally {
            setLoading(false);
        }
    };

    useEffect(() => { load(); }, [page, actionFilter, orgFilter, datePreset, customStart, customEnd]);

    useEffect(() => {
        api.get("/platform/audit/actions").then(r => setActions(r.data)).catch(() => { });
        api.get("/platform/audit/organizations").then(r => setOrgs(r.data)).catch(() => { });
    }, []);

    const totalPages = Math.ceil(total / PAGE_SIZE);

    const clearFilters = () => {
        setActionFilter("");
        setOrgFilter("");
        setDatePreset("all");
        setCustomStart("");
        setCustomEnd("");
        setPage(0);
    };

    return (
        <div className="p-8">
            <div className="flex justify-between items-start mb-8">
                <div>
                    <h1 className="text-3xl font-extrabold text-white">Audit Log</h1>
                    <p className="text-sm text-slate-500 mt-1">Every action across the platform, newest first.</p>
                </div>
                <button
                    onClick={load}
                    disabled={loading}
                    className="flex items-center gap-2 px-4 py-2 bg-slate-800 hover:bg-slate-700 border border-slate-700 rounded-lg text-sm font-medium text-slate-200"
                >
                    <RefreshCw size={14} className={loading ? "animate-spin" : ""} /> Refresh
                </button>
            </div>

            <div className="bg-[#0f131c] border border-slate-800 rounded-xl overflow-hidden">
                {/* Filters */}
                <div className="p-4 border-b border-slate-800 space-y-3">
                    <div className="flex flex-wrap gap-3 items-center">
                        <div className="flex items-center gap-2">
                            <Building2 size={14} className="text-slate-500" />
                            <select
                                value={orgFilter}
                                onChange={(e) => { setOrgFilter(e.target.value); setPage(0); }}
                                className="bg-slate-900 border border-slate-700 rounded-lg px-3 py-2 text-sm text-white focus:outline-none focus:border-amber-500 min-w-[180px]"
                            >
                                <option value="">All organizations</option>
                                {orgs.map((o) => <option key={o.id} value={o.id}>{o.name}</option>)}
                            </select>
                        </div>

                        <select
                            value={actionFilter}
                            onChange={(e) => { setActionFilter(e.target.value); setPage(0); }}
                            className="bg-slate-900 border border-slate-700 rounded-lg px-3 py-2 text-sm text-white focus:outline-none focus:border-amber-500"
                        >
                            <option value="">All actions</option>
                            {actions.map((a) => <option key={a} value={a}>{a}</option>)}
                        </select>

                        <div className="flex items-center gap-2">
                            <Calendar size={14} className="text-slate-500" />
                            <select
                                value={datePreset}
                                onChange={(e) => { setDatePreset(e.target.value as any); setPage(0); }}
                                className="bg-slate-900 border border-slate-700 rounded-lg px-3 py-2 text-sm text-white focus:outline-none focus:border-amber-500"
                            >
                                <option value="all">All time</option>
                                <option value="today">Today</option>
                                <option value="month">This month</option>
                                <option value="custom">Custom range</option>
                            </select>
                        </div>

                        {(actionFilter || orgFilter || datePreset !== "all") && (
                            <button onClick={clearFilters} className="text-xs font-bold uppercase tracking-widest text-amber-500 hover:text-amber-400">
                                Clear filters
                            </button>
                        )}
                    </div>

                    {datePreset === "custom" && (
                        <div className="flex items-center gap-2">
                            <input
                                type="date"
                                value={customStart}
                                onChange={(e) => setCustomStart(e.target.value)}
                                className="bg-slate-900 border border-slate-700 rounded-lg px-3 py-2 text-sm text-white focus:outline-none focus:border-amber-500"
                            />
                            <span className="text-slate-500 text-sm">to</span>
                            <input
                                type="date"
                                value={customEnd}
                                onChange={(e) => setCustomEnd(e.target.value)}
                                className="bg-slate-900 border border-slate-700 rounded-lg px-3 py-2 text-sm text-white focus:outline-none focus:border-amber-500"
                            />
                        </div>
                    )}

                    <p className="text-xs text-slate-500">{total} records</p>
                </div>

                <div className="overflow-x-auto">
                    <table className="w-full text-sm">
                        <thead className="bg-slate-900/50 text-slate-500 text-[10px] uppercase tracking-widest">
                            <tr>
                                <th className="text-left px-6 py-3 font-bold">Time</th>
                                <th className="text-left px-6 py-3 font-bold">Action</th>
                                <th className="text-left px-6 py-3 font-bold">Organization</th>
                                <th className="text-left px-6 py-3 font-bold">Actor</th>
                                <th className="text-left px-6 py-3 font-bold">Description</th>
                            </tr>
                        </thead>
                        <tbody className="divide-y divide-slate-800">
                            {loading ? (
                                <tr><td colSpan={5} className="px-6 py-8 text-center text-slate-500">Loading...</td></tr>
                            ) : rows.length === 0 ? (
                                <tr><td colSpan={5} className="px-6 py-8 text-center text-slate-500">No audit records match your filters.</td></tr>
                            ) : rows.map((r) => (
                                <tr key={r.id} className="hover:bg-slate-800/30">
                                    <td className="px-6 py-3 text-xs text-slate-500 font-mono whitespace-nowrap">
                                        {new Date(r.created_at).toLocaleString()}
                                    </td>
                                    <td className="px-6 py-3">
                                        <span className="inline-flex items-center gap-1.5 px-2 py-1 rounded-full text-[10px] font-bold uppercase tracking-widest bg-slate-500/20 text-slate-300">
                                            <ShieldCheck size={10} /> {r.action}
                                        </span>
                                    </td>
                                    <td className="px-6 py-3 text-xs text-slate-400 whitespace-nowrap">{r.organization_name || "—"}</td>
                                    <td className="px-6 py-3 text-xs text-slate-400 whitespace-nowrap">{r.actor_name || "—"}</td>
                                    <td className="px-6 py-3 text-xs text-slate-300 max-w-md">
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
                    <div className="px-6 py-3 border-t border-slate-800 flex justify-between items-center">
                        <button
                            onClick={() => setPage(Math.max(0, page - 1))}
                            disabled={page === 0}
                            className="text-xs font-bold uppercase tracking-widest text-amber-500 hover:text-amber-400 disabled:text-slate-600"
                        >
                            ← Previous
                        </button>
                        <span className="text-xs text-slate-500">Page {page + 1} of {totalPages}</span>
                        <button
                            onClick={() => setPage(Math.min(totalPages - 1, page + 1))}
                            disabled={page >= totalPages - 1}
                            className="text-xs font-bold uppercase tracking-widest text-amber-500 hover:text-amber-400 disabled:text-slate-600"
                        >
                            Next →
                        </button>
                    </div>
                )}
            </div>
        </div>
    );
}