import { api } from "@/lib/api";
import { useAuthStore } from "@/lib/auth";
import { Bell, CheckCircle, User, XCircle } from "lucide-react";
import { useEffect, useState } from "react";

type Pending = {
    id: string;
    platform_admin_name: string;
    reason: string | null;
    duration_hours: number | null;
    until_ended: boolean;
    requested_at: string;
};

export default function OwnerNotifications() {
    const { user } = useAuthStore();
    const [pending, setPending] = useState<Pending[]>([]);
    const [open, setOpen] = useState(false);

    const load = async () => {
        if (user?.role !== "OWNER") return;
        try {
            const res = await api.get("/impersonation/pending");
            setPending(res.data);
        } catch { }
    };

    useEffect(() => {
        load();
        const timer = setInterval(load, 15000); // Poll every 15s
        return () => clearInterval(timer);
    }, [user]);

    const respond = async (id: string, action: "accept" | "decline") => {
        try {
            await api.post(`/impersonation/${id}/${action}`);
            setPending((p) => p.filter((r) => r.id !== id));
            if (action === "accept") {
                alert("Admin can now access your organization. You'll see a banner when they enter.");
            }
        } catch (err: any) {
            alert(err.response?.data?.detail || "Failed");
        }
    };

    if (user?.role !== "OWNER" || pending.length === 0) return null;

    return (
        <div className="relative">
            <button
                onClick={() => setOpen(!open)}
                className="relative h-9 w-9 rounded-full bg-white border border-slate-200 flex items-center justify-center hover:bg-slate-50"
            >
                <Bell size={16} className="text-slate-600" />
                <span className="absolute -top-1 -right-1 bg-red-500 text-white text-[10px] font-bold rounded-full h-4 w-4 flex items-center justify-center">
                    {pending.length}
                </span>
            </button>

            {open && (
                <>
                    <div className="fixed inset-0 z-40" onClick={() => setOpen(false)} />
                    <div className="absolute right-0 top-12 z-50 w-96 bg-white border border-slate-200 rounded-xl shadow-lg overflow-hidden">
                        <div className="p-4 border-b border-slate-200 bg-amber-50">
                            <p className="text-sm font-bold text-slate-900">Impersonation Requests</p>
                            <p className="text-xs text-slate-500 mt-0.5">A platform admin wants to access your organization.</p>
                        </div>
                        <div className="max-h-96 overflow-y-auto">
                            {pending.map((req) => (
                                <div key={req.id} className="p-4 border-b border-slate-100 last:border-b-0">
                                    <div className="flex items-start gap-3 mb-3">
                                        <div className="h-9 w-9 rounded-full bg-amber-500 flex items-center justify-center text-white">
                                            <User size={16} />
                                        </div>
                                        <div className="flex-1">
                                            <p className="text-sm font-semibold text-slate-900">{req.platform_admin_name}</p>
                                            <p className="text-xs text-slate-500">
                                                {req.until_ended ? "Until they exit" : `${req.duration_hours} hour${(req.duration_hours || 0) !== 1 ? "s" : ""}`}
                                            </p>
                                            {req.reason && (
                                                <p className="text-xs text-slate-600 mt-1 bg-slate-50 rounded px-2 py-1">"{req.reason}"</p>
                                            )}
                                        </div>
                                    </div>
                                    <div className="flex gap-2">
                                        <button
                                            onClick={() => respond(req.id, "accept")}
                                            className="flex-1 py-2 bg-emerald-600 hover:bg-emerald-700 text-white rounded-lg text-xs font-bold flex items-center justify-center gap-1"
                                        >
                                            <CheckCircle size={12} /> Accept
                                        </button>
                                        <button
                                            onClick={() => respond(req.id, "decline")}
                                            className="flex-1 py-2 bg-white border border-red-300 text-red-600 hover:bg-red-50 rounded-lg text-xs font-bold flex items-center justify-center gap-1"
                                        >
                                            <XCircle size={12} /> Decline
                                        </button>
                                    </div>
                                </div>
                            ))}
                        </div>
                    </div>
                </>
            )}
        </div>
    );
}