import { api } from "@/lib/api";
import { Plus, ShieldAlert, User as UserIcon, Users } from "lucide-react";
import { useEffect, useState } from "react";
import StaffFormModal from "./StaffFormModal";

type Staff = {
    id: string;
    email: string;
    full_name: string;
    role: string;
    branch_id: string | null;
    is_active: boolean;
};

const ROLE_LABELS: Record<string, string> = {
    OWNER: "Owner",
    MANAGER: "Manager",
    CASHIER: "Cashier",
    SALES_REP: "Sales Rep",
    WAREHOUSE: "Warehouse",
    ACCOUNTANT: "Accountant",
};

const ROLE_COLORS: Record<string, string> = {
    OWNER: "bg-purple-100 text-purple-700",
    MANAGER: "bg-blue-100 text-blue-700",
    CASHIER: "bg-green-100 text-green-700",
    SALES_REP: "bg-orange-100 text-orange-700",
    WAREHOUSE: "bg-yellow-100 text-yellow-700",
    ACCOUNTANT: "bg-slate-100 text-slate-700",
};

export default function StaffPage() {
    const [staff, setStaff] = useState<Staff[]>([]);
    const [isLoading, setIsLoading] = useState(true);
    const [isModalOpen, setIsModalOpen] = useState(false);

    const fetchStaff = async () => {
        try {
            setIsLoading(true);
            const res = await api.get("/users");
            setStaff(res.data);
        } catch (err) {
            console.error("Failed to fetch staff", err);
        } finally {
            setIsLoading(false);
        }
    };

    useEffect(() => {
        fetchStaff();
    }, []);

    const handleDeactivate = async (user: Staff) => {
        if (!confirm(`Deactivate ${user.full_name}? They will not be able to log in.`)) return;
        try {
            await api.delete(`/users/${user.id}`);
            await fetchStaff();
        } catch (err: any) {
            alert(err.response?.data?.detail || "Failed to deactivate");
        }
    };

    return (
        <div className="space-y-6">
            <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
                <div>
                    <h1 className="text-2xl font-bold text-slate-900">Staff</h1>
                    <p className="text-sm text-slate-500">Manage your team — cashiers, managers, warehouse.</p>
                </div>
                <button
                    onClick={() => setIsModalOpen(true)}
                    className="flex items-center justify-center px-4 py-2 bg-blue-600 text-white rounded-md text-sm font-medium hover:bg-blue-700"
                >
                    <Plus className="h-4 w-4 mr-2" />
                    Add Staff
                </button>
            </div>

            <div className="bg-white border border-slate-200 rounded-xl shadow-sm overflow-hidden">
                <table className="w-full text-sm text-left">
                    <thead className="bg-slate-50 text-slate-500 font-medium border-b border-slate-200">
                        <tr>
                            <th className="px-6 py-4">Name</th>
                            <th className="px-6 py-4">Email</th>
                            <th className="px-6 py-4">Role</th>
                            <th className="px-6 py-4">Status</th>
                            <th className="px-6 py-4 text-right">Actions</th>
                        </tr>
                    </thead>
                    <tbody className="divide-y divide-slate-100">
                        {isLoading ? (
                            <tr><td colSpan={5} className="px-6 py-12 text-center text-slate-500">Loading...</td></tr>
                        ) : staff.length === 0 ? (
                            <tr>
                                <td colSpan={5} className="px-6 py-12 text-center text-slate-500">
                                    <Users className="h-12 w-12 mx-auto text-slate-300 mb-3" />
                                    No staff yet. Add your first team member!
                                </td>
                            </tr>
                        ) : (
                            staff.map((s) => (
                                <tr key={s.id} className="hover:bg-slate-50">
                                    <td className="px-6 py-4">
                                        <div className="flex items-center">
                                            <div className="h-8 w-8 rounded-full bg-slate-100 flex items-center justify-center mr-3">
                                                <UserIcon className="h-4 w-4 text-slate-500" />
                                            </div>
                                            <span className="font-medium text-slate-900">{s.full_name}</span>
                                        </div>
                                    </td>
                                    <td className="px-6 py-4 text-slate-600">{s.email}</td>
                                    <td className="px-6 py-4">
                                        <span className={`inline-flex items-center px-2.5 py-1 rounded-full text-xs font-medium ${ROLE_COLORS[s.role] || "bg-slate-100 text-slate-700"}`}>
                                            {ROLE_LABELS[s.role] || s.role}
                                        </span>
                                    </td>
                                    <td className="px-6 py-4">
                                        {s.is_active ? (
                                            <span className="inline-flex items-center px-2 py-1 rounded bg-green-100 text-green-700 text-xs font-medium">
                                                Active
                                            </span>
                                        ) : (
                                            <span className="inline-flex items-center px-2 py-1 rounded bg-red-100 text-red-700 text-xs font-medium">
                                                Inactive
                                            </span>
                                        )}
                                    </td>
                                    <td className="px-6 py-4 text-right">
                                        {s.is_active && s.role !== "OWNER" ? (
                                            <button
                                                onClick={() => handleDeactivate(s)}
                                                className="text-red-600 hover:text-red-800 text-sm font-medium"
                                            >
                                                Deactivate
                                            </button>
                                        ) : s.role === "OWNER" ? (
                                            <span className="text-xs text-slate-400 flex items-center justify-end">
                                                <ShieldAlert className="h-3 w-3 mr-1" />
                                                Protected
                                            </span>
                                        ) : (
                                            <span className="text-xs text-slate-400">Inactive</span>
                                        )}
                                    </td>
                                </tr>
                            ))
                        )}
                    </tbody>
                </table>
            </div>

            <StaffFormModal
                isOpen={isModalOpen}
                onClose={() => setIsModalOpen(false)}
                onSuccess={fetchStaff}
            />
        </div>
    );
}