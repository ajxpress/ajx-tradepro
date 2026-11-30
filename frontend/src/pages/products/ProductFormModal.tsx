import { api } from "@/lib/api";
import { AlertTriangle, Barcode, Loader2, Plus, RefreshCw, Star, Trash2, X } from "lucide-react";
import { useEffect, useState } from "react";
import "./ProductFormModal.css";

type PriceTier = {
  id?: string;
  tier_name: string;
  base_unit_quantity: string;
  price: string;
  wholesale_price: string;
  quantity_price_tiers: QuantityPriceTier[];
};

type QuantityPriceTier = {
  id?: string;
  price_type: "RETAIL" | "WHOLESALE";
  minimum_quantity: string;
  unit_price: string;
};

interface ProductFormModalProps {
  isOpen: boolean;
  onClose: () => void;
  onSuccess: () => void;
  branchId: string | null;
  productToEdit?: any | null;
  barcodeMode?: boolean;
}

function generateEAN13(): string {
  let digits = "200";
  for (let i = 0; i < 9; i++) {
    digits += Math.floor(Math.random() * 10).toString();
  }

  let sum = 0;
  for (let i = 0; i < 12; i++) {
    const d = parseInt(digits[i], 10);
    sum += i % 2 === 0 ? d : d * 3;
  }

  const check = (10 - (sum % 10)) % 10;
  return digits + check.toString();
}

