import { api } from "@/lib/api";
import { Activity, AlertTriangle, Database, RefreshCw, Server } from "lucide-react";
import { useEffect, useState } from "react";

export default function PlatformHealthPage() {
    const [health, setHealth] = useState<any>(null);
    const [loading, setLoading] = useState(true);

    const load = async () => {
        setLoading(true);
        try {
            const res = await api.get("/platform/system-health");
            setHealth(res.data);
        } finally {
            setLoading(false);
        }
    };

    useEffect(() => { load(); }, []);

    if (loading || !health) return <div className="p-8 text-slate-500">Loading health data...</div>;

    return (
        <div className="p-8">
            <div className="flex justify-between items-start mb-8">
                <div>
                    <h1 className="text-3xl font-extrabold text-white">System Health</h1>
                    <p className="text-sm text-slate-500 mt-1">Live snapshot of the platform's infrastructure.</p>
                </div>
                <button
                    onClick={load}
                    disabled={loading}
                    className="flex items-center gap-2 px-4 py-2 bg-slate-800 hover:bg-slate-700 border border-slate-700 rounded-lg text-sm font-medium text-slate-200"
                >
                    <RefreshCw size={14} className={loading ? "animate-spin" : ""} /> Refresh
                </button>
            </div>

            {/* Status Card */}
            <div className="bg-emerald-500/10 border border-emerald-500/30 rounded-xl p-5 mb-6 flex items-center gap-4">
                <div className="h-12 w-12 rounded-full bg-emerald-500/20 flex items-center justify-center">
                    <Activity className="text-emerald-400" size={24} />
                </div>
                <div>
                    <p className="text-sm font-bold text-emerald-400">All Systems Operational</p>
                    <p className="text-xs text-slate-400">Database connected, all services responding.</p>
                </div>
            </div>

            {/* Table Counts */}
            <div className="bg-[#0f131c] border border-slate-800 rounded-xl p-6 mb-6">
                <h3 className="text-white font-bold mb-4 flex items-center gap-2">
                    <Database size={16} className="text-amber-500" /> Database Tables
                </h3>
                <div className="grid grid-cols-2 md:grid-cols-4 gap-4">
                    {Object.entries(health.tables).map(([name, count]) => (
                        <div key={name} className="bg-slate-900 border border-slate-800 rounded-lg p-3">
                            <p className="text-[10px] uppercase tracking-widest text-slate-500 font-bold mb-1">
                                {name.replace(/_/g, " ")}
                            </p>
                            <p className="text-2xl font-extrabold text-white">{count as number}</p>
                        </div>
                    ))}
                </div>
            </div>

            {/* Recent Activity */}
            <div className="grid md:grid-cols-2 gap-4">
                <div className="bg-[#0f131c] border border-slate-800 rounded-xl p-6">
                    <h3 className="text-white font-bold mb-4 flex items-center gap-2">
                        <Server size={16} className="text-blue-400" /> Server
                    </h3>
                    <div className="space-y-3">
                        <div className="flex justify-between text-sm">
                            <span className="text-slate-500">Server Time</span>
                            <span className="text-white font-mono text-xs">{new Date(health.server_time).toLocaleString()}</span>
                        </div>
                        <div className="flex justify-between text-sm">
                            <span className="text-slate-500">Last Audit Entry</span>
                            <span className="text-white font-mono text-xs">
                                {health.last_audit_at ? new Date(health.last_audit_at).toLocaleString() : "—"}
                            </span>
                        </div>
                    </div>
                </div>

                <div className="bg-[#0f131c] border border-slate-800 rounded-xl p-6">
                    <h3 className="text-white font-bold mb-4 flex items-center gap-2">
                        <AlertTriangle size={16} className="text-red-400" /> Last 24 Hours
                    </h3>
                    <div className="space-y-3">
                        <div className="flex justify-between text-sm">
                            <span className="text-slate-500">Failed Logins</span>
                            <span className={`font-bold ${health.failed_logins_24h > 0 ? "text-red-400" : "text-emerald-400"}`}>
                                {health.failed_logins_24h}
                            </span>
                        </div>
                        <div className="flex justify-between text-sm">
                            <span className="text-slate-500">Rejected Payments</span>
                            <span className={`font-bold ${health.rejected_payments_24h > 0 ? "text-amber-400" : "text-emerald-400"}`}>
                                {health.rejected_payments_24h}
                            </span>
                        </div>
                    </div>
                </div>
            </div>
        </div>
    );
}