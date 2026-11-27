import { api } from "@/lib/api";
import { useAuthStore } from "@/lib/auth";
import {
    Building2,
    CheckCircle,
    Clock,
    GitBranch,
    Lock,
    LogIn,
    RefreshCw,
    Shield,
    TrendingUp,
    Users,
} from "lucide-react";
import { useEffect, useState } from "react";
import { useNavigate } from "react-router-dom";

type Stats = {
    total_orgs: number;
    total_branches: number;
    total_users: number;
    active_subs: number;
    expiring_soon: number;
    locked_orgs: number;
    pending_reviews: number;
    mrr_kes: string;
};

type ActiveSession = {
    id: string;
    target_user_name: string | null;
    expires_at: string | null;
    until_ended: boolean;
};

export default function PlatformDashboard() {
    const navigate = useNavigate();
    const { enterImpersonation } = useAuthStore();
    const [stats, setStats] = useState<Stats | null>(null);
    const [loading, setLoading] = useState(true);
    const [activeSession, setActiveSession] = useState<ActiveSession | null>(null);
    const [resuming, setResuming] = useState(false);

    const load = async () => {
        setLoading(true);
        try {
            const [statsRes, activeRes] = await Promise.all([
                api.get("/platform/stats"),
                api.get("/impersonation/active").catch(() => ({ data: null })),
            ]);
            setStats(statsRes.data);
            setActiveSession(activeRes.data);
        } catch (err) {
            console.error(err);
        } finally {
            setLoading(false);
        }
    };

    useEffect(() => {
        load();
    }, []);

    const handleResume = async () => {
        if (!activeSession) return;
        setResuming(true);
        try {
            const res = await api.post(`/impersonation/${activeSession.id}/enter`);
            await enterImpersonation(res.data.access_token);
            navigate("/dashboard");
        } catch (err: any) {
            alert(err.response?.data?.detail || "Failed to resume impersonation");
        } finally {
            setResuming(false);
        }
    };

    const cards = stats
        ? [
            { label: "Organizations", value: stats.total_orgs, icon: Building2, accent: "text-amber-500" },
            { label: "Branches", value: stats.total_branches, icon: GitBranch, accent: "text-blue-400" },
            { label: "Total Users", value: stats.total_users, icon: Users, accent: "text-slate-300" },
            { label: "Active Subs", value: stats.active_subs, icon: CheckCircle, accent: "text-emerald-400" },
            { label: "Expiring Soon", value: stats.expiring_soon, icon: Clock, accent: "text-amber-400" },
            { label: "Locked", value: stats.locked_orgs, icon: Lock, accent: "text-red-400" },
            { label: "Pending Reviews", value: stats.pending_reviews, icon: Shield, accent: "text-slate-300" },
            {
                label: "MRR (30d)",
                value: `KSh ${Number(stats.mrr_kes).toLocaleString()}`,
                icon: TrendingUp,
                accent: "text-emerald-400",
            },
        ]
        : [];

    return (
        <div className="p-8">
            {/* Active impersonation banner */}
            {activeSession && (
                <div className="mb-6 bg-emerald-500/10 border border-emerald-500/30 rounded-xl p-4 flex items-center justify-between">
                    <div>
                        <p className="text-sm font-bold text-emerald-400 flex items-center gap-2">
                            <LogIn size={14} /> Active Impersonation Session
                        </p>
                        <p className="text-xs text-slate-400 mt-1">
                            Currently impersonating{" "}
                            <strong className="text-white">{activeSession.target_user_name}</strong>
                            {activeSession.expires_at
                                ? ` · expires ${new Date(activeSession.expires_at).toLocaleString()}`
                                : activeSession.until_ended
                                    ? " · until you exit"
                                    : ""}
                        </p>
                    </div>
                    <button
                        onClick={handleResume}
                        disabled={resuming}
                        className="px-4 py-2 bg-emerald-500 hover:bg-emerald-400 text-black rounded-lg text-sm font-bold disabled:opacity-50"
                    >
                        {resuming ? "Resuming..." : "Resume Impersonation"}
                    </button>
                </div>
            )}

            <div className="flex justify-between items-start mb-8">
                <div>
                    <h1 className="text-3xl font-extrabold text-white">Platform Overview</h1>
                    <p className="text-sm text-slate-500 mt-1">
                        Live metrics across every organization on AJX TradePro.
                    </p>
                </div>
                <button
                    onClick={load}
                    disabled={loading}
                    className="flex items-center gap-2 px-4 py-2 bg-slate-800 hover:bg-slate-700 border border-slate-700 rounded-lg text-sm font-medium text-slate-200"
                >
                    <RefreshCw size={14} className={loading ? "animate-spin" : ""} /> Refresh
                </button>
            </div>

            {loading && !stats ? (
                <div className="text-slate-500">Loading metrics...</div>
            ) : (
                <div className="grid grid-cols-2 md:grid-cols-4 gap-4">
                    {cards.map((c) => (
                        <div key={c.label} className="bg-[#0f131c] border border-slate-800 rounded-xl p-5">
                            <div className="flex items-center justify-between mb-3">
                                <p className="text-[10px] uppercase tracking-widest text-slate-500 font-bold">
                                    {c.label}
                                </p>
                                <c.icon size={16} className={c.accent} />
                            </div>
                            <p className="text-3xl font-extrabold text-white">{c.value}</p>
                        </div>
                    ))}
                </div>
            )}

            <div className="grid md:grid-cols-2 gap-4 mt-6">
                <div className="bg-[#0f131c] border border-slate-800 rounded-xl p-6">
                    <h3 className="text-white font-bold mb-1">Pending Payment Reviews</h3>
                    <p className="text-xs text-slate-500 mb-6">Submitted payments awaiting your approval.</p>
                    <div className="border border-dashed border-slate-700 rounded-lg p-8 text-center">
                        <CheckCircle size={24} className="text-emerald-500 mx-auto mb-2" />
                        <p className="text-sm text-emerald-400 font-medium">
                            {stats && stats.pending_reviews > 0
                                ? `${stats.pending_reviews} payment(s) awaiting review`
                                : "All payments reviewed."}
                        </p>
                    </div>
                </div>
                <div className="bg-[#0f131c] border border-slate-800 rounded-xl p-6">
                    <h3 className="text-white font-bold mb-1">Expiring Soon</h3>
                    <p className="text-xs text-slate-500 mb-6">Subscriptions expiring in the next 7 days.</p>
                    <div className="border border-dashed border-slate-700 rounded-lg p-8 text-center">
                        <CheckCircle size={24} className="text-emerald-500 mx-auto mb-2" />
                        <p className="text-sm text-emerald-400 font-medium">
                            {stats && stats.expiring_soon > 0
                                ? `${stats.expiring_soon} subscription(s) expiring soon`
                                : "No subscriptions expiring soon."}
                        </p>
                    </div>
                </div>
            </div>
        </div>
    );
}