import { api } from "@/lib/api";
import { Search, Shield, User as UserIcon } from "lucide-react";
import { useEffect, useState } from "react";

type User = {
    id: string;
    full_name: string;
    email: string;
    role: string;
    organization_id: string;
    organization_name: string | null;
    is_active: boolean;
    is_platform_admin: boolean;
    created_at: string;
};

export default function PlatformUsersPage() {
    const [users, setUsers] = useState<User[]>([]);
    const [loading, setLoading] = useState(true);
    const [search, setSearch] = useState("");
    const [roleFilter, setRoleFilter] = useState("");

    const load = async () => {
        setLoading(true);
        try {
            const params = new URLSearchParams();
            if (search) params.set("search", search);
            if (roleFilter) params.set("role", roleFilter);
            const res = await api.get(`/platform/users?${params}`);
            setUsers(res.data);
        } finally {
            setLoading(false);
        }
    };

    useEffect(() => { load(); }, [search, roleFilter]);

    const roles = ["OWNER", "MANAGER", "CASHIER", "SALES_REP", "WAREHOUSE", "STOREKEEPER", "ACCOUNTANT"];

    return (
        <div className="p-8">
            <div className="flex justify-between items-start mb-8">
                <div>
                    <h1 className="text-3xl font-extrabold text-white">Users</h1>
                    <p className="text-sm text-slate-500 mt-1">All users across every tenant on the platform.</p>
                </div>
            </div>

            <div className="bg-[#0f131c] border border-slate-800 rounded-xl overflow-hidden">
                <div className="p-4 border-b border-slate-800 flex gap-3">
                    <div className="relative max-w-md flex-1">
                        <Search size={16} className="absolute left-3 top-3 text-slate-500" />
                        <input
                            value={search}
                            onChange={(e) => setSearch(e.target.value)}
                            placeholder="Search by name or email..."
                            className="w-full bg-slate-900 border border-slate-700 rounded-lg pl-10 pr-3 py-2 text-sm text-white placeholder-slate-500 focus:outline-none focus:border-amber-500"
                        />
                    </div>
                    <select
                        value={roleFilter}
                        onChange={(e) => setRoleFilter(e.target.value)}
                        className="bg-slate-900 border border-slate-700 rounded-lg px-3 py-2 text-sm text-white focus:outline-none focus:border-amber-500"
                    >
                        <option value="">All roles</option>
                        {roles.map((r) => <option key={r} value={r}>{r}</option>)}
                    </select>
                </div>

                <table className="w-full text-sm">
                    <thead className="bg-slate-900/50 text-slate-500 text-[10px] uppercase tracking-widest">
                        <tr>
                            <th className="text-left px-6 py-3 font-bold">User</th>
                            <th className="text-left px-6 py-3 font-bold">Organization</th>
                            <th className="text-left px-6 py-3 font-bold">Role</th>
                            <th className="text-left px-6 py-3 font-bold">Status</th>
                            <th className="text-left px-6 py-3 font-bold">Joined</th>
                        </tr>
                    </thead>
                    <tbody className="divide-y divide-slate-800">
                        {loading ? (
                            <tr><td colSpan={5} className="px-6 py-8 text-center text-slate-500">Loading...</td></tr>
                        ) : users.length === 0 ? (
                            <tr><td colSpan={5} className="px-6 py-8 text-center text-slate-500">No users found.</td></tr>
                        ) : users.map((u) => (
                            <tr key={u.id} className="hover:bg-slate-800/30">
                                <td className="px-6 py-3">
                                    <div className="flex items-center gap-3">
                                        <div className="h-8 w-8 rounded-full bg-amber-500/20 text-amber-400 flex items-center justify-center flex-shrink-0">
                                            {u.is_platform_admin ? <Shield size={14} /> : <UserIcon size={14} />}
                                        </div>
                                        <div>
                                            <div className="font-semibold text-white">{u.full_name}</div>
                                            <div className="text-xs text-slate-500">@{u.email}</div>
                                        </div>
                                    </div>
                                </td>
                                <td className="px-6 py-3 text-slate-400 text-xs">{u.organization_name || "—"}</td>
                                <td className="px-6 py-3">
                                    <span className={`px-2 py-1 rounded-full text-[10px] font-bold uppercase tracking-widest ${u.role === "OWNER" ? "bg-purple-500/20 text-purple-400" :
                                            u.role === "MANAGER" ? "bg-blue-500/20 text-blue-400" :
                                                "bg-slate-500/20 text-slate-400"
                                        }`}>{u.role}</span>
                                </td>
                                <td className="px-6 py-3">
                                    {u.is_active ? (
                                        <span className="text-emerald-400 text-xs font-bold">Active</span>
                                    ) : (
                                        <span className="text-red-400 text-xs font-bold">Inactive</span>
                                    )}
                                </td>
                                <td className="px-6 py-3 text-xs text-slate-500">{new Date(u.created_at).toLocaleDateString()}</td>
                            </tr>
                        ))}
                    </tbody>
                </table>
            </div>
        </div>
    );
}