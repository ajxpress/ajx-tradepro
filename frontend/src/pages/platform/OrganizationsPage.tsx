import { api } from "@/lib/api";
import {
    Ban,
    Barcode,
    Building2,
    GitBranch,
    KeyRound,
    Pencil,
    Plus,
    Power,
    Search,
    Users,
    X,
} from "lucide-react";
import { useEffect, useState } from "react";
import AddBranchModal from "./AddBranchModal";
import ImpersonationRequestModal from "./ImpersonationRequestModal";
import OnboardOrgModal from "./OnboardOrgModal";

type Org = {
    id: string;
    name: string;
    slug: string;
    business_type: string;
    status: string;
    plan: string;
    branch_count: number;
    user_count: number;
    created_at: string;
};

type OrgDetail = Org & {
    phone: string | null;
    email: string | null;
    tax_pin: string | null;
    owner_name: string | null;
    owner_email: string | null;
    branches: any[];
    users: any[];
};

export default function OrganizationsPage() {
    const [orgs, setOrgs] = useState<Org[]>([]);
    const [search, setSearch] = useState("");
    const [loading, setLoading] = useState(true);
    const [selected, setSelected] = useState<OrgDetail | null>(null);
    const [drawerLoading, setDrawerLoading] = useState(false);
    const [tab, setTab] = useState<"branches" | "users">("branches");
    const [actionLoading, setActionLoading] = useState(false);
    const [paymentModal, setPaymentModal] = useState(false);
    const [plans, setPlans] = useState<any[]>([]);
    const [selectedPlanId, setSelectedPlanId] = useState("");
    const [agreedAmount, setAgreedAmount] = useState("");
    const [durationDays, setDurationDays] = useState("30");
    const [impersonationModal, setImpersonationModal] = useState(false);
    const [onboardModal, setOnboardModal] = useState(false);
    const [editOrgOpen, setEditOrgOpen] = useState(false);
    const [editOwnerOpen, setEditOwnerOpen] = useState(false);
    const [addBranchOpen, setAddBranchOpen] = useState(false);

    // Feature flags
    const [barcodeMode, setBarcodeMode] = useState(false);
    const [featureSaving, setFeatureSaving] = useState(false);

    const load = async () => {
        setLoading(true);
        try {
            const res = await api.get(`/platform/organizations?search=${encodeURIComponent(search)}`);
            setOrgs(res.data);
        } catch (err) {
            console.error(err);
        } finally {
            setLoading(false);
        }
    };

    useEffect(() => {
        load();
    }, [search]);

    useEffect(() => {
        if (paymentModal) {
            api.get("/subscriptions/plans").then((r) => {
                setPlans(r.data);
                if (r.data.length > 0) {
                    setSelectedPlanId(r.data[0].id);
                    setAgreedAmount(r.data[0].price);
                    setDurationDays(String(r.data[0].duration_days));
                }
            });
        }
    }, [paymentModal]);

    const openOrg = async (id: string) => {
        setDrawerLoading(true);
        try {
            const [detailRes, featuresRes] = await Promise.all([
                api.get(`/platform/organizations/${id}`),
                api.get(`/platform/organizations/${id}/features`),
            ]);
            setSelected(detailRes.data);
            setBarcodeMode(featuresRes.data.barcode_mode);
        } catch (err) {
            console.error(err);
        } finally {
            setDrawerLoading(false);
        }
    };

    const toggleBarcodeMode = async () => {
        if (!selected) return;
        setFeatureSaving(true);
        const newValue = !barcodeMode;
        try {
            await api.patch(`/platform/organizations/${selected.id}/features`, {
                barcode_mode: newValue,
            });
            setBarcodeMode(newValue);
        } catch (err: any) {
            alert(err.response?.data?.detail || "Failed to update feature");
        } finally {
            setFeatureSaving(false);
        }
    };

    const handleSuspend = async () => {
        if (!selected || !confirm(`Suspend ${selected.name}? They will lose access.`)) return;
        setActionLoading(true);
        try {
            await api.post(`/platform/organizations/${selected.id}/suspend`);
            const res = await api.get(`/platform/organizations/${selected.id}`);
            setSelected(res.data);
            load();
        } catch (err: any) {
            alert(err.response?.data?.detail || "Failed");
        } finally {
            setActionLoading(false);
        }
    };

    const handleReactivate = async () => {
        if (!selected) return;
        setActionLoading(true);
        try {
            await api.post(`/platform/organizations/${selected.id}/reactivate`);
            const res = await api.get(`/platform/organizations/${selected.id}`);
            setSelected(res.data);
            load();
        } catch (err: any) {
            alert(err.response?.data?.detail || "Failed");
        } finally {
            setActionLoading(false);
        }
    };

    const handleResetOwnerPassword = async () => {
        if (!selected) return;
        if (
            !confirm(
                `Reset password for ${selected.owner_name}?\n\nTheir current password will stop working immediately and all active sessions will be logged out.`
            )
        ) {
            return;
        }
        setActionLoading(true);
        try {
            const res = await api.post(`/platform/organizations/${selected.id}/reset-owner-password`);
            alert(
                `Password reset for ${res.data.owner_name}\n\n` +
                `Email: ${res.data.owner_email}\n` +
                `Temporary PIN: ${res.data.temporary_pin}\n\n` +
                `Share this PIN with the owner. They must log in with this PIN and set a new password on first login.`
            );
        } catch (err: any) {
            alert(err.response?.data?.detail || "Failed to reset owner password");
        } finally {
            setActionLoading(false);
        }
    };

    const handleSendPaymentRequest = async () => {
        if (!selected) return;
        try {
            await api.post(`/subscriptions/admin/organizations/${selected.id}/payment-request`, {
                plan_id: selectedPlanId,
                agreed_amount: Number(agreedAmount),
                duration_days: Number(durationDays),
                payment_method: "MPESA",
            });
            setPaymentModal(false);
            alert("Payment request sent to tenant owner.");
        } catch (err: any) {
            alert(err.response?.data?.detail || "Failed to send request");
        }
    };

    const handleEditOrgSave = async (form: any) => {
        if (!selected) return;
        try {
            await api.patch(`/platform/organizations/${selected.id}`, {
                name: form.name.trim(),
                slug: form.slug.trim().toLowerCase(),
                business_type: form.business_type,
                status: form.status,
                phone: form.phone || null,
                email: form.email || null,
                tax_pin: form.tax_pin || null,
            });
            setEditOrgOpen(false);
            const res = await api.get(`/platform/organizations/${selected.id}`);
            setSelected(res.data);
            load();
        } catch (err: any) {
            throw new Error(err.response?.data?.detail || "Failed to update organization");
        }
    };

    const handleEditOwnerSave = async (form: any) => {
        if (!selected) return;
        try {
            await api.patch(`/platform/organizations/${selected.id}/owner`, {
                full_name: form.full_name.trim(),
                email: form.email.trim().toLowerCase(),
                phone: form.phone || null,
            });
            setEditOwnerOpen(false);
            const res = await api.get(`/platform/organizations/${selected.id}`);
            setSelected(res.data);
            load();
        } catch (err: any) {
            throw new Error(err.response?.data?.detail || "Failed to update owner");
        }
    };

    return (
        <div className="p-8">
            <div className="flex justify-between items-start mb-8">
                <div>
                    <h1 className="text-3xl font-extrabold text-white">Organizations</h1>
                    <p className="text-sm text-slate-500 mt-1">Manage every tenant on the platform.</p>
                </div>
                <button
                    onClick={() => setOnboardModal(true)}
                    className="flex items-center gap-2 px-4 py-2 bg-amber-500 hover:bg-amber-400 text-black rounded-lg text-sm font-bold"
                >
                    <Plus size={14} /> Add Organization
                </button>
            </div>

            <div className="bg-[#0f131c] border border-slate-800 rounded-xl overflow-hidden">
                <div className="p-4 border-b border-slate-800">
                    <div className="relative max-w-md">
                        <Search size={16} className="absolute left-3 top-3 text-slate-500" />
                        <input
                            value={search}
                            onChange={(e) => setSearch(e.target.value)}
                            placeholder="Search by name or slug..."
                            className="w-full bg-slate-900 border border-slate-700 rounded-lg pl-10 pr-3 py-2 text-sm text-white placeholder-slate-500 focus:outline-none focus:border-amber-500"
                        />
                    </div>
                </div>

                <table className="w-full text-sm">
                    <thead className="bg-slate-900/50 text-slate-500 text-[10px] uppercase tracking-widest">
                        <tr>
                            <th className="text-left px-6 py-3 font-bold">Organization</th>
                            <th className="text-left px-6 py-3 font-bold">Business</th>
                            <th className="text-left px-6 py-3 font-bold">Status</th>
                            <th className="text-left px-6 py-3 font-bold">Plan</th>
                            <th className="text-left px-6 py-3 font-bold">Branches</th>
                            <th className="text-left px-6 py-3 font-bold">Users</th>
                            <th className="text-right px-6 py-3 font-bold">Actions</th>
                        </tr>
                    </thead>
                    <tbody className="divide-y divide-slate-800">
                        {loading ? (
                            <tr>
                                <td colSpan={7} className="px-6 py-8 text-center text-slate-500">
                                    Loading...
                                </td>
                            </tr>
                        ) : orgs.length === 0 ? (
                            <tr>
                                <td colSpan={7} className="px-6 py-8 text-center text-slate-500">
                                    No organizations found.
                                </td>
                            </tr>
                        ) : (
                            orgs.map((o) => (
                                <tr key={o.id} className="hover:bg-slate-800/30">
                                    <td className="px-6 py-3">
                                        <div className="flex items-center gap-3">
                                            <div className="h-8 w-8 rounded-lg bg-amber-500/20 text-amber-400 flex items-center justify-center">
                                                <Building2 size={14} />
                                            </div>
                                            <div>
                                                <div className="font-semibold text-white">{o.name}</div>
                                                <div className="text-xs text-slate-500">@{o.slug}</div>
                                            </div>
                                        </div>
                                    </td>
                                    <td className="px-6 py-3 text-slate-400 text-xs uppercase tracking-widest">
                                        {o.business_type}
                                    </td>
                                    <td className="px-6 py-3">
                                        <span
                                            className={`px-2 py-1 rounded-full text-[10px] font-bold uppercase tracking-widest ${o.status === "ACTIVE"
                                                ? "bg-emerald-500/20 text-emerald-400"
                                                : o.status === "TRIAL"
                                                    ? "bg-amber-500/20 text-amber-400"
                                                    : o.status === "SUSPENDED"
                                                        ? "bg-red-500/20 text-red-400"
                                                        : "bg-slate-500/20 text-slate-400"
                                                }`}
                                        >
                                            {o.status}
                                        </span>
                                    </td>
                                    <td className="px-6 py-3 text-slate-300 font-medium">{o.plan}</td>
                                    <td className="px-6 py-3 text-slate-400">{o.branch_count}</td>
                                    <td className="px-6 py-3 text-slate-400">{o.user_count}</td>
                                    <td className="px-6 py-3 text-right">
                                        <button
                                            onClick={() => openOrg(o.id)}
                                            className="text-amber-500 hover:text-amber-400 text-xs font-bold uppercase tracking-widest"
                                        >
                                            View →
                                        </button>
                                    </td>
                                </tr>
                            ))
                        )}
                    </tbody>
                </table>
            </div>

            {/* DRAWER */}
            {selected && (
                <div className="fixed inset-0 z-50 flex justify-end">
                    <div className="absolute inset-0 bg-black/70" onClick={() => setSelected(null)} />
                    <div className="relative w-[600px] h-full bg-[#0a0d14] border-l border-slate-800 overflow-y-auto">
                        <div className="p-6 border-b border-slate-800">
                            <div className="flex justify-between items-start">
                                <div className="flex-1">
                                    <p className="text-[10px] uppercase tracking-widest text-amber-500 font-bold mb-1">
                                        Organization Detail
                                    </p>
                                    <h2 className="text-2xl font-extrabold text-white">{selected.name}</h2>
                                    <p className="text-xs text-slate-500 mt-1">
                                        @{selected.slug} · {selected.business_type}
                                    </p>
                                </div>
                                <div className="flex items-start gap-2">
                                    <button
                                        onClick={() => setEditOrgOpen(true)}
                                        className="flex items-center gap-1 px-2 py-1 rounded bg-amber-500/20 hover:bg-amber-500/30 text-amber-400 border border-amber-500/40 text-[10px] font-bold uppercase tracking-widest"
                                    >
                                        <Pencil size={10} /> Edit
                                    </button>
                                    <button
                                        onClick={() => setSelected(null)}
                                        className="text-slate-500 hover:text-white"
                                    >
                                        <X size={20} />
                                    </button>
                                </div>
                            </div>
                        </div>

                        <div className="p-6 space-y-4">
                            <div className="grid grid-cols-4 gap-3">
                                <div className="bg-slate-900 border border-slate-800 rounded-lg p-3">
                                    <p className="text-[9px] uppercase tracking-widest text-slate-500 mb-1">Plan</p>
                                    <p className="text-sm font-bold text-white">{selected.plan}</p>
                                </div>
                                <div className="bg-slate-900 border border-slate-800 rounded-lg p-3">
                                    <p className="text-[9px] uppercase tracking-widest text-slate-500 mb-1">Status</p>
                                    <p
                                        className={`text-sm font-bold ${selected.status === "ACTIVE"
                                            ? "text-emerald-400"
                                            : selected.status === "SUSPENDED"
                                                ? "text-red-400"
                                                : "text-amber-400"
                                            }`}
                                    >
                                        {selected.status}
                                    </p>
                                </div>
                                <div className="bg-slate-900 border border-slate-800 rounded-lg p-3">
                                    <p className="text-[9px] uppercase tracking-widest text-slate-500 mb-1">Branches</p>
                                    <p className="text-sm font-bold text-white">{selected.branch_count}</p>
                                </div>
                                <div className="bg-slate-900 border border-slate-800 rounded-lg p-3">
                                    <p className="text-[9px] uppercase tracking-widest text-slate-500 mb-1">Users</p>
                                    <p className="text-sm font-bold text-white">{selected.user_count}</p>
                                </div>
                            </div>

                            {/* Owner card */}
                            <div className="bg-slate-900 border border-slate-800 rounded-lg p-4">
                                <div className="flex justify-between items-start mb-3">
                                    <div>
                                        <p className="text-[10px] uppercase tracking-widest text-slate-500 mb-2">
                                            Owner
                                        </p>
                                        <p className="text-white font-semibold">{selected.owner_name}</p>
                                        <p className="text-xs text-slate-500">{selected.owner_email}</p>
                                    </div>
                                    <div className="flex flex-wrap gap-1.5 justify-end">
                                        <button
                                            onClick={() => setEditOwnerOpen(true)}
                                            className="flex items-center gap-1 px-2 py-1 rounded bg-blue-500/20 hover:bg-blue-500/30 text-blue-400 border border-blue-500/40 text-[10px] font-bold uppercase tracking-widest"
                                        >
                                            <Pencil size={10} /> Edit
                                        </button>
                                        <button
                                            onClick={handleResetOwnerPassword}
                                            disabled={actionLoading}
                                            className="flex items-center gap-1 px-2 py-1 rounded bg-orange-500/20 hover:bg-orange-500/30 text-orange-400 border border-orange-500/40 text-[10px] font-bold uppercase tracking-widest disabled:opacity-50"
                                        >
                                            <KeyRound size={10} /> Reset Password
                                        </button>
                                    </div>
                                </div>
                            </div>

                            <div className="grid grid-cols-2 gap-3">
                                <button
                                    onClick={() => setPaymentModal(true)}
                                    className="py-3 rounded-lg bg-amber-500 hover:bg-amber-400 text-black font-bold text-sm flex items-center justify-center gap-2"
                                >
                                    <Plus size={14} /> Send Payment Request
                                </button>
                                <button
                                    onClick={() => setImpersonationModal(true)}
                                    className="py-3 rounded-lg bg-slate-800 hover:bg-slate-700 border border-slate-700 text-white font-bold text-sm"
                                >
                                    View as Owner
                                </button>
                            </div>

                            {/* ================================================================ */}
                            {/* FEATURES SECTION */}
                            {/* ================================================================ */}
                            <div className="bg-slate-900 border border-slate-800 rounded-lg p-4">
                                <p className="text-[10px] uppercase tracking-widest text-slate-500 font-bold mb-3">
                                    Features
                                </p>

                                <div className="flex items-center justify-between py-2">
                                    <div className="flex items-center gap-2">
                                        <div className="h-8 w-8 rounded-lg bg-slate-800 flex items-center justify-center">
                                            <Barcode size={16} className="text-slate-400" />
                                        </div>
                                        <div>
                                            <p className="text-sm font-semibold text-white">Barcode Mode</p>
                                            <p className="text-xs text-slate-500">
                                                Requires barcodes on products. POS uses scan-first flow.
                                            </p>
                                        </div>
                                    </div>
                                    <button
                                        onClick={toggleBarcodeMode}
                                        disabled={featureSaving}
                                        className={`relative inline-flex h-6 w-11 items-center rounded-full transition-colors ${barcodeMode ? "bg-emerald-500" : "bg-slate-700"
                                            } ${featureSaving ? "opacity-50 cursor-wait" : ""}`}
                                    >
                                        <span
                                            className={`inline-block h-4 w-4 transform rounded-full bg-white transition-transform ${barcodeMode ? "translate-x-6" : "translate-x-1"
                                                }`}
                                        />
                                    </button>
                                </div>

                                <div className="mt-2 pt-2 border-t border-slate-800">
                                    <p className="text-[10px] text-slate-500">
                                        Status:{" "}
                                        <span className={barcodeMode ? "text-emerald-400 font-bold" : "text-slate-400"}>
                                            {barcodeMode ? "ON — Barcode-first POS" : "OFF — Standard name/SKU search"}
                                        </span>
                                    </p>
                                </div>
                            </div>

                            {selected.status === "SUSPENDED" ? (
                                <button
                                    onClick={handleReactivate}
                                    disabled={actionLoading}
                                    className="w-full py-2 rounded-lg bg-emerald-500 hover:bg-emerald-400 text-black font-bold text-sm flex items-center justify-center gap-2"
                                >
                                    <Power size={14} /> Reactivate Organization
                                </button>
                            ) : (
                                <button
                                    onClick={handleSuspend}
                                    disabled={actionLoading}
                                    className="w-full py-2 rounded-lg bg-red-500 hover:bg-red-400 text-white font-bold text-sm flex items-center justify-center gap-2"
                                >
                                    <Ban size={14} /> Suspend Organization
                                </button>
                            )}

                            <div className="flex border-b border-slate-800 mt-6">
                                <button
                                    onClick={() => setTab("branches")}
                                    className={`px-4 py-2 text-xs font-bold uppercase tracking-widest border-b-2 ${tab === "branches"
                                        ? "text-amber-500 border-amber-500"
                                        : "text-slate-500 border-transparent"
                                        }`}
                                >
                                    <GitBranch size={12} className="inline mr-1" /> Branches ({selected.branch_count})
                                </button>
                                <button
                                    onClick={() => setTab("users")}
                                    className={`px-4 py-2 text-xs font-bold uppercase tracking-widest border-b-2 ${tab === "users"
                                        ? "text-amber-500 border-amber-500"
                                        : "text-slate-500 border-transparent"
                                        }`}
                                >
                                    <Users size={12} className="inline mr-1" /> Users ({selected.user_count})
                                </button>
                            </div>

                            {tab === "branches" ? (
                                <div className="space-y-2">
                                    <button
                                        onClick={() => setAddBranchOpen(true)}
                                        className="w-full py-2 rounded-lg bg-amber-500/20 hover:bg-amber-500/30 text-amber-400 border border-amber-500/40 text-xs font-bold uppercase tracking-widest flex items-center justify-center gap-1.5 mb-2"
                                    >
                                        <Plus size={12} /> Add Branch to this Organization
                                    </button>
                                    {selected.branches.map((b: any) => (
                                        <div
                                            key={b.id}
                                            className="bg-slate-900 border border-slate-800 rounded-lg p-3 flex justify-between items-center"
                                        >
                                            <div>
                                                <p className="text-sm font-semibold text-white">{b.name}</p>
                                                <p className="text-xs text-slate-500">Code: {b.code}</p>
                                            </div>
                                            <span className="text-[10px] uppercase tracking-widest text-emerald-400 font-bold">
                                                {b.is_warehouse ? "WAREHOUSE" : "RETAIL"}
                                            </span>
                                        </div>
                                    ))}
                                </div>
                            ) : (
                                <div className="space-y-2">
                                    {selected.users.map((u: any) => (
                                        <div key={u.id} className="bg-slate-900 border border-slate-800 rounded-lg p-3">
                                            <div className="flex justify-between items-center">
                                                <div>
                                                    <p className="text-sm font-semibold text-white">{u.full_name}</p>
                                                    <p className="text-xs text-slate-500">{u.email}</p>
                                                </div>
                                                <span className="text-[10px] uppercase tracking-widest text-amber-400 font-bold">
                                                    {u.role}
                                                </span>
                                            </div>
                                        </div>
                                    ))}
                                </div>
                            )}
                        </div>
                    </div>
                </div>
            )}

            {/* PAYMENT REQUEST MODAL */}
            {paymentModal && selected && (
                <div className="fixed inset-0 z-[60] flex items-center justify-center bg-black/70 p-4">
                    <div className="bg-[#0f131c] border border-slate-800 rounded-xl w-full max-w-md p-6 space-y-4">
                        <h2 className="text-xl font-bold text-white">Send Payment Request</h2>
                        <p className="text-xs text-slate-500">
                            To: <span className="text-white font-semibold">{selected.owner_name}</span>
                        </p>

                        <div>
                            <label className="block text-[10px] uppercase tracking-widest text-slate-500 font-bold mb-2">
                                Plan
                            </label>
                            <select
                                value={selectedPlanId}
                                onChange={(e) => {
                                    setSelectedPlanId(e.target.value);
                                    const p = plans.find((x) => x.id === e.target.value);
                                    if (p) {
                                        setAgreedAmount(p.price);
                                        setDurationDays(String(p.duration_days));
                                    }
                                }}
                                className="w-full bg-slate-900 border border-slate-700 rounded-lg px-3 py-2 text-sm text-white focus:outline-none focus:border-amber-500"
                            >
                                {plans.map((p) => (
                                    <option key={p.id} value={p.id}>
                                        {p.name} — KSh {Number(p.price).toLocaleString()}
                                    </option>
                                ))}
                            </select>
                        </div>

                        <div className="grid grid-cols-2 gap-3">
                            <div>
                                <label className="block text-[10px] uppercase tracking-widest text-slate-500 font-bold mb-2">
                                    Agreed Amount (KSh)
                                </label>
                                <input
                                    type="number"
                                    value={agreedAmount}
                                    onChange={(e) => setAgreedAmount(e.target.value)}
                                    className="w-full bg-slate-900 border border-slate-700 rounded-lg px-3 py-2 text-sm text-white focus:outline-none focus:border-amber-500"
                                />
                            </div>
                            <div>
                                <label className="block text-[10px] uppercase tracking-widest text-slate-500 font-bold mb-2">
                                    Duration (days)
                                </label>
                                <input
                                    type="number"
                                    value={durationDays}
                                    onChange={(e) => setDurationDays(e.target.value)}
                                    className="w-full bg-slate-900 border border-slate-700 rounded-lg px-3 py-2 text-sm text-white focus:outline-none focus:border-amber-500"
                                />
                            </div>
                        </div>

                        <div className="flex gap-2 pt-2">
                            <button
                                onClick={() => setPaymentModal(false)}
                                className="flex-1 py-2 bg-slate-800 hover:bg-slate-700 rounded-lg text-sm text-slate-300"
                            >
                                Cancel
                            </button>
                            <button
                                onClick={handleSendPaymentRequest}
                                className="flex-1 py-2 bg-amber-500 hover:bg-amber-400 text-black rounded-lg text-sm font-bold"
                            >
                                Send Request
                            </button>
                        </div>
                    </div>
                </div>
            )}

            {/* IMPERSONATION REQUEST MODAL */}
            {impersonationModal && selected && (
                <ImpersonationRequestModal
                    orgId={selected.id}
                    orgName={selected.name}
                    ownerUserId={selected.users.find((u: any) => u.role === "OWNER")?.id || ""}
                    ownerName={selected.owner_name || "Owner"}
                    onClose={() => setImpersonationModal(false)}
                />
            )}

            {/* ONBOARD NEW ORGANIZATION MODAL */}
            {onboardModal && (
                <OnboardOrgModal
                    onClose={() => setOnboardModal(false)}
                    onSuccess={() => {
                        setOnboardModal(false);
                        load();
                    }}
                />
            )}

            {/* EDIT ORGANIZATION MODAL */}
            {editOrgOpen && selected && (
                <EditOrgInlineModal
                    org={selected}
                    onSave={handleEditOrgSave}
                    onClose={() => setEditOrgOpen(false)}
                />
            )}

            {/* EDIT OWNER MODAL */}
            {editOwnerOpen && selected && (
                <EditOwnerInlineModal
                    org={selected}
                    ownerName={selected.owner_name || ""}
                    ownerEmail={selected.owner_email || ""}
                    onSave={handleEditOwnerSave}
                    onClose={() => setEditOwnerOpen(false)}
                />
            )}

            {/* ADD BRANCH MODAL */}
            {addBranchOpen && selected && (
                <AddBranchModal
                    organizationId={selected.id}
                    organizationName={selected.name}
                    onClose={() => setAddBranchOpen(false)}
                    onSuccess={() => {
                        setAddBranchOpen(false);
                        openOrg(selected.id);
                    }}
                />
            )}
        </div>
    );
}

