import { api } from "@/lib/api";
import { AlertCircle, Loader2, X } from "lucide-react";
import { useState } from "react";

// ===========================================================================
// Edit Organization Modal
// ===========================================================================
interface EditOrgModalProps {
    org: any;   // OrgDetail from OrganizationsPage
    onClose: () => void;
    onSuccess: () => void;
}

const BUSINESS_TYPES = [
    "GENERAL_RETAIL", "WHOLESALE_RETAIL", "ELECTRONICS",
    "HARDWARE", "AGROVET", "SUPERMARKET",
];

const ORG_STATUSES = ["ACTIVE", "TRIAL", "SUSPENDED", "CANCELLED"];

export function EditOrgModal({ org, onClose, onSuccess }: EditOrgModalProps) {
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
            await api.patch(`/platform/organizations/${org.id}`, {
                name: form.name.trim(),
                slug: form.slug.trim().toLowerCase(),
                business_type: form.business_type,
                status: form.status,
                phone: form.phone || null,
                email: form.email || null,
                tax_pin: form.tax_pin || null,
            });
            onSuccess();
        } catch (err: any) {
            setError(err.response?.data?.detail || "Failed to update organization");
        } finally {
            setSubmitting(false);
        }
    };

    return (
        <div className="fixed inset-0 z-[70] flex items-center justify-center bg-black/70 p-4">
            <div className="bg-[#0f131c] border border-slate-800 rounded-xl w-full max-w-md">
                <div className="p-6 border-b border-slate-800 flex justify-between items-center">
                    <div>
                        <p className="text-[10px] uppercase tracking-widest text-amber-500 font-bold mb-1">Edit Organization</p>
                        <h2 className="text-xl font-bold text-white">{org.name}</h2>
                    </div>
                    <button onClick={onClose} className="text-slate-500 hover:text-white">
                        <X size={20} />
                    </button>
                </div>

                <form onSubmit={submit} className="p-6 space-y-4">
                    {error && (
                        <div className="bg-red-500/20 border border-red-500/30 rounded-lg p-3 text-sm text-red-400 flex items-center gap-2">
                            <AlertCircle size={16} /> {error}
                        </div>
                    )}

                    <div>
                        <label className="block text-[10px] uppercase tracking-widest text-slate-500 font-bold mb-2">Name</label>
                        <input
                            value={form.name}
                            onChange={(e) => setForm({ ...form, name: e.target.value })}
                            required
                            className="w-full bg-slate-900 border border-slate-700 rounded-lg px-3 py-2 text-sm text-white focus:outline-none focus:border-amber-500"
                        />
                    </div>

                    <div>
                        <label className="block text-[10px] uppercase tracking-widest text-slate-500 font-bold mb-2">Slug (URL identifier)</label>
                        <input
                            value={form.slug}
                            onChange={(e) => setForm({ ...form, slug: e.target.value.toLowerCase() })}
                            required
                            className="w-full bg-slate-900 border border-slate-700 rounded-lg px-3 py-2 text-sm text-white font-mono focus:outline-none focus:border-amber-500"
                        />
                        <p className="text-[10px] text-slate-500 mt-1">Lowercase, no spaces. Must be unique across the platform.</p>
                    </div>

                    <div className="grid grid-cols-2 gap-3">
                        <div>
                            <label className="block text-[10px] uppercase tracking-widest text-slate-500 font-bold mb-2">Business Type</label>
                            <select
                                value={form.business_type}
                                onChange={(e) => setForm({ ...form, business_type: e.target.value })}
                                className="w-full bg-slate-900 border border-slate-700 rounded-lg px-3 py-2 text-sm text-white focus:outline-none focus:border-amber-500"
                            >
                                {BUSINESS_TYPES.map((t) => <option key={t} value={t}>{t}</option>)}
                            </select>
                        </div>
                        <div>
                            <label className="block text-[10px] uppercase tracking-widest text-slate-500 font-bold mb-2">Status</label>
                            <select
                                value={form.status}
                                onChange={(e) => setForm({ ...form, status: e.target.value })}
                                className="w-full bg-slate-900 border border-slate-700 rounded-lg px-3 py-2 text-sm text-white focus:outline-none focus:border-amber-500"
                            >
                                {ORG_STATUSES.map((s) => <option key={s} value={s}>{s}</option>)}
                            </select>
                        </div>
                    </div>

                    <div className="grid grid-cols-2 gap-3">
                        <div>
                            <label className="block text-[10px] uppercase tracking-widest text-slate-500 font-bold mb-2">Phone</label>
                            <input
                                value={form.phone}
                                onChange={(e) => setForm({ ...form, phone: e.target.value })}
                                placeholder="+254..."
                                className="w-full bg-slate-900 border border-slate-700 rounded-lg px-3 py-2 text-sm text-white focus:outline-none focus:border-amber-500"
                            />
                        </div>
                        <div>
                            <label className="block text-[10px] uppercase tracking-widest text-slate-500 font-bold mb-2">Email</label>
                            <input
                                type="email"
                                value={form.email}
                                onChange={(e) => setForm({ ...form, email: e.target.value })}
                                placeholder="owner@shop.com"
                                className="w-full bg-slate-900 border border-slate-700 rounded-lg px-3 py-2 text-sm text-white focus:outline-none focus:border-amber-500"
                            />
                        </div>
                    </div>

                    <div>
                        <label className="block text-[10px] uppercase tracking-widest text-slate-500 font-bold mb-2">Tax PIN</label>
                        <input
                            value={form.tax_pin}
                            onChange={(e) => setForm({ ...form, tax_pin: e.target.value })}
                            placeholder="e.g. P051234567X"
                            className="w-full bg-slate-900 border border-slate-700 rounded-lg px-3 py-2 text-sm text-white focus:outline-none focus:border-amber-500"
                        />
                    </div>

                    <div className="flex gap-2 pt-4 border-t border-slate-800">
                        <button type="button" onClick={onClose} className="flex-1 py-2 bg-slate-800 hover:bg-slate-700 rounded-lg text-sm text-slate-300">
                            Cancel
                        </button>
                        <button
                            type="submit"
                            disabled={submitting}
                            className="flex-1 py-2 bg-amber-500 hover:bg-amber-400 text-black rounded-lg text-sm font-bold flex items-center justify-center gap-2 disabled:opacity-50"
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

// ===========================================================================
// Edit Owner Modal
// ===========================================================================
interface EditOwnerModalProps {
    org: any;
    ownerName: string;
    ownerEmail: string;
    onClose: () => void;
    onSuccess: () => void;
}

export function EditOwnerModal({ org, ownerName, ownerEmail, onClose, onSuccess }: EditOwnerModalProps) {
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
            await api.patch(`/platform/organizations/${org.id}/owner`, {
                full_name: form.full_name.trim(),
                email: form.email.trim().toLowerCase(),
                phone: form.phone || null,
            });
            onSuccess();
        } catch (err: any) {
            setError(err.response?.data?.detail || "Failed to update owner");
        } finally {
            setSubmitting(false);
        }
    };

    return (
        <div className="fixed inset-0 z-[70] flex items-center justify-center bg-black/70 p-4">
            <div className="bg-[#0f131c] border border-slate-800 rounded-xl w-full max-w-md">
                <div className="p-6 border-b border-slate-800 flex justify-between items-center">
                    <div>
                        <p className="text-[10px] uppercase tracking-widest text-amber-500 font-bold mb-1">Edit Owner</p>
                        <h2 className="text-xl font-bold text-white">{org.name}</h2>
                    </div>
                    <button onClick={onClose} className="text-slate-500 hover:text-white">
                        <X size={20} />
                    </button>
                </div>

                <form onSubmit={submit} className="p-6 space-y-4">
                    {error && (
                        <div className="bg-red-500/20 border border-red-500/30 rounded-lg p-3 text-sm text-red-400 flex items-center gap-2">
                            <AlertCircle size={16} /> {error}
                        </div>
                    )}

                    <div>
                        <label className="block text-[10px] uppercase tracking-widest text-slate-500 font-bold mb-2">Full Name</label>
                        <input
                            value={form.full_name}
                            onChange={(e) => setForm({ ...form, full_name: e.target.value })}
                            required
                            className="w-full bg-slate-900 border border-slate-700 rounded-lg px-3 py-2 text-sm text-white focus:outline-none focus:border-amber-500"
                        />
                    </div>

                    <div>
                        <label className="block text-[10px] uppercase tracking-widest text-slate-500 font-bold mb-2">Email / Username</label>
                        <input
                            type="email"
                            value={form.email}
                            onChange={(e) => setForm({ ...form, email: e.target.value.toLowerCase() })}
                            required
                            className="w-full bg-slate-900 border border-slate-700 rounded-lg px-3 py-2 text-sm text-white focus:outline-none focus:border-amber-500"
                        />
                        <p className="text-[10px] text-slate-500 mt-1">Used for login. Must be unique across the platform.</p>
                    </div>

                    <div>
                        <label className="block text-[10px] uppercase tracking-widest text-slate-500 font-bold mb-2">Phone (optional)</label>
                        <input
                            value={form.phone}
                            onChange={(e) => setForm({ ...form, phone: e.target.value })}
                            placeholder="+254..."
                            className="w-full bg-slate-900 border border-slate-700 rounded-lg px-3 py-2 text-sm text-white focus:outline-none focus:border-amber-500"
                        />
                    </div>

                    <div className="flex gap-2 pt-4 border-t border-slate-800">
                        <button type="button" onClick={onClose} className="flex-1 py-2 bg-slate-800 hover:bg-slate-700 rounded-lg text-sm text-slate-300">
                            Cancel
                        </button>
                        <button
                            type="submit"
                            disabled={submitting}
                            className="flex-1 py-2 bg-amber-500 hover:bg-amber-400 text-black rounded-lg text-sm font-bold flex items-center justify-center gap-2 disabled:opacity-50"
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