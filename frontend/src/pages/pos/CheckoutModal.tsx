import { api, extractErrorMessage } from "@/lib/api";
import {
  CheckCircle2,
  Loader2,
  Plus,
  Printer,
  Smartphone,
  Trash2,
  User,
  Wallet,
  X,
} from "lucide-react";
import { useEffect, useState } from "react";
import MpesaStkModal from "../../components/MpesaStkModal";
import { useBranchMpesaChannels } from "../../lib/branchPaymentChannels";
import "./CheckoutModal.css";

// Type for the line items passed in from POSPage
type CartLine = {
  key: string;
  product_id: string;
  product_name: string;
  base_unit: string;
  tier: { id: string; tier_name: string; base_unit_quantity: string };
  price_type: "RETAIL" | "WHOLESALE";
  quantity: number;
  base_qty: number;
  unit_price: number;
  line_total: number;
  discount_amount: number;
  discount: { type: "FIXED" | "PERCENTAGE"; value: string } | null;
  minimum_wholesale_quantity?: string | null;
  max_stock: number;
  tax_rate: number;
};

interface CheckoutModalProps {
  isOpen: boolean;
  onClose: () => void;
  onSuccess: () => void;
  cart: CartLine[];
  priceType: "RETAIL" | "WHOLESALE";
  subtotal: number;
  tax: number;
  total: number;
  branchId: string;
}

type Customer = {
  id: string;
  name: string;
  credit_limit: string;
  store_credit_balance: string;
};

type MpesaMode = "STK" | "MANUAL";

type PaymentRow = {
  id: string;
  method: "CASH" | "MPESA" | "ON_ACCOUNT";
  amount: string;
  mpesaMode?: MpesaMode;
  mpesaReference?: string;
  mpesaPhone?: string;
};

type DiscountType = "FIXED" | "PERCENTAGE";

