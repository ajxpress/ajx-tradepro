import { TableSkeleton } from "@/components/LoadingSkeleton";
import { api } from "@/lib/api";
import { invalidateCache, useCachedFetch } from "@/lib/useCache";
import { PackageCheck, PackageX, Plus, Truck } from "lucide-react";
import { useState } from "react";
import PurchaseFormModal from "./PurchaseFormModal";

type Purchase = {
  id: string;
  purchase_number: string;
  status: string;
  purchase_date: string;
  total_amount: string;
  amount_paid: string;
  items: any[];
};

export default function PurchasesPage() {
  const { data: purchaseData, isLoading: isCacheLoading, refetch } = useCachedFetch<Purchase[]>("purchases", "/purchases");
  const purchases = purchaseData ?? [];
  const [isMutating, setIsMutating] = useState(false);
  const isLoading = isCacheLoading || isMutating;
  const [isFormOpen, setIsFormOpen] = useState(false);

  const handleReceive = async (purchaseId: string) => {
    if (!confirm("Are you sure you want to receive this PO? This will update stock levels and cannot be undone.")) {
      return;
    }

    try {
      setIsMutating(true);
      await api.post(`/purchases/${purchaseId}/receive`);
      invalidateCache("products");
      invalidateCache("dashboard-sales");
      await refetch();
    } catch (err: any) {
      alert(err.response?.data?.detail || "Failed to receive purchase");
    } finally {
      setIsMutating(false);
    }
  };

  const handlePay = async (po: Purchase) => {
    const remaining = Number(po.total_amount) - Number(po.amount_paid);
    const amount = prompt(
      `Outstanding: KES ${remaining.toLocaleString()}\n\nHow much are you paying now?`,
      remaining.toString()
    );

    if (!amount) return; // User cancelled

    try {
      setIsMutating(true);
      await api.post(`/purchases/${po.id}/pay?amount=${amount}`);
      await refetch();
    } catch (err: any) {
      alert(err.response?.data?.detail || "Failed to record payment");
    } finally {
      setIsMutating(false);
    }
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold text-slate-900">Purchases</h1>
          <p className="text-sm text-slate-500">Receive stock from your suppliers.</p>
        </div>
        <button
          className="flex items-center justify-center px-4 py-2 bg-blue-600 text-white rounded-md text-sm font-medium hover:bg-blue-700 transition-colors"
          onClick={() => setIsFormOpen(true)}
        >
          <Plus className="h-4 w-4 mr-2" />
          New Purchase
        </button>
      </div>

      {/* Data Table */}
      {isLoading ? (
        <TableSkeleton rows={3} />
      ) : (
        <div className="bg-white border border-slate-200 rounded-xl shadow-sm overflow-hidden">
          <table className="w-full text-sm text-left">
            <thead className="bg-slate-50 text-slate-500 font-medium border-b border-slate-200">
              <tr>
                <th className="px-6 py-4">PO Number</th>
                <th className="px-6 py-4">Date</th>
                <th className="px-6 py-4">Total</th>
                <th className="px-6 py-4">Status</th>
                <th className="px-6 py-4">Items</th>
                <th className="px-6 py-4 text-right">Actions</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {purchases.length === 0 ? (
                <tr>
                  <td colSpan={6} className="px-6 py-12 text-center text-slate-500">
                    <Truck className="h-12 w-12 mx-auto text-slate-300 mb-3" />
                    No purchase orders yet. Create one to receive stock.
                  </td>
                </tr>
              ) : (
                purchases.map((po) => {
                  const isReceived = po.status === "RECEIVED";
                  const isPaid = Number(po.amount_paid) >= Number(po.total_amount);
                  const hasBalance = Number(po.amount_paid) < Number(po.total_amount);

                  return (
                    <tr key={po.id} className="hover:bg-slate-50 transition-colors">
                      <td className="px-6 py-4 font-medium text-slate-900">{po.purchase_number}</td>
                      <td className="px-6 py-4 text-slate-600">{po.purchase_date}</td>
                      <td className="px-6 py-4 text-slate-600">
                        KES {Number(po.total_amount).toLocaleString()}
                        <div className="text-xs text-slate-400">
                          Paid: KES {Number(po.amount_paid).toLocaleString()}
                        </div>
                      </td>
                      <td className="px-6 py-4">
                        <span
                          className={`inline-flex items-center px-2.5 py-1 rounded-full text-xs font-medium ${isReceived
                            ? "bg-green-100 text-green-700"
                            : "bg-yellow-100 text-yellow-700"
                            }`}
                        >
                          {isReceived ? <PackageCheck className="w-3 h-3 mr-1" /> : <PackageX className="w-3 h-3 mr-1" />}
                          {po.status}
                        </span>
                      </td>
                      <td className="px-6 py-4 text-slate-600">{po.items?.length || 0}</td>
                      <td className="px-6 py-4 text-right">
                        <div className="flex items-center justify-end space-x-3">
                          {!isReceived && (
                            <button
                              onClick={() => handleReceive(po.id)}
                              className="text-blue-600 hover:text-blue-800 font-medium text-sm"
                            >
                              Receive
                            </button>
                          )}
                          {isReceived && hasBalance && (
                            <button
                              onClick={() => handlePay(po)}
                              className="text-green-600 hover:text-green-800 font-medium text-sm"
                            >
                              Pay
                            </button>
                          )}
                          {isReceived && isPaid && (
                            <span className="text-xs text-green-600 font-medium">Paid ✓</span>
                          )}
                        </div>
                      </td>
                    </tr>
                  );
                })
              )}
            </tbody>
          </table>
        </div>
      )}

      <PurchaseFormModal
        isOpen={isFormOpen}
        onClose={() => setIsFormOpen(false)}
        onSuccess={() => invalidateCache("purchases")}
      />

    </div>
  );
}