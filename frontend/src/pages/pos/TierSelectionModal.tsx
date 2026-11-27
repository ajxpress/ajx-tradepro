import { X } from "lucide-react";

type Tier = {
    id: string;
    tier_name: string;
    base_unit_quantity: string;
    price: string;
    wholesale_price?: string | null;
    is_default: boolean;
};

type Product = {
    id: string;
    name: string;
    base_unit: string;
    stock_quantity_base_units: string;
    minimum_wholesale_quantity?: string | null;
    price_tiers: Tier[];
};

interface TierSelectionModalProps {
    isOpen: boolean;
    onClose: () => void;
    product: Product | null;
    onSelectTier: (tier: Tier, priceType: "RETAIL" | "WHOLESALE") => void;
}

export default function TierSelectionModal({ isOpen, onClose, product, onSelectTier }: TierSelectionModalProps) {
    if (!isOpen || !product) return null;

    const totalStock = Number(product.stock_quantity_base_units);

    return (
        <div className="fixed inset-0 z-[100] flex items-center justify-center bg-black/50 p-4">
            <div className="bg-white rounded-xl shadow-xl w-full max-w-md overflow-hidden flex flex-col">
                {/* Header */}
                <div className="flex items-center justify-between p-4 border-b border-slate-100 bg-slate-50">
                    <div>
                        <h2 className="text-lg font-bold text-slate-900">{product.name}</h2>
                        <p className="text-xs text-slate-500 font-medium mt-0.5">
                            Available: {totalStock.toFixed(2)} {product.base_unit}
                        </p>
                    </div>
                    <button onClick={onClose} className="p-2 text-slate-400 hover:text-slate-600 hover:bg-slate-200 rounded-full transition-colors">
                        <X size={20} />
                    </button>
                </div>

                {/* Tiers List */}
                <div className="p-4 space-y-3 overflow-y-auto max-h-[60vh]">
                    <p className="text-xs font-bold text-slate-400 uppercase tracking-widest mb-2">Select Price Tier</p>

                    {product.price_tiers.map((tier) => {
                        const isWholesale = tier.wholesale_price && Number(tier.wholesale_price) < Number(tier.price);
                        const wholesaleMin = product.minimum_wholesale_quantity ? Number(product.minimum_wholesale_quantity) : 1;
                        const canWholesale = totalStock >= (wholesaleMin * Number(tier.base_unit_quantity));

                        return (
                            <div key={tier.id} className="border border-slate-200 rounded-lg p-3 hover:border-blue-300 hover:bg-blue-50/30 transition-colors">
                                <div className="flex items-center justify-between mb-2">
                                    <span className="font-bold text-slate-800 bg-slate-100 px-2 py-0.5 rounded text-sm">
                                        {tier.tier_name} ({Number(tier.base_unit_quantity)} {product.base_unit})
                                    </span>
                                    {isWholesale && (
                                        <span className="text-[10px] font-bold text-blue-600 uppercase tracking-widest bg-blue-100 px-2 py-0.5 rounded">
                                            Wholesale Available
                                        </span>
                                    )}
                                </div>

                                <div className="grid grid-cols-2 gap-2 mt-3">
                                    {/* Retail Button */}
                                    <button
                                        onClick={() => onSelectTier(tier, "RETAIL")}
                                        className="flex flex-col items-center justify-center p-3 rounded-lg border-2 border-slate-100 hover:border-emerald-400 hover:bg-emerald-50 transition-all group"
                                    >
                                        <span className="text-xs font-semibold text-slate-500 mb-1 group-hover:text-emerald-700">Retail</span>
                                        <span className="text-lg font-bold text-slate-900">
                                            KES {Number(tier.price).toLocaleString()}
                                        </span>
                                    </button>

                                    {/* Wholesale Button */}
                                    {isWholesale && (
                                        <button
                                            onClick={() => onSelectTier(tier, "WHOLESALE")}
                                            disabled={!canWholesale}
                                            className={`flex flex-col items-center justify-center p-3 rounded-lg border-2 transition-all group ${canWholesale
                                                    ? "border-slate-100 hover:border-blue-400 hover:bg-blue-50"
                                                    : "border-slate-100 bg-slate-50 opacity-50 cursor-not-allowed"
                                                }`}
                                        >
                                            <span className="text-xs font-semibold text-slate-500 mb-1 group-hover:text-blue-700">Wholesale</span>
                                            <span className="text-lg font-bold text-slate-900">
                                                KES {Number(tier.wholesale_price).toLocaleString()}
                                            </span>
                                            <span className="text-[10px] text-slate-400 mt-1">Min: {wholesaleMin}</span>
                                        </button>
                                    )}
                                </div>
                            </div>
                        );
                    })}
                </div>

                <div className="p-4 border-t border-slate-100 bg-slate-50 text-right">
                    <button onClick={onClose} className="px-4 py-2 text-sm font-medium text-slate-600 hover:bg-slate-200 rounded-lg">
                        Cancel
                    </button>
                </div>
            </div>
        </div>
    );
}