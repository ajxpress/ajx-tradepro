import { api } from "@/lib/api";
import { useAuthStore } from "@/lib/auth";
import { Edit, Eye, Loader2, Power, Search, Settings, Store, Warehouse, X } from "lucide-react";
import { useEffect, useState } from "react";
import BranchSettingsModal from "./BranchSettingsModal";
import BranchStockDrawer from "./BranchStockDrawer";

type Branch = {
    id: string;
    name: string;
    code: string;
    is_warehouse: boolean;
    address: string | null;
    phone: string | null;
    is_active: boolean;
    settings: Record<string, any> | null;
    created_at: string;
};

export default function BranchesPage() {
    const { user } = useAuthStore();
    const isPlatformAdmin = user?.is_platform_admin === true;

    const [branches, setBranches] = useState<Branch[]>([]);
    const [loading, setLoading] = useState(true);
    const [search, setSearch] = useState("");
    const [selected, setSelected] = useState<Branch | null>(null);
    const [editOpen, setEditOpen] = useState(false);
    const [stockOpen, setStockOpen] = useState<Branch | null>(null);
    const [settingsBranch, setSettingsBranch] = useState<Branch | null>(null);
    const [actionLoading, setActionLoading] = useState(false);

    const load = async () => {
        setLoading(true);
        try {
            const res = await api.get("/branches");
            setBranches(res.data);
        } catch (err) {
            console.error(err);
        } finally {
            setLoading(false);
        }
    };

    useEffect(() => {
        load();
    }, []);

    const filtered = branches.filter((b) => {
        if (!search) return true;
        const term = search.toLowerCase();
        return b.name.toLowerCase().includes(term) || b.code.toLowerCase().includes(term);
    });

    const handleToggleActive = async (branch: Branch) => {
        const endpoint = branch.is_active ? "deactivate" : "activate";
        if (!confirm(`${branch.is_active ? "Deactivate" : "Activate"} ${branch.name}?`)) return;
        setActionLoading(true);
        try {
            await api.post(`/branches/${branch.id}/${endpoint}`);
            await load();
            if (selected?.id === branch.id) setSelected(null);
        } catch (err: any) {
            alert(err.response?.data?.detail || "Failed");
        } finally {
            setActionLoading(false);
        }
    };

    return (
        <div className="space-y-6">
            <div className="flex justify-between items-start">
                <div>
                    <h1 className="text-2xl font-bold text-slate-900">Branches</h1>
                    <p className="text-sm text-slate-500 mt-1">
                        Manage your organization's branches.
                        {!isPlatformAdmin && branches.length === 1 && (
                            <span className="block text-xs text-slate-400 mt-1">
                                To add more branches, contact platform support.
                            </span>
                        )}
                    </p>
                </div>
            </div>

            <div className="bg-white border border-slate-200 rounded-xl shadow-sm overflow-hidden">
                <div className="p-4 border-b border-slate-200">
                    <div className="relative max-w-md">
                        <Search size={16} className="absolute left-3 top-3 text-slate-400" />
                        <input
                            value={search}
                            onChange={(e) => setSearch(e.target.value)}
                            placeholder="Search by name or code..."
                            className="w-full border border-slate-300 rounded-lg pl-10 pr-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-blue-500"
                        />
                    </div>
                </div>

                <table className="w-full text-sm">
                    <thead className="bg-slate-50 text-slate-500 text-[10px] uppercase tracking-widest border-b border-slate-200">
                        <tr>
                            <th className="text-left px-6 py-3 font-bold">Branch</th>
                            <th className="text-left px-6 py-3 font-bold">Code</th>
                            <th className="text-left px-6 py-3 font-bold">Type</th>
                            <th className="text-left px-6 py-3 font-bold">Phone</th>
                            <th className="text-left px-6 py-3 font-bold">Status</th>
                            <th className="text-right px-6 py-3 font-bold">Actions</th>
                        </tr>
                    </thead>
                    <tbody className="divide-y divide-slate-100">
                        {loading ? (
                            <tr>
                                <td colSpan={6} className="px-6 py-8 text-center text-slate-500">
                                    Loading...
                                </td>
                            </tr>
                        ) : filtered.length === 0 ? (
                            <tr>
                                <td colSpan={6} className="px-6 py-8 text-center text-slate-500">
                                    No branches found.
                                </td>
                            </tr>
                        ) : (
                            filtered.map((b) => (
                                <tr key={b.id} className="hover:bg-slate-50">
                                    <td className="px-6 py-3">
                                        <div className="flex items-center gap-3">
                                            <div
                                                className={`h-8 w-8 rounded-lg flex items-center justify-center ${b.is_warehouse ? "bg-purple-100 text-purple-600" : "bg-blue-100 text-blue-600"
                                                    }`}
                                            >
                                                {b.is_warehouse ? <Warehouse size={14} /> : <Store size={14} />}
                                            </div>
                                            <div>
                                                <div className="font-semibold text-slate-900">{b.name}</div>
                                                {b.address && <div className="text-xs text-slate-500">{b.address}</div>}
                                            </div>
                                        </div>
                                    </td>
                                    <td className="px-6 py-3 font-mono text-xs text-slate-600">{b.code}</td>
                                    <td className="px-6 py-3 text-xs uppercase tracking-widest text-slate-500">
                                        {b.is_warehouse ? "Warehouse" : "Retail"}
                                    </td>
                                    <td className="px-6 py-3 text-xs text-slate-600">{b.phone || "—"}</td>
                                    <td className="px-6 py-3">
                                        {b.is_active ? (
                                            <span className="inline-flex items-center px-2 py-1 rounded-full bg-emerald-100 text-emerald-700 text-[10px] font-bold uppercase tracking-widest">
                                                Active
                                            </span>
                                        ) : (
                                            <span className="inline-flex items-center px-2 py-1 rounded-full bg-slate-100 text-slate-600 text-[10px] font-bold uppercase tracking-widest">
                                                Inactive
                                            </span>
                                        )}
                                    </td>
                                    <td className="px-6 py-3 text-right space-x-4 flex items-center justify-end">
                                        <button
                                            onClick={() => setStockOpen(b)}
                                            className="text-slate-600 hover:text-slate-900 text-xs font-bold uppercase tracking-widest inline-flex items-center gap-1"
                                            title="View Stock"
                                        >
                                            <Eye size={11} /> Stock
                                        </button>
                                        <button
                                            onClick={() => setSettingsBranch(b)}
                                            className="text-slate-500 hover:text-slate-900 text-xs font-bold uppercase tracking-widest inline-flex items-center gap-1"
                                            title="Receipt Settings"
                                        >
                                            <Settings size={11} /> Receipt
                                        </button>
                                        <button
                                            onClick={() => {
                                                setSelected(b);
                                                setEditOpen(true);
                                            }}
                                            className="text-blue-600 hover:text-blue-800 text-xs font-bold uppercase tracking-widest inline-flex items-center gap-1"
                                        >
                                            <Edit size={11} /> Edit
                                        </button>
                                        <button
                                            onClick={() => handleToggleActive(b)}
                                            disabled={actionLoading}
                                            className={`text-xs font-bold uppercase tracking-widest inline-flex items-center gap-1 ${b.is_active ? "text-red-600 hover:text-red-800" : "text-emerald-600 hover:text-emerald-800"
                                                }`}
                                        >
                                            <Power size={11} /> {b.is_active ? "Deactivate" : "Activate"}
                                        </button>
                                    </td>
                                </tr>
                            ))
                        )}
                    </tbody>
                </table>
            </div>

            {editOpen && selected && (
                <EditBranchModal
                    branch={selected}
                    onClose={() => {
                        setEditOpen(false);
                        setSelected(null);
                    }}
                    onSuccess={() => {
                        setEditOpen(false);
                        setSelected(null);
                        load();
                    }}
                />
            )}

            {stockOpen && (
                <BranchStockDrawer
                    branchId={stockOpen.id}
                    branchName={stockOpen.name}
                    onClose={() => setStockOpen(null)}
                />
            )}

            {settingsBranch && (
                <BranchSettingsModal
                    isOpen={!!settingsBranch}
                    onClose={() => setSettingsBranch(null)}
                    branchId={settingsBranch.id}
                    branchName={settingsBranch.name}
                    initialSettings={settingsBranch.settings}
                    onSave={() => {
                        // Refresh the branches list so the UI shows the new settings
                        load();
                    }}
                />
            )}
        </div>
    );
}

// ===========================================================================
// Edit Branch Modal (unchanged)
// ===========================================================================
function EditBranchModal({
    branch,
    onClose,
    onSuccess,
}: {
    branch: Branch;
    onClose: () => void;
    onSuccess: () => void;
}) {
    const [form, setForm] = useState({
        name: branch.name,
        code: branch.code,
        is_warehouse: branch.is_warehouse,
        address: branch.address || "",
        phone: branch.phone || "",
    });
    const [submitting, setSubmitting] = useState(false);
    const [error, setError] = useState<string | null>(null);

    const submit = async (e: React.FormEvent) => {
        e.preventDefault();
        setError(null);
        setSubmitting(true);
        try {
            await api.patch(`/branches/${branch.id}`, {
                name: form.name.trim(),
                code: form.code.trim(),
                is_warehouse: form.is_warehouse,
                address: form.address || null,
                phone: form.phone || null,
            });
            onSuccess();
        } catch (err: any) {
            setError(err.response?.data?.detail || "Failed to update branch");
        } finally {
            setSubmitting(false);
        }
    };

    return (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/50 p-4">
            <div className="bg-white rounded-xl shadow-xl w-full max-w-md">
                <div className="p-6 border-b border-slate-200 flex justify-between items-center">
                    <h2 className="text-lg font-bold text-slate-900">Edit Branch</h2>
                    <button onClick={onClose} className="text-slate-500 hover:text-slate-900">
                        <X size={20} />
                    </button>
                </div>
                <form onSubmit={submit} className="p-6 space-y-4">
                    {error && (
                        <div className="bg-red-50 border border-red-200 rounded-lg p-3 text-sm text-red-700">
                            {error}
                        </div>
                    )}

                    <div>
                        <label className="block text-sm font-medium text-slate-700 mb-1">Branch Name</label>
                        <input
                            value={form.name}
                            onChange={(e) => setForm({ ...form, name: e.target.value })}
                            required
                            className="w-full border border-slate-300 rounded-lg px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-blue-500"
                        />
                    </div>

                    <div>
                        <label className="block text-sm font-medium text-slate-700 mb-1">Code</label>
                        <input
                            value={form.code}
                            onChange={(e) => setForm({ ...form, code: e.target.value.toUpperCase() })}
                            required
                            className="w-full border border-slate-300 rounded-lg px-3 py-2 text-sm font-mono focus:outline-none focus:ring-2 focus:ring-blue-500"
                        />
                    </div>

                    <div className="flex items-center gap-2">
                        <input
                            id="is_warehouse_edit"
                            type="checkbox"
                            checked={form.is_warehouse}
                            onChange={(e) => setForm({ ...form, is_warehouse: e.target.checked })}
                            className="h-4 w-4 accent-blue-600"
                        />
                        <label htmlFor="is_warehouse_edit" className="text-sm text-slate-700">
                            This is a warehouse
                        </label>
                    </div>

                    <div>
                        <label className="block text-sm font-medium text-slate-700 mb-1">Address</label>
                        <input
                            value={form.address}
                            onChange={(e) => setForm({ ...form, address: e.target.value })}
                            placeholder="Optional"
                            className="w-full border border-slate-300 rounded-lg px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-blue-500"
                        />
                    </div>

                    <div>
                        <label className="block text-sm font-medium text-slate-700 mb-1">Phone</label>
                        <input
                            value={form.phone}
                            onChange={(e) => setForm({ ...form, phone: e.target.value })}
                            placeholder="Optional"
                            className="w-full border border-slate-300 rounded-lg px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-blue-500"
                        />
                    </div>

                    <div className="flex gap-2 pt-4 border-t border-slate-200">
                        <button
                            type="button"
                            onClick={onClose}
                            className="flex-1 py-2 bg-white border border-slate-300 rounded-lg text-sm text-slate-700 hover:bg-slate-50"
                        >
                            Cancel
                        </button>
                        <button
                            type="submit"
                            disabled={submitting}
                            className="flex-1 py-2 bg-blue-600 hover:bg-blue-700 text-white rounded-lg text-sm font-bold flex items-center justify-center gap-2 disabled:opacity-50"
                        >
                            {submitting && <Loader2 size={14} className="animate-spin" />}
                            {submitting ? "Saving..." : "Save Changes"}
                        </button>
                    </div>
                </form>
            </div>
        </div>
    );
}