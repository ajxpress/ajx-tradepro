import { api } from "@/lib/api";
import { useAuthStore } from "@/lib/auth";
import { AlertTriangle, LogOut } from "lucide-react";
import { useEffect, useState } from "react";
import { useNavigate } from "react-router-dom";

export default function ImpersonationBanner() {
    const { user, exitImpersonation } = useAuthStore();
    const navigate = useNavigate();
    const [timeLeft, setTimeLeft] = useState<string>("");

    useEffect(() => {
        if (!user?.impersonation) return;
        const expires = user.impersonation.expires_at ? new Date(user.impersonation.expires_at) : null;
        if (!expires) {
            setTimeLeft("until you exit");
            return;
        }

        const update = () => {
            const remaining = expires.getTime() - Date.now();
            if (remaining <= 0) {
                setTimeLeft("expired");
                exitImpersonation().then(() => navigate("/platform/dashboard"));
                return;
            }
            const hrs = Math.floor(remaining / 3600000);
            const mins = Math.floor((remaining % 3600000) / 60000);
            const secs = Math.floor((remaining % 60000) / 1000);
            setTimeLeft(`${hrs}h ${mins}m ${secs}s`);
        };

        update();
        const timer = setInterval(update, 1000);
        return () => clearInterval(timer);
    }, [user?.impersonation, exitImpersonation, navigate]);

    if (!user?.impersonation) return null;

    const handleExit = async () => {
        // End session on server
        if (user?.impersonation?.session_id) {
            try {
                await api.post(`/impersonation/${user.impersonation.session_id}/exit`);
            } catch { }
        }
        await exitImpersonation();
        navigate("/platform/dashboard");
    };

    return (
        <div className="sticky top-0 z-[100] bg-amber-500 text-black px-4 py-2 flex items-center justify-between shadow-md">
            <div className="flex items-center gap-2 text-sm font-semibold">
                <AlertTriangle size={16} />
                <span>
                    ⚠️ Impersonating <strong>{user.full_name}</strong> — expires in {timeLeft}
                </span>
                <span className="text-xs opacity-70">Admin: {user?.impersonation?.admin_name || "Unknown"}</span>
            </div>
            <button
                onClick={handleExit}
                className="flex items-center gap-1 px-3 py-1 bg-black text-amber-500 rounded-lg text-xs font-bold uppercase tracking-widest hover:bg-slate-900"
            >
                <LogOut size={12} /> Exit Impersonation
            </button>
        </div>
    );
}