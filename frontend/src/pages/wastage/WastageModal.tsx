import { useState, useEffect } from "react";
import { api } from "@/lib/api";
import { X, Loader2 } from "lucide-react";

interface WastageModalProps {
  isOpen: boolean;
  onClose: () => void;
  onSuccess: () => void;
  branchId: string | null;
}

const REASONS = [
  { value: "DAMAGED", label: "Damaged / Broken" },
  { value: "EXPIRED", label: "Expired" },
  { value: "THEFT", label: "Theft / Lost" },
  { value: "OBSOLETE", label: "Obsolete / Outdated" },
  { value: "OTHER", label: "Other" },
];

export default function WastageModal({ isOpen, onClose, onSuccess, branchId }: WastageModalProps) {
  const [isSubmitting, setIsSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const [products, setProducts] = useState<any[]>([]);
  const [productId, setProductId] = useState("");
  const [quantity, setQuantity] = useState("1");
  const [reason, setReason] = useState("DAMAGED");
  const [note, setNote] = useState("");

  useEffect(() => {
    if (isOpen) {
      api.get("/products").then((res) => {
        setProducts(res.data);
        if (res.data.length > 0) setProductId(res.data[0].id);
      });
    }
  }, [isOpen]);

  if (!isOpen) return null;

  const selectedProduct = products.find((p) => p.id === productId);

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!branchId) {
      setError("No branch assigned to your user.");
      return;
    }

    setError(null);
    setIsSubmitting(true);
    try {
      await api.post("/wastage", {
        branch_id: branchId,
        product_id: productId,
        base_unit_quantity: quantity,
        reason_category: reason,
        reason_note: note || null,
      });
      onSuccess();
      onClose();
      setQuantity("1"); setNote(""); setReason("DAMAGED");
    } catch (err: any) {
      setError(err.response?.data?.detail || "Failed to log wastage");
    } finally {
      setIsSubmitting(false);
    }
  };

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/50 p-4">
      <div className="bg-white rounded-xl shadow-xl w-full max-w-md">
        <div className="px-6 py-4 border-b border-slate-200 flex items-center justify-between">
          <h2 className="text-xl font-bold text-slate-900">Log Wastage</h2>
          <button onClick={onClose} className="p-2 hover:bg-slate-100 rounded-md">
            <X className="h-5 w-5" />
          </button>
        </div>

        <form onSubmit={handleSubmit} className="p-6 space-y-4">
          {error && (
            <div className="bg-red-50 text-red-600 p-3 rounded-md text-sm border border-red-100">
              {error}
            </div>
          )}

          <div>
            <label className="block text-sm font-medium text-slate-700 mb-1">Product</label>
            <select
              required
              value={productId}
              onChange={(e) => setProductId(e.target.value)}
              className="w-full rounded-md border border-slate-300 px-3 py-2 text-sm focus:ring-2 focus:ring-blue-500 focus:outline-none"
            >
              {products.map((p) => (
                <option key={p.id} value={p.id}>{p.name} ({p.sku})</option>
              ))}
            </select>
            {selectedProduct && (
              <p className="text-xs text-slate-500 mt-1">
                In stock: {Number(selectedProduct.stock_quantity_base_units).toFixed(2)} {selectedProduct.base_unit}
              </p>
            )}
          </div>

          <div>
            <label className="block text-sm font-medium text-slate-700 mb-1">
              Quantity ({selectedProduct?.base_unit || "units"})
            </label>
            <input
              required
              type="number"
              step="0.01"
              min="0.01"
              value={quantity}
              onChange={(e) => setQuantity(e.target.value)}
              className="w-full rounded-md border border-slate-300 px-3 py-2 text-sm focus:ring-2 focus:ring-blue-500 focus:outline-none"
            />
          </div>

          <div>
            <label className="block text-sm font-medium text-slate-700 mb-1">Reason</label>
            <select
              required
              value={reason}
              onChange={(e) => setReason(e.target.value)}
              className="w-full rounded-md border border-slate-300 px-3 py-2 text-sm focus:ring-2 focus:ring-blue-500 focus:outline-none"
            >
              {REASONS.map((r) => (
                <option key={r.value} value={r.value}>{r.label}</option>
              ))}
            </select>
          </div>

          <div>
            <label className="block text-sm font-medium text-slate-700 mb-1">Note (optional)</label>
            <input
              type="text"
              value={note}
              onChange={(e) => setNote(e.target.value)}
              placeholder="e.g. Fell off shelf during cleaning"
              className="w-full rounded-md border border-slate-300 px-3 py-2 text-sm focus:ring-2 focus:ring-blue-500 focus:outline-none"
            />
          </div>

          <div className="flex justify-end space-x-3 pt-4 border-t border-slate-200">
            <button type="button" onClick={onClose} className="px-4 py-2 text-sm font-medium text-slate-700 bg-white border border-slate-300 rounded-md hover:bg-slate-50">
              Cancel
            </button>
            <button type="submit" disabled={isSubmitting} className="flex items-center px-4 py-2 text-sm font-medium text-white bg-red-600 rounded-md hover:bg-red-700 disabled:opacity-50">
              {isSubmitting && <Loader2 className="h-4 w-4 mr-2 animate-spin" />}
              Log Wastage
            </button>
          </div>
        </form>
      </div>
    </div>
  );
}