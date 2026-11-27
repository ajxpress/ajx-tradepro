import { api } from "@/lib/api";
import { Loader2, X } from "lucide-react";
import { useEffect, useState } from "react";

type StockRow = {
    product_id: string;
    product_name: string;
    sku: string;
    base_unit: string;
    quantity: string;
};

type StockResponse = {
    branch_id: string;
    branch_name: string;
    products: StockRow[];
};

interface BranchStockDrawerProps {
    branchId: string;
    branchName: string;
    onClose: () => void;
}

export default function BranchStockDrawer({
    branchId,
    branchName,
    onClose,
}: BranchStockDrawerProps) {
    const [data, setData] = useState<StockResponse | null>(null);
    const [loading, setLoading] = useState(true);
    const [error, setError] = useState<string | null>(null);

    useEffect(() => {
        setLoading(true);
        setError(null);
        api
            .get(`/stock/branch/${branchId}`)
            .then((res) => setData(res.data))
            .catch((err) =>
                setError(err.response?.data?.detail || "Failed to load stock")
            )
            .finally(() => setLoading(false));
    }, [branchId]);

    return (
        <div className="fixed inset-0 z-50 flex justify-end">
            <div className="absolute inset-0 bg-black/50" onClick={onClose} />
            <div className="relative w-[500px] h-full bg-white border-l border-slate-200 overflow-y-auto">
                <div className="p-6 border-b border-slate-200 flex justify-between items-start">
                    <div>
                        <p className="text-[10px] uppercase tracking-widest text-slate-500 font-bold mb-1">
                            Branch Stock
                        </p>
                        <h2 className="text-2xl font-bold text-slate-900">{branchName}</h2>
                    </div>
                    <button onClick={onClose} className="text-slate-400 hover:text-slate-900">
                        <X size={20} />
                    </button>
                </div>

                <div className="p-6">
                    {loading ? (
                        <div className="flex justify-center py-12">
                            <Loader2 size={24} className="animate-spin text-slate-400" />
                        </div>
                    ) : error ? (
                        <div className="bg-red-50 border border-red-200 rounded-lg p-3 text-sm text-red-700">
                            {error}
                        </div>
                    ) : !data || data.products.length === 0 ? (
                        <div className="text-center py-12 text-slate-500">
                            <p className="text-sm">No stock at this branch.</p>
                            <p className="text-xs mt-1">Stock will appear here when goods are received or transferred in.</p>
                        </div>
                    ) : (
                        <div className="border border-slate-200 rounded-lg overflow-hidden">
                            <table className="w-full text-sm">
                                <thead className="bg-slate-50 text-slate-500 text-[10px] uppercase tracking-widest">
                                    <tr>
                                        <th className="text-left px-4 py-2 font-bold">Product</th>
                                        <th className="text-right px-4 py-2 font-bold">Quantity</th>
                                    </tr>
                                </thead>
                                <tbody className="divide-y divide-slate-100">
                                    {data.products.map((p) => (
                                        <tr key={p.product_id}>
                                            <td className="px-4 py-2">
                                                <div className="font-medium text-slate-900">{p.product_name}</div>
                                                <div className="text-xs text-slate-500">{p.sku}</div>
                                            </td>
                                            <td className="px-4 py-2 text-right font-mono text-slate-700">
                                                {Number(p.quantity).toFixed(2)} {p.base_unit}
                                            </td>
                                        </tr>
                                    ))}
                                </tbody>
                            </table>
                        </div>
                    )}
                </div>
            </div>
        </div>
    );
}