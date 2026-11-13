import { api } from "@/lib/api";
import { Edit2, Mail, Phone, Plus, Search, Trash2, Truck } from "lucide-react";
import { useEffect, useState } from "react";
import SupplierFormModal from "../purchases/SupplierFormModal"; // Reuse existing modal

type Supplier = {
    id: string;
    name: string;
    contact_person: string | null;
    phone: string | null;
    email: string | null;
    address: string | null;
    tax_pin: string | null;
    is_active: boolean;
};

export default function SuppliersPage() {
    const [suppliers, setSuppliers] = useState<Supplier[]>([]);
    const [isLoading, setIsLoading] = useState(true);
    const [search, setSearch] = useState("");
    const [isModalOpen, setIsModalOpen] = useState(false);
    const [supplierToEdit, setSupplierToEdit] = useState<Supplier | null>(null);

    const fetchSuppliers = async () => {
        try {
            setIsLoading(true);
            const res = await api.get("/suppliers");
            setSuppliers(res.data);
        } catch (err) {
            console.error("Failed to fetch suppliers", err);
        } finally {
            setIsLoading(false);
        }
    };

    useEffect(() => {
        fetchSuppliers();
    }, []);

    const handleDelete = async (supplier: Supplier) => {
        if (!confirm(`Deactivate ${supplier.name}? They will no longer appear in purchase forms.`)) return;
        try {
            await api.delete(`/suppliers/${supplier.id}`);
            fetchSuppliers();
        } catch (err: any) {
            alert(err.response?.data?.detail || "Failed to deactivate");
        }
    };

    const filteredSuppliers = suppliers.filter((s) => {
        const q = search.toLowerCase();
        return (
            s.name.toLowerCase().includes(q) ||
            (s.contact_person && s.contact_person.toLowerCase().includes(q)) ||
            (s.phone && s.phone.includes(q))
        );
    });

    return (
        <div className="space-y-6">
            <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
                <div>
                    <h1 className="text-2xl font-bold text-slate-900">Suppliers</h1>
                    <p className="text-sm text-slate-500">Manage your supplier directory.</p>
                </div>
                <button
                    onClick={() => {
                        setSupplierToEdit(null);
                        setIsModalOpen(true);
                    }}
                    className="flex items-center justify-center px-4 py-2 bg-blue-600 text-white rounded-md text-sm font-medium hover:bg-blue-700"
                >
                    <Plus className="h-4 w-4 mr-2" />
                    Add Supplier
                </button>
            </div>

            <div className="relative">
                <Search className="absolute left-3 top-1/2 -translate-y-1/2 h-5 w-5 text-slate-400" />
                <input
                    type="text"
                    placeholder="Search by name, contact, or phone..."
                    value={search}
                    onChange={(e) => setSearch(e.target.value)}
                    className="w-full pl-10 pr-4 py-2.5 rounded-lg border border-slate-200 focus:outline-none focus:ring-2 focus:ring-blue-500 focus:border-transparent"
                />
            </div>

            <div className="bg-white border border-slate-200 rounded-xl shadow-sm overflow-hidden">
                <table className="w-full text-sm text-left">
                    <thead className="bg-slate-50 text-slate-500 font-medium border-b border-slate-200">
                        <tr>
                            <th className="px-6 py-4">Supplier</th>
                            <th className="px-6 py-4">Contact Person</th>
                            <th className="px-6 py-4">Contact Info</th>
                            <th className="px-6 py-4">Status</th>
                            <th className="px-6 py-4 text-right">Actions</th>
                        </tr>
                    </thead>
                    <tbody className="divide-y divide-slate-100">
                        {isLoading ? (
                            <tr>
                                <td colSpan={5} className="px-6 py-12 text-center text-slate-500">
                                    Loading suppliers...
                                </td>
                            </tr>
                        ) : filteredSuppliers.length === 0 ? (
                            <tr>
                                <td colSpan={5} className="px-6 py-12 text-center text-slate-500">
                                    <Truck className="h-12 w-12 mx-auto text-slate-300 mb-3" />
                                    No suppliers yet. Add your first one!
                                </td>
                            </tr>
                        ) : (
                            filteredSuppliers.map((s) => (
                                <tr key={s.id} className="hover:bg-slate-50">
                                    <td className="px-6 py-4">
                                        <div className="font-medium text-slate-900">{s.name}</div>
                                        {s.tax_pin && (
                                            <div className="text-xs text-slate-500">PIN: {s.tax_pin}</div>
                                        )}
                                    </td>
                                    <td className="px-6 py-4 text-slate-600">
                                        {s.contact_person || <span className="text-slate-400">—</span>}
                                    </td>
                                    <td className="px-6 py-4 text-slate-600">
                                        {s.phone && (
                                            <div className="flex items-center text-xs">
                                                <Phone className="h-3 w-3 mr-1 text-slate-400" />
                                                {s.phone}
                                            </div>
                                        )}
                                        {s.email && (
                                            <div className="flex items-center text-xs mt-0.5">
                                                <Mail className="h-3 w-3 mr-1 text-slate-400" />
                                                {s.email}
                                            </div>
                                        )}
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
                                        <div className="flex items-center justify-end space-x-2">
                                            <button
                                                onClick={() => {
                                                    setSupplierToEdit(s);
                                                    setIsModalOpen(true);
                                                }}
                                                className="p-1.5 text-blue-600 hover:bg-blue-50 rounded"
                                            >
                                                <Edit2 className="h-4 w-4" />
                                            </button>
                                            <button
                                                onClick={() => handleDelete(s)}
                                                className="p-1.5 text-red-500 hover:bg-red-50 rounded"
                                            >
                                                <Trash2 className="h-4 w-4" />
                                            </button>
                                        </div>
                                    </td>
                                </tr>
                            ))
                        )}
                    </tbody>
                </table>
            </div>

            <SupplierFormModal
                isOpen={isModalOpen}
                onClose={() => {
                    setIsModalOpen(false);
                    setSupplierToEdit(null);
                }}
                onSuccess={() => {
                    fetchSuppliers();
                }}
                supplierToEdit={supplierToEdit}
            />
        </div>
    );
}