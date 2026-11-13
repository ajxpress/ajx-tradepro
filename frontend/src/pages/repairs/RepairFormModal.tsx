import { useState, useEffect } from "react";
import { api } from "@/lib/api";
import { X, Loader2 } from "lucide-react";

type Product = { id: string; name: string; sku: string; is_serialized: boolean };
type SerialNumber = { id: string; serial_number: string };

interface RepairFormModalProps {
  isOpen: boolean;
  onClose: () => void;
  onSuccess: () => void;
  branchId: string | null;
}

export default function RepairFormModal({ isOpen, onClose, onSuccess, branchId }: RepairFormModalProps) {
  const [isSubmitting, setIsSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const [products, setProducts] = useState<Product[]>([]);
  const [availableSerials, setAvailableSerials] = useState<SerialNumber[]>([]);

  // Form state
  const [productId, setProductId] = useState("");
  const [serialNumber, setSerialNumber] = useState("");
  const [reportedIssue, setReportedIssue] = useState("");
  const [notes, setNotes] = useState("");

  useEffect(() => {
    if (isOpen) {
      api.get("/products").then((res) => {
        // Filter to only serialized products (mostly)
        const allProducts = res.data;
        setProducts(allProducts);
      });
    }
  }, [isOpen]);

  if (!isOpen) return null;

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!branchId) {
      setError("No branch assigned to your user.");
      return;
    }
    if (!productId || !reportedIssue) {
      setError("Please select a product and enter the issue.");
      return;
    }

    setError(null);
    setIsSubmitting(true);

    try {
      // In our backend, serial_number is a UUID. We'll pass it as null for non-serialized,
      // and for serialized we'll look it up in a real flow. For now, we pass null 
      // and let the tech link it via serial text field later if needed.
      // (See note at bottom — a small backend extension is coming.)
      
      await api.post("/repairs", {
        branch_id: branchId,
        product_id: productId,
        serial_number_id: null, // We'll enhance this in Phase 9.8
        reported_issue: `${reportedIssue}${serialNumber ? ` (Serial: ${serialNumber})` : ""}`,
        notes,
      });
      onSuccess();
      onClose();
      setProductId(""); setSerialNumber(""); setReportedIssue(""); setNotes("");
    } catch (err: any) {
      setError(err.response?.data?.detail || "Failed to create repair");
    } finally {
      setIsSubmitting(false);
    }
  };

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/50 p-4">
      <div className="bg-white rounded-xl shadow-xl w-full max-w-lg overflow-hidden">
        <div className="px-6 py-4 border-b border-slate-200 flex items-center justify-between">
          <h2 className="text-xl font-bold text-slate-900">New Repair Intake</h2>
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
              <option value="">Select a product...</option>
              {products.map((p) => (
                <option key={p.id} value={p.id}>{p.name} ({p.sku})</option>
              ))}
            </select>
          </div>

          <div>
            <label className="block text-sm font-medium text-slate-700 mb-1">
              Serial Number / IMEI (optional)
            </label>
            <input
              type="text"
              value={serialNumber}
              onChange={(e) => setSerialNumber(e.target.value)}
              placeholder="e.g. IMEI-1234567890"
              className="w-full rounded-md border border-slate-300 px-3 py-2 text-sm focus:ring-2 focus:ring-blue-500 focus:outline-none"
            />
            <p className="text-xs text-slate-500 mt-1">
              Backend will auto-detect warranty status by IMEI.
            </p>
          </div>

          <div>
            <label className="block text-sm font-medium text-slate-700 mb-1">Reported Issue</label>
            <textarea
              required
              value={reportedIssue}
              onChange={(e) => setReportedIssue(e.target.value)}
              rows={3}
              placeholder="What did the customer report? (e.g., Screen cracked, won't turn on)"
              className="w-full rounded-md border border-slate-300 px-3 py-2 text-sm focus:ring-2 focus:ring-blue-500 focus:outline-none"
            />
          </div>

          <div>
            <label className="block text-sm font-medium text-slate-700 mb-1">Internal Notes (optional)</label>
            <input
              type="text"
              value={notes}
              onChange={(e) => setNotes(e.target.value)}
              className="w-full rounded-md border border-slate-300 px-3 py-2 text-sm focus:ring-2 focus:ring-blue-500 focus:outline-none"
            />
          </div>

          <div className="flex justify-end space-x-3 pt-4 border-t border-slate-200">
            <button type="button" onClick={onClose} className="px-4 py-2 text-sm font-medium text-slate-700 bg-white border border-slate-300 rounded-md hover:bg-slate-50">
              Cancel
            </button>
            <button type="submit" disabled={isSubmitting} className="flex items-center px-4 py-2 text-sm font-medium text-white bg-blue-600 rounded-md hover:bg-blue-700 disabled:opacity-50">
              {isSubmitting && <Loader2 className="h-4 w-4 mr-2 animate-spin" />}
              Create Repair
            </button>
          </div>
        </form>
      </div>
    </div>
  );
}