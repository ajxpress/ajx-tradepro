import { api } from "@/lib/api";
import { Loader2, X } from "lucide-react";
import { useEffect, useState } from "react";
import type { Customer } from "./CustomersPage";

interface CustomerFormModalProps {
    isOpen: boolean;
    onClose: () => void;
    onSuccess: () => void;
    customerToEdit: Customer | null;
}

export default function CustomerFormModal({
    isOpen,
    onClose,
    onSuccess,
    customerToEdit,
}: CustomerFormModalProps) {
    const [isSubmitting, setIsSubmitting] = useState(false);
    const [error, setError] = useState<string | null>(null);

    const [name, setName] = useState("");
    const [phone, setPhone] = useState("");
    const [email, setEmail] = useState("");
    const [address, setAddress] = useState("");
    const [taxPin, setTaxPin] = useState("");
    const [isBusiness, setIsBusiness] = useState(false);
    const [creditLimit, setCreditLimit] = useState("0");

    useEffect(() => {
        if (customerToEdit) {
            setName(customerToEdit.name);
            setPhone(customerToEdit.phone || "");
            setEmail(customerToEdit.email || "");
            setAddress(customerToEdit.address || "");
            setTaxPin(customerToEdit.tax_pin || "");
            setIsBusiness(customerToEdit.is_business);
            setCreditLimit(customerToEdit.credit_limit);
        } else {
            setName("");
            setPhone("");
            setEmail("");
            setAddress("");
            setTaxPin("");
            setIsBusiness(false);
            setCreditLimit("0");
        }
    }, [customerToEdit, isOpen]);

    if (!isOpen) return null;

    const handleSubmit = async (e: React.FormEvent) => {
        e.preventDefault();
        setError(null);
        setIsSubmitting(true);

        try {
            const payload = {
                name: name.trim(),
                phone: phone || null,
                email: email || null,
                address: address || null,
                tax_pin: taxPin || null,
                is_business: isBusiness,
                credit_limit: creditLimit,
                is_active: true,
            };

            if (customerToEdit) {
                await api.patch(`/customers/${customerToEdit.id}`, payload);
            } else {
                await api.post("/customers", payload);
            }
            onSuccess();
            onClose();
        } catch (err: any) {
            setError(err.response?.data?.detail || "Failed to save customer");
        } finally {
            setIsSubmitting(false);
        }
    };

    return (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/50 p-4">
            <div className="bg-white rounded-xl shadow-xl w-full max-w-lg max-h-[90vh] overflow-y-auto">
                <div className="px-6 py-4 border-b border-slate-200 flex items-center justify-between sticky top-0 bg-white">
                    <h2 className="text-lg font-bold text-slate-900">
                        {customerToEdit ? "Edit Customer" : "Add Customer"}
                    </h2>
                    <button onClick={onClose} className="p-2 hover:bg-slate-100 rounded">
                        <X className="h-5 w-5" />
                    </button>
                </div>

                <form onSubmit={handleSubmit} className="p-6 space-y-4">
                    {error && (
                        <div className="bg-red-50 text-red-600 p-3 rounded text-sm">{error}</div>
                    )}

                    <div>
                        <label className="block text-sm font-medium text-slate-700 mb-1">
                            Customer Name *
                        </label>
                        <input
                            required
                            value={name}
                            onChange={(e) => setName(e.target.value)}
                            placeholder="e.g. Kamau Mwangi"
                            className="w-full rounded-md border border-slate-300 px-3 py-2 text-sm focus:outline-none"
                        />
                    </div>

                    <div className="grid grid-cols-2 gap-3">
                        <div>
                            <label className="block text-sm font-medium text-slate-700 mb-1">
                                Phone
                            </label>
                            <input
                                value={phone}
                                onChange={(e) => setPhone(e.target.value)}
                                placeholder="+254 700 000 000"
                                className="w-full rounded-md border border-slate-300 px-3 py-2 text-sm focus:outline-none"
                            />
                        </div>
                        <div>
                            <label className="block text-sm font-medium text-slate-700 mb-1">
                                Email
                            </label>
                            <input
                                type="email"
                                value={email}
                                onChange={(e) => setEmail(e.target.value)}
                                placeholder="(optional)"
                                className="w-full rounded-md border border-slate-300 px-3 py-2 text-sm focus:outline-none"
                            />
                        </div>
                    </div>

                    <div>
                        <label className="block text-sm font-medium text-slate-700 mb-1">
                            Address
                        </label>
                        <input
                            value={address}
                            onChange={(e) => setAddress(e.target.value)}
                            placeholder="(optional)"
                            className="w-full rounded-md border border-slate-300 px-3 py-2 text-sm focus:outline-none"
                        />
                    </div>

                    <div>
                        <label className="block text-sm font-medium text-slate-700 mb-1">
                            Tax PIN (KRA)
                        </label>
                        <input
                            value={taxPin}
                            onChange={(e) => setTaxPin(e.target.value)}
                            placeholder="(optional)"
                            className="w-full rounded-md border border-slate-300 px-3 py-2 text-sm focus:outline-none"
                        />
                    </div>

                    <div>
                        <label className="block text-sm font-medium text-slate-700 mb-1">
                            Credit Limit (KES)
                        </label>
                        <input
                            type="number"
                            step="0.01"
                            min="0"
                            value={creditLimit}
                            onChange={(e) => setCreditLimit(e.target.value)}
                            className="w-full rounded-md border border-slate-300 px-3 py-2 text-sm focus:outline-none"
                        />
                        <p className="text-xs text-slate-500 mt-1">
                            Set to 0 for cash-only customers. Any amount above 0 enables credit sales.
                        </p>
                    </div>

                    <div className="flex items-center space-x-2">
                        <input
                            id="isBusiness"
                            type="checkbox"
                            checked={isBusiness}
                            onChange={(e) => setIsBusiness(e.target.checked)}
                            className="h-4 w-4 rounded border-slate-300 text-blue-600"
                        />
                        <label htmlFor="isBusiness" className="text-sm text-slate-700">
                            This is a business (needs invoice with tax)
                        </label>
                    </div>

                    <div className="flex justify-end space-x-3 pt-4 border-t border-slate-200">
                        <button
                            type="button"
                            onClick={onClose}
                            className="px-4 py-2 text-sm text-slate-700 bg-white border border-slate-300 rounded-md hover:bg-slate-50"
                        >
                            Cancel
                        </button>
                        <button
                            type="submit"
                            disabled={isSubmitting}
                            className="px-4 py-2 text-sm text-white bg-blue-600 rounded-md hover:bg-blue-700 disabled:opacity-50 flex items-center"
                        >
                            {isSubmitting && <Loader2 className="h-4 w-4 mr-2 animate-spin" />}
                            {customerToEdit ? "Save Changes" : "Create Customer"}
                        </button>
                    </div>
                </form>
            </div>
        </div>
    );
}