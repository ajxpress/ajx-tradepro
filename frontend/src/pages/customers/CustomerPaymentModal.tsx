import { api } from "@/lib/api";
import { Loader2, X } from "lucide-react";
import { useState } from "react";
import type { Customer } from "./CustomersPage";

interface CustomerPaymentModalProps {
    isOpen: boolean;
    onClose: () => void;
    onSuccess: () => void;
    customer: Customer | null;
}

export default function CustomerPaymentModal({
    isOpen,
    onClose,
    onSuccess,
    customer,
}: CustomerPaymentModalProps) {
    const [isSubmitting, setIsSubmitting] = useState(false);
    const [error, setError] = useState<string | null>(null);
    const [amount, setAmount] = useState("");

    if (!isOpen || !customer) return null;

    const balance = Number(customer.store_credit_balance);
    const payment = Number(amount) || 0;
    const remaining = Math.max(0, balance - payment);

    const handleSubmit = async (e: React.FormEvent) => {
        e.preventDefault();
        if (payment <= 0) {
            setError("Enter a positive amount.");
            return;
        }
        if (payment > balance) {
            setError(`Amount exceeds outstanding balance (KES ${balance.toLocaleString()})`);
            return;
        }

        setError(null);
        setIsSubmitting(true);
        try {
            await api.post(`/customers/${customer.id}/payments`, {
                amount: payment.toString(),
                notes: "Payment received",
            });
            setAmount("");
            onSuccess();
            onClose();
        } catch (err: any) {
            setError(err.response?.data?.detail || "Failed to record payment");
        } finally {
            setIsSubmitting(false);
        }
    };

    return (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/50 p-4">
            <div className="bg-white rounded-xl shadow-xl w-full max-w-md">
                <div className="px-6 py-4 border-b border-slate-200 flex items-center justify-between">
                    <h2 className="text-lg font-bold text-slate-900">Receive Payment</h2>
                    <button onClick={onClose} className="p-2 hover:bg-slate-100 rounded">
                        <X className="h-5 w-5" />
                    </button>
                </div>

                <form onSubmit={handleSubmit} className="p-6 space-y-4">
                    {error && (
                        <div className="bg-red-50 text-red-600 p-3 rounded text-sm">{error}</div>
                    )}

                    <div className="bg-slate-50 p-4 rounded-lg">
                        <p className="text-sm text-slate-500">Customer</p>
                        <p className="font-semibold text-slate-900 text-lg">{customer.name}</p>
                        <p className="text-sm text-slate-600 mt-2">
                            Outstanding: <span className="font-bold text-red-600">KES {balance.toLocaleString()}</span>
                        </p>
                    </div>

                    <div>
                        <label className="block text-sm font-medium text-slate-700 mb-1">
                            Amount Received (KES)
                        </label>
                        <input
                            required
                            type="number"
                            step="0.01"
                            min="0.01"
                            max={balance}
                            autoFocus
                            value={amount}
                            onChange={(e) => setAmount(e.target.value)}
                            placeholder="0.00"
                            className="w-full text-2xl rounded-md border border-slate-300 px-4 py-3 focus:ring-2 focus:ring-blue-500 focus:outline-none"
                        />
                        <button
                            type="button"
                            onClick={() => setAmount(balance.toString())}
                            className="text-xs text-blue-600 hover:underline mt-1"
                        >
                            Pay full balance (KES {balance.toLocaleString()})
                        </button>
                    </div>

                    <div className="bg-blue-50 p-4 rounded-lg flex justify-between items-center border border-blue-100">
                        <span className="font-medium text-blue-900">Remaining Balance</span>
                        <span className="text-xl font-bold text-blue-700">
                            KES {remaining.toLocaleString()}
                        </span>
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
                            disabled={isSubmitting || payment <= 0 || payment > balance}
                            className="px-4 py-2 text-sm text-white bg-green-600 rounded-md hover:bg-green-700 disabled:opacity-50 flex items-center"
                        >
                            {isSubmitting && <Loader2 className="h-4 w-4 mr-2 animate-spin" />}
                            Receive Payment
                        </button>
                    </div>
                </form>
            </div>
        </div>
    );
}