export default function CheckoutModal({
  isOpen,
  onClose,
  onSuccess,
  cart,
  priceType,
  subtotal,
  tax,
  branchId,
}: CheckoutModalProps) {
  const [isSubmitting, setIsSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [receipt, setReceipt] = useState<any>(null);

  const [customers, setCustomers] = useState<Customer[]>([]);
  const [selectedCustomerId, setSelectedCustomerId] = useState("");

  const [rows, setRows] = useState<PaymentRow[]>([
    { id: "row-1", method: "CASH", amount: "", mpesaMode: "STK" },
  ]);

  const [orderId, setOrderId] = useState<string | null>(null);
  const [orderStatus, setOrderStatus] = useState<string | null>(null);
  const [serverTotal, setServerTotal] = useState<number | null>(null);
  const [orderDiscountType, setOrderDiscountType] = useState<DiscountType | "">("");
  const [orderDiscountValue, setOrderDiscountValue] = useState("");
  const [managerEmail, setManagerEmail] = useState("");
  const [managerPassword, setManagerPassword] = useState("");

  // State for the STK Modal
  const [showStkModal, setShowStkModal] = useState(false);

  // Branch configured payment channels (shows active Till/Paybill/Pochi options info)
  const { channels: branchChannels } = useBranchMpesaChannels(branchId);
  const enabledMpesaChannels = branchChannels.filter(
    (c) => c.enabled && c.method === "MPESA"
  );

  useEffect(() => {
    if (isOpen) {
      api
        .get("/customers")
        .then((res) => setCustomers(Array.isArray(res.data) ? res.data : []))
        .catch(() => setCustomers([]));

      setRows([
        { id: `row-${Date.now()}`, method: "CASH", amount: "", mpesaMode: "STK" },
      ]);
      setSelectedCustomerId("");
      setError(null);
      setReceipt(null);
      setOrderId(null);
      setOrderStatus(null);
      setServerTotal(null);
      setOrderDiscountType("");
      setOrderDiscountValue("");
      setManagerEmail("");
      setManagerPassword("");
      setShowStkModal(false);
    }
  }, [isOpen]);

  if (!isOpen) return null;

  const selectedCustomer = customers.find((c) => c.id === selectedCustomerId);
  const customerBalance = selectedCustomer
    ? Number(selectedCustomer.store_credit_balance)
    : 0;
  const customerLimit = selectedCustomer
    ? Number(selectedCustomer.credit_limit)
    : 0;

  const orderDiscountValueNumber = Number(orderDiscountValue) || 0;

  const orderDiscountAmount =
    orderDiscountType === "PERCENTAGE"
      ? (subtotal * Math.min(100, orderDiscountValueNumber)) / 100
      : orderDiscountType === "FIXED"
        ? Math.min(subtotal, orderDiscountValueNumber)
        : 0;

  const estimatedSubtotal = Math.max(0, subtotal - orderDiscountAmount);
  const estimatedTax =
    subtotal > 0 ? (tax * estimatedSubtotal) / subtotal : tax;
  const estimatedTotal = estimatedSubtotal + estimatedTax;
  const amountDue = serverTotal ?? estimatedTotal;

  // --- MATH ---
  const cashTotal = rows
    .filter((r) => r.method === "CASH")
    .reduce((s, r) => s + (Number(r.amount) || 0), 0);

  const nonCashTotal = rows
    .filter((r) => r.method !== "CASH")
    .reduce((s, r) => s + (Number(r.amount) || 0), 0);

  const remainingForCash = Math.max(0, amountDue - nonCashTotal);
  const change = cashTotal > remainingForCash ? cashTotal - remainingForCash : 0;

  const isOverpayingNonCash = nonCashTotal > amountDue + 0.01;
  const totalProvided = nonCashTotal + cashTotal;
  const isUnderpaying = totalProvided < amountDue - 0.01;

  const totalAccount = rows
    .filter((r) => r.method === "ON_ACCOUNT")
    .reduce((s, r) => s + (Number(r.amount) || 0), 0);

  const stkRow = rows.find((row) => {
    if (row.method !== "MPESA") return false;
    const mode = row.mpesaMode || "STK";
    return mode === "STK";
  });

  const stkAmount = stkRow ? Number(stkRow.amount) || 0 : 0;

  const hasStkPhone = Boolean(
    stkRow &&
    stkRow.mpesaPhone?.trim() &&
    stkRow.mpesaPhone.trim().length >= 9
  );

  const newAccountBalance = customerBalance + totalAccount;
  const accountOverLimit = newAccountBalance > customerLimit && totalAccount > 0;

  // --- HELPERS ---
  const updateRow = (id: string, field: keyof PaymentRow, value: string) => {
    setRows((rs) =>
      rs.map((r) => (r.id === id ? { ...r, [field]: value } : r))
    );
  };

  const fillExactRemaining = (rowId: string) => {
    const otherTotal = rows
      .filter((r) => r.id !== rowId)
      .reduce((s, r) => s + (Number(r.amount) || 0), 0);
    const needed = Math.max(0, amountDue - otherTotal);
    updateRow(rowId, "amount", needed > 0 ? needed.toFixed(2) : "");
  };

  const addRow = () => {
    const usedMethods = rows.map((r) => r.method);
    let method: PaymentRow["method"] = "MPESA";
    if (usedMethods.includes("MPESA")) {
      method = usedMethods.includes("ON_ACCOUNT") ? "CASH" : "ON_ACCOUNT";
    }

    const remainingNow = amountDue - totalProvided;

    setRows([
      ...rows,
      {
        id: `row-${Date.now()}`,
        method,
        mpesaMode: "STK",
        amount: remainingNow > 0 ? remainingNow.toFixed(2) : "",
      },
    ]);
  };

  const removeRow = (id: string) => {
    if (rows.length <= 1) return;
    setRows((rs) => rs.filter((r) => r.id !== id));
  };

  const recordNonStkPayments = async (activeOrderId: string) => {
    for (const row of rows) {
      if (!row.amount || Number(row.amount) <= 0) continue;
      if (stkRow && row.id === stkRow.id) continue;

      if (row.method === "CASH") {
        await api.post(`/pos/orders/${activeOrderId}/pay`, {
          method: "CASH",
          amount: Number(row.amount).toString(),
          idempotency_key: `pay-${activeOrderId}-cash-${row.id}`,
        });
      } else if (row.method === "ON_ACCOUNT") {
        await api.post(`/pos/orders/${activeOrderId}/pay`, {
          method: "ON_ACCOUNT",
          amount: row.amount,
          idempotency_key: `pay-${activeOrderId}-credit-${row.id}`,
        });
      } else if (row.method === "MPESA" && row.mpesaReference?.trim()) {
        const ref = row.mpesaReference.trim().toUpperCase();
        await api.post(`/pos/orders/${activeOrderId}/pay`, {
          method: "MPESA",
          amount: row.amount,
          payment_reference: ref,
          idempotency_key: `mpesa-${ref}`,
        });
      }
    }
  };

  // --- CHECKOUT ---
  const handleCheckout = async () => {
    if (orderStatus === "PENDING_APPROVAL") {
      setError("A manager must approve this discount before payment.");
      return;
    }

    if (isUnderpaying) {
      setError("Payment provided is less than total.");
      return;
    }

    if (rows.some((r) => r.method === "ON_ACCOUNT") && !selectedCustomerId) {
      setError("Please select a customer for the 'Credit' payment.");
      return;
    }

    if (isOverpayingNonCash) {
      setError("Overpayment is only allowed with Cash.");
      return;
    }

    if (accountOverLimit) {
      setError("Customer credit limit exceeded.");
      return;
    }

    for (const row of rows) {
      if (row.method !== "MPESA") continue;
      const mode = row.mpesaMode || "STK";
      if (mode === "MANUAL") {
        if (!row.mpesaReference || row.mpesaReference.trim().length !== 10) {
          setError("Enter a valid 10-character M-Pesa confirmation code.");
          return;
        }
      } else {
        if (!row.mpesaPhone || row.mpesaPhone.trim().length < 9) {
          setError("Enter the customer's M-Pesa phone number for STK Push.");
          return;
        }
        if (Number(row.amount) <= 0) {
          setError("Enter the M-Pesa amount to charge via STK Push.");
          return;
        }
      }
    }

    setError(null);
    setIsSubmitting(true);

    try {
      let activeOrderId = orderId;
      let activeTotal = serverTotal ?? estimatedTotal;
      let activeStatus = orderStatus;

      if (!activeOrderId) {
        const checkoutItems = cart.map((line) => ({
          product_id: line.product_id,
          tier_id: line.tier.id,
          quantity: line.quantity,
          price_type: line.price_type,
          ...(line.discount && Number(line.discount.value) > 0
            ? { discount: line.discount }
            : {}),
        }));

        const checkoutRes = await api.post("/pos/checkout", {
          cart_session_id: `sess-${Date.now()}`,
          customer_id: selectedCustomerId || null,
          price_type: priceType,
          order_discount:
            orderDiscountType && orderDiscountValueNumber > 0
              ? {
                type: orderDiscountType,
                value: orderDiscountValueNumber.toString(),
              }
              : null,
          items: checkoutItems,
        });

        activeOrderId = checkoutRes.data.order_id;
        activeTotal = Number(checkoutRes.data.total);
        activeStatus = checkoutRes.data.status;

        setOrderId(activeOrderId);
        setServerTotal(activeTotal);
        setOrderStatus(activeStatus);

        if (activeStatus === "PENDING_APPROVAL") {
          setError(
            "Discount approval is required before this order can be paid."
          );
          setIsSubmitting(false);
          return;
        }
      }

      if (activeStatus === "PENDING_APPROVAL") {
        setIsSubmitting(false);
        return;
      }

      if (totalProvided < activeTotal - 0.01) {
        setError(
          `Server-calculated total is KES ${activeTotal.toFixed(2)}. Update the payment amounts.`
        );
        setIsSubmitting(false);
        return;
      }

      if (nonCashTotal > activeTotal + 0.01) {
        setError("Overpayment is only allowed with Cash.");
        setIsSubmitting(false);
        return;
      }

      if (!activeOrderId) {
        setError("Checkout did not return an order ID. Please retry.");
        setIsSubmitting(false);
        return;
      }

      if (stkRow && hasStkPhone) {
        setShowStkModal(true);
        setIsSubmitting(false);
        return;
      }

      await recordNonStkPayments(activeOrderId);
      const receiptRes = await api.get(`/pos/orders/${activeOrderId}/receipt`);
      setReceipt(receiptRes.data);
    } catch (err: any) {
      setError(extractErrorMessage(err, "Checkout failed"));
    } finally {
      setIsSubmitting(false);
    }
  };

  const handleApproveDiscount = async () => {
    if (!orderId) return;

    setError(null);
    setIsSubmitting(true);

    try {
      const response = await api.post(
        `/pos/orders/${orderId}/approve-discount`,
        {
          manager_email: managerEmail,
          manager_password: managerPassword,
        }
      );

      setServerTotal(Number(response.data.total));
      setOrderStatus(response.data.status);
      setManagerPassword("");
    } catch (err: any) {
      setError(extractErrorMessage(err, "Discount approval failed"));
    } finally {
      setIsSubmitting(false);
    }
  };

  const handleClose = async () => {
    if (
      orderId &&
      ["PENDING_APPROVAL", "PENDING_PAYMENT"].includes(orderStatus || "")
    ) {
      try {
        await api.post(`/pos/orders/${orderId}/cancel`);
      } catch (err: any) {
        setError(extractErrorMessage(err, "Order could not be cancelled"));
        return;
      }
    }

    onClose();
  };

  const handleCloseReceipt = () => {
    setReceipt(null);
    onSuccess();
    onClose();
  };

  // ============================================================
  // RECEIPT VIEW
  // ============================================================
  if (receipt) {
    return (
      <div className="ajx-checkout-overlay">
        <div
          className={`ajx-receipt ${receipt.paper_size === "A4"
            ? "ajx-receipt-a4"
            : "ajx-receipt-thermal"
            }`}
        >
          <div className="ajx-receipt-header">
            <CheckCircle2 size={48} />
            <h2>Payment Successful</h2>
            <p>{receipt.order_code}</p>
          </div>

          <div className="ajx-receipt-body">
            <div className="ajx-receipt-org">
              {receipt.header_text && (
                <p className="ajx-receipt-custom-header">
                  {receipt.header_text}
                </p>
              )}

              <h3>{receipt.organization_name}</h3>
              <p>{receipt.branch_name} Branch</p>

              {receipt.organization_phone && (
                <p className="ajx-receipt-small">
                  Tel: {receipt.organization_phone}
                </p>
              )}

              {receipt.organization_address && (
                <p className="ajx-receipt-small">
                  {receipt.organization_address}
                </p>
              )}

              {receipt.organization_tax_pin && receipt.show_tax_pin && (
                <p className="ajx-receipt-small">
                  PIN: {receipt.organization_tax_pin}
                </p>
              )}
            </div>

            <div className="ajx-receipt-meta">
              {receipt.show_cashier_name && (
                <span>Cashier: {receipt.cashier_name}</span>
              )}

              <span>
                {new Date(receipt.created_at).toLocaleString("en-KE", {
                  day: "2-digit",
                  month: "short",
                  year: "numeric",
                  hour: "2-digit",
                  minute: "2-digit",
                })}
              </span>
            </div>

            <div className="ajx-receipt-lines">
              {receipt.lines.map((line: any, i: number) => (
                <div key={i} className="ajx-receipt-line">
                  <div>
                    <span>
                      {Number(line.quantity)} × {line.product_name}
                    </span>

                    <div className="ajx-receipt-item-meta">
                      {line.price_type} · KES{" "}
                      {Number(line.final_unit_price).toLocaleString(undefined, {
                        minimumFractionDigits: 2,
                      })}{" "}
                      / {line.tier_name}
                    </div>

                    {Number(line.discount_amount) > 0 && (
                      <div className="ajx-receipt-item-meta">
                        Was KES{" "}
                        {Number(line.original_unit_price).toLocaleString(
                          undefined,
                          { minimumFractionDigits: 2 }
                        )}{" "}
                        · discount KES{" "}
                        {Number(line.discount_amount).toLocaleString()}
                      </div>
                    )}
                  </div>

                  <span>KES {Number(line.line_total).toLocaleString()}</span>
                </div>
              ))}
            </div>

            <div className="ajx-receipt-totals">
              <div className="ajx-receipt-totals-row">
                <span>Subtotal</span>
                <span>KES {Number(receipt.subtotal).toLocaleString()}</span>
              </div>

              {Number(receipt.discount_total) > 0 && (
                <div className="ajx-receipt-totals-row">
                  <span>Discount</span>
                  <span>
                    - KES {Number(receipt.discount_total).toLocaleString()}
                  </span>
                </div>
              )}

              <div className="ajx-receipt-totals-row">
                <span>Tax</span>
                <span>KES {Number(receipt.tax_total).toLocaleString()}</span>
              </div>

              <div className="ajx-receipt-totals-row grand">
                <span>Total</span>
                <span>KES {Number(receipt.total).toLocaleString()}</span>
              </div>
            </div>

            <div className="ajx-receipt-payment">
              <div className="ajx-receipt-payment-row paid">
                <span>Paid ({receipt.payment_method})</span>
                <span>KES {Number(receipt.paid).toLocaleString()}</span>
              </div>

              {receipt.payment_reference && (
                <div className="ajx-receipt-payment-row ajx-receipt-reference">
                  <span>Ref</span>
                  <span>{receipt.payment_reference}</span>
                </div>
              )}

              {Number(receipt.change) > 0 && (
                <div className="ajx-receipt-payment-row change">
                  <span>Change</span>
                  <span>KES {Number(receipt.change).toLocaleString()}</span>
                </div>
              )}

              {Number(receipt.credit_charged) > 0 && (
                <div className="ajx-receipt-payment-row">
                  <span>Charged to account</span>
                  <span>
                    KES {Number(receipt.credit_charged).toLocaleString()}
                  </span>
                </div>
              )}
            </div>

            {receipt.footer_text && (
              <div className="ajx-receipt-footer">{receipt.footer_text}</div>
            )}
          </div>

          <div className="ajx-receipt-actions">
            <button
              onClick={() => window.print()}
              className="ajx-btn ajx-btn-secondary"
            >
              <Printer size={16} /> Print
            </button>

            <button
              onClick={handleCloseReceipt}
              className="ajx-btn ajx-btn-primary"
            >
              Next Sale
            </button>
          </div>
        </div>
      </div>
    );
  }

  // ============================================================
  // MAIN CHECKOUT VIEW
  // ============================================================
  return (
    <>
      <div className="ajx-checkout-overlay">
        <div className="ajx-checkout">
          <div className="ajx-checkout-header">
            <h2 className="ajx-checkout-title">Checkout</h2>

            <button
              type="button"
              onClick={handleClose}
              className="ajx-checkout-close"
              aria-label="Close checkout"
            >
              <X size={20} />
            </button>
          </div>

          <div className="ajx-checkout-body">
            {error && <div className="ajx-pos-error">{error}</div>}

            <div className="ajx-total-display">
              <div className="ajx-total-label">
                {serverTotal === null
                  ? "Estimated total"
                  : "Server-calculated total"}
              </div>

              <div className="ajx-total-value">
                KES{" "}
                {amountDue.toLocaleString(undefined, {
                  minimumFractionDigits: 2,
                })}
              </div>
            </div>

            {!orderId && (
              <div className="ajx-field">
                <label>Order discount</label>

                <div className="ajx-discount-controls">
                  <select
                    value={orderDiscountType}
                    onChange={(event) =>
                      setOrderDiscountType(
                        event.target.value as DiscountType | ""
                      )
                    }
                    className="ajx-discount-type"
                  >
                    <option value="">No order discount</option>
                    <option value="FIXED">Fixed amount</option>
                    <option value="PERCENTAGE">Percentage</option>
                  </select>

                  {orderDiscountType && (
                    <input
                      type="number"
                      min="0"
                      max={
                        orderDiscountType === "PERCENTAGE" ? "100" : undefined
                      }
                      step="0.01"
                      value={orderDiscountValue}
                      onChange={(event) =>
                        setOrderDiscountValue(event.target.value)
                      }
                      placeholder={
                        orderDiscountType === "PERCENTAGE" ? "%" : "KES"
                      }
                    />
                  )}
                </div>

                {orderDiscountAmount > 0 && (
                  <span className="ajx-field-hint">
                    Estimated order discount: KES{" "}
                    {orderDiscountAmount.toFixed(2)}
                  </span>
                )}
              </div>
            )}

            <div className="ajx-field">
              <label className="ajx-customer-label">
                <User size={14} />
                Customer
              </label>

              <select
                value={selectedCustomerId}
                onChange={(e) => setSelectedCustomerId(e.target.value)}
                disabled={Boolean(orderId)}
              >
                <option value="">Walk-in customer (no customer)</option>

                {customers.map((c) => (
                  <option key={c.id} value={c.id}>
                    {c.name} — owed{" "}
                    {Number(c.store_credit_balance).toLocaleString()} / limit{" "}
                    {Number(c.credit_limit).toLocaleString()}
                  </option>
                ))}
              </select>
            </div>

            {orderStatus === "PENDING_APPROVAL" && (
              <div className="ajx-approval-panel">
                <div className="ajx-approval-title">
                  Manager approval required
                </div>

                <p className="ajx-approval-description">
                  Payment is blocked until an owner or manager approves this discount.
                </p>

                <div className="ajx-field">
                  <label htmlFor="discount-manager-email">Approver email</label>
                  <input
                    id="discount-manager-email"
                    type="email"
                    value={managerEmail}
                    onChange={(event) => setManagerEmail(event.target.value)}
                    autoComplete="username"
                  />
                </div>

                <div className="ajx-field">
                  <label htmlFor="discount-manager-password">
                    Approver password
                  </label>
                  <input
                    id="discount-manager-password"
                    type="password"
                    value={managerPassword}
                    onChange={(event) => setManagerPassword(event.target.value)}
                    autoComplete="current-password"
                  />
                </div>

                <button
                  type="button"
                  className="ajx-btn ajx-btn-primary"
                  onClick={handleApproveDiscount}
                  disabled={isSubmitting || !managerEmail || !managerPassword}
                >
                  {isSubmitting ? (
                    <Loader2 size={18} className="animate-spin" />
                  ) : (
                    "Approve discount"
                  )}
                </button>
              </div>
            )}

            {orderStatus !== "PENDING_APPROVAL" && (
              <div className="ajx-split-container">
                {rows.map((row) => {
                  const isMpesa = row.method === "MPESA";
                  const mode = row.mpesaMode || "STK";

                  return (
                    <div key={row.id} className="ajx-payment-card">
                      <div className="ajx-split-row">
                        <div className="ajx-split-row-method">
                          <select
                            value={row.method}
                            onChange={(e) =>
                              updateRow(
                                row.id,
                                "method",
                                e.target.value as PaymentRow["method"]
                              )
                            }
                          >
                            <option value="CASH">Cash</option>
                            <option value="MPESA">M-Pesa</option>
                            <option value="ON_ACCOUNT">Credit</option>
                          </select>
                        </div>

                        <div className="ajx-split-row-amount">
                          <input
                            type="number"
                            step="0.01"
                            min="0"
                            placeholder={
                              row.method === "CASH" ? "Cash given..." : "0.00"
                            }
                            value={row.amount}
                            onChange={(e) =>
                              updateRow(row.id, "amount", e.target.value)
                            }
                          />
                        </div>

                        <button
                          type="button"
                          className="ajx-exact-btn"
                          onClick={() => fillExactRemaining(row.id)}
                          title="Fill remaining amount"
                        >
                          Exact
                        </button>

                        {rows.length > 1 && (
                          <button
                            type="button"
                            className="ajx-split-row-remove"
                            onClick={() => removeRow(row.id)}
                            aria-label="Remove payment method"
                          >
                            <Trash2 size={16} />
                          </button>
                        )}
                      </div>

                      {isMpesa && (
                        <div className="ajx-mpesa-details">
                          <div className="ajx-mpesa-mode-toggle">
                            <button
                              type="button"
                              className={`ajx-mpesa-mode-btn ${mode === "STK" ? "active" : ""
                                }`}
                              onClick={() => {
                                updateRow(row.id, "mpesaMode", "STK");
                                updateRow(row.id, "mpesaReference", "");
                              }}
                            >
                              <Smartphone size={14} /> STK Push Prompt
                            </button>

                            <button
                              type="button"
                              className={`ajx-mpesa-mode-btn ${mode === "MANUAL" ? "active" : ""
                                }`}
                              onClick={() => {
                                updateRow(row.id, "mpesaMode", "MANUAL");
                                updateRow(row.id, "mpesaPhone", "");
                              }}
                            >
                              Manual Code
                            </button>
                          </div>

                          {mode === "STK" ? (
                            <div className="ajx-field">
                              <label className="ajx-mpesa-label">
                                Customer M-Pesa Phone
                              </label>
                              <input
                                className="ajx-mpesa-input"
                                type="tel"
                                value={row.mpesaPhone || ""}
                                onChange={(e) =>
                                  updateRow(row.id, "mpesaPhone", e.target.value)
                                }
                                placeholder="e.g. 0712345678"
                              />
                              {enabledMpesaChannels.length > 0 && (
                                <span className="ajx-field-hint">
                                  Available:{" "}
                                  {enabledMpesaChannels
                                    .map((c) => c.display_name)
                                    .join(", ")}
                                </span>
                              )}
                            </div>
                          ) : (
                            <div className="ajx-field">
                              <label className="ajx-mpesa-label">
                                M-Pesa Confirmation Code (10 chars)
                              </label>
                              <input
                                className="ajx-mpesa-input"
                                type="text"
                                maxLength={10}
                                value={row.mpesaReference || ""}
                                onChange={(e) =>
                                  updateRow(
                                    row.id,
                                    "mpesaReference",
                                    e.target.value.toUpperCase()
                                  )
                                }
                                placeholder="e.g. QWE123XYZ9"
                              />
                            </div>
                          )}
                        </div>
                      )}
                    </div>
                  );
                })}

                <button
                  type="button"
                  className="ajx-split-add"
                  onClick={addRow}
                >
                  <Plus size={14} /> Add Split Payment
                </button>

                <div
                  className={`ajx-split-total ${isUnderpaying ? "short" : "exact"
                    }`}
                >
                  <span>
                    {isUnderpaying
                      ? `Remaining: KES ${(amountDue - totalProvided).toFixed(2)}`
                      : "✓ Amount fully covered"}
                  </span>

                  <span className="ajx-split-total-amount">
                    {totalProvided.toLocaleString(undefined, {
                      minimumFractionDigits: 2,
                    })}{" "}
                    /{" "}
                    {amountDue.toLocaleString(undefined, {
                      minimumFractionDigits: 2,
                    })}
                  </span>
                </div>

                {change > 0 && (
                  <div className="ajx-split-total exact ajx-change-due">
                    <span className="ajx-change-label">Change Due:</span>
                    <span className="ajx-split-total-amount">
                      KES{" "}
                      {change.toLocaleString(undefined, {
                        minimumFractionDigits: 2,
                      })}
                    </span>
                  </div>
                )}

                {accountOverLimit && (
                  <div className="ajx-pos-error ajx-credit-warning">
                    Credit limit exceeded. New balance would be KES{" "}
                    {newAccountBalance.toFixed(2)} against a limit of{" "}
                    {customerLimit.toFixed(2)}.
                  </div>
                )}
              </div>
            )}
          </div>

          <div className="ajx-checkout-actions">
            <button
              type="button"
              onClick={handleClose}
              className="ajx-btn ajx-btn-secondary"
              disabled={isSubmitting}
            >
              Cancel
            </button>

            {orderStatus !== "PENDING_APPROVAL" && (
              <button
                type="button"
                onClick={handleCheckout}
                className="ajx-btn ajx-btn-success"
                style={
                  hasStkPhone
                    ? { backgroundColor: "#2563eb", borderColor: "#2563eb" }
                    : undefined
                }
                disabled={
                  isSubmitting ||
                  isUnderpaying ||
                  isOverpayingNonCash ||
                  accountOverLimit ||
                  (rows.some((r) => r.method === "ON_ACCOUNT") &&
                    !selectedCustomerId)
                }
              >
                {isSubmitting ? (
                  <Loader2 size={18} className="animate-spin" />
                ) : hasStkPhone ? (
                  <>
                    <Smartphone size={18} /> Send M-Pesa STK Push
                  </>
                ) : (
                  <>
                    <Wallet size={18} />{" "}
                    {orderId ? "Record Payment" : "Complete Sale"}
                  </>
                )}
              </button>
            )}
          </div>
        </div>
      </div>

      {/* M-Pesa STK Modal Rendering */}
      {showStkModal && orderId && (
        <MpesaStkModal
          isOpen={showStkModal}
          onClose={() => setShowStkModal(false)}
          orderId={orderId}
          branchId={branchId}
          orderTotal={stkAmount > 0 ? stkAmount : Number(amountDue)}
          initialPhone={stkRow?.mpesaPhone}
          onSuccess={async () => {
            try {
              // Record any remaining split rows (Cash / Credit / manual M-Pesa)
              await recordNonStkPayments(orderId);
              const receiptRes = await api.get(`/pos/orders/${orderId}/receipt`);
              setShowStkModal(false);
              setReceipt(receiptRes.data);
            } catch (err: any) {
              setShowStkModal(false);
              setError(
                extractErrorMessage(
                  err,
                  "M-Pesa payment succeeded, but remaining payments or receipt could not be finalized."
                )
              );
            }
          }}
        />
      )}
    </>
  );
}