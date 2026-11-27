import { api } from "@/lib/api";
import { useAuthStore } from "@/lib/auth";
import { Clock, LogIn, ShieldAlert, StopCircle, User } from "lucide-react";
import { useEffect, useState } from "react";

type ImpersonationSession = {
    id: string;
    platform_admin_id: string;
    platform_admin_name: string | null;
    target_user_id: string;
    target_user_name: string | null;
    organization_id: string;
    organization_name: string | null;
    status: string;
    duration_hours: number | null;
    until_ended: boolean;
    reason: string | null;
    requested_at: string;
    accepted_at: string | null;
    expires_at: string | null;
    ended_at: string | null;
};

export default function ActiveImpersonationPage() {
    const { enterImpersonation } = useAuthStore();
    const [sessions, setSessions] = useState<ImpersonationSession[]>([]);
    const [loading, setLoading] = useState(true);
    const [actionLoading, setActionLoading] = useState<string | null>(null);

    const load = async () => {
        setLoading(true);
        try {
            const res = await api.get("/impersonation/history?limit=50");
            // Filter to only ACCEPTED (active) sessions
            const active = res.data.filter((s: ImpersonationSession) => s.status === "ACCEPTED");
            setSessions(active);
        } catch (err) {
            console.error(err);
        } finally {
            setLoading(false);
        }
    };

    useEffect(() => {
        load();
    }, []);

    const handleResume = async (session: ImpersonationSession) => {
        setActionLoading(session.id);
        try {
            const res = await api.post(`/impersonation/${session.id}/enter`);
            await enterImpersonation(res.data.access_token);
            window.location.href = "/dashboard";
        } catch (err: any) {
            alert(err.response?.data?.detail || "Failed to resume impersonation");
        } finally {
            setActionLoading(null);
        }
    };

    const handleEnd = async (session: ImpersonationSession) => {
        if (!confirm(`End impersonation session for ${session.target_user_name}?`)) return;
        setActionLoading(session.id);
        try {
            await api.post(`/impersonation/${session.id}/exit`);
            await load();
        } catch (err: any) {
            alert(err.response?.data?.detail || "Failed to end session");
        } finally {
            setActionLoading(null);
        }
    };

    return (
        <div className="p-8">
            <div className="mb-8">
                <h1 className="text-3xl font-extrabold text-white">Active Impersonations</h1>
                <p className="text-sm text-slate-500 mt-1">
                    Resume or end any of your accepted impersonation sessions.
                </p>
            </div>

            {loading ? (
                <div className="text-slate-500 text-center py-12">Loading...</div>
            ) : sessions.length === 0 ? (
                <div className="bg-[#0f131c] border border-slate-800 rounded-xl p-12 text-center">
                    <ShieldAlert size={48} className="mx-auto text-slate-600 mb-4" />
                    <h2 className="text-lg font-bold text-white mb-2">No Active Sessions</h2>
                    <p className="text-sm text-slate-500">
                        When you request and an owner accepts, the session will appear here.
                    </p>
                </div>
            ) : (
                <div className="grid grid-cols-1 gap-4">
                    {sessions.map((session) => {
                        const isExpired = session.expires_at && new Date(session.expires_at) < new Date();
                        return (
                            <div
                                key={session.id}
                                className="bg-[#0f131c] border border-slate-800 rounded-xl p-6 flex items-center justify-between"
                            >
                                <div className="flex items-start gap-4">
                                    <div className="h-12 w-12 rounded-full bg-amber-500/20 text-amber-400 flex items-center justify-center flex-shrink-0">
                                        <User size={20} />
                                    </div>
                                    <div>
                                        <h3 className="text-white font-bold text-lg">
                                            {session.target_user_name || "Unknown User"}
                                        </h3>
                                        <p className="text-sm text-slate-400">
                                            {session.organization_name || "Unknown Organization"}
                                        </p>
                                        <div className="flex items-center gap-4 mt-2 text-xs text-slate-500">
                                            <span className="flex items-center gap-1">
                                                <Clock size={12} />
                                                Started: {session.accepted_at ? new Date(session.accepted_at).toLocaleString() : "—"}
                                            </span>
                                            {session.until_ended ? (
                                                <span className="text-emerald-400">Until ended</span>
                                            ) : session.expires_at ? (
                                                <span className={isExpired ? "text-red-400" : "text-amber-400"}>
                                                    Expires: {new Date(session.expires_at).toLocaleString()}
                                                </span>
                                            ) : null}
                                        </div>
                                        {session.reason && (
                                            <p className="text-xs text-slate-500 mt-2 italic">
                                                Reason: {session.reason}
                                            </p>
                                        )}
                                    </div>
                                </div>

                                <div className="flex items-center gap-2">
                                    <button
                                        onClick={() => handleResume(session)}
                                        disabled={actionLoading === session.id || !!isExpired}
                                        className="flex items-center gap-2 px-4 py-2 bg-amber-500 hover:bg-amber-600 text-black rounded-lg text-sm font-bold disabled:opacity-50"
                                    >
                                        {actionLoading === session.id ? (
                                            <span>Resuming...</span>
                                        ) : (
                                            <>
                                                <LogIn size={14} /> Resume
                                            </>
                                        )}
                                    </button>
                                    <button
                                        onClick={() => handleEnd(session)}
                                        disabled={actionLoading === session.id}
                                        className="flex items-center gap-2 px-4 py-2 bg-transparent border border-red-500/30 text-red-400 hover:bg-red-500/10 rounded-lg text-sm font-bold disabled:opacity-50"
                                    >
                                        <StopCircle size={14} /> End
                                    </button>
                                </div>
                            </div>
                        );
                    })}
                </div>
            )}
        </div>
    );
}