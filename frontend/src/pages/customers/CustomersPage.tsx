import { api } from "@/lib/api";
import { Edit2, Phone, Plus, Search, Trash2, Users, Wallet } from "lucide-react";
import { useEffect, useState } from "react";
import CustomerFormModal from "./CustomerFormModal";
import CustomerPaymentModal from "./CustomerPaymentModal";

export type Customer = {
    id: string;
    name: string;
    phone: string | null;
    email: string | null;
    address: string | null;
    tax_pin: string | null;
    is_business: boolean;
    credit_limit: string;
    store_credit_balance: string;
    is_active: boolean;
};

export default function CustomersPage() {
    const [customers, setCustomers] = useState<Customer[]>([]);
    const [isLoading, setIsLoading] = useState(true);
    const [search, setSearch] = useState("");
    const [isModalOpen, setIsModalOpen] = useState(false);
    const [customerToEdit, setCustomerToEdit] = useState<Customer | null>(null);
    const [customerToPay, setCustomerToPay] = useState<Customer | null>(null);

    const fetchCustomers = async () => {
        try {
            setIsLoading(true);
            const res = await api.get("/customers");
            setCustomers(res.data);
        } catch (err) {
            console.error("Failed to fetch customers", err);
        } finally {
            setIsLoading(false);
        }
    };

    useEffect(() => {
        fetchCustomers();
    }, []);

    const handleDelete = async (customer: Customer) => {
        if (!confirm(`Deactivate ${customer.name}?`)) return;
        try {
            await api.delete(`/customers/${customer.id}`);
            fetchCustomers();
        } catch (err: any) {
            alert(err.response?.data?.detail || "Failed to deactivate");
        }
    };

    const filteredCustomers = customers.filter((c) => {
        const q = search.toLowerCase();
        return (
            c.name.toLowerCase().includes(q) ||
            (c.phone && c.phone.includes(q)) ||
            (c.email && c.email.toLowerCase().includes(q))
        );
    });

    const totalReceivables = customers.reduce(
        (s, c) => s + Number(c.store_credit_balance),
        0
    );

    return (
        <div className="space-y-6">
            <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
                <div>
                    <h1 className="text-2xl font-bold text-slate-900">Customers</h1>
                    <p className="text-sm text-slate-500">
                        Manage your customer list, credit limits, and outstanding balances.
                    </p>
                </div>
                <button
                    onClick={() => {
                        setCustomerToEdit(null);
                        setIsModalOpen(true);
                    }}
                    className="flex items-center justify-center px-4 py-2 bg-blue-600 text-white rounded-md text-sm font-medium hover:bg-blue-700"
                >
                    <Plus className="h-4 w-4 mr-2" />
                    Add Customer
                </button>
            </div>

            {totalReceivables > 0 && (
                <div className="bg-amber-50 border border-amber-200 rounded-lg p-4 flex justify-between items-center">
                    <span className="text-sm font-medium text-amber-900">
                        Total Outstanding Receivables
                    </span>
                    <span className="text-xl font-bold text-amber-900">
                        KES {totalReceivables.toLocaleString()}
                    </span>
                </div>
            )}

            <div className="relative">
                <Search className="absolute left-3 top-1/2 -translate-y-1/2 h-5 w-5 text-slate-400" />
                <input
                    type="text"
                    placeholder="Search by name, phone, or email..."
                    value={search}
                    onChange={(e) => setSearch(e.target.value)}
                    className="w-full pl-10 pr-4 py-2.5 rounded-lg border border-slate-200 focus:outline-none focus:ring-2 focus:ring-blue-500 focus:border-transparent"
                />
            </div>

            <div className="bg-white border border-slate-200 rounded-xl shadow-sm overflow-hidden">
                <table className="w-full text-sm text-left">
                    <thead className="bg-slate-50 text-slate-500 font-medium border-b border-slate-200">
                        <tr>
                            <th className="px-6 py-4">Name</th>
                            <th className="px-6 py-4">Contact</th>
                            <th className="px-6 py-4">Credit Limit</th>
                            <th className="px-6 py-4">Outstanding</th>
                            <th className="px-6 py-4">Available</th>
                            <th className="px-6 py-4 text-right">Actions</th>
                        </tr>
                    </thead>
                    <tbody className="divide-y divide-slate-100">
                        {isLoading ? (
                            <tr>
                                <td colSpan={6} className="px-6 py-12 text-center text-slate-500">
                                    Loading customers...
                                </td>
                            </tr>
                        ) : filteredCustomers.length === 0 ? (
                            <tr>
                                <td colSpan={6} className="px-6 py-12 text-center text-slate-500">
                                    <Users className="h-12 w-12 mx-auto text-slate-300 mb-3" />
                                    No customers yet. Add your first one!
                                </td>
                            </tr>
                        ) : (
                            filteredCustomers.map((c) => {
                                const limit = Number(c.credit_limit);
                                const balance = Number(c.store_credit_balance);
                                const available = limit - balance;
                                const pctUsed = limit > 0 ? (balance / limit) * 100 : 0;
                                const isOverLimit = balance > limit && limit > 0;

                                return (
                                    <tr key={c.id} className="hover:bg-slate-50">
                                        <td className="px-6 py-4">
                                            <div className="font-medium text-slate-900">{c.name}</div>
                                            {c.is_business && (
                                                <span className="inline-flex items-center px-2 py-0.5 rounded text-xs bg-slate-100 text-slate-600 mt-1">
                                                    Business
                                                </span>
                                            )}
                                        </td>
                                        <td className="px-6 py-4 text-slate-600">
                                            {c.phone && (
                                                <div className="flex items-center">
                                                    <Phone className="h-3 w-3 mr-1 text-slate-400" />
                                                    {c.phone}
                                                </div>
                                            )}
                                            {c.email && (
                                                <div className="text-xs text-slate-400">{c.email}</div>
                                            )}
                                        </td>
                                        <td className="px-6 py-4 text-slate-600">
                                            KES {limit.toLocaleString()}
                                        </td>
                                        <td className="px-6 py-4">
                                            <div className={`font-medium ${balance > 0 ? "text-red-600" : "text-slate-400"}`}>
                                                KES {balance.toLocaleString()}
                                            </div>
                                            {limit > 0 && (
                                                <div className="w-24 bg-slate-100 rounded h-1.5 mt-1">
                                                    <div
                                                        className={`h-1.5 rounded ${isOverLimit ? "bg-red-500" : pctUsed > 75 ? "bg-orange-500" : "bg-green-500"
                                                            }`}
                                                        style={{ width: `${Math.min(pctUsed, 100)}%` }}
                                                    />
                                                </div>
                                            )}
                                        </td>
                                        <td className="px-6 py-4">
                                            <span className={`font-medium ${available < 0 ? "text-red-600" : "text-green-600"}`}>
                                                KES {available.toLocaleString()}
                                            </span>
                                        </td>
                                        <td className="px-6 py-4 text-right">
                                            <div className="flex items-center justify-end space-x-2">
                                                {/* Only show Pay button if they owe money */}
                                                {Number(c.store_credit_balance) > 0 && (
                                                    <button
                                                        onClick={() => setCustomerToPay(c)}
                                                        className="p-1.5 text-green-600 hover:bg-green-50 rounded"
                                                        title="Receive Payment"
                                                    >
                                                        <Wallet className="h-4 w-4" />
                                                    </button>
                                                )}
                                                <button
                                                    onClick={() => {
                                                        setCustomerToEdit(c);
                                                        setIsModalOpen(true);
                                                    }}
                                                    className="p-1.5 text-blue-600 hover:bg-blue-50 rounded"
                                                >
                                                    <Edit2 className="h-4 w-4" />
                                                </button>
                                                <button
                                                    onClick={() => handleDelete(c)}
                                                    className="p-1.5 text-red-500 hover:bg-red-50 rounded"
                                                >
                                                    <Trash2 className="h-4 w-4" />
                                                </button>
                                            </div>
                                        </td>
                                    </tr>
                                );
                            })
                        )}
                    </tbody>
                </table>
            </div>

            <CustomerFormModal
                isOpen={isModalOpen}
                onClose={() => {
                    setIsModalOpen(false);
                    setCustomerToEdit(null);
                }}
                onSuccess={fetchCustomers}
                customerToEdit={customerToEdit}
            />

            <CustomerPaymentModal
                isOpen={!!customerToPay}
                onClose={() => setCustomerToPay(null)}
                onSuccess={fetchCustomers}
                customer={customerToPay}
            />
        </div>
    );
}