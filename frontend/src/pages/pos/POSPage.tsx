import { invalidateCache, useCachedFetch } from "@/lib/useCache";
import { AlertCircle, Search, ShoppingCart, Trash2 } from "lucide-react";
import { useEffect, useRef, useState } from "react";
import CheckoutModal from "./CheckoutModal";
import "./POSPage.css";

type Tier = {
  id: string;
  tier_name: string;
  base_unit_quantity: string;
  price: string;
  is_default: boolean;
};

type Product = {
  id: string;
  name: string;
  sku: string;
  base_unit: string;
  stock_quantity_base_units: string;
  price_tiers: Tier[];
  tax_rate: string;
};

type CartLine = {
  key: string;
  product_id: string;
  product_name: string;
  base_unit: string;
  tier: Tier;
  quantity: number;
  base_qty: number;
  line_total: number;
  max_stock: number;
  tax_rate: number;
};

export default function POSPage() {
  const { data: productData, isLoading } = useCachedFetch<Product[]>("products", "/products");
  const products = productData ?? [];
  const [search, setSearch] = useState("");
  const [cart, setCart] = useState<CartLine[]>([]);
  const [error, setError] = useState<string | null>(null);
  const searchInputRef = useRef<HTMLInputElement>(null);
  const [isCheckoutOpen, setIsCheckoutOpen] = useState(false);

  useEffect(() => {
    searchInputRef.current?.focus();
  }, []);

  useEffect(() => {
    if (error) {
      const t = setTimeout(() => setError(null), 3000);
      return () => clearTimeout(t);
    }
  }, [error]);

  const filteredProducts = products.filter(
    (p) =>
      p.name.toLowerCase().includes(search.toLowerCase()) ||
      p.sku.toLowerCase().includes(search.toLowerCase())
  );

  const addToCart = (product: Product, tier: Tier, quantity: number) => {
    if (quantity <= 0) return;

    const base_qty = quantity * Number(tier.base_unit_quantity);

    const existingInCart = cart
      .filter((l) => l.product_id === product.id)
      .reduce((sum, l) => sum + l.base_qty, 0);

    if (existingInCart + base_qty > Number(product.stock_quantity_base_units)) {
      setError(
        `Insufficient stock for ${product.name}. Available: ${product.stock_quantity_base_units} ${product.base_unit}`
      );
      return;
    }

    const existingIdx = cart.findIndex(
      (l) => l.product_id === product.id && l.tier.id === tier.id
    );

    if (existingIdx >= 0) {
      const newCart = [...cart];
      newCart[existingIdx].quantity += quantity;
      newCart[existingIdx].base_qty += base_qty;
      newCart[existingIdx].line_total = newCart[existingIdx].quantity * Number(tier.price);
      setCart(newCart);
    } else {
      setCart([
        ...cart,
        {
          key: `${product.id}-${tier.id}-${Date.now()}`,
          product_id: product.id,
          product_name: product.name,
          base_unit: product.base_unit,
          tier,
          quantity,
          base_qty,
          line_total: quantity * Number(tier.price),
          max_stock: Number(product.stock_quantity_base_units),
          tax_rate: Number(product.tax_rate) || 0,
        },
      ]);
    }
    setSearch("");
    searchInputRef.current?.focus();
  };

  const removeLine = (key: string) => {
    setCart(cart.filter((l) => l.key !== key));
  };

  const updateQuantity = (key: string, newQty: number) => {
    if (newQty <= 0) {
      removeLine(key);
      return;
    }
    setCart(
      cart.map((l) =>
        l.key === key
          ? {
            ...l,
            quantity: newQty,
            base_qty: newQty * Number(l.tier.base_unit_quantity),
            line_total: newQty * Number(l.tier.price),
          }
          : l
      )
    );
  };

  const subtotal = cart.reduce((s, l) => s + l.line_total, 0);
  const tax = cart.reduce((s, l) => s + l.line_total * l.tax_rate, 0);
  const total = subtotal + tax;

  const uniqueRates = Array.from(new Set(cart.map((l) => l.tax_rate)));
  let taxLabel = "Tax";
  if (uniqueRates.length === 1 && uniqueRates[0] > 0) {
    taxLabel = `Tax (${(uniqueRates[0] * 100).toFixed(0)}%)`;
  } else if (uniqueRates.length > 1) {
    taxLabel = "Tax (Mixed)";
  }

  return (
    <>
      <div className="ajx-pos-shell">
        {/* LEFT: Products */}
        <div className="ajx-pos-products">
          <div className="ajx-pos-search">
            <Search size={20} />
            <input
              ref={searchInputRef}
              type="text"
              placeholder="Scan barcode or search products..."
              value={search}
              onChange={(e) => setSearch(e.target.value)}
            />
            {error && (
              <div className="ajx-pos-error">
                <AlertCircle size={16} /> {error}
              </div>
            )}
          </div>

          <div className="ajx-pos-grid">
            {isLoading
              ? Array.from({ length: 6 }).map((_, i) => (
                <div key={i} className="ajx-pos-card" style={{ opacity: 0.6 }}>
                  <div className="ajx-skeleton" style={{ height: "16px", width: "70%" }} />
                  <div className="ajx-skeleton" style={{ height: "12px", width: "40%", marginTop: "6px" }} />
                  <div className="ajx-skeleton" style={{ height: "12px", width: "50%", marginTop: "12px" }} />
                </div>
              ))
              : filteredProducts.map((product) => {
                const isOutOfStock = Number(product.stock_quantity_base_units) <= 0;
                const isLowStock = Number(product.stock_quantity_base_units) < 10 && !isOutOfStock;
                const defaultTier = product.price_tiers.find((t) => t.is_default) || product.price_tiers[0];

                return (
                  <div
                    key={product.id}
                    className={`ajx-pos-card ${isOutOfStock ? "out-of-stock" : ""}`}
                    onClick={() => {
                      if (!isOutOfStock && defaultTier) addToCart(product, defaultTier, 1);
                    }}
                  >
                    <div className="ajx-pos-card-header">
                      <div>
                        <div className="ajx-pos-card-name">{product.name}</div>
                        <div className="ajx-pos-card-sku">{product.sku}</div>
                      </div>
                      <div className="ajx-pos-card-price">
                        <div className="ajx-pos-card-price-value">
                          KES {Number(defaultTier?.price || 0).toLocaleString()}
                        </div>
                        <div className="ajx-pos-card-price-tier">
                          /{defaultTier?.tier_name || "unit"}
                        </div>
                      </div>
                    </div>
                    <div className="ajx-pos-card-footer">
                      <span className={`ajx-pos-card-stock ${isLowStock || isOutOfStock ? "low" : ""}`}>
                        Stock: {Number(product.stock_quantity_base_units).toFixed(2)} {product.base_unit}
                      </span>
                      <span className="ajx-pos-card-tiers">
                        {product.price_tiers.length} tier{product.price_tiers.length !== 1 ? "s" : ""}
                      </span>
                    </div>
                  </div>
                );
              })}
            {!isLoading && filteredProducts.length === 0 && (
              <div style={{ gridColumn: "1 / -1", textAlign: "center", padding: "2rem", color: "#94a3b8" }}>
                No products match "{search}"
              </div>
            )}
          </div>
        </div>

        {/* RIGHT: Cart */}
        <div className="ajx-pos-cart">
          <div className="ajx-pos-cart-header">
            <div className="ajx-pos-cart-title">
              <ShoppingCart size={20} color="#2563eb" />
              Cart ({cart.length})
            </div>
            {cart.length > 0 && (
              <button className="ajx-pos-cart-clear" onClick={() => setCart([])}>
                Clear all
              </button>
            )}
          </div>

          <div className="ajx-pos-cart-lines">
            {cart.length === 0 ? (
              <div className="ajx-pos-cart-empty">
                <ShoppingCart size={48} />
                <p style={{ fontSize: "0.875rem" }}>Cart is empty</p>
                <p style={{ fontSize: "0.75rem", marginTop: "0.25rem" }}>
                  Click a product to add it
                </p>
              </div>
            ) : (
              cart.map((line) => (
                <div key={line.key} className="ajx-pos-line">
                  <div className="ajx-pos-line-header">
                    <div>
                      <div className="ajx-pos-line-name">{line.product_name}</div>
                      <div className="ajx-pos-line-tier">{line.tier.tier_name}</div>
                    </div>
                    <button
                      className="ajx-pos-line-remove"
                      onClick={() => removeLine(line.key)}
                    >
                      <Trash2 size={16} />
                    </button>
                  </div>
                  <div className="ajx-pos-line-controls">
                    <div className="ajx-pos-qty">
                      <button
                        className="ajx-pos-qty-btn"
                        onClick={() => updateQuantity(line.key, line.quantity - 1)}
                      >
                        −
                      </button>
                      <input
                        className="ajx-pos-qty-input"
                        type="number"
                        value={line.quantity}
                        onChange={(e) => updateQuantity(line.key, Number(e.target.value))}
                      />
                      <button
                        className="ajx-pos-qty-btn"
                        onClick={() => updateQuantity(line.key, line.quantity + 1)}
                      >
                        +
                      </button>
                    </div>
                    <div className="ajx-pos-line-total">
                      KES {line.line_total.toLocaleString(undefined, { minimumFractionDigits: 2 })}
                    </div>
                  </div>
                  <div className="ajx-pos-line-base">
                    ({line.base_qty.toFixed(2)} {line.base_unit} total)
                  </div>
                </div>
              ))
            )}
          </div>

          <div className="ajx-pos-totals">
            <div className="ajx-pos-total-row">
              <span>Subtotal</span>
              <span>KES {subtotal.toLocaleString(undefined, { minimumFractionDigits: 2 })}</span>
            </div>
            <div className="ajx-pos-total-row">
              <span>{taxLabel}</span>
              <span>KES {tax.toLocaleString(undefined, { minimumFractionDigits: 2 })}</span>
            </div>
            <div className="ajx-pos-total-row grand">
              <span>Total</span>
              <span>KES {total.toLocaleString(undefined, { minimumFractionDigits: 2 })}</span>
            </div>
            <button
              className="ajx-pos-checkout-btn"
              disabled={cart.length === 0}
              onClick={() => setIsCheckoutOpen(true)}
            >
              Checkout ({cart.length} item{cart.length !== 1 ? "s" : ""})
            </button>
          </div>
        </div>
      </div>

      <CheckoutModal
        isOpen={isCheckoutOpen}
        onClose={() => setIsCheckoutOpen(false)}
        onSuccess={() => {
          setCart([]);
          invalidateCache("products");
          invalidateCache("dashboard-sales");
        }}
        cart={cart}
        subtotal={subtotal}
        tax={tax}
        total={total}
      />
    </>
  );
}