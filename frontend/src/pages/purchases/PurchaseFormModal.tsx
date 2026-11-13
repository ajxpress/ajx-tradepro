import { api } from "@/lib/api";
import { Loader2, Plus, Trash2, X } from "lucide-react";
import { useEffect, useState } from "react";
import SupplierFormModal from "./SupplierFormModal";

type Supplier = { id: string; name: string };
type Branch = { id: string; name: string };
type Product = { id: string; name: string; sku: string; buying_unit_name: string; units_per_buying_unit: string };

type LineItem = {
  product_id: string;
  buying_unit_name: string;
  units_per_buying_unit: string;
  quantity_buying_units: string;
  unit_cost_per_buying_unit: string;
};

interface PurchaseFormModalProps {
  isOpen: boolean;
  onClose: () => void;
  onSuccess: () => void;
}

export default function PurchaseFormModal({ isOpen, onClose, onSuccess }: PurchaseFormModalProps) {
  const [isSubmitting, setIsSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);

  // Dropdown data
  const [suppliers, setSuppliers] = useState<Supplier[]>([]);
  const [branches, setBranches] = useState<Branch[]>([]);
  const [products, setProducts] = useState<Product[]>([]);

  // Form state
  const [supplierId, setSupplierId] = useState("");
  const [branchId, setBranchId] = useState("");
  const [purchaseDate, setPurchaseDate] = useState(new Date().toISOString().split("T")[0]);
  const [lines, setLines] = useState<LineItem[]>([]);

  // Supplier modal state
  const [isSupplierModalOpen, setIsSupplierModalOpen] = useState(false);

  // Load dropdowns when modal opens
  useEffect(() => {
    if (isOpen) {
      api.get("/suppliers").then((res) => setSuppliers(res.data));
      api.get("/branches").then((res) => setBranches(res.data));
      api.get("/products").then((res) => setProducts(res.data));
    }
  }, [isOpen]);

  if (!isOpen) return null;

  const addLine = () => {
    if (products.length === 0) return;
    const p = products[0];
    setLines([
      ...lines,
      {
        product_id: p.id,
        buying_unit_name: p.buying_unit_name || "Piece",
        units_per_buying_unit: p.units_per_buying_unit,
        quantity_buying_units: "1",
        unit_cost_per_buying_unit: "0",
      },
    ]);
  };

  const removeLine = (i: number) => setLines(lines.filter((_, idx) => idx !== i));

  const updateLine = (i: number, field: keyof LineItem, value: string) => {
    const newLines = [...lines];
    if (field === "product_id") {
      const p = products.find((pr) => pr.id === value);
      if (p) {
        newLines[i].product_id = value;
        newLines[i].buying_unit_name = p.buying_unit_name || "Piece";
        newLines[i].units_per_buying_unit = p.units_per_buying_unit;
      }
    } else {
      newLines[i] = { ...newLines[i], [field]: value };
    }
    setLines(newLines);
  };

  const subtotal = lines.reduce((sum, l) => {
    return sum + Number(l.quantity_buying_units) * Number(l.unit_cost_per_buying_unit);
  }, 0);

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!supplierId || !branchId || lines.length === 0) {
      setError("Please select a supplier, a branch, and at least one product.");
      return;
    }

    setError(null);
    setIsSubmitting(true);

    try {
      await api.post("/purchases", {
        supplier_id: supplierId,
        branch_id: branchId,
        purchase_date: purchaseDate,
        items: lines.map((l) => ({
          product_id: l.product_id,
          buying_unit_name: l.buying_unit_name,
          units_per_buying_unit: l.units_per_buying_unit,
          quantity_buying_units: l.quantity_buying_units,
          unit_cost_per_buying_unit: l.unit_cost_per_buying_unit,
        })),
      });
      onSuccess();
      onClose();
      // Reset
      setSupplierId("");
      setBranchId("");
      setLines([]);
    } catch (err: any) {
      setError(err.response?.data?.detail || "Failed to create purchase order");
    } finally {
      setIsSubmitting(false);
    }
  };

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/50 p-4">
      <div className="bg-white rounded-xl shadow-xl w-full max-w-4xl max-h-[90vh] overflow-y-auto">
        <div className="sticky top-0 bg-white border-b border-slate-200 px-6 py-4 flex items-center justify-between z-10">
          <h2 className="text-xl font-bold text-slate-900">New Purchase Order</h2>
          <button onClick={onClose} className="p-2 hover:bg-slate-100 rounded-md">
            <X className="h-5 w-5" />
          </button>
        </div>

        <form onSubmit={handleSubmit} className="p-6 space-y-6">
          {error && (
            <div className="bg-red-50 text-red-600 p-3 rounded-md text-sm border border-red-100">
              {error}
            </div>
          )}

          {/* Header Info */}
          <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
            <div>
              <label className="block text-sm font-medium text-slate-700 mb-1">Supplier</label>
              <div className="flex space-x-2">
                <select
                  required
                  value={supplierId}
                  onChange={(e) => setSupplierId(e.target.value)}
                  className="flex-1 rounded-md border border-slate-300 px-3 py-2 text-sm focus:ring-2 focus:ring-blue-500 focus:outline-none"
                >
                  <option value="">Select supplier...</option>
                  {suppliers.map((s) => (
                    <option key={s.id} value={s.id}>{s.name}</option>
                  ))}
                </select>
                <button
                  type="button"
                  onClick={() => setIsSupplierModalOpen(true)}
                  className="px-3 py-2 bg-blue-50 text-blue-600 border border-blue-200 rounded-md hover:bg-blue-100 flex items-center"
                  title="Add New Supplier"
                >
                  <Plus className="h-4 w-4" />
                </button>
              </div>
            </div>
            <div>
              <label className="block text-sm font-medium text-slate-700 mb-1">Receiving Branch</label>
              <select
                required
                value={branchId}
                onChange={(e) => setBranchId(e.target.value)}
                className="w-full rounded-md border border-slate-300 px-3 py-2 text-sm focus:ring-2 focus:ring-blue-500 focus:outline-none"
              >
                <option value="">Select branch...</option>
                {branches.map((b) => (
                  <option key={b.id} value={b.id}>{b.name}</option>
                ))}
              </select>
            </div>
            <div>
              <label className="block text-sm font-medium text-slate-700 mb-1">Date</label>
              <input
                required
                type="date"
                value={purchaseDate}
                onChange={(e) => setPurchaseDate(e.target.value)}
                className="w-full rounded-md border border-slate-300 px-3 py-2 text-sm focus:ring-2 focus:ring-blue-500 focus:outline-none"
              />
            </div>
          </div>

          {/* Line Items */}
          <div className="space-y-3">
            <div className="flex items-center justify-between">
              <h3 className="font-semibold text-slate-900 text-sm uppercase tracking-wider">Line Items</h3>
              <button
                type="button"
                onClick={addLine}
                className="flex items-center text-sm text-blue-600 hover:text-blue-800 font-medium"
              >
                <Plus className="h-4 w-4 mr-1" /> Add Line
              </button>
            </div>

            {lines.length === 0 ? (
              <div className="text-center py-8 bg-slate-50 rounded-lg border-2 border-dashed border-slate-200 text-slate-500 text-sm">
                No items yet. Click "Add Line" to start.
              </div>
            ) : (
              <div className="space-y-2">
                {lines.map((line, i) => (
                  <div key={i} className="bg-slate-50 p-3 rounded-lg border border-slate-200">
                    <div className="grid grid-cols-12 gap-2 items-end">
                      <div className="col-span-4">
                        <label className="block text-xs text-slate-500 mb-1">Product</label>
                        <select
                          value={line.product_id}
                          onChange={(e) => updateLine(i, "product_id", e.target.value)}
                          className="w-full rounded-md border border-slate-300 px-2 py-1.5 text-sm focus:outline-none"
                        >
                          {products.map((p) => (
                            <option key={p.id} value={p.id}>{p.name} ({p.sku})</option>
                          ))}
                        </select>
                      </div>
                      <div className="col-span-2">
                        <label className="block text-xs text-slate-500 mb-1">Qty ({line.buying_unit_name || "Unit"})</label>
                        <input
                          required
                          type="number"
                          step="0.01"
                          value={line.quantity_buying_units}
                          onChange={(e) => updateLine(i, "quantity_buying_units", e.target.value)}
                          className="w-full rounded-md border border-slate-300 px-2 py-1.5 text-sm focus:outline-none"
                        />
                      </div>
                      <div className="col-span-3">
                        <label className="block text-xs text-slate-500 mb-1">Cost per {line.buying_unit_name || "Unit"} (KES)</label>
                        <input
                          required
                          type="number"
                          step="0.01"
                          value={line.unit_cost_per_buying_unit}
                          onChange={(e) => updateLine(i, "unit_cost_per_buying_unit", e.target.value)}
                          className="w-full rounded-md border border-slate-300 px-2 py-1.5 text-sm focus:outline-none"
                        />
                      </div>
                      <div className="col-span-2 text-sm">
                        <label className="block text-xs text-slate-500 mb-1">Line Total</label>
                        <div className="py-1.5 font-medium text-slate-800">
                          KES {(Number(line.quantity_buying_units) * Number(line.unit_cost_per_buying_unit)).toLocaleString()}
                        </div>
                      </div>
                      <div className="col-span-1 flex justify-end">
                        <button
                          type="button"
                          onClick={() => removeLine(i)}
                          className="p-1.5 text-red-500 hover:bg-red-50 rounded-md"
                        >
                          <Trash2 className="h-4 w-4" />
                        </button>
                      </div>
                    </div>
                  </div>
                ))}
              </div>
            )}
          </div>

          {/* Summary */}
          <div className="bg-blue-50 p-4 rounded-lg border border-blue-100 flex justify-between items-center">
            <span className="font-medium text-blue-900">Order Total</span>
            <span className="text-2xl font-bold text-blue-700">
              KES {subtotal.toLocaleString(undefined, { minimumFractionDigits: 2 })}
            </span>
          </div>

          <div className="flex justify-end space-x-3 pt-4 border-t border-slate-200">
            <button type="button" onClick={onClose} className="px-4 py-2 text-sm font-medium text-slate-700 bg-white border border-slate-300 rounded-md hover:bg-slate-50">
              Cancel
            </button>
            <button type="submit" disabled={isSubmitting} className="flex items-center px-4 py-2 text-sm font-medium text-white bg-blue-600 rounded-md hover:bg-blue-700 disabled:opacity-50">
              {isSubmitting && <Loader2 className="h-4 w-4 mr-2 animate-spin" />}
              Save as Draft
            </button>
          </div>
        </form>
      </div>

      {/* Supplier modal to add a new supplier on the fly */}
      <SupplierFormModal
        isOpen={isSupplierModalOpen}
        onClose={() => setIsSupplierModalOpen(false)}
        onSuccess={(newSupplier) => {
          // Add the new supplier to the local list
          setSuppliers([...suppliers, newSupplier]);
          // Auto-select the new supplier
          setSupplierId(newSupplier.id);
        }}
      />
    </div>
  );
}