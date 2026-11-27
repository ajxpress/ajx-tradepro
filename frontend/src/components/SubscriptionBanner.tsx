import { api } from "@/lib/api";
import { AlertTriangle } from "lucide-react";
import { useEffect, useState } from "react";
import { useNavigate } from "react-router-dom";

export default function SubscriptionBanner() {
    const [status, setStatus] = useState<any>(null);
    const navigate = useNavigate();

    const load = () => {
        api.get("/subscriptions/status").then((r) => setStatus(r.data)).catch(() => { });
    };

    useEffect(() => {
        load();
        const timer = setInterval(load, 60000);
        return () => clearInterval(timer);
    }, []);

    if (!status) return null;

    const state = status.state;

    // Fully active with plenty of runway — hide the banner
    if (state === "ACTIVE" && status.days_remaining > 5) return null;

    // CANCELLED is handled by the global red banner in Layout.tsx
    // to avoid double-stacking two red bars. Skip here.
    if (state === "CANCELLED") return null;

    // LOCKED and TRIAL_EXPIRED are also shown in the global banner as the
    // "primary" alert. Hide here to prevent duplicate red bars stacking.
    if (state === "LOCKED" || state === "TRIAL_EXPIRED") return null;

    const colors: Record<string, string> = {
        TRIAL: "bg-blue-500",
        TRIAL_EXPIRING_SOON: "bg-amber-500",
        EXPIRING_SOON: "bg-amber-500",
        GRACE: "bg-amber-600",
    };

    const messages: Record<string, string> = {
        TRIAL: `Trial: ${status.days_remaining} day${status.days_remaining !== 1 ? "s" : ""} remaining`,
        TRIAL_EXPIRING_SOON: `Trial expiring in ${status.days_remaining} day${status.days_remaining !== 1 ? "s" : ""}`,
        EXPIRING_SOON: `Subscription expires in ${status.days_remaining} day${status.days_remaining !== 1 ? "s" : ""}`,
        GRACE: `Subscription expired. Grace period active — renew now.`,
    };

    const color = colors[state] || "bg-slate-500";
    const message = messages[state] || state;

    return (
        <div className={`${color} text-white px-4 py-2 flex items-center justify-between text-sm font-medium`}>
            <div className="flex items-center gap-2">
                <AlertTriangle size={16} />
                <span>{message}</span>
            </div>
            <button
                onClick={() => navigate("/billing")}
                className="px-3 py-1 bg-white text-black rounded-lg text-xs font-bold uppercase tracking-widest"
            >
                Pay Now
            </button>
        </div>
    );
}