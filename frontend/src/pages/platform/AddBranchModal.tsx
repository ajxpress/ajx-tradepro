import { api } from "@/lib/api";
import { Loader2, X } from "lucide-react";
import { useState } from "react";

interface AddBranchModalProps {
    organizationId: string;
    organizationName: string;
    onClose: () => void;
    onSuccess: () => void;
}

export default function AddBranchModal({
    organizationId,
    organizationName,
    onClose,
    onSuccess,
}: AddBranchModalProps) {
    const [form, setForm] = useState({
        name: "",
        code: "",
        is_warehouse: false,
        address: "",
        phone: "",
    });
    const [submitting, setSubmitting] = useState(false);
    const [error, setError] = useState<string | null>(null);

    const submit = async (e: React.FormEvent) => {
        e.preventDefault();
        setError(null);
        setSubmitting(true);
        try {
            await api.post("/branches", {
                organization_id: organizationId,
                name: form.name.trim(),
                code: form.code.trim(),
                is_warehouse: form.is_warehouse,
                address: form.address || null,
                phone: form.phone || null,
            });
            onSuccess();
        } catch (err: any) {
            setError(err.response?.data?.detail || "Failed to create branch");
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
                            Add Branch
                        </p>
                        <h2 className="text-xl font-bold text-white">{organizationName}</h2>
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
                            Branch Name
                        </label>
                        <input
                            value={form.name}
                            onChange={(e) => setForm({ ...form, name: e.target.value })}
                            required
                            placeholder="e.g. Westlands Branch"
                            className="w-full bg-slate-900 border border-slate-700 rounded-lg px-3 py-2 text-sm text-white focus:outline-none focus:border-amber-500"
                            autoFocus
                        />
                    </div>

                    <div>
                        <label className="block text-[10px] uppercase tracking-widest text-slate-500 font-bold mb-2">
                            Code
                        </label>
                        <input
                            value={form.code}
                            onChange={(e) => setForm({ ...form, code: e.target.value.toUpperCase() })}
                            required
                            placeholder="e.g. WEST"
                            className="w-full bg-slate-900 border border-slate-700 rounded-lg px-3 py-2 text-sm text-white font-mono focus:outline-none focus:border-amber-500"
                        />
                    </div>

                    <div className="flex items-center gap-2">
                        <input
                            id="is_warehouse"
                            type="checkbox"
                            checked={form.is_warehouse}
                            onChange={(e) => setForm({ ...form, is_warehouse: e.target.checked })}
                            className="h-4 w-4 accent-amber-500"
                        />
                        <label htmlFor="is_warehouse" className="text-sm text-slate-300">
                            This is a warehouse
                        </label>
                    </div>

                    <div>
                        <label className="block text-[10px] uppercase tracking-widest text-slate-500 font-bold mb-2">
                            Address (optional)
                        </label>
                        <input
                            value={form.address}
                            onChange={(e) => setForm({ ...form, address: e.target.value })}
                            placeholder="Physical location"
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
                            placeholder="+254..."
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
                            className="flex-1 py-2 bg-amber-500 hover:bg-amber-400 text-black rounded-lg text-sm font-bold flex items-center justify-center gap-2 disabled:opacity-50"
                        >
                            {submitting && <Loader2 size={14} className="animate-spin" />}
                            {submitting ? "Creating..." : "Add Branch"}
                        </button>
                    </div>
                </form>
            </div>
        </div>
    );
}