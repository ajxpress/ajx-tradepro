import { api } from "@/lib/api";
import { Loader2, X } from "lucide-react";
import { useEffect, useState } from "react";

interface StaffFormModalProps {
    isOpen: boolean;
    onClose: () => void;
    onSuccess: () => void;
}

const ROLES = [
    { value: "MANAGER", label: "Manager — full access except subscription" },
    { value: "CASHIER", label: "Cashier — POS only" },
    { value: "SALES_REP", label: "Sales Rep — POS + own reports" },
    { value: "WAREHOUSE", label: "Warehouse — stock receiving, repairs" },
    { value: "ACCOUNTANT", label: "Accountant — read-only financials" },
];

export default function StaffFormModal({ isOpen, onClose, onSuccess }: StaffFormModalProps) {
    const [isSubmitting, setIsSubmitting] = useState(false);
    const [error, setError] = useState<string | null>(null);
    const [branches, setBranches] = useState<any[]>([]);

    const [username, setUsername] = useState("");
    const [fullName, setFullName] = useState("");
    const [password, setPassword] = useState("");
    const [role, setRole] = useState("CASHIER");
    const [branchId, setBranchId] = useState("");

    useEffect(() => {
        if (isOpen) {
            api.get("/branches").then((res) => {
                setBranches(res.data);
                if (res.data.length > 0) setBranchId(res.data[0].id);
            });
        }
    }, [isOpen]);

    if (!isOpen) return null;

    const handleSubmit = async (e: React.FormEvent) => {
        e.preventDefault();
        if (password.length < 8) {
            setError("Password must be at least 8 characters.");
            return;
        }

        setError(null);
        setIsSubmitting(true);
        try {
            await api.post("/users", {
                username: username, // <-- Sends username to backend
                full_name: fullName,
                password,
                role,
                phone: null,
                branch_id: branchId || null,
            });
            onSuccess();
            onClose();
            // Reset
            setUsername(""); setFullName(""); setPassword("");
        } catch (err: any) {
            const detail = err.response?.data?.detail;
            if (Array.isArray(detail)) {
                setError(detail.map((d: any) => `${d.loc?.join(".") || ""}: ${d.msg}`).join(" • "));
            } else {
                setError(detail || "Failed to create staff member");
            }
        } finally {
            setIsSubmitting(false);
        }
    };

    return (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/50 p-4">
            <div className="bg-white rounded-xl shadow-xl w-full max-w-md">
                <div className="px-6 py-4 border-b border-slate-200 flex items-center justify-between">
                    <h2 className="text-lg font-bold text-slate-900">Add Staff Member</h2>
                    <button onClick={onClose} className="p-2 hover:bg-slate-100 rounded">
                        <X className="h-5 w-5" />
                    </button>
                </div>

                <form onSubmit={handleSubmit} className="p-6 space-y-4">
                    {error && (
                        <div className="bg-red-50 text-red-600 p-3 rounded text-sm">{error}</div>
                    )}

                    <div>
                        <label className="block text-sm font-medium text-slate-700 mb-1">Full Name</label>
                        <input required value={fullName} onChange={(e) => setFullName(e.target.value)} className="w-full rounded-md border border-slate-300 px-3 py-2 text-sm focus:outline-none" />
                    </div>

                    <div>
                        <label className="block text-sm font-medium text-slate-700 mb-1">Username</label>
                        <input required type="text" value={username} onChange={(e) => setUsername(e.target.value)} placeholder="e.g. efsie" className="w-full rounded-md border border-slate-300 px-3 py-2 text-sm focus:outline-none" />
                    </div>

                    <div>
                        <label className="block text-sm font-medium text-slate-700 mb-1">Initial Password</label>
                        <input required type="text" minLength={8} value={password} onChange={(e) => setPassword(e.target.value)} placeholder="Must be at least 8 characters" className="w-full rounded-md border border-slate-300 px-3 py-2 text-sm focus:outline-none" />
                    </div>

                    <div>
                        <label className="block text-sm font-medium text-slate-700 mb-1">Role</label>
                        <select value={role} onChange={(e) => setRole(e.target.value)} className="w-full rounded-md border border-slate-300 px-3 py-2 text-sm focus:outline-none">
                            {ROLES.map((r) => <option key={r.value} value={r.value}>{r.label}</option>)}
                        </select>
                    </div>

                    <div>
                        <label className="block text-sm font-medium text-slate-700 mb-1">Assigned Branch</label>
                        <select value={branchId} onChange={(e) => setBranchId(e.target.value)} className="w-full rounded-md border border-slate-300 px-3 py-2 text-sm focus:outline-none">
                            <option value="">No branch (org-wide access)</option>
                            {branches.map((b) => <option key={b.id} value={b.id}>{b.name}</option>)}
                        </select>
                    </div>

                    <div className="flex justify-end space-x-3 pt-4 border-t border-slate-200">
                        <button type="button" onClick={onClose} className="px-4 py-2 text-sm text-slate-700 bg-white border border-slate-300 rounded-md hover:bg-slate-50">
                            Cancel
                        </button>
                        <button type="submit" disabled={isSubmitting} className="px-4 py-2 text-sm text-white bg-blue-600 rounded-md hover:bg-blue-700 disabled:opacity-50 flex items-center">
                            {isSubmitting && <Loader2 className="h-4 w-4 mr-2 animate-spin" />}
                            Create Staff
                        </button>
                    </div>
                </form>
            </div>
        </div>
    );
}