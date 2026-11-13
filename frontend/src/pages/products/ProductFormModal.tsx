import { useState, useEffect } from "react";
import { api } from "@/lib/api";
import { X, Plus, Trash2, Loader2 } from "lucide-react";

type PriceTier = {
  id?: string; // present only on edit
  tier_name: string;
  base_unit_quantity: string;
  price: string;
};

interface ProductFormModalProps {
  isOpen: boolean;
  onClose: () => void;
  onSuccess: () => void;
  branchId: string | null;
  productToEdit?: any | null; // when set, we're in edit mode
}

export default function ProductFormModal({
  isOpen,
  onClose,
  onSuccess,
  branchId,
  productToEdit,
}: ProductFormModalProps) {
  const [isSubmitting, setIsSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const isEdit = !!productToEdit;

  // Basic info
  const [name, setName] = useState("");
  const [sku, setSku] = useState("");
  const [baseUnit, setBaseUnit] = useState("PCS");
  const [buyingUnitName, setBuyingUnitName] = useState("Piece");
  const [unitsPerBuyingUnit, setUnitsPerBuyingUnit] = useState("1");
  const [buyingCostPerUnit, setBuyingCostPerUnit] = useState("0");
  const [taxRate, setTaxRate] = useState("0");
  const [reorderLevel, setReorderLevel] = useState("5");
  const [isSerialized, setIsSerialized] = useState(false);
  const [warrantyDays, setWarrantyDays] = useState("0");
  const [isActive, setIsActive] = useState(true);
  
  // Category state
  const [categories, setCategories] = useState<any[]>([]);
  const [categoryId, setCategoryId] = useState("");

  // Opening stock (only in create mode)
  const [openingStock, setOpeningStock] = useState("0");

  // Price tiers
  const [tiers, setTiers] = useState<PriceTier[]>([
    { tier_name: "Piece", base_unit_quantity: "1", price: "0" },
  ]);

  // Load categories when modal opens
  useEffect(() => {
    if (isOpen) {
      api.get("/categories").then((res) => setCategories(res.data));
    }
  }, [isOpen]);

  // Populate form when editing
  useEffect(() => {
    if (productToEdit) {
      setName(productToEdit.name);
      setSku(productToEdit.sku);
      setBaseUnit(productToEdit.base_unit);
      setBuyingUnitName(productToEdit.buying_unit_name || "Piece");
      setUnitsPerBuyingUnit(productToEdit.units_per_buying_unit);
      setBuyingCostPerUnit(productToEdit.buying_cost_per_unit);
      setTaxRate(productToEdit.tax_rate);
      setReorderLevel(productToEdit.reorder_level);
      setIsSerialized(productToEdit.is_serialized);
      setWarrantyDays(productToEdit.warranty_period_days?.toString() || "0");
      setCategoryId(productToEdit.category_id || "");
      setIsActive(productToEdit.is_active ?? true);
      setTiers(
        productToEdit.price_tiers?.map((t: any) => ({
          id: t.id,
          tier_name: t.tier_name,
          base_unit_quantity: t.base_unit_quantity,
          price: t.price,
        })) || []
      );
    } else {
      // Reset to defaults
      setName(""); setSku(""); setBaseUnit("PCS");
      setBuyingUnitName("Piece"); setUnitsPerBuyingUnit("1");
      setBuyingCostPerUnit("0"); setTaxRate("0"); setReorderLevel("5");
      setIsSerialized(false); setWarrantyDays("0"); setIsActive(true);
      setOpeningStock("0");
      setTiers([{ tier_name: "Piece", base_unit_quantity: "1", price: "0" }]);
      setCategoryId("");
    }
  }, [productToEdit, isOpen]);

  if (!isOpen) return null;

  const costPerBase =
    Number(unitsPerBuyingUnit) > 0
      ? Number(buyingCostPerUnit) / Number(unitsPerBuyingUnit)
      : 0;

  const addTier = () => {
    setTiers([...tiers, { tier_name: "", base_unit_quantity: "1", price: "0" }]);
  };

  const removeTier = (index: number) => {
    setTiers(tiers.filter((_, i) => i !== index));
  };

  const updateTier = (index: number, field: keyof PriceTier, value: string) => {
    const newTiers = [...tiers];
    newTiers[index] = { ...newTiers[index], [field]: value };
    setTiers(newTiers);
  };

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    setIsSubmitting(true);

    try {
      const payload: any = {
        name,
        sku,
        base_unit: baseUnit,
        buying_unit_name: buyingUnitName,
        units_per_buying_unit: unitsPerBuyingUnit,
        buying_cost_per_unit: buyingCostPerUnit,
        tax_rate: taxRate,
        reorder_level: reorderLevel,
        is_serialized: isSerialized,
        warranty_period_days: parseInt(warrantyDays) || 0,
        quantity_precision: baseUnit === "PCS" ? 0 : 2,
        is_active: isActive,
        category_id: categoryId || null,
      };

      if (isEdit) {
        await api.patch(`/products/${productToEdit.id}`, payload);
      } else {
        payload.price_tiers = tiers.map((t, i) => ({
          tier_name: t.tier_name,
          base_unit_quantity: t.base_unit_quantity,
          price: t.price,
          is_default: i === 0,
        }));
        if (Number(openingStock) > 0 && branchId) {
          payload.opening_stock_quantity = openingStock;
          payload.opening_stock_branch_id = branchId;
        }
        await api.post("/products", payload);
      }

      onSuccess();
      onClose();
    } catch (err: any) {
      setError(err.response?.data?.detail || "Failed to save product");
    } finally {
      setIsSubmitting(false);
    }
  };

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/50 p-4">
      <div className="bg-white rounded-xl shadow-xl w-full max-w-3xl max-h-[90vh] overflow-y-auto">
        <div className="sticky top-0 bg-white border-b border-slate-200 px-6 py-4 flex items-center justify-between z-10">
          <h2 className="text-xl font-bold text-slate-900">
            {isEdit ? "Edit Product" : "Add New Product"}
          </h2>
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

          {/* Basics */}
          <div className="space-y-4">
            <h3 className="font-semibold text-slate-900 text-sm uppercase tracking-wider">Basics</h3>
            <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
              <div>
                <label className="block text-sm font-medium text-slate-700 mb-1">Product Name</label>
                <input required value={name} onChange={(e) => setName(e.target.value)} className="w-full rounded-md border border-slate-300 px-3 py-2 text-sm focus:ring-2 focus:ring-blue-500 focus:outline-none" />
              </div>
              <div>
                <label className="block text-sm font-medium text-slate-700 mb-1">SKU {isEdit && <span className="text-xs text-slate-400">(cannot be changed)</span>}</label>
                <input required disabled={isEdit} value={sku} onChange={(e) => setSku(e.target.value)} className={`w-full rounded-md border border-slate-300 px-3 py-2 text-sm focus:outline-none ${isEdit ? "bg-slate-100 text-slate-500" : "focus:ring-2 focus:ring-blue-500"}`} />
              </div>
              <div>
                <label className="block text-sm font-medium text-slate-700 mb-1">Category</label>
                <select 
                  value={categoryId} 
                  onChange={(e) => setCategoryId(e.target.value)} 
                  className="w-full rounded-md border border-slate-300 px-3 py-2 text-sm focus:ring-2 focus:ring-blue-500 focus:outline-none"
                >
                  <option value="">— No category —</option>
                  {/* Render top-level categories */}
                  {categories.filter((c) => !c.parent_id && c.is_active !== false).map((topCat) => (
                    <optgroup key={topCat.id} label={topCat.name}>
                      <option value={topCat.id}>{topCat.name}</option>
                      {/* Render child categories indented */}
                      {categories.filter((c) => c.parent_id === topCat.id && c.is_active !== false).map((child) => (
                        <option key={child.id} value={child.id}>  {child.name}</option>
                      ))}
                    </optgroup>
                  ))}
                  {/* Render orphan categories (no parent) that aren't top-level */}
                  {categories.filter((c) => !c.parent_id && c.is_active === false).length === 0 && null}
                </select>
              </div>
              <div>
                <label className="block text-sm font-medium text-slate-700 mb-1">Base Unit</label>
                <select value={baseUnit} onChange={(e) => setBaseUnit(e.target.value)} className="w-full rounded-md border border-slate-300 px-3 py-2 text-sm focus:ring-2 focus:ring-blue-500 focus:outline-none">
                  <option value="PCS">Pieces (PCS)</option>
                  <option value="KG">Kilograms (KG)</option>
                  <option value="G">Grams (G)</option>
                  <option value="L">Litres (L)</option>
                  <option value="ML">Millilitres (ML)</option>
                  <option value="M">Metres (M)</option>
                  <option value="CM">Centimetres (CM)</option>
                  <option value="BOX">Box</option>
                </select>
              </div>
              <div>
                <label className="block text-sm font-medium text-slate-700 mb-1">Reorder Level</label>
                <input type="number" value={reorderLevel} onChange={(e) => setReorderLevel(e.target.value)} className="w-full rounded-md border border-slate-300 px-3 py-2 text-sm focus:ring-2 focus:ring-blue-500 focus:outline-none" />
              </div>
            </div>
          </div>

          {/* Buying */}
          <div className="space-y-4">
            <h3 className="font-semibold text-slate-900 text-sm uppercase tracking-wider">Buying</h3>
            <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
              <div>
                <label className="block text-sm font-medium text-slate-700 mb-1">Buying Unit</label>
                <input value={buyingUnitName} onChange={(e) => setBuyingUnitName(e.target.value)} className="w-full rounded-md border border-slate-300 px-3 py-2 text-sm focus:ring-2 focus:ring-blue-500 focus:outline-none" placeholder="e.g. Roll, Carton" />
              </div>
              <div>
                <label className="block text-sm font-medium text-slate-700 mb-1">Units per Buying Unit</label>
                <input type="number" step="0.01" value={unitsPerBuyingUnit} onChange={(e) => setUnitsPerBuyingUnit(e.target.value)} className="w-full rounded-md border border-slate-300 px-3 py-2 text-sm focus:ring-2 focus:ring-blue-500 focus:outline-none" />
              </div>
              <div>
                <label className="block text-sm font-medium text-slate-700 mb-1">Cost per Buying Unit (KES)</label>
                <input type="number" step="0.01" value={buyingCostPerUnit} onChange={(e) => setBuyingCostPerUnit(e.target.value)} className="w-full rounded-md border border-slate-300 px-3 py-2 text-sm focus:ring-2 focus:ring-blue-500 focus:outline-none" />
              </div>
            </div>
            <div className="bg-blue-50 text-blue-800 p-3 rounded-md text-sm">
              <strong>Cost per base unit:</strong> KES {costPerBase.toFixed(2)} per {baseUnit}
            </div>
          </div>

          {/* Price Tiers — only in create mode */}
          {!isEdit && (
            <div className="space-y-4">
              <div className="flex items-center justify-between">
                <h3 className="font-semibold text-slate-900 text-sm uppercase tracking-wider">Price Tiers</h3>
                <button type="button" onClick={addTier} className="flex items-center text-sm text-blue-600 hover:text-blue-800 font-medium">
                  <Plus className="h-4 w-4 mr-1" /> Add Tier
                </button>
              </div>
              <div className="space-y-3">
                {tiers.map((tier, index) => {
                  const tierQty = Number(tier.base_unit_quantity);
                  const tierPrice = Number(tier.price);
                  const profitPerTier = tierPrice - costPerBase * tierQty;
                  const margin = tierPrice > 0 ? (profitPerTier / tierPrice) * 100 : 0;
                  return (
                    <div key={index} className="bg-slate-50 p-3 rounded-md border border-slate-200">
                      <div className="grid grid-cols-1 md:grid-cols-12 gap-2 items-end">
                        <div className="md:col-span-3">
                          <label className="block text-xs text-slate-500 mb-1">Tier Name</label>
                          <input required value={tier.tier_name} onChange={(e) => updateTier(index, "tier_name", e.target.value)} className="w-full rounded-md border border-slate-300 px-2 py-1.5 text-sm focus:outline-none" placeholder="Piece, Carton, Roll" />
                        </div>
                        <div className="md:col-span-2">
                          <label className="block text-xs text-slate-500 mb-1">Base Qty</label>
                          <input required type="number" step="0.01" value={tier.base_unit_quantity} onChange={(e) => updateTier(index, "base_unit_quantity", e.target.value)} className="w-full rounded-md border border-slate-300 px-2 py-1.5 text-sm focus:outline-none" />
                        </div>
                        <div className="md:col-span-3">
                          <label className="block text-xs text-slate-500 mb-1">Price (KES)</label>
                          <input required type="number" step="0.01" value={tier.price} onChange={(e) => updateTier(index, "price", e.target.value)} className="w-full rounded-md border border-slate-300 px-2 py-1.5 text-sm focus:outline-none" />
                        </div>
                        <div className="md:col-span-3">
                          <div className={`text-xs ${profitPerTier >= 0 ? "text-green-700" : "text-red-700"}`}>
                            Profit: KES {profitPerTier.toFixed(2)} ({margin.toFixed(1)}%)
                          </div>
                        </div>
                        <div className="md:col-span-1 flex justify-end">
                          {tiers.length > 1 && (
                            <button type="button" onClick={() => removeTier(index)} className="p-1.5 text-red-500 hover:bg-red-50 rounded-md">
                              <Trash2 className="h-4 w-4" />
                            </button>
                          )}
                        </div>
                      </div>
                    </div>
                  );
                })}
              </div>
              <p className="text-xs text-slate-500">Tier editing after save is coming in a future update.</p>
            </div>
          )}

          {/* Flags */}
          <div className="space-y-4">
            <h3 className="font-semibold text-slate-900 text-sm uppercase tracking-wider">Flags & Stock</h3>
            <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
              <div>
                <label className="block text-sm font-medium text-slate-700 mb-1">Tax Rate</label>
                <input type="number" step="0.01" value={taxRate} onChange={(e) => setTaxRate(e.target.value)} className="w-full rounded-md border border-slate-300 px-3 py-2 text-sm focus:ring-2 focus:ring-blue-500 focus:outline-none" />
                <p className="text-xs text-slate-500 mt-1">
                  0.16 = 16% VAT (cables, bulbs, phones).<br/>
                  0 = Exempt (sugar, milk, unga).
                </p>
              </div>
              <div>
                <label className="block text-sm font-medium text-slate-700 mb-1">Warranty (days)</label>
                <input type="number" value={warrantyDays} onChange={(e) => setWarrantyDays(e.target.value)} className="w-full rounded-md border border-slate-300 px-3 py-2 text-sm focus:ring-2 focus:ring-blue-500 focus:outline-none" />
              </div>
              {!isEdit && (
                <div>
                  <label className="block text-sm font-medium text-slate-700 mb-1">Opening Stock ({baseUnit})</label>
                  <input type="number" step="0.01" value={openingStock} onChange={(e) => setOpeningStock(e.target.value)} className="w-full rounded-md border border-slate-300 px-3 py-2 text-sm focus:ring-2 focus:ring-blue-500 focus:outline-none" />
                  {!branchId && <p className="text-xs text-red-500 mt-1">No branch assigned to your user</p>}
                </div>
              )}
            </div>

            <div className="flex flex-wrap gap-6">
              <div className="flex items-center space-x-2">
                <input id="isSerialized" type="checkbox" checked={isSerialized} onChange={(e) => setIsSerialized(e.target.checked)} className="h-4 w-4 rounded border-slate-300 text-blue-600 focus:ring-blue-500" />
                <label htmlFor="isSerialized" className="text-sm text-slate-700">Serialized (requires IMEI — for phones only)</label>
              </div>
              {isEdit && (
                <div className="flex items-center space-x-2">
                  <input id="isActive" type="checkbox" checked={isActive} onChange={(e) => setIsActive(e.target.checked)} className="h-4 w-4 rounded border-slate-300 text-blue-600 focus:ring-blue-500" />
                  <label htmlFor="isActive" className="text-sm text-slate-700">Active (show in POS)</label>
                </div>
              )}
            </div>
          </div>

          {/* Footer */}
          <div className="flex justify-end space-x-3 pt-4 border-t border-slate-200">
            <button type="button" onClick={onClose} className="px-4 py-2 text-sm font-medium text-slate-700 bg-white border border-slate-300 rounded-md hover:bg-slate-50">
              Cancel
            </button>
            <button type="submit" disabled={isSubmitting} className="flex items-center px-4 py-2 text-sm font-medium text-white bg-blue-600 rounded-md hover:bg-blue-700 disabled:opacity-50">
              {isSubmitting && <Loader2 className="h-4 w-4 mr-2 animate-spin" />}
              {isEdit ? "Save Changes" : "Create Product"}
            </button>
          </div>
        </form>
      </div>
    </div>
  );
}