export default function ProductFormModal({
  isOpen,
  onClose,
  onSuccess,
  branchId,
  productToEdit,
  barcodeMode = false,
}: ProductFormModalProps) {
  const [isSubmitting, setIsSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const isEdit = !!productToEdit;
  const stockExists =
    isEdit &&
    Number(productToEdit?.stock_quantity_base_units || 0) > 0;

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
  const [minimumWholesaleQuantity, setMinimumWholesaleQuantity] =
    useState("");

  const [categories, setCategories] = useState<any[]>([]);
  const [categoryId, setCategoryId] = useState("");

  const [openingStock, setOpeningStock] = useState("0");

  const [barcodes, setBarcodes] = useState<string[]>([]);
  const [newBarcode, setNewBarcode] = useState("");

  const [tiers, setTiers] = useState<PriceTier[]>([
    {
      tier_name: "Piece",
      base_unit_quantity: "1",
      price: "0",
      wholesale_price: "0",
      quantity_price_tiers: [],
    },
  ]);

  useEffect(() => {
    if (isOpen) {
      api.get("/categories").then((res) => setCategories(res.data));
    }
  }, [isOpen]);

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
      setWarrantyDays(
        productToEdit.warranty_period_days?.toString() || "0"
      );
      setCategoryId(productToEdit.category_id || "");
      setIsActive(productToEdit.is_active ?? true);
      setMinimumWholesaleQuantity(
        productToEdit.minimum_wholesale_quantity || ""
      );

      // Sort barcodes: primary first
      const sortedBarcodes = [...(productToEdit.barcodes || [])].sort(
        (a: any, b: any) => {
          if (a.is_primary && !b.is_primary) return -1;
          if (!a.is_primary && b.is_primary) return 1;
          return 0;
        }
      );

      setBarcodes(sortedBarcodes.map((b: any) => b.barcode));

      setTiers(
        productToEdit.price_tiers?.map((t: any) => ({
          id: t.id,
          tier_name: t.tier_name,
          base_unit_quantity: t.base_unit_quantity,
          price: t.price,
          wholesale_price: t.wholesale_price ?? t.price,
          quantity_price_tiers: (t.quantity_price_tiers || []).map(
            (q: any) => ({
              id: q.id,
              price_type: q.price_type,
              minimum_quantity: q.minimum_quantity,
              unit_price: q.unit_price,
            })
          ),
        })) || []
      );
    } else {
      setName("");
      setSku("");
      setBaseUnit("PCS");
      setBuyingUnitName("Piece");
      setUnitsPerBuyingUnit("1");
      setBuyingCostPerUnit("0");
      setTaxRate("0");
      setReorderLevel("5");
      setIsSerialized(false);
      setWarrantyDays("0");
      setIsActive(true);
      setMinimumWholesaleQuantity("");
      setOpeningStock("0");
      setBarcodes([]);
      setNewBarcode("");
      setTiers([
        {
          tier_name: "Piece",
          base_unit_quantity: "1",
          price: "0",
          wholesale_price: "0",
          quantity_price_tiers: [],
        },
      ]);
      setCategoryId("");
    }
  }, [productToEdit, isOpen]);

  if (!isOpen) return null;

  const costPerBase =
    Number(unitsPerBuyingUnit) > 0
      ? Number(buyingCostPerUnit) / Number(unitsPerBuyingUnit)
      : 0;

  const primaryBarcode = barcodes[0];

  const addBarcode = () => {
    const code = newBarcode.trim();

    if (!code) return;

    if (barcodes.includes(code)) {
      setError(`Barcode "${code}" already added`);
      return;
    }

    setBarcodes([...barcodes, code]);
    setNewBarcode("");
  };

  const removeBarcode = (code: string) => {
    if (isEdit && stockExists && code === primaryBarcode) {
      setError(
        `Cannot remove primary barcode "${code}" — this product has ` +
        `${productToEdit.stock_quantity_base_units} ${productToEdit.base_unit} in stock. ` +
        `Either keep it as alternate, or reduce stock to 0 first.`
      );
      return;
    }

    setBarcodes(barcodes.filter((b) => b !== code));
  };

  const setAsPrimary = (code: string) => {
    if (code === primaryBarcode) return;

    if (isEdit && stockExists) {
      const confirmed = window.confirm(
        `⚠ Change Primary Barcode?\n\n` +
        `This product has ${productToEdit.stock_quantity_base_units} ${productToEdit.base_unit} in stock.\n\n` +
        `The old primary barcode "${primaryBarcode}" will be kept as an ALTERNATE ` +
        `(still scannable at POS).\n\n` +
        `New primary: "${code}"\n\n` +
        `Make sure you reprint labels with the new barcode. Continue?`
      );

      if (!confirmed) return;
    }

    setBarcodes([code, ...barcodes.filter((b) => b !== code)]);
  };

  const generateAndAddBarcode = () => {
    const code = generateEAN13();

    if (barcodes.includes(code)) {
      generateAndAddBarcode();
      return;
    }

    setBarcodes([...barcodes, code]);
  };

  const addTier = () => {
    setTiers([
      ...tiers,
      {
        tier_name: "",
        base_unit_quantity: "1",
        price: "0",
        wholesale_price: "0",
        quantity_price_tiers: [],
      },
    ]);
  };

  const removeTier = (index: number) => {
    setTiers(tiers.filter((_, i) => i !== index));
  };

  const updateTier = (
    index: number,
    field: keyof PriceTier,
    value: string
  ) => {
    const newTiers = [...tiers];

    newTiers[index] = {
      ...newTiers[index],
      [field]: value,
    };

    setTiers(newTiers);
  };

  const addQuantityPriceTier = (tierIndex: number) => {
    setTiers((current) =>
      current.map((tier, index) =>
        index === tierIndex
          ? {
            ...tier,
            quantity_price_tiers: [
              ...tier.quantity_price_tiers,
              {
                price_type: "RETAIL",
                minimum_quantity: "10",
                unit_price: "0",
              },
            ],
          }
          : tier
      )
    );
  };

  const updateQuantityPriceTier = (
    tierIndex: number,
    quantityIndex: number,
    field: keyof QuantityPriceTier,
    value: string
  ) => {
    setTiers((current) =>
      current.map((tier, index) =>
        index === tierIndex
          ? {
            ...tier,
            quantity_price_tiers: tier.quantity_price_tiers.map(
              (quantityTier, qIndex) =>
                qIndex === quantityIndex
                  ? { ...quantityTier, [field]: value }
                  : quantityTier
            ),
          }
          : tier
      )
    );
  };

  const removeQuantityPriceTier = (
    tierIndex: number,
    quantityIndex: number
  ) => {
    setTiers((current) =>
      current.map((tier, index) =>
        index === tierIndex
          ? {
            ...tier,
            quantity_price_tiers: tier.quantity_price_tiers.filter(
              (_, qIndex) => qIndex !== quantityIndex
            ),
          }
          : tier
      )
    );
  };

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);

    if (barcodeMode && barcodes.length === 0) {
      setError(
        "Barcode is required for this organization. Add at least one barcode or click 'Generate'."
      );
      return;
    }

    // Price change warning for products with stock
    if (isEdit && stockExists) {
      const oldPrices = (productToEdit?.price_tiers || []).map(
        (t: any) => `${t.tier_name}:${t.price}`
      );

      const newPrices = tiers.map(
        (t) => `${t.tier_name}:${t.price}`
      );

      const pricesChanged =
        JSON.stringify(oldPrices) !== JSON.stringify(newPrices);

      if (pricesChanged) {
        const confirmed = window.confirm(
          `⚠ Price Change Warning\n\n` +
          `"${name}" has ${productToEdit.stock_quantity_base_units} ${productToEdit.base_unit} in stock.\n\n` +
          `Changing prices will:\n` +
          `• Apply to all FUTURE sales immediately\n` +
          `• NOT affect historical orders (they keep old prices)\n` +
          `• Be logged in the audit trail\n\n` +
          `Continue with price change?`
        );

        if (!confirmed) return;
      }
    }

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
        minimum_wholesale_quantity: minimumWholesaleQuantity || null,
        barcodes: barcodes,
        price_tiers: tiers.map((tier, index) => ({
          id: tier.id,
          tier_name: tier.tier_name,
          base_unit_quantity: tier.base_unit_quantity,
          price: tier.price,
          wholesale_price: tier.wholesale_price,
          is_default: index === 0,
          sort_order: index,
          quantity_price_tiers: tier.quantity_price_tiers,
        })),
      };

      if (isEdit) {
        await api.patch(`/products/${productToEdit.id}`, payload);
      } else {
        if (Number(openingStock) > 0 && branchId) {
          payload.opening_stock_quantity = openingStock;
          payload.opening_stock_branch_id = branchId;
        }

        await api.post("/products", payload);
      }

      onSuccess();
      onClose();
    } catch (err: any) {
      const detail = err.response?.data?.detail;

      if (Array.isArray(detail)) {
        setError(
          detail
            .map((d: any) => `${d.loc?.join(".") || ""}: ${d.msg}`)
            .join(" • ")
        );
      } else {
        setError(detail || "Failed to save product");
      }
    } finally {
      setIsSubmitting(false);
    }
  };

  return (
    <div className="product-form-overlay">
      <div className="product-form-dialog">

        {/* Header */}
        <div className="product-form-header">
          <h2 className="text-xl font-bold text-slate-900">
            {isEdit ? "Edit Product" : "Add New Product"}
          </h2>

          <button
            type="button"
            onClick={onClose}
            className="p-2 hover:bg-slate-100 rounded-md"
            aria-label="Close product form"
          >
            <X className="h-5 w-5" />
          </button>
        </div>

        <form
          onSubmit={handleSubmit}
          className="product-form-content space-y-6"
        >
          {error && (
            <div className="bg-red-50 text-red-600 p-3 rounded-md text-sm border border-red-100">
              {error}
            </div>
          )}

          {/* BASICS */}
          <div className="space-y-4">
            <h3 className="font-semibold text-slate-900 text-sm uppercase tracking-wider">
              Basics
            </h3>

            <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
              <div>
                <label className="block text-sm font-medium text-slate-700 mb-1">
                  Product Name
                </label>
                <input
                  required
                  value={name}
                  onChange={(e) => setName(e.target.value)}
                  className="w-full rounded-md border border-slate-300 px-3 py-2 text-sm focus:ring-2 focus:ring-blue-500 focus:outline-none"
                />
              </div>

              <div>
                <label className="block text-sm font-medium text-slate-700 mb-1">
                  SKU {isEdit && (
                    <span className="text-xs text-slate-400">
                      (cannot be changed)
                    </span>
                  )}
                </label>
                <input
                  required
                  disabled={isEdit}
                  value={sku}
                  onChange={(e) => setSku(e.target.value)}
                  className={`w-full rounded-md border border-slate-300 px-3 py-2 text-sm focus:outline-none ${isEdit
                      ? "bg-slate-100 text-slate-500"
                      : "focus:ring-2 focus:ring-blue-500"
                    }`}
                />
              </div>

              <div>
                <label className="block text-sm font-medium text-slate-700 mb-1">
                  Category
                </label>
                <select
                  value={categoryId}
                  onChange={(e) => setCategoryId(e.target.value)}
                  className="w-full rounded-md border border-slate-300 px-3 py-2 text-sm focus:ring-2 focus:ring-blue-500 focus:outline-none"
                >
                  <option value="">— No category —</option>

                  {categories
                    .filter((c) => !c.parent_id && c.is_active !== false)
                    .map((topCat) => (
                      <optgroup key={topCat.id} label={topCat.name}>
                        <option value={topCat.id}>
                          {topCat.name}
                        </option>

                        {categories
                          .filter(
                            (c) =>
                              c.parent_id === topCat.id &&
                              c.is_active !== false
                          )
                          .map((child) => (
                            <option key={child.id} value={child.id}>
                              {child.name}
                            </option>
                          ))}
                      </optgroup>
                    ))}
                </select>
              </div>

              <div>
                <label className="block text-sm font-medium text-slate-700 mb-1">
                  Base Unit
                </label>
                <select
                  value={baseUnit}
                  onChange={(e) => setBaseUnit(e.target.value)}
                  className="w-full rounded-md border border-slate-300 px-3 py-2 text-sm focus:ring-2 focus:ring-blue-500 focus:outline-none"
                >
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
                <label className="block text-sm font-medium text-slate-700 mb-1">
                  Reorder Level
                </label>
                <input
                  type="number"
                  value={reorderLevel}
                  onChange={(e) => setReorderLevel(e.target.value)}
                  className="w-full rounded-md border border-slate-300 px-3 py-2 text-sm focus:ring-2 focus:ring-blue-500 focus:outline-none"
                />
              </div>
            </div>
          </div>

          {/* BARCODES */}
          {barcodeMode && (
            <div className="space-y-3 bg-emerald-50 border border-emerald-200 rounded-lg p-4">
              <div className="flex items-center gap-2">
                <Barcode className="h-4 w-4 text-emerald-600" />
                <h3 className="font-semibold text-emerald-800 text-sm uppercase tracking-wider">
                  Barcodes <span className="text-red-500">*</span>
                </h3>
              </div>

              <p className="text-xs text-emerald-700">
                The <strong>primary</strong> barcode is printed on labels.
                All barcodes work at POS.
              </p>

              {barcodes.length >= 2 && barcodes.length < 5 && (
                <div className="flex items-start gap-2 p-2 bg-yellow-50 border border-yellow-200 rounded text-xs text-yellow-800">
                  <AlertTriangle size={14} className="flex-shrink-0 mt-0.5" />
                  <span>
                    You have {barcodes.length} barcodes. All will work at POS.
                    Make sure they belong to the same physical product.
                  </span>
                </div>
              )}

              {barcodes.length >= 5 && (
                <div className="flex items-start gap-2 p-2 bg-red-50 border border-red-200 rounded text-xs text-red-800">
                  <AlertTriangle size={14} className="flex-shrink-0 mt-0.5" />
                  <span>
                    ⚠ {barcodes.length} barcodes is unusual. Confirm all
                    belong to this same product.
                  </span>
                </div>
              )}

              {/* Barcode list */}
              {barcodes.length > 0 && (
                <div className="space-y-1.5">
                  {barcodes.map((code, idx) => {
                    const isPrimary = idx === 0;
                    const canDelete = !(
                      isEdit &&
                      stockExists &&
                      isPrimary
                    );

                    return (
                      <div
                        key={code}
                        className={`flex items-center gap-2 px-2.5 py-1.5 rounded-md border text-sm ${isPrimary
                            ? "bg-emerald-100 border-emerald-400"
                            : "bg-white border-emerald-300"
                          }`}
                      >
                        <button
                          type="button"
                          onClick={() => setAsPrimary(code)}
                          className={`flex-shrink-0 ${isPrimary
                              ? "text-emerald-600"
                              : "text-slate-300 hover:text-emerald-500"
                            }`}
                          title={
                            isPrimary
                              ? "This is the primary barcode"
                              : "Click to make primary"
                          }
                        >
                          <Star
                            size={14}
                            fill={isPrimary ? "currentColor" : "none"}
                          />
                        </button>

                        <Barcode
                          size={12}
                          className={
                            isPrimary
                              ? "text-emerald-700"
                              : "text-emerald-600"
                          }
                        />

                        <span className="font-mono flex-1 text-emerald-900 break-all">
                          {code}
                        </span>

                        {isPrimary ? (
                          <span className="text-[10px] uppercase tracking-wider font-bold text-emerald-700 bg-emerald-200 px-1.5 py-0.5 rounded">
                            Primary
                          </span>
                        ) : (
                          <span className="text-[10px] uppercase tracking-wider font-semibold text-slate-500 bg-slate-100 px-1.5 py-0.5 rounded">
                            Alt
                          </span>
                        )}

                        <button
                          type="button"
                          onClick={() => removeBarcode(code)}
                          disabled={!canDelete}
                          className={`p-1.5 rounded ${canDelete
                              ? "text-red-500 hover:bg-red-50"
                              : "text-slate-300 cursor-not-allowed"
                            }`}
                          title={
                            canDelete
                              ? "Remove"
                              : `Cannot remove primary while ${productToEdit?.stock_quantity_base_units} ${productToEdit?.base_unit} in stock`
                          }
                        >
                          <X size={14} />
                        </button>
                      </div>
                    );
                  })}
                </div>
              )}

              {/* Add barcode */}
              <div className="product-barcode-input-row flex gap-2">
                <input
                  type="text"
                  value={newBarcode}
                  onChange={(e) => setNewBarcode(e.target.value)}
                  onKeyDown={(e) => {
                    if (e.key === "Enter") {
                      e.preventDefault();
                      addBarcode();
                    }
                  }}
                  placeholder="Scan or type barcode, press Enter"
                  className="flex-1 rounded-md border border-emerald-300 px-3 py-2 text-sm focus:ring-2 focus:ring-emerald-500 focus:outline-none font-mono"
                />

                <button
                  type="button"
                  onClick={addBarcode}
                  disabled={!newBarcode.trim()}
                  className="px-3 py-2 bg-emerald-600 hover:bg-emerald-700 text-white rounded-md text-sm font-medium disabled:opacity-50 flex items-center gap-1"
                >
                  <Plus size={14} /> Add
                </button>

                <button
                  type="button"
                  onClick={generateAndAddBarcode}
                  className="px-3 py-2 bg-white border border-emerald-300 text-emerald-700 hover:bg-emerald-50 rounded-md text-sm font-medium flex items-center gap-1"
                  title="Generate a random EAN-13 barcode"
                >
                  <RefreshCw size={14} /> Generate
                </button>
              </div>

              {barcodes.length === 0 && (
                <p className="text-xs text-red-600 font-medium">
                  ⚠ At least one barcode is required for this organization.
                </p>
              )}
            </div>
          )}

          {/* BUYING */}
          <div className="space-y-4">
            <h3 className="font-semibold text-slate-900 text-sm uppercase tracking-wider">
              Buying
            </h3>

            <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
              <div>
                <label className="block text-sm font-medium text-slate-700 mb-1">
                  Buying Unit
                </label>
                <input
                  value={buyingUnitName}
                  onChange={(e) => setBuyingUnitName(e.target.value)}
                  className="w-full rounded-md border border-slate-300 px-3 py-2 text-sm focus:ring-2 focus:ring-blue-500 focus:outline-none"
                  placeholder="e.g. Roll, Carton"
                />
              </div>

              <div>
                <label className="block text-sm font-medium text-slate-700 mb-1">
                  Units per Buying Unit
                </label>
                <input
                  type="number"
                  step="0.01"
                  value={unitsPerBuyingUnit}
                  onChange={(e) => setUnitsPerBuyingUnit(e.target.value)}
                  className="w-full rounded-md border border-slate-300 px-3 py-2 text-sm focus:ring-2 focus:ring-blue-500 focus:outline-none"
                />
              </div>

              <div>
                <label className="block text-sm font-medium text-slate-700 mb-1">
                  Cost per Buying Unit (KES)
                </label>
                <input
                  type="number"
                  step="0.01"
                  value={buyingCostPerUnit}
                  onChange={(e) => setBuyingCostPerUnit(e.target.value)}
                  className="w-full rounded-md border border-slate-300 px-3 py-2 text-sm focus:ring-2 focus:ring-blue-500 focus:outline-none"
                />
              </div>
            </div>

            <div className="bg-blue-50 text-blue-800 p-3 rounded-md text-sm">
              <strong>Cost per base unit:</strong> KES{" "}
              {costPerBase.toFixed(2)} per {baseUnit}
            </div>
          </div>

          {/* PRICE TIERS */}
          <div className="space-y-4">
            <div className="flex items-center justify-between gap-3">
              <h3 className="font-semibold text-slate-900 text-sm uppercase tracking-wider">
                Price Tiers
              </h3>

              <button
                type="button"
                onClick={addTier}
                className="flex items-center text-sm text-blue-600 hover:text-blue-800 font-medium"
              >
                <Plus className="h-4 w-4 mr-1" />
                Add Tier
              </button>
            </div>

            {isEdit && stockExists && (
              <div className="flex items-start gap-2 p-2 bg-yellow-50 border border-yellow-200 rounded text-xs text-yellow-800">
                <AlertTriangle size={14} className="flex-shrink-0 mt-0.5" />
                <span>
                  This product has {productToEdit.stock_quantity_base_units}{" "}
                  {productToEdit.base_unit} in stock. Price changes will apply
                  to future sales only — historical orders keep their original
                  prices.
                </span>
              </div>
            )}

            <div className="space-y-3">
              {tiers.map((tier, index) => {
                const tierQty = Number(tier.base_unit_quantity);
                const tierPrice = Number(tier.price);
                const profitPerTier = tierPrice - costPerBase * tierQty;
                const margin =
                  tierPrice > 0
                    ? (profitPerTier / tierPrice) * 100
                    : 0;

                return (
                  <div
                    key={index}
                    className="bg-slate-50 p-3 rounded-md border border-slate-200"
                  >
                    <div className="grid grid-cols-1 md:grid-cols-12 gap-2 items-end">
                      <div className="md:col-span-3">
                        <label className="block text-xs text-slate-500 mb-1">
                          Tier Name
                        </label>
                        <input
                          required
                          value={tier.tier_name}
                          onChange={(e) =>
                            updateTier(index, "tier_name", e.target.value)
                          }
                          className="w-full rounded-md border border-slate-300 px-2 py-1.5 text-sm focus:outline-none"
                          placeholder="Piece, Carton, Roll"
                        />
                      </div>

                      <div className="md:col-span-2">
                        <label className="block text-xs text-slate-500 mb-1">
                          Base Qty
                        </label>
                        <input
                          required
                          type="number"
                          step="0.01"
                          value={tier.base_unit_quantity}
                          onChange={(e) =>
                            updateTier(
                              index,
                              "base_unit_quantity",
                              e.target.value
                            )
                          }
                          className="w-full rounded-md border border-slate-300 px-2 py-1.5 text-sm focus:outline-none"
                        />
                      </div>

                      <div className="md:col-span-2">
                        <label className="block text-xs text-slate-500 mb-1">
                          Retail (KES)
                        </label>
                        <input
                          required
                          type="number"
                          step="0.01"
                          value={tier.price}
                          onChange={(e) =>
                            updateTier(index, "price", e.target.value)
                          }
                          className="w-full rounded-md border border-slate-300 px-2 py-1.5 text-sm focus:outline-none"
                        />
                      </div>

                      <div className="md:col-span-2">
                        <label className="block text-xs text-slate-500 mb-1">
                          Wholesale (KES)
                        </label>
                        <input
                          required
                          type="number"
                          min="0"
                          step="0.01"
                          value={tier.wholesale_price}
                          onChange={(e) =>
                            updateTier(
                              index,
                              "wholesale_price",
                              e.target.value
                            )
                          }
                          className="w-full rounded-md border border-slate-300 px-2 py-1.5 text-sm focus:outline-none"
                        />
                      </div>

                      <div className="md:col-span-2">
                        <div
                          className={`text-xs ${profitPerTier >= 0
                              ? "text-green-700"
                              : "text-red-700"
                            }`}
                        >
                          Profit: KES {profitPerTier.toFixed(2)} (
                          {margin.toFixed(1)}%)
                        </div>
                      </div>

                      <div className="md:col-span-1 flex justify-end">
                        {tiers.length > 1 && (
                          <button
                            type="button"
                            onClick={() => removeTier(index)}
                            className="p-1.5 text-red-500 hover:bg-red-50 rounded-md"
                            aria-label="Remove price tier"
                          >
                            <Trash2 className="h-4 w-4" />
                          </button>
                        )}
                      </div>
                    </div>

                    {/* Quantity-based prices */}
                    {tier.quantity_price_tiers.map(
                      (quantityTier, quantityIndex) => (
                        <div
                          key={
                            quantityTier.id ||
                            `${index}-${quantityIndex}`
                          }
                          className="grid grid-cols-1 md:grid-cols-12 gap-2 items-end mt-3 pl-3 border-l-2 border-blue-200"
                        >
                          <div className="md:col-span-3">
                            <label className="block text-xs text-slate-500 mb-1">
                              Price type
                            </label>
                            <select
                              value={quantityTier.price_type}
                              onChange={(e) =>
                                updateQuantityPriceTier(
                                  index,
                                  quantityIndex,
                                  "price_type",
                                  e.target.value as "RETAIL" | "WHOLESALE"
                                )
                              }
                              className="w-full rounded-md border border-slate-300 px-2 py-1.5 text-sm"
                            >
                              <option value="RETAIL">Retail</option>
                              <option value="WHOLESALE">Wholesale</option>
                            </select>
                          </div>

                          <div className="md:col-span-3">
                            <label className="block text-xs text-slate-500 mb-1">
                              Minimum quantity ({tier.tier_name || "unit"})
                            </label>
                            <input
                              required
                              type="number"
                              min="0.000001"
                              step="0.01"
                              value={quantityTier.minimum_quantity}
                              onChange={(e) =>
                                updateQuantityPriceTier(
                                  index,
                                  quantityIndex,
                                  "minimum_quantity",
                                  e.target.value
                                )
                              }
                              className="w-full rounded-md border border-slate-300 px-2 py-1.5 text-sm"
                            />
                          </div>

                          <div className="md:col-span-4">
                            <label className="block text-xs text-slate-500 mb-1">
                              Unit price (KES)
                            </label>
                            <input
                              required
                              type="number"
                              min="0"
                              step="0.01"
                              value={quantityTier.unit_price}
                              onChange={(e) =>
                                updateQuantityPriceTier(
                                  index,
                                  quantityIndex,
                                  "unit_price",
                                  e.target.value
                                )
                              }
                              className="w-full rounded-md border border-slate-300 px-2 py-1.5 text-sm"
                            />
                          </div>

                          <div className="md:col-span-2 flex justify-end">
                            <button
                              type="button"
                              onClick={() =>
                                removeQuantityPriceTier(
                                  index,
                                  quantityIndex
                                )
                              }
                              className="p-1.5 text-red-500 hover:bg-red-50 rounded-md"
                              aria-label="Remove quantity price tier"
                            >
                              <Trash2 className="h-4 w-4" />
                            </button>
                          </div>
                        </div>
                      )
                    )}

                    <button
                      type="button"
                      onClick={() => addQuantityPriceTier(index)}
                      className="mt-3 text-xs text-blue-700 hover:text-blue-900 font-medium"
                    >
                      Add quantity price
                    </button>
                  </div>
                );
              })}
            </div>
          </div>

          {/* WHOLESALE MINIMUM */}
          <div className="max-w-xs">
            <label className="block text-sm font-medium text-slate-700 mb-1">
              Minimum wholesale quantity ({baseUnit}, optional)
            </label>

            <input
              type="number"
              min="0.000001"
              step="0.01"
              value={minimumWholesaleQuantity}
              onChange={(e) =>
                setMinimumWholesaleQuantity(e.target.value)
              }
              className="w-full rounded-md border border-slate-300 px-3 py-2 text-sm"
            />
          </div>

          {/* FLAGS AND STOCK */}
          <div className="space-y-4">
            <h3 className="font-semibold text-slate-900 text-sm uppercase tracking-wider">
              Flags & Stock
            </h3>

            <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
              <div>
                <label className="block text-sm font-medium text-slate-700 mb-1">
                  Tax Rate
                </label>

                <input
                  type="number"
                  step="0.01"
                  value={taxRate}
                  onChange={(e) => setTaxRate(e.target.value)}
                  className="w-full rounded-md border border-slate-300 px-3 py-2 text-sm focus:ring-2 focus:ring-blue-500 focus:outline-none"
                />

                <p className="text-xs text-slate-500 mt-1">
                  0.16 = 16% VAT.
                  <br />
                  0 = Exempt.
                </p>
              </div>

              <div>
                <label className="block text-sm font-medium text-slate-700 mb-1">
                  Warranty (days)
                </label>

                <input
                  type="number"
                  value={warrantyDays}
                  onChange={(e) => setWarrantyDays(e.target.value)}
                  className="w-full rounded-md border border-slate-300 px-3 py-2 text-sm focus:ring-2 focus:ring-blue-500 focus:outline-none"
                />
              </div>

              {!isEdit && (
                <div>
                  <label className="block text-sm font-medium text-slate-700 mb-1">
                    Opening Stock ({baseUnit})
                  </label>

                  <input
                    type="number"
                    step="0.01"
                    value={openingStock}
                    onChange={(e) => setOpeningStock(e.target.value)}
                    className="w-full rounded-md border border-slate-300 px-3 py-2 text-sm focus:ring-2 focus:ring-blue-500 focus:outline-none"
                  />

                  {!branchId && (
                    <p className="text-xs text-red-500 mt-1">
                      No branch assigned to your user
                    </p>
                  )}
                </div>
              )}
            </div>

            <div className="flex flex-wrap gap-6">
              <div className="flex items-center space-x-2">
                <input
                  id="isSerialized"
                  type="checkbox"
                  checked={isSerialized}
                  onChange={(e) => setIsSerialized(e.target.checked)}
                  className="h-4 w-4 rounded border-slate-300 text-blue-600 focus:ring-blue-500"
                />

                <label
                  htmlFor="isSerialized"
                  className="text-sm text-slate-700"
                >
                  Serialized (requires IMEI)
                </label>
              </div>

              {isEdit && (
                <div className="flex items-center space-x-2">
                  <input
                    id="isActive"
                    type="checkbox"
                    checked={isActive}
                    onChange={(e) => setIsActive(e.target.checked)}
                    className="h-4 w-4 rounded border-slate-300 text-blue-600 focus:ring-blue-500"
                  />

                  <label
                    htmlFor="isActive"
                    className="text-sm text-slate-700"
                  >
                    Active (show in POS)
                  </label>
                </div>
              )}
            </div>
          </div>

          {/* STICKY FOOTER */}
          <div className="product-form-footer flex justify-end space-x-3 pt-4 border-t border-slate-200">
            <button
              type="button"
              onClick={onClose}
              className="px-4 py-2 text-sm font-medium text-slate-700 bg-white border border-slate-300 rounded-md hover:bg-slate-50"
            >
              Cancel
            </button>

            <button
              type="submit"
              disabled={isSubmitting}
              className="flex items-center px-4 py-2 text-sm font-medium text-white bg-blue-600 rounded-md hover:bg-blue-700 disabled:opacity-50"
            >
              {isSubmitting && (
                <Loader2 className="h-4 w-4 mr-2 animate-spin" />
              )}

              {isEdit ? "Save Changes" : "Create Product"}
            </button>
          </div>
        </form>
      </div>
    </div>
  );
}