// ===========================================================================
// Inline Edit Organization Modal
// ===========================================================================
function EditOrgInlineModal({
    org,
    onSave,
    onClose,
}: {
    org: any;
    onSave: (form: any) => Promise<void>;
    onClose: () => void;
}) {
    const [form, setForm] = useState({
        name: org.name || "",
        slug: org.slug || "",
        business_type: org.business_type || "GENERAL_RETAIL",
        status: org.status || "ACTIVE",
        phone: org.phone || "",
        email: org.email || "",
        tax_pin: org.tax_pin || "",
    });
    const [submitting, setSubmitting] = useState(false);
    const [error, setError] = useState<string | null>(null);

    const submit = async (e: React.FormEvent) => {
        e.preventDefault();
        setError(null);
        setSubmitting(true);
        try {
            await onSave(form);
        } catch (err: any) {
            setError(err.message || "Failed");
        } finally {
            setSubmitting(false);
        }
    };

    return (
        <div className="fixed inset-0 z-[70] flex items-center justify-center bg-black/70 p-4">
            <div className="bg-[#0f131c] border border-slate-800 rounded-xl w-full max-w-md">
                <div className="p-6 border-b border-slate-800 flex justify-between items-center">
                    <div>
                        <p className="text-[10px] uppercase tracking-widest text-amber-500 font-bold mb-1">
                            Edit Organization
                        </p>
                        <h2 className="text-xl font-bold text-white">{org.name}</h2>
                    </div>
                    <button onClick={onClose} className="text-slate-500 hover:text-white">
                        <X size={20} />
                    </button>
                </div>
                <form onSubmit={submit} className="p-6 space-y-4">
                    {error && (
                        <div className="bg-red-500/20 border border-red-500/30 rounded-lg p-3 text-sm text-red-400">
                            {error}
                        </div>
                    )}
                    <div>
                        <label className="block text-[10px] uppercase tracking-widest text-slate-500 font-bold mb-2">
                            Name
                        </label>
                        <input
                            value={form.name}
                            onChange={(e) => setForm({ ...form, name: e.target.value })}
                            required
                            className="w-full bg-slate-900 border border-slate-700 rounded-lg px-3 py-2 text-sm text-white focus:outline-none focus:border-amber-500"
                        />
                    </div>
                    <div>
                        <label className="block text-[10px] uppercase tracking-widest text-slate-500 font-bold mb-2">
                            Slug
                        </label>
                        <input
                            value={form.slug}
                            onChange={(e) => setForm({ ...form, slug: e.target.value.toLowerCase() })}
                            required
                            className="w-full bg-slate-900 border border-slate-700 rounded-lg px-3 py-2 text-sm text-white font-mono focus:outline-none focus:border-amber-500"
                        />
                    </div>
                    <div className="grid grid-cols-2 gap-3">
                        <div>
                            <label className="block text-[10px] uppercase tracking-widest text-slate-500 font-bold mb-2">
                                Business Type
                            </label>
                            <select
                                value={form.business_type}
                                onChange={(e) => setForm({ ...form, business_type: e.target.value })}
                                className="w-full bg-slate-900 border border-slate-700 rounded-lg px-3 py-2 text-sm text-white focus:outline-none focus:border-amber-500"
                            >
                                <option value="GENERAL_RETAIL">GENERAL_RETAIL</option>
                                <option value="WHOLESALE_RETAIL">WHOLESALE_RETAIL</option>
                                <option value="ELECTRONICS">ELECTRONICS</option>
                                <option value="HARDWARE">HARDWARE</option>
                                <option value="AGROVET">AGROVET</option>
                                <option value="SUPERMARKET">SUPERMARKET</option>
                            </select>
                        </div>
                        <div>
                            <label className="block text-[10px] uppercase tracking-widest text-slate-500 font-bold mb-2">
                                Status
                            </label>
                            <select
                                value={form.status}
                                onChange={(e) => setForm({ ...form, status: e.target.value })}
                                className="w-full bg-slate-900 border border-slate-700 rounded-lg px-3 py-2 text-sm text-white focus:outline-none focus:border-amber-500"
                            >
                                <option value="ACTIVE">ACTIVE</option>
                                <option value="TRIAL">TRIAL</option>
                                <option value="SUSPENDED">SUSPENDED</option>
                                <option value="CANCELLED">CANCELLED</option>
                            </select>
                        </div>
                    </div>
                    <div className="grid grid-cols-2 gap-3">
                        <div>
                            <label className="block text-[10px] uppercase tracking-widest text-slate-500 font-bold mb-2">
                                Phone
                            </label>
                            <input
                                value={form.phone}
                                onChange={(e) => setForm({ ...form, phone: e.target.value })}
                                className="w-full bg-slate-900 border border-slate-700 rounded-lg px-3 py-2 text-sm text-white focus:outline-none focus:border-amber-500"
                            />
                        </div>
                        <div>
                            <label className="block text-[10px] uppercase tracking-widest text-slate-500 font-bold mb-2">
                                Email
                            </label>
                            <input
                                type="text"
                                value={form.email}
                                onChange={(e) => setForm({ ...form, email: e.target.value })}
                                className="w-full bg-slate-900 border border-slate-700 rounded-lg px-3 py-2 text-sm text-white focus:outline-none focus:border-amber-500"
                            />
                        </div>
                    </div>
                    <div>
                        <label className="block text-[10px] uppercase tracking-widest text-slate-500 font-bold mb-2">
                            Tax PIN
                        </label>
                        <input
                            value={form.tax_pin}
                            onChange={(e) => setForm({ ...form, tax_pin: e.target.value })}
                            className="w-full bg-slate-900 border border-slate-700 rounded-lg px-3 py-2 text-sm text-white focus:outline-none focus:border-amber-500"
                        />
                    </div>
                    <div className="flex gap-2 pt-4 border-t border-slate-800">
                        <button
                            type="button"
                            onClick={onClose}
                            className="flex-1 py-2 bg-slate-800 hover:bg-slate-700 rounded-lg text-sm text-slate-300"
                        >
                            Cancel
                        </button>
                        <button
                            type="submit"
                            disabled={submitting}
                            className="flex-1 py-2 bg-amber-500 hover:bg-amber-400 text-black rounded-lg text-sm font-bold disabled:opacity-50"
                        >
                            {submitting ? "Saving..." : "Save Changes"}
                        </button>
                    </div>
                </form>
            </div>
        </div>
    );
}

