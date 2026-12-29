import { TableSkeleton } from "@/components/LoadingSkeleton";
import { api } from "@/lib/api";
import { useAuthStore } from "@/lib/auth";
import { invalidateCache, useCachedFetch } from "@/lib/useCache";
import {
  AlertCircle,
  Barcode,
  Boxes,
  Layers,
  Package,
  Plus,
  Printer,
  Search,
  Star,
  Tag,
} from "lucide-react";
import { useEffect, useMemo, useState } from "react";
import BarcodeLabelModal from "./BarcodeLabelModal";
import ProductFormModal from "./ProductFormModal";
import "./ProductList.css";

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
  barcodes?: { id: string; barcode: string; is_primary?: boolean }[];
};

export default function ProductList() {
  const { user } = useAuthStore();
  const barcodeMode = user?.barcode_mode === true;

  const cacheKey = `products-${user?.branch_id || "no-branch"}-${user?.organization_id || "no-org"}`;

  const { data: productData, isLoading, error, refetch } = useCachedFetch<Product[]>(
    cacheKey,
    "/products"
  );

  const products = productData ?? [];

  const [categories, setCategories] = useState<any[]>([]);
  const [search, setSearch] = useState("");
  const [isModalOpen, setIsModalOpen] = useState(false);
  const [productToEdit, setProductToEdit] = useState<Product | null>(null);
  const [labelProduct, setLabelProduct] = useState<Product | null>(null);

  useEffect(() => {
    api
      .get("/categories")
      .then((res) => setCategories(res.data))
      .catch((error) => {
        console.error("Failed to load product categories:", error);
      });
  }, []);

  const filteredProducts = useMemo(() => {
    const term = search.trim().toLowerCase();

    if (!term) return products;

    return products.filter((product) => {
      return (
        product.name.toLowerCase().includes(term) ||
        product.sku.toLowerCase().includes(term) ||
        (product.barcodes || []).some((barcode) =>
          barcode.barcode.toLowerCase().includes(term)
        )
      );
    });
  }, [products, search]);

  const getCategoryName = (categoryId: string | null) => {
    if (!categoryId) return null;

    return categories.find((category) => category.id === categoryId)?.name;
  };

  const formatCost = (cost: string) => {
    const value = Number(cost);

    return Number.isFinite(value)
      ? value.toLocaleString("en-KE", {
        minimumFractionDigits: 0,
        maximumFractionDigits: 2,
      })
      : "0";
  };

  const openAddModal = () => {
    setProductToEdit(null);
    setIsModalOpen(true);
  };

  const openEditModal = (product: Product) => {
    setProductToEdit(product);
    setIsModalOpen(true);
  };

  const renderBarcodeBadges = (product: Product, compact = false) => {
    const barcodes = product.barcodes || [];

    if (barcodes.length === 0) {
      return (
        <span className="product-missing-barcode">
          Missing barcode
        </span>
      );
    }

    return (
      <div className="product-barcode-list">
        {barcodes.slice(0, compact ? 2 : 3).map((barcode) => (
          <span
            key={barcode.id}
            className={`product-barcode-badge ${barcode.is_primary ? "primary" : ""
              }`}
            title={barcode.barcode}
          >
            {barcode.is_primary && (
              <Star size={10} fill="currentColor" />
            )}
            <Barcode size={12} />
            {barcode.barcode}
          </span>
        ))}

        {barcodes.length > (compact ? 2 : 3) && (
          <span className="product-barcode-more">
            +{barcodes.length - (compact ? 2 : 3)} more
          </span>
        )}
      </div>
    );
  };

  const renderStock = (product: Product) => {
    const quantity = Number(product.stock_quantity_base_units) || 0;
    const isLowStock = quantity < 10;

    return (
      <span
        className={`product-stock-badge ${isLowStock ? "low-stock" : "healthy-stock"
          }`}
      >
        {isLowStock && <AlertCircle size={13} />}
        {quantity.toFixed(2)} {product.base_unit}
      </span>
    );
  };

  return (
    <div className="product-list-page">
      {/* PAGE HEADER */}
      <div className="product-list-header">
        <div className="product-list-heading">
          <h1>Products</h1>

          <p>
            Manage your catalog and pricing tiers.

            {barcodeMode && (
              <span className="product-barcode-mode">
                <Barcode size={12} />
                Barcode Mode
              </span>
            )}
          </p>
        </div>

        <button
          type="button"
          className="product-add-button"
          onClick={openAddModal}
        >
          <Plus size={18} />
          <span>Add Product</span>
        </button>
      </div>

      {/* SEARCH */}
      <div className="product-search-container">
        <Search className="product-search-icon" size={19} />

        <input
          type="text"
          placeholder={
            barcodeMode
              ? "Search by name, SKU, or barcode..."
              : "Search by product name or SKU..."
          }
          value={search}
          onChange={(event) => setSearch(event.target.value)}
          className="product-search-input"
        />

        {search && (
          <button
            type="button"
            className="product-clear-search"
            onClick={() => setSearch("")}
            aria-label="Clear search"
          >
            Clear
          </button>
        )}
      </div>

      {/* LOADING / ERROR / DATA */}
      {isLoading ? (
        <TableSkeleton rows={5} />
      ) : error ? (
        <div className="product-mobile-empty">
          <AlertCircle size={44} />
          <strong>Could not load products</strong>
          <span>{error}</span>
          <button
            type="button"
            className="product-add-button"
            onClick={() => refetch()}
          >
            Retry
          </button>
        </div>
      ) : (
        <>
          {/* DESKTOP TABLE */}
          <div className="product-desktop-table">
            <div className="product-table-scroll">
              <table className="product-table">
                <thead>
                  <tr>
                    <th>Product</th>
                    <th>SKU</th>
                    {barcodeMode && <th>Barcodes</th>}
                    <th>Category</th>
                    <th>Stock</th>
                    <th>Cost</th>
                    <th>Tiers</th>
                    <th className="text-right">Actions</th>
                  </tr>
                </thead>

                <tbody>
                  {filteredProducts.length === 0 ? (
                    <tr>
                      <td
                        colSpan={barcodeMode ? 8 : 7}
                        className="product-empty-cell"
                      >
                        <Package size={42} />
                        <strong>No products found</strong>
                        <span>
                          {search
                            ? "Try a different search term."
                            : "Add your first product to get started."}
                        </span>
                      </td>
                    </tr>
                  ) : (
                    filteredProducts.map((product) => {
                      const categoryName = getCategoryName(
                        product.category_id
                      );

                      const barcodes = product.barcodes || [];

                      return (
                        <tr key={product.id}>
                          <td>
                            <div className="product-table-name">
                              {product.name}
                            </div>
                            <div className="product-table-subtitle">
                              Base unit: {product.base_unit}
                            </div>
                          </td>

                          <td className="product-table-sku">
                            {product.sku}
                          </td>

                          {barcodeMode && (
                            <td>
                              {renderBarcodeBadges(product)}
                            </td>
                          )}

                          <td className="product-table-muted">
                            {categoryName || "—"}
                          </td>

                          <td>{renderStock(product)}</td>

                          <td className="product-table-cost">
                            KES {formatCost(product.buying_cost_per_unit)}
                          </td>

                          <td className="product-table-muted">
                            {(product.price_tiers || []).length} tier
                            {(product.price_tiers || []).length !== 1
                              ? "s"
                              : ""}
                          </td>

                          <td>
                            <div className="product-table-actions">
                              {barcodeMode && barcodes.length > 0 && (
                                <button
                                  type="button"
                                  className="product-label-action"
                                  onClick={() => setLabelProduct(product)}
                                  title="Print barcode labels"
                                >
                                  <Printer size={15} />
                                  Labels
                                </button>
                              )}

                              <button
                                type="button"
                                className="product-edit-action"
                                onClick={() => openEditModal(product)}
                              >
                                Edit
                              </button>
                            </div>
                          </td>
                        </tr>
                      );
                    })
                  )}
                </tbody>
              </table>
            </div>
          </div>

          {/* MOBILE PRODUCT CARDS */}
          <div className="product-mobile-list">
            {filteredProducts.length === 0 ? (
              <div className="product-mobile-empty">
                <Package size={44} />
                <strong>No products found</strong>
                <span>
                  {search
                    ? "Try searching with another name, SKU or barcode."
                    : "Add your first product to get started."}
                </span>
              </div>
            ) : (
              filteredProducts.map((product) => {
                const categoryName = getCategoryName(product.category_id);
                const barcodes = product.barcodes || [];
                const tiers = product.price_tiers || [];

                return (
                  <article
                    className="product-mobile-card"
                    key={product.id}
                  >
                    {/* CARD TOP */}
                    <div className="product-mobile-card-top">
                      <div className="product-mobile-identity">
                        <div className="product-mobile-icon">
                          <Package size={21} />
                        </div>

                        <div className="product-mobile-name-area">
                          <h3>{product.name}</h3>
                          <span className="product-mobile-sku">
                            SKU: {product.sku}
                          </span>
                        </div>
                      </div>

                      {renderStock(product)}
                    </div>

                    {/* PRODUCT INFORMATION */}
                    <div className="product-mobile-details">
                      <div className="product-mobile-detail">
                        <span>
                          <Tag size={13} />
                          Category
                        </span>
                        <strong>{categoryName || "Uncategorized"}</strong>
                      </div>

                      <div className="product-mobile-detail">
                        <span>
                          <Boxes size={13} />
                          Base unit
                        </span>
                        <strong>{product.base_unit}</strong>
                      </div>

                      <div className="product-mobile-detail">
                        <span>
                          <Package size={13} />
                          Buying cost
                        </span>
                        <strong>
                          KES {formatCost(product.buying_cost_per_unit)}
                        </strong>
                      </div>

                      <div className="product-mobile-detail">
                        <span>
                          <Layers size={13} />
                          Pricing tiers
                        </span>
                        <strong>
                          {tiers.length} tier{tiers.length !== 1 ? "s" : ""}
                        </strong>
                      </div>
                    </div>

                    {/* BARCODE INFORMATION */}
                    {barcodeMode && (
                      <div className="product-mobile-barcode-section">
                        <span className="product-mobile-section-label">
                          <Barcode size={14} />
                          Barcodes
                        </span>

                        {renderBarcodeBadges(product, true)}
                      </div>
                    )}

                    {/* ACTIONS */}
                    <div className="product-mobile-actions">
                      <button
                        type="button"
                        className="product-mobile-edit"
                        onClick={() => openEditModal(product)}
                      >
                        Edit Product
                      </button>

                      {barcodeMode && barcodes.length > 0 && (
                        <button
                          type="button"
                          className="product-mobile-print"
                          onClick={() => setLabelProduct(product)}
                        >
                          <Printer size={16} />
                          Print Labels
                        </button>
                      )}
                    </div>
                  </article>
                );
              })
            )}
          </div>
        </>
      )}

      {/* PRODUCT FORM MODAL */}
      <ProductFormModal
        isOpen={isModalOpen}
        onClose={() => {
          setIsModalOpen(false);
          setProductToEdit(null);
        }}
        onSuccess={() => invalidateCache(cacheKey)}
        branchId={user?.branch_id || null}
        productToEdit={productToEdit}
        barcodeMode={barcodeMode}
      />

      {/* BARCODE LABEL MODAL */}
      <BarcodeLabelModal
        isOpen={!!labelProduct}
        onClose={() => setLabelProduct(null)}
        product={labelProduct}
      />
    </div>
  );
}