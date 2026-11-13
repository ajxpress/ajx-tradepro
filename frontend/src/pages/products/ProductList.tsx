
import { TableSkeleton } from "@/components/LoadingSkeleton";
import { api } from "@/lib/api";
import { useAuthStore } from "@/lib/auth";
import { invalidateCache, useCachedFetch } from "@/lib/useCache";
import { AlertCircle, Package, Plus, Search } from "lucide-react";
import { useEffect, useState } from "react";
import ProductFormModal from "./ProductFormModal";

export type Product = {
  id: string;
  name: string;
  sku: string;
  category_id: string | null;
  base_unit: string;
  buying_unit_name: string;
  buying_cost_per_unit: string;
  stock_quantity_base_units: string;
  is_active: boolean;
  price_tiers: any[];
};

export default function ProductList() {
  const { user } = useAuthStore();
  const { data: productData, isLoading } = useCachedFetch<Product[]>("products", "/products");
  const products = productData ?? [];
  const [categories, setCategories] = useState<any[]>([]);
  const [search, setSearch] = useState("");
  const [isModalOpen, setIsModalOpen] = useState(false);
  const [productToEdit, setProductToEdit] = useState<Product | null>(null);

  useEffect(() => {
    api.get("/categories").then((res) => setCategories(res.data));
  }, []);

  const filteredProducts = products.filter(
    (p) =>
      p.name.toLowerCase().includes(search.toLowerCase()) ||
      p.sku.toLowerCase().includes(search.toLowerCase())
  );

  return (
    <div className="space-y-6">
      {/* Header */}
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold text-slate-900">Products</h1>
          <p className="text-sm text-slate-500">Manage your catalog and pricing tiers.</p>
        </div>
        <div className="flex space-x-2">
          <button
            className="flex items-center justify-center px-4 py-2 bg-blue-600 text-white rounded-md text-sm font-medium hover:bg-blue-700 transition-colors"
            onClick={() => {
              setProductToEdit(null);
              setIsModalOpen(true);
            }}
          >
            <Plus className="h-4 w-4 mr-2" />
            Add Product
          </button>
        </div>
      </div>

      {/* Search Bar */}
      <div className="relative">
        <Search className="absolute left-3 top-1/2 -translate-y-1/2 h-5 w-5 text-slate-400" />
        <input
          type="text"
          placeholder="Search by product name or SKU..."
          value={search}
          onChange={(e) => setSearch(e.target.value)}
          className="w-full pl-10 pr-4 py-2.5 rounded-lg border border-slate-200 focus:outline-none focus:ring-2 focus:ring-blue-500 focus:border-transparent"
        />
      </div>

      {/* Data Table */}
      {isLoading ? (
        <TableSkeleton rows={5} />
      ) : (
        <div className="bg-white border border-slate-200 rounded-xl shadow-sm overflow-hidden">
          <table className="w-full text-sm text-left">
            <thead className="bg-slate-50 text-slate-500 font-medium border-b border-slate-200">
              <tr>
                <th className="px-6 py-4">Product</th>
                <th className="px-6 py-4">SKU</th>
                <th className="px-6 py-4">Category</th>
                <th className="px-6 py-4">Stock</th>
                <th className="px-6 py-4">Cost</th>
                <th className="px-6 py-4">Tiers</th>
                <th className="px-6 py-4 text-right">Actions</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {filteredProducts.length === 0 ? (
                <tr>
                  <td colSpan={7} className="px-6 py-12 text-center text-slate-500">
                    <Package className="h-12 w-12 mx-auto text-slate-300 mb-3" />
                    No products found. Add your first product!
                  </td>
                </tr>
              ) : (
                filteredProducts.map((product) => {
                  const isLowStock = Number(product.stock_quantity_base_units) < 10;
                  const categoryName = categories.find((c) => c.id === product.category_id)?.name;

                  return (
                    <tr key={product.id} className="hover:bg-slate-50 transition-colors">
                      <td className="px-6 py-4">
                        <div className="font-medium text-slate-900">{product.name}</div>
                        <div className="text-xs text-slate-500">
                          Base unit: {product.base_unit}
                        </div>
                      </td>
                      <td className="px-6 py-4 text-slate-600">{product.sku}</td>
                      <td className="px-6 py-4 text-slate-600">
                        {categoryName ? (
                          categoryName
                        ) : categories.length > 0 ? (
                          <span className="text-slate-400 italic text-xs">—</span>
                        ) : null}
                      </td>
                      <td className="px-6 py-4">
                        <div className={`inline-flex items-center px-2.5 py-1 rounded-full text-xs font-medium ${isLowStock ? 'bg-red-100 text-red-700' : 'bg-green-100 text-green-700'}`}>
                          {isLowStock && <AlertCircle className="w-3 h-3 mr-1" />}
                          {Number(product.stock_quantity_base_units).toFixed(2)} {product.base_unit}
                        </div>
                      </td>
                      <td className="px-6 py-4 text-slate-600">
                        KES {Number(product.buying_cost_per_unit).toLocaleString()}
                      </td>
                      <td className="px-6 py-4 text-slate-600">
                        {product.price_tiers.length} tier{product.price_tiers.length !== 1 ? 's' : ''}
                      </td>
                      <td className="px-6 py-4 text-right">
                        <button
                          onClick={() => {
                            setProductToEdit(product);
                            setIsModalOpen(true);
                          }}
                          className="text-blue-600 hover:text-blue-800 font-medium text-sm"
                        >
                          Edit
                        </button>
                      </td>
                    </tr>
                  );
                })
              )}
            </tbody>
          </table>
        </div>
      )}

      {/* Modal is rendered here at the bottom */}
      <ProductFormModal
        isOpen={isModalOpen}
        onClose={() => {
          setIsModalOpen(false);
          setProductToEdit(null);
        }}
        onSuccess={() => invalidateCache("products")}
        branchId={user?.branch_id || null}
        productToEdit={productToEdit}
      />
    </div>
  );
}