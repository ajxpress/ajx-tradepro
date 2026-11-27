import { api } from "@/lib/api";
import { useAuthStore } from "@/lib/auth";
import {
    Activity,
    Building2,
    CreditCard,
    LayoutDashboard,
    LogOut,
    Receipt,
    Settings,
    ShieldCheck,
    UserCheck,
    Users,
} from "lucide-react";
import { useEffect, useState } from "react";
import { Link, Outlet, useLocation } from "react-router-dom";

export default function PlatformLayout() {
    const { user, logout } = useAuthStore();
    const location = useLocation();
    const [activeImpersonations, setActiveImpersonations] = useState(0);

    // Fetch active impersonation count
    const loadActiveCount = async () => {
        try {
            const res = await api.get("/impersonation/history?limit=50");
            const active = (res.data || []).filter((s: any) => s.status === "ACCEPTED");
            setActiveImpersonations(active.length);
        } catch {
            // Silently ignore — this is a nice-to-have indicator
        }
    };

    useEffect(() => {
        loadActiveCount();
        // Refresh every 30 seconds in case the owner just accepted or a session expired
        const interval = setInterval(loadActiveCount, 30000);
        return () => clearInterval(interval);
    }, [location.pathname]); // Re-check on navigation

    const nav = [
        { name: "Dashboard", href: "/platform/dashboard", icon: LayoutDashboard },
        { name: "Organizations", href: "/platform/organizations", icon: Building2 },
        { name: "Subscriptions", href: "/platform/subscriptions", icon: CreditCard },
        { name: "Plans", href: "/platform/plans", icon: Receipt },
        { name: "Users", href: "/platform/users", icon: Users },
        { name: "Impersonation", href: "/platform/impersonation", icon: UserCheck }, // <--- NEW
        { name: "Audit Log", href: "/platform/audit-log", icon: ShieldCheck },
        { name: "System Health", href: "/platform/system-health", icon: Activity },
        { name: "Settings", href: "/platform/settings", icon: Settings },
    ];

    return (
        <div className="flex h-screen bg-[#0a0d14] text-slate-200">
            {/* Sidebar */}
            <aside className="w-64 bg-[#0f131c] border-r border-slate-800 flex flex-col">
                <div className="h-16 flex items-center gap-3 px-5 border-b border-slate-800">
                    <div className="h-9 w-9 rounded-lg bg-amber-500 flex items-center justify-center font-black text-black">
                        AJX
                    </div>
                    <div>
                        <p className="text-[10px] font-bold uppercase tracking-widest text-amber-500 leading-tight">
                            AJX Platform
                        </p>
                        <p className="text-[9px] uppercase tracking-widest text-slate-500">
                            Operator Console
                        </p>
                    </div>
                </div>

                <div className="px-3 py-4">
                    <div className="flex items-center gap-2 px-3 py-2 bg-amber-500/10 border border-amber-500/30 rounded-lg">
                        <ShieldCheck size={16} className="text-amber-500" />
                        <div>
                            <p className="text-xs font-bold text-amber-500 leading-tight">
                                Platform Administrator
                            </p>
                            <p className="text-[10px] text-slate-500">Full access to all tenants</p>
                        </div>
                    </div>
                </div>

                <p className="px-5 text-[10px] uppercase tracking-widest text-slate-600 font-bold mb-2">
                    Platform
                </p>

                <nav className="flex-1 overflow-y-auto px-2 space-y-0.5">
                    {nav.map((item) => {
                        const isActive = location.pathname.startsWith(item.href);
                        const isImpersonationItem = item.href === "/platform/impersonation";
                        return (
                            <Link
                                key={item.name}
                                to={item.href}
                                className={`flex items-center gap-3 px-3 py-2.5 rounded-md text-sm font-medium transition-colors ${isActive
                                        ? "bg-amber-500 text-black"
                                        : "text-slate-400 hover:bg-slate-800 hover:text-white"
                                    }`}
                            >
                                <item.icon size={16} />
                                <span className="flex-1">{item.name}</span>
                                {/* Active impersonation count badge */}
                                {isImpersonationItem && activeImpersonations > 0 && (
                                    <span
                                        className={`text-[10px] font-bold px-1.5 py-0.5 rounded-full ${isActive
                                                ? "bg-black text-amber-500"
                                                : "bg-amber-500 text-black"
                                            }`}
                                    >
                                        {activeImpersonations}
                                    </span>
                                )}
                            </Link>
                        );
                    })}
                </nav>

                <div className="p-3 border-t border-slate-800">
                    <button
                        onClick={logout}
                        className="flex w-full items-center gap-3 px-3 py-2.5 rounded-md text-sm font-medium text-slate-400 hover:bg-slate-800 hover:text-white"
                    >
                        <LogOut size={16} /> Sign out
                    </button>
                </div>
            </aside>

            {/* Main content */}
            <div className="flex-1 flex flex-col overflow-hidden">
                <header className="h-16 bg-[#0f131c] border-b border-slate-800 flex items-center justify-between px-8">
                    <p className="text-sm font-medium text-slate-400">
                        {nav.find((n) => location.pathname.startsWith(n.href))?.name || "Platform"}
                    </p>

                    <div className="flex items-center gap-3">
                        <div className="text-right">
                            <p className="text-sm font-semibold text-white">{user?.full_name}</p>
                            <p className="text-[10px] uppercase tracking-widest text-amber-500 font-bold">
                                Super Admin
                            </p>
                        </div>
                        <div className="h-9 w-9 rounded-full bg-amber-500 text-black flex items-center justify-center font-bold text-sm">
                            {user?.full_name?.charAt(0) || "A"}
                        </div>
                    </div>
                </header>

                <main className="flex-1 overflow-y-auto">
                    <Outlet />
                </main>
            </div>
        </div>
    );
}