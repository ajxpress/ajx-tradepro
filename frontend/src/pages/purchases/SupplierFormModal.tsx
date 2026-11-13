import { api } from "@/lib/api";
import { Loader2, X } from "lucide-react";
import { useEffect, useState } from "react";

interface SupplierFormModalProps {
    isOpen: boolean;
    onClose: () => void;
    onSuccess: (newSupplier: any) => void;
    supplierToEdit?: any | null;
}

export default function SupplierFormModal({ isOpen, onClose, onSuccess, supplierToEdit }: SupplierFormModalProps) {
    const [isSubmitting, setIsSubmitting] = useState(false);
    const [error, setError] = useState<string | null>(null);

    const [name, setName] = useState("");
    const [contactPerson, setContactPerson] = useState("");
    const [phone, setPhone] = useState("");
    const [email, setEmail] = useState("");
    const [address, setAddress] = useState("");
    const [taxPin, setTaxPin] = useState("");
    const [notes, setNotes] = useState("");

    useEffect(() => {
        if (isOpen) {
            if (supplierToEdit) {
                setName(supplierToEdit.name || "");
                setContactPerson(supplierToEdit.contact_person || "");
                setPhone(supplierToEdit.phone || "");
                setEmail(supplierToEdit.email || "");
                setAddress(supplierToEdit.address || "");
                setTaxPin(supplierToEdit.tax_pin || "");
                setNotes(supplierToEdit.notes || "");
            } else {
                setName(""); setContactPerson(""); setPhone("");
                setEmail(""); setAddress(""); setTaxPin(""); setNotes("");
            }
        }
    }, [isOpen, supplierToEdit]);

    if (!isOpen) return null;

    const handleSubmit = async (e: React.FormEvent) => {
        e.preventDefault();
        setError(null);
        setIsSubmitting(true);

        try {
            const payload = {
                name,
                contact_person: contactPerson || null,
                phone: phone || null,
                email: email || null,
                address: address || null,
                tax_pin: taxPin || null,
                notes: notes || null,
            };

            let res;
            if (supplierToEdit) {
                res = await api.patch(`/suppliers/${supplierToEdit.id}`, payload);
            } else {
                res = await api.post("/suppliers", payload);
            }

            onSuccess(res.data);
            onClose();
        } catch (err: any) {
            setError(err.response?.data?.detail || "Failed to save supplier");
        } finally {
            setIsSubmitting(false);
        }
    };

    return (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/50 p-4">
            <div className="bg-white rounded-xl shadow-xl w-full max-w-lg max-h-[90vh] overflow-y-auto">
                <div className="sticky top-0 bg-white border-b border-slate-200 px-6 py-4 flex items-center justify-between">
                    <h2 className="text-lg font-bold text-slate-900">
                        {supplierToEdit ? "Edit Supplier" : "Add New Supplier"}
                    </h2>
                    <button onClick={onClose} className="p-2 hover:bg-slate-100 rounded">
                        <X className="h-5 w-5" />
                    </button>
                </div>

                <form onSubmit={handleSubmit} className="p-6 space-y-4">
                    {error && <div className="bg-red-50 text-red-600 p-3 rounded text-sm">{error}</div>}

                    <div>
                        <label className="block text-sm font-medium text-slate-700 mb-1">Supplier Name *</label>
                        <input required value={name} onChange={(e) => setName(e.target.value)} className="w-full rounded-md border border-slate-300 px-3 py-2 text-sm focus:outline-none" />
                    </div>

                    <div className="grid grid-cols-2 gap-3">
                        <div>
                            <label className="block text-sm font-medium text-slate-700 mb-1">Contact Person</label>
                            <input value={contactPerson} onChange={(e) => setContactPerson(e.target.value)} placeholder="e.g. John Kamau" className="w-full rounded-md border border-slate-300 px-3 py-2 text-sm focus:outline-none" />
                        </div>
                        <div>
                            <label className="block text-sm font-medium text-slate-700 mb-1">Phone Number</label>
                            <input value={phone} onChange={(e) => setPhone(e.target.value)} placeholder="+254..." className="w-full rounded-md border border-slate-300 px-3 py-2 text-sm focus:outline-none" />
                        </div>
                    </div>

                    <div>
                        <label className="block text-sm font-medium text-slate-700 mb-1">Email</label>
                        <input type="email" value={email} onChange={(e) => setEmail(e.target.value)} placeholder="(optional)" className="w-full rounded-md border border-slate-300 px-3 py-2 text-sm focus:outline-none" />
                    </div>

                    <div>
                        <label className="block text-sm font-medium text-slate-700 mb-1">Physical Address</label>
                        <input value={address} onChange={(e) => setAddress(e.target.value)} placeholder="e.g. Industrial Area, Nairobi" className="w-full rounded-md border border-slate-300 px-3 py-2 text-sm focus:outline-none" />
                    </div>

                    <div>
                        <label className="block text-sm font-medium text-slate-700 mb-1">Tax PIN</label>
                        <input value={taxPin} onChange={(e) => setTaxPin(e.target.value)} placeholder="(optional)" className="w-full rounded-md border border-slate-300 px-3 py-2 text-sm focus:outline-none" />
                    </div>

                    <div>
                        <label className="block text-sm font-medium text-slate-700 mb-1">Notes</label>
                        <textarea value={notes} onChange={(e) => setNotes(e.target.value)} rows={2} placeholder="Any special instructions or notes" className="w-full rounded-md border border-slate-300 px-3 py-2 text-sm focus:outline-none" />
                    </div>

                    <div className="flex justify-end space-x-3 pt-4 border-t border-slate-200">
                        <button type="button" onClick={onClose} className="px-4 py-2 text-sm text-slate-700 bg-white border border-slate-300 rounded-md hover:bg-slate-50">
                            Cancel
                        </button>
                        <button type="submit" disabled={isSubmitting} className="px-4 py-2 text-sm text-white bg-blue-600 rounded-md hover:bg-blue-700 disabled:opacity-50 flex items-center">
                            {isSubmitting && <Loader2 className="h-4 w-4 mr-2 animate-spin" />}
                            {supplierToEdit ? "Save Changes" : "Create Supplier"}
                        </button>
                    </div>
                </form>
            </div>
        </div>
    );
}