// ===========================================================================
// Inline Edit Owner Modal
// ===========================================================================
function EditOwnerInlineModal({
    org,
    ownerName,
    ownerEmail,
    onSave,
    onClose,
}: {
    org: any;
    ownerName: string;
    ownerEmail: string;
    onSave: (form: any) => Promise<void>;
    onClose: () => void;
}) {
    const [form, setForm] = useState({
        full_name: ownerName || "",
        email: ownerEmail || "",
        phone: "",
    });
    const [submitting, setSubmitting] = useState(false);
    const [error, setError] = useState<string | null>(null);

    const submit = async (e: React.FormEvent) => {
        e.preventDefault();
        setError(null);
        setSubmitting(true);
        try {
            await onSave(form);
        } catch (err: any) {
            setError(err.message || "Failed");
        } finally {
            setSubmitting(false);
        }
    };

    return (
        <div className="fixed inset-0 z-[70] flex items-center justify-center bg-black/70 p-4">
            <div className="bg-[#0f131c] border border-slate-800 rounded-xl w-full max-w-md">
                <div className="p-6 border-b border-slate-800 flex justify-between items-center">
                    <div>
                        <p className="text-[10px] uppercase tracking-widest text-amber-500 font-bold mb-1">
                            Edit Owner
                        </p>
                        <h2 className="text-xl font-bold text-white">{org.name}</h2>
                    </div>
                    <button onClick={onClose} className="text-slate-500 hover:text-white">
                        <X size={20} />
                    </button>
                </div>
                <form onSubmit={submit} className="p-6 space-y-4">
                    {error && (
                        <div className="bg-red-500/20 border border-red-500/30 rounded-lg p-3 text-sm text-red-400">
                            {error}
                        </div>
                    )}
                    <div>
                        <label className="block text-[10px] uppercase tracking-widest text-slate-500 font-bold mb-2">
                            Full Name
                        </label>
                        <input
                            value={form.full_name}
                            onChange={(e) => setForm({ ...form, full_name: e.target.value })}
                            required
                            className="w-full bg-slate-900 border border-slate-700 rounded-lg px-3 py-2 text-sm text-white focus:outline-none focus:border-amber-500"
                        />
                    </div>
                    <div>
                        <label className="block text-[10px] uppercase tracking-widest text-slate-500 font-bold mb-2">
                            Email / Username
                        </label>
                        <input
                            type="text"
                            value={form.email}
                            onChange={(e) => setForm({ ...form, email: e.target.value.toLowerCase().trim() })}
                            required
                            placeholder="username or email"
                            className="w-full bg-slate-900 border border-slate-700 rounded-lg px-3 py-2 text-sm text-white focus:outline-none focus:border-amber-500"
                        />
                    </div>
                    <div>
                        <label className="block text-[10px] uppercase tracking-widest text-slate-500 font-bold mb-2">
                            Phone (optional)
                        </label>
                        <input
                            value={form.phone}
                            onChange={(e) => setForm({ ...form, phone: e.target.value })}
                            className="w-full bg-slate-900 border border-slate-700 rounded-lg px-3 py-2 text-sm text-white focus:outline-none focus:border-amber-500"
                        />
                    </div>
                    <div className="flex gap-2 pt-4 border-t border-slate-800">
                        <button
                            type="button"
                            onClick={onClose}
                            className="flex-1 py-2 bg-slate-800 hover:bg-slate-700 rounded-lg text-sm text-slate-300"
                        >
                            Cancel
                        </button>
                        <button
                            type="submit"
                            disabled={submitting}
                            className="flex-1 py-2 bg-amber-500 hover:bg-amber-400 text-black rounded-lg text-sm font-bold disabled:opacity-50"
                        >
                            {submitting ? "Saving..." : "Save Changes"}
                        </button>
                    </div>
                </form>
            </div>
        </div>
    );
}