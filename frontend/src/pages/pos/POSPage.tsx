import { useAuthStore } from "@/lib/auth";
import { invalidateCache, useCachedFetch } from "@/lib/useCache";
import { AlertCircle, Barcode, Lock, LogOut, Search, ShoppingCart, Trash2, Wallet, X } from "lucide-react";
import { useCallback, useEffect, useRef, useState } from "react";
import CloseShiftModal from "../../components/CloseShiftModal";
import OpenShiftModal from "../../components/OpenShiftModal";
import { api, extractErrorMessage } from "../../lib/api";
import {
  getCurrentShift,
  type CashierShift,
} from "../../lib/cashierShifts";
import CheckoutModal from "./CheckoutModal";
import { HeldOrdersDrawer, type HeldOrderDetail } from "./HeldOrdersDrawer";
import "./POSPage.css";
import TierSelectionModal from "./TierSelectionModal";

type Tier = {
  id: string;
  tier_name: string;
  base_unit_quantity: string;
  price: string;
  wholesale_price?: string | null;
  is_default: boolean;
  quantity_price_tiers?: QuantityPriceTier[];
};

type PriceType = "RETAIL" | "WHOLESALE";
type DiscountType = "FIXED" | "PERCENTAGE";

type QuantityPriceTier = {
  price_type: PriceType;
  minimum_quantity: string;
  unit_price: string;
};

type DiscountDraft = {
  type: DiscountType;
  value: string;
};

type Product = {
  id: string;
  name: string;
  sku: string;
  base_unit: string;
  stock_quantity_base_units: string;
  minimum_wholesale_quantity?: string | null;
  price_tiers: Tier[];
  tax_rate: string;
  barcodes?: { id: string; barcode: string }[];
};

type CartLine = {
  key: string;
  product_id: string;
  product_name: string;
  base_unit: string;
  tier: Tier;
  price_type: PriceType;
  quantity: number;
  base_qty: number;
  unit_price: number;
  line_total: number;
  discount_amount: number;
  discount: DiscountDraft | null;
  minimum_wholesale_quantity?: string | null;
  max_stock: number;
  tax_rate: number;
};

type LockInfo = {
  code: string;
  message: string;
};

function getApplicablePrice(tier: Tier, priceType: PriceType, quantity: number) {
  const basePrice = priceType === "WHOLESALE"
    ? Number(tier.wholesale_price ?? tier.price)
    : Number(tier.price);
  const matchingBreaks = (tier.quantity_price_tiers || [])
    .filter((priceBreak) => priceBreak.price_type === priceType && Number(priceBreak.minimum_quantity) <= quantity)
    .sort((left, right) => Number(left.minimum_quantity) - Number(right.minimum_quantity));
  const selectedBreak = matchingBreaks[matchingBreaks.length - 1];

  return {
    unitPrice: selectedBreak ? Number(selectedBreak.unit_price) : basePrice,
    minimumQuantity: selectedBreak ? Number(selectedBreak.minimum_quantity) : null,
  };
}

function discountAmount(gross: number, discount: DiscountDraft | null) {
  if (!discount || Number(discount.value) <= 0) return 0;
  const requested = discount.type === "PERCENTAGE"
    ? gross * Number(discount.value) / 100
    : Number(discount.value);
  return Math.min(gross, Math.max(0, requested));
}

const LOCKED_STATES = ["LOCKED", "CANCELLED", "TRIAL_EXPIRED"];

function lockMessageFor(state: string): string {
  if (state === "TRIAL_EXPIRED") {
    return "Your free trial has expired. Sales are disabled until you renew.";
  }
  if (state === "CANCELLED") {
    return "Subscription cancelled. Contact support to reactivate.";
  }
  return "Subscription locked. Renew to continue selling.";
}

export default function POSPage() {
  const { user } = useAuthStore();
  const barcodeMode = user?.barcode_mode === true;

  const { data: productData, isLoading } = useCachedFetch<Product[]>(
    `products-${user?.branch_id || "no-branch"}-${user?.organization_id || "no-org"}`,
    "/products"
  );
  const products = productData ?? [];
  const [search, setSearch] = useState("");
  const [cart, setCart] = useState<CartLine[]>([]);
  const [isMobileCartOpen, setIsMobileCartOpen] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [scanSuccess, setScanSuccess] = useState<string | null>(null);
  const searchInputRef = useRef<HTMLInputElement>(null);
  const [isCheckoutOpen, setIsCheckoutOpen] = useState(false);

  const [selectedProduct, setSelectedProduct] = useState<Product | null>(null);

  const [isHeldDrawerOpen, setIsHeldDrawerOpen] = useState(false);
  const [heldCount, setHeldCount] = useState(0);
  const [activeHoldId, setActiveHoldId] = useState<string | null>(null);

  const [lockedInfo, setLockedInfo] = useState<LockInfo | null>(null);

  // Daily Session State
  const [activeSession, setActiveSession] = useState<any>(null);

  // Phase 4B: Cashier Shift state
  const [currentShift, setCurrentShift] = useState<CashierShift | null>(null);
  const [shiftExpected, setShiftExpected] = useState<string | null>(null);
  const [shiftLoading, setShiftLoading] = useState(true);
  const [showOpenShiftModal, setShowOpenShiftModal] = useState(false);
  const [showCloseShiftModal, setShowCloseShiftModal] = useState(false);

  const refreshShift = useCallback(async () => {
    if (!user?.branch_id) {
      setCurrentShift(null);
      setShiftExpected(null);
      setShiftLoading(false);
      return;
    }
    setShiftLoading(true);
    try {
      const res = await getCurrentShift(user.branch_id);
      setCurrentShift(res.shift);
      setShiftExpected(res.expected_cash);
    } catch {
      setCurrentShift(null);
      setShiftExpected(null);
    } finally {
      setShiftLoading(false);
    }
  }, [user?.branch_id]);

  useEffect(() => {
    api.get("/pos/held")
      .then((res) => setHeldCount(res.data.length))
      .catch(() => { });
  }, []);

  useEffect(() => {
    api.get("/subscriptions/status")
      .then((r) => {
        const state = r.data?.state;
        if (state && LOCKED_STATES.includes(state)) {
          setLockedInfo({ code: state, message: lockMessageFor(state) });
        }
      })
      .catch(() => { });
  }, []);

  // Fetch Daily Session
  useEffect(() => {
    if (!user?.branch_id) return;
    api.get(`/daily-sessions/current?branch_id=${user.branch_id}`)
      .then(res => setActiveSession(res.data))
      .catch(() => setActiveSession(null));
  }, [user?.branch_id]);

  // Fetch Shift on mount + when session changes
  useEffect(() => {
    refreshShift();
  }, [refreshShift, activeSession?.id]);

  useEffect(() => {
    const handler = (e: any) => {
      setLockedInfo({ code: e.detail.code, message: e.detail.message });
    };
    window.addEventListener("ajx:subscription-locked", handler);
    return () => window.removeEventListener("ajx:subscription-locked", handler);
  }, []);

  useEffect(() => {
    searchInputRef.current?.focus();
  }, []);

  useEffect(() => {
    if (error) {
      const t = setTimeout(() => setError(null), 4000);
      return () => clearTimeout(t);
    }
  }, [error]);

  useEffect(() => {
    if (scanSuccess) {
      const t = setTimeout(() => setScanSuccess(null), 2000);
      return () => clearTimeout(t);
    }
  }, [scanSuccess]);

  const filteredProducts = products.filter((p) => {
    const term = search.toLowerCase();
    if (!term) return true;
    if (p.name.toLowerCase().includes(term)) return true;
    if (p.sku.toLowerCase().includes(term)) return true;
    if ((p.barcodes || []).some((b) => b.barcode.toLowerCase().includes(term))) return true;
    return false;
  });

  const repriceLine = (line: CartLine): CartLine => {
    const base_qty = line.quantity * Number(line.tier.base_unit_quantity);
    const { unitPrice } = getApplicablePrice(line.tier, line.price_type, line.quantity);
    const gross = line.quantity * unitPrice;
    const lineDiscount = discountAmount(gross, line.discount);
    return {
      ...line,
      base_qty,
      unit_price: unitPrice,
      line_total: gross - lineDiscount,
      discount_amount: lineDiscount,
    };
  };

  const addToCart = (product: Product, tier: Tier, quantity: number, priceType: PriceType) => {
    if (lockedInfo) {
      setError(lockedInfo.message);
      return;
    }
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
      (l) => l.product_id === product.id && l.tier.id === tier.id && l.price_type === priceType && l.discount === null
    );

    if (existingIdx >= 0) {
      const newCart = [...cart];
      newCart[existingIdx] = repriceLine({
        ...newCart[existingIdx],
        quantity: newCart[existingIdx].quantity + quantity,
      });
      setCart(newCart);
    } else {
      setCart((current) => [
        ...current,
        repriceLine({
          key: `${product.id}-${tier.id}-${priceType}-${Date.now()}`,
          product_id: product.id,
          product_name: product.name,
          base_unit: product.base_unit,
          tier,
          price_type: priceType,
          quantity,
          base_qty,
          unit_price: 0,
          line_total: 0,
          discount_amount: 0,
          discount: null,
          minimum_wholesale_quantity: product.minimum_wholesale_quantity,
          max_stock: Number(product.stock_quantity_base_units),
          tax_rate: Number(product.tax_rate) || 0,
        }),
      ]);
    }
    setSearch("");
    setIsMobileCartOpen(false);
    searchInputRef.current?.focus();
  };

  const handleProductClick = (product: Product) => {
    if (lockedInfo) {
      setError(lockedInfo.message);
      return;
    }
    if (Number(product.stock_quantity_base_units) <= 0) return;

    if (product.price_tiers.length === 1) {
      addToCart(product, product.price_tiers[0], 1, "RETAIL");
    } else {
      setSelectedProduct(product);
    }
  };

  const handleBarcodeScan = async (scannedCode: string) => {
    const code = scannedCode.trim();
    if (!code) return;

    try {
      const res = await api.get(`/pos/scan/${encodeURIComponent(code)}`);
      const data = res.data;
      if (data.product_id) {
        const product = products.find((p) => p.id === data.product_id);
        if (product) {
          const defaultTier = product.price_tiers.find((t) => t.is_default) || product.price_tiers[0];
          if (defaultTier) {
            addToCart(product, defaultTier, 1, "RETAIL");
            setScanSuccess(`✓ ${data.name} added`);
            setSearch("");
            return;
          }
        }
      }
    } catch (err: any) {
      if (err.response?.status !== 404) {
        setError(extractErrorMessage(err, "Scan failed"));
        return;
      }
    }

    const localMatch = products.find((p) =>
      (p.barcodes || []).some((b) => b.barcode === code)
    );
    if (localMatch) {
      handleProductClick(localMatch);
      setSearch("");
      return;
    }

    const skuMatch = products.find((p) => p.sku.toLowerCase() === code.toLowerCase());
    if (skuMatch) {
      handleProductClick(skuMatch);
      setSearch("");
      return;
    }

    const nameMatch = products.find((p) => p.name.toLowerCase() === code.toLowerCase());
    if (nameMatch) {
      handleProductClick(nameMatch);
      setSearch("");
      return;
    }

    setError(`Barcode "${code}" not found`);
  };

  const handleSearchKeyDown = (e: React.KeyboardEvent<HTMLInputElement>) => {
    if (e.key === "Enter") {
      e.preventDefault();
      const term = search.trim();
      if (!term) return;

      if (barcodeMode) {
        handleBarcodeScan(term);
      } else {
        if (filteredProducts.length === 1) {
          handleProductClick(filteredProducts[0]);
        }
      }
    }
  };

  const handleSelectTier = (tier: Tier, selectedPriceType: PriceType) => {
    if (selectedProduct) {
      addToCart(selectedProduct, tier, 1, selectedPriceType);
      setSelectedProduct(null);
    }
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
          ? repriceLine({ ...l, quantity: newQty })
          : l
      )
    );
  };

  const updateDiscount = (key: string, discount: DiscountDraft | null) => {
    setCart((current) => current.map((line) => line.key === key
      ? repriceLine({ ...line, discount })
      : line));
  };

  const handleHoldCart = async () => {
    if (lockedInfo) {
      setError(lockedInfo.message);
      return;
    }
    if (cart.length === 0) return;
    const note = window.prompt("Optional note for held order:");
    if (note === null) return;

    try {
      await api.post("/pos/held", {
        cart_session_id: activeHoldId || "pos-session-" + Date.now(),
        price_type: cart[0]?.price_type || "RETAIL",
        note: note || undefined,
        items: cart.map(item => ({
          product_id: item.product_id,
          tier_id: item.tier.id,
          quantity: item.quantity,
        }))
      });
      setCart([]);
      setIsMobileCartOpen(false);
      setHeldCount((c) => c + 1);
    } catch (err: any) {
      setError(extractErrorMessage(err, "Failed to hold order"));
    }
  };

  const subtotal = cart.reduce((s, l) => s + Number(l.line_total), 0);
  const tax = cart.reduce((s, l) => s + (Number(l.line_total) * Number(l.tax_rate)), 0);
  const total = subtotal + tax;

  const wholesaleMinimumMissing = cart.some((line) =>
    line.price_type === "WHOLESALE" && line.minimum_wholesale_quantity && line.base_qty < Number(line.minimum_wholesale_quantity)
  );

  const uniqueRates = Array.from(new Set(cart.map((l) => l.tax_rate)));
  let taxLabel = "Tax";
  if (uniqueRates.length === 1 && uniqueRates[0] > 0) {
    taxLabel = `Tax (${(uniqueRates[0] * 100).toFixed(0)}%)`;
  } else if (uniqueRates.length > 1) {
    taxLabel = "Tax (Mixed)";
  }

  const checkoutDisabled = cart.length === 0 || wholesaleMinimumMissing || !!lockedInfo;
  const holdDisabled = cart.length === 0 || !!lockedInfo;

  const handleCheckoutClick = () => {
    if (lockedInfo) {
      setError(lockedInfo.message);
      return;
    }
    if (!activeSession) {
      setError("No active Daily Session. Please go to Daily Reports and open a session first.");
      return;
    }
    if (!currentShift) {
      setShowOpenShiftModal(true);
      return;
    }
    setIsMobileCartOpen(false);
    setIsCheckoutOpen(true);
  };

  return (
    <>
      {lockedInfo && (
        <div className="bg-red-50 border-b-2 border-red-200 px-4 py-3 flex items-center gap-3">
          <Lock size={18} className="text-red-600 flex-shrink-0" />
          <div className="flex-1">
            <p className="text-sm font-semibold text-red-800">Read-only mode</p>
            <p className="text-xs text-red-700">{lockedInfo.message}</p>
          </div>
        </div>
      )}

      {barcodeMode && (
        <div className="bg-emerald-50 border-b border-emerald-200 px-4 py-2 flex items-center gap-2 text-emerald-800">
          <Barcode size={16} />
          <span className="text-xs font-bold uppercase tracking-widest">
            Barcode Mode Active
          </span>
          <span className="text-xs text-emerald-600">
            — Scan a barcode to add items. Or type to search by name/SKU.
          </span>
        </div>
      )}

      {scanSuccess && (
        <div className="fixed top-20 left-1/2 -translate-x-1/2 z-[70] bg-emerald-600 text-white px-6 py-3 rounded-xl shadow-2xl text-sm font-bold flex items-center gap-2 animate-in fade-in">
          {scanSuccess}
        </div>
      )}

      <div className="ajx-pos-shell">
        <div className="ajx-pos-products">
          <div className="ajx-pos-search">
            {barcodeMode ? <Barcode size={20} /> : <Search size={20} />}
            <input
              ref={searchInputRef}
              type="text"
              placeholder={barcodeMode ? "Scan barcode or type product name..." : "Search products..."}
              value={search}
              onChange={(e) => setSearch(e.target.value)}
              onKeyDown={handleSearchKeyDown}
              disabled={!!lockedInfo}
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
                const displayPrice = defaultTier ? getApplicablePrice(defaultTier, "RETAIL", 1).unitPrice : 0;
                const bulkTier = product.price_tiers.find(t => Number(t.base_unit_quantity) > 1);
                const bulkStock = bulkTier ? Math.floor(Number(product.stock_quantity_base_units) / Number(bulkTier.base_unit_quantity)) : 0;

                return (
                  <div
                    key={product.id}
                    className={`ajx-pos-card ${isOutOfStock ? "out-of-stock" : ""} ${lockedInfo ? "locked" : ""}`}
                    onClick={() => handleProductClick(product)}
                    style={lockedInfo ? { opacity: 0.55, cursor: "not-allowed" } : undefined}
                  >
                    <div className="ajx-pos-card-header">
                      <div>
                        <div className="ajx-pos-card-name">{product.name}</div>
                        <div className="ajx-pos-card-sku">{product.sku}</div>
                      </div>
                      <div className="ajx-pos-card-price">
                        <div className="ajx-pos-card-price-value">
                          KES {displayPrice.toLocaleString()}
                        </div>
                        <div className="ajx-pos-card-price-tier">
                          /{defaultTier?.tier_name || "unit"}
                        </div>
                      </div>
                    </div>
                    <div className="ajx-pos-card-footer flex flex-col gap-1">
                      <span className={`ajx-pos-card-stock ${isLowStock || isOutOfStock ? "low" : ""}`}>
                        Stock: {Number(product.stock_quantity_base_units).toFixed(2)} {product.base_unit}
                      </span>
                      {bulkTier && Number(bulkTier.base_unit_quantity) > 1 && (
                        <span className="text-[10px] text-slate-500 font-medium bg-slate-100 inline-block px-1.5 py-0.5 rounded w-fit">
                          ({bulkStock} {bulkTier.tier_name}s remaining)
                        </span>
                      )}
                      <span className="ajx-pos-card-tiers mt-1">
                        {product.price_tiers.length} tier{product.price_tiers.length !== 1 ? "s" : ""}
                      </span>
                    </div>
                  </div>
                );
              })}
            {!isLoading && filteredProducts.length === 0 && (
              <div style={{ gridColumn: "1 / -1", textAlign: "center", padding: "2rem", color: "#94a3b8" }}>
                {search ? `No products match "${search}"` : "No products available in this branch"}
              </div>
            )}
          </div>
        </div>

        <button
          type="button"
          className="ajx-pos-mobile-cart-trigger"
          onClick={() => setIsMobileCartOpen(true)}
          aria-label={`Open cart with ${cart.length} items`}
        >
          <span className="ajx-pos-mobile-cart-trigger-icon">
            <ShoppingCart size={20} />
            {cart.length > 0 && <span className="ajx-pos-mobile-cart-count">{cart.length}</span>}
          </span>
          <span className="ajx-pos-mobile-cart-label">
            {cart.length === 0 ? "View cart" : `${cart.length} item${cart.length !== 1 ? "s" : ""}`}
          </span>
          <strong>KES {total.toLocaleString(undefined, { minimumFractionDigits: 2 })}</strong>
        </button>

        {isMobileCartOpen && (
          <button
            type="button"
            className="ajx-pos-cart-backdrop"
            aria-label="Close cart"
            onClick={() => setIsMobileCartOpen(false)}
          />
        )}

        <div className={`ajx-pos-cart ${isMobileCartOpen ? "is-mobile-open" : ""}`}>
          {/* Shift Status Bar */}
          {!shiftLoading && activeSession && (
            <div
              className={`px-4 py-2 border-b flex items-center justify-between text-xs font-medium ${currentShift
                ? "bg-green-50 border-green-200 text-green-800"
                : "bg-amber-50 border-amber-200 text-amber-800"
                }`}
            >
              {currentShift ? (
                <>
                  <div className="flex items-center gap-2">
                    <span className="w-2 h-2 rounded-full bg-green-600 animate-pulse" />
                    <Wallet size={14} />
                    <span>
                      Shift open · Opening KES{" "}
                      {Number(currentShift.opening_cash).toLocaleString()}
                    </span>
                  </div>
                  <button
                    onClick={() => setShowCloseShiftModal(true)}
                    className="text-xs font-bold px-2 py-1 rounded bg-white border border-green-300 hover:bg-green-100 flex items-center gap-1"
                  >
                    <LogOut size={12} /> Close Shift
                  </button>
                </>
              ) : (
                <>
                  <div className="flex items-center gap-2">
                    <AlertCircle size={14} />
                    <span>No shift open — you must open a shift before selling.</span>
                  </div>
                  <button
                    onClick={() => setShowOpenShiftModal(true)}
                    className="text-xs font-bold px-2 py-1 rounded bg-amber-600 text-white hover:bg-amber-700 flex items-center gap-1"
                  >
                    <Wallet size={12} /> Open Shift
                  </button>
                </>
              )}
            </div>
          )}

          <div className="ajx-pos-cart-header">
            <div className="ajx-pos-cart-title">
              <ShoppingCart size={20} color="#2563eb" />
              Cart ({cart.length})
            </div>
            <button
              type="button"
              className="ajx-pos-cart-mobile-close"
              onClick={() => setIsMobileCartOpen(false)}
              aria-label="Close cart"
            >
              <X size={21} />
            </button>
            {cart.length > 0 && (
              <button
                className="ajx-pos-cart-clear"
                onClick={() => { setCart([]); setActiveHoldId(null); }}
              >
                Clear all
              </button>
            )}
          </div>

          <div className="ajx-pos-cart-lines">
            {cart.length === 0 ? (
              <div className="ajx-pos-cart-empty">
                {lockedInfo ? <Lock size={48} /> : <ShoppingCart size={48} />}
                <p style={{ fontSize: "0.875rem" }}>
                  {lockedInfo ? "Sales are disabled" : "Cart is empty"}
                </p>
                <p style={{ fontSize: "0.75rem", marginTop: "0.25rem" }}>
                  {lockedInfo ? lockedInfo.message : barcodeMode ? "Scan a product to begin" : "Click a product to add it"}
                </p>
              </div>
            ) : (
              cart.map((line) => (
                <div key={line.key} className="ajx-pos-line">
                  <div className="ajx-pos-line-header">
                    <div>
                      <div className="ajx-pos-line-name">{line.product_name}</div>
                      <div className="ajx-pos-line-tier flex items-center gap-1">
                        <span className={`px-1.5 py-0.5 rounded text-[10px] font-bold ${line.price_type === "WHOLESALE" ? "bg-blue-100 text-blue-700" : "bg-slate-100 text-slate-600"
                          }`}>
                          {line.price_type}
                        </span>
                        · KES {Number(line.unit_price).toLocaleString(undefined, { minimumFractionDigits: 2 })} / {line.tier.tier_name}
                      </div>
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
                      KES {Number(line.line_total).toLocaleString(undefined, { minimumFractionDigits: 2 })}
                    </div>
                  </div>
                  <div className="ajx-pos-line-base">
                    ({Number(line.base_qty).toFixed(2)} {line.base_unit} total)
                  </div>

                  {line.price_type === "WHOLESALE" && line.minimum_wholesale_quantity && line.base_qty < Number(line.minimum_wholesale_quantity) && (
                    <p className="text-xs text-red-600">Wholesale minimum: {line.minimum_wholesale_quantity} {line.base_unit}</p>
                  )}

                  {line.tier.quantity_price_tiers?.some((priceBreak) => priceBreak.price_type === line.price_type && Number(priceBreak.minimum_quantity) <= line.quantity) && (
                    <p className="text-xs text-green-700">Quantity price applied at {getApplicablePrice(line.tier, line.price_type, line.quantity).minimumQuantity} {line.tier.tier_name}</p>
                  )}
                  <div className="mt-2 flex gap-2">
                    <select
                      aria-label={`Discount type for ${line.product_name}`}
                      value={line.discount?.type || ""}
                      onChange={(event) => updateDiscount(line.key, event.target.value
                        ? { type: event.target.value as DiscountType, value: "" }
                        : null)}
                      className="rounded border border-slate-300 px-2 py-1 text-xs"
                    >
                      <option value="">No discount</option>
                      <option value="FIXED">Fixed discount</option>
                      <option value="PERCENTAGE">Percentage discount</option>
                    </select>
                    {line.discount && (
                      <input
                        aria-label={`Discount value for ${line.product_name}`}
                        type="number"
                        min="0"
                        max={line.discount.type === "PERCENTAGE" ? "100" : undefined}
                        step="0.01"
                        value={line.discount.value}
                        onChange={(event) => updateDiscount(line.key, { ...line.discount!, value: event.target.value })}
                        placeholder={line.discount.type === "PERCENTAGE" ? "%" : "KES"}
                        className="w-24 rounded border border-slate-300 px-2 py-1 text-xs"
                      />
                    )}
                  </div>
                  {line.discount_amount > 0 && (
                    <div className="text-xs text-slate-500">Line discount: KES {Number(line.discount_amount).toFixed(2)}</div>
                  )}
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

            <div style={{ display: "flex", gap: "8px", marginTop: "12px" }}>
              <button
                className="ajx-pos-checkout-btn"
                style={{ flex: 1, backgroundColor: "#eab308", color: "#000", opacity: holdDisabled ? 0.5 : 1 }}
                disabled={holdDisabled}
                onClick={handleHoldCart}
                title={lockedInfo ? lockedInfo.message : undefined}
              >
                Hold Cart
              </button>
              <button
                className="ajx-pos-checkout-btn"
                style={{ flex: 2, opacity: checkoutDisabled ? 0.5 : 1 }}
                disabled={checkoutDisabled}
                onClick={handleCheckoutClick}
                title={lockedInfo ? lockedInfo.message : undefined}
              >
                {lockedInfo
                  ? "Sales Locked"
                  : `Checkout (${cart.length} item${cart.length !== 1 ? "s" : ""})`}
              </button>
            </div>

            <button
              className="mt-2 w-full rounded bg-slate-100 py-2 text-sm font-semibold text-slate-700 hover:bg-slate-200"
              onClick={() => setIsHeldDrawerOpen(true)}
            >
              View Held Orders ({heldCount})
            </button>
          </div>
        </div>
      </div>

      <TierSelectionModal
        isOpen={!!selectedProduct}
        onClose={() => setSelectedProduct(null)}
        product={selectedProduct}
        onSelectTier={handleSelectTier}
      />

      <CheckoutModal
        isOpen={isCheckoutOpen}
        onClose={() => setIsCheckoutOpen(false)}
        onSuccess={() => {
          setCart([]);
          setIsMobileCartOpen(false);
          setActiveHoldId(null);
          refreshShift(); // refresh expected cash after sale
          invalidateCache(`products-${user?.branch_id || "no-branch"}-${user?.organization_id || "no-org"}`);
          invalidateCache("dashboard-sales");
        }}
        cart={cart}
        priceType={cart[0]?.price_type || "RETAIL"}
        subtotal={subtotal}
        tax={tax}
        total={total}
        branchId={user?.branch_id || ""}
      />

      <HeldOrdersDrawer
        isOpen={isHeldDrawerOpen}
        onClose={() => setIsHeldDrawerOpen(false)}
        onResume={(heldOrder: HeldOrderDetail) => {
          const restoredCart: CartLine[] = heldOrder.lines.map((line) => {
            const product = products.find((p) => p.id === line.product_id);
            const tier = product?.price_tiers.find((t) => t.id === line.tier_id);

            return {
              key: `${line.product_id}-${line.tier_id}-${Date.now()}`,
              product_id: line.product_id,
              product_name: line.product_name,
              base_unit: product?.base_unit || "PCS",
              tier: tier || ({} as Tier),
              price_type: (heldOrder.price_type as PriceType) || "RETAIL",
              quantity: line.quantity,
              base_qty: line.quantity * Number(tier?.base_unit_quantity || 1),
              unit_price: Number(line.unit_price),
              line_total: Number(line.line_total),
              discount_amount: 0,
              discount: null,
              max_stock: Number(product?.stock_quantity_base_units || 0),
              tax_rate: Number(product?.tax_rate || 0),
            };
          });

          setCart(restoredCart);
          setIsMobileCartOpen(false);
          setActiveHoldId(heldOrder.order_id);
          setIsHeldDrawerOpen(false);
          setHeldCount((c) => Math.max(0, c - 1));
        }}
      />

      {/* Phase 4B: Shift modals */}
      {user?.branch_id && (
        <>
          <OpenShiftModal
            isOpen={showOpenShiftModal}
            onClose={() => setShowOpenShiftModal(false)}
            branchId={user.branch_id}
            onSuccess={async () => {
              await refreshShift();
              // After opening shift, immediately retry checkout
              if (cart.length > 0) {
                setIsCheckoutOpen(true);
              }
            }}
          />

          {currentShift && shiftExpected !== null && (
            <CloseShiftModal
              isOpen={showCloseShiftModal}
              onClose={() => setShowCloseShiftModal(false)}
              shift={currentShift}
              expectedCash={shiftExpected}
              onSuccess={async () => {
                await refreshShift();
                setCart([]);
              }}
            />
          )}
        </>
      )}
    </>
  );
}