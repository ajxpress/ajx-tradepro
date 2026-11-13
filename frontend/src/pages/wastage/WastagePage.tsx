import { api } from "@/lib/api";
import { useAuthStore } from "@/lib/auth";
import { AlertCircle, Plus } from "lucide-react";
import { useEffect, useState } from "react";
import WastageModal from "./WastageModal";

export default function WastagePage() {
  const { user } = useAuthStore();
  const [wastages, setWastages] = useState<any[]>([]);
  const [isLoading, setIsLoading] = useState(true);
  const [isModalOpen, setIsModalOpen] = useState(false);

  const fetchWastages = async () => {
    try {
      setIsLoading(true);
      const res = await api.get("/wastage");
      setWastages(res.data);
    } catch (err) {
      console.error("Failed to fetch wastage", err);
    } finally {
      setIsLoading(false);
    }
  };

  useEffect(() => {
    fetchWastages();
  }, []);

  return (
    <div className="space-y-6">
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold text-slate-900">Wastage & Losses</h1>
          <p className="text-sm text-slate-500">Track damaged, expired, or lost inventory.</p>
        </div>
        <button
          onClick={() => setIsModalOpen(true)}
          className="flex items-center justify-center px-4 py-2 bg-red-600 text-white rounded-md text-sm font-medium hover:bg-red-700 transition-colors"
        >
          <Plus className="h-4 w-4 mr-2" />
          Log Wastage
        </button>
      </div>

      <div className="bg-white border border-slate-200 rounded-xl shadow-sm overflow-hidden">
        <table className="w-full text-sm text-left">
          <thead className="bg-slate-50 text-slate-500 font-medium border-b border-slate-200">
            <tr>
              <th className="px-6 py-4">Date</th>
              <th className="px-6 py-4">Product</th>
              <th className="px-6 py-4">Reason</th>
              <th className="px-6 py-4">Quantity</th>
              <th className="px-6 py-4">Financial Loss</th>
              <th className="px-6 py-4">Note</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-100">
            {isLoading ? (
              <tr>
                <td colSpan={6} className="px-6 py-12 text-center text-slate-500">
                  Loading...
                </td>
              </tr>
            ) : wastages.length === 0 ? (
              <tr>
                <td colSpan={6} className="px-6 py-12 text-center text-slate-500">
                  <AlertCircle className="h-12 w-12 mx-auto text-slate-300 mb-3" />
                  No wastage logged yet. Good job keeping stock safe!
                </td>
              </tr>
            ) : (
              wastages.map((w) => (
                <tr key={w.id} className="hover:bg-slate-50">
                  <td className="px-6 py-4 text-slate-600">
                    {new Date(w.created_at).toLocaleDateString()}
                  </td>
                  <td className="px-6 py-4">
                    <div className="font-medium text-slate-900">{w.product_name}</div>
                  </td>
                  <td className="px-6 py-4">
                    <span className="inline-flex items-center px-2 py-1 rounded bg-red-100 text-red-700 text-xs font-medium">
                      {w.reason_category}
                    </span>
                  </td>
                  <td className="px-6 py-4 text-slate-900 font-medium">
                    {Number(w.base_unit_quantity).toFixed(2)}
                  </td>
                  <td className="px-6 py-4 text-red-600 font-medium">
                    KES {Number(w.financial_loss).toLocaleString()}
                  </td>
                  <td className="px-6 py-4 text-slate-500 italic">
                    {w.reason_note || "—"}
                  </td>
                </tr>
              ))
            )}
          </tbody>
        </table>
      </div>

      <WastageModal
        isOpen={isModalOpen}
        onClose={() => setIsModalOpen(false)}
        onSuccess={fetchWastages}
        branchId={user?.branch_id || null}
      />
    </div>
  );
}