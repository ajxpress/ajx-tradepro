import { api } from "@/lib/api";
import { CheckCircle2, Loader2, Plus, Printer, Smartphone, Trash2, User, Wallet, X } from "lucide-react";
import { useEffect, useRef, useState } from "react";
import "./CheckoutModal.css";

interface CheckoutModalProps {
  isOpen: boolean;
  onClose: () => void;
  onSuccess: () => void;
  cart: any[];
  subtotal: number;
  tax: number;
  total: number;
}

type Customer = {
  id: string;
  name: string;
  credit_limit: string;
  store_credit_balance: string;
};

type PaymentRow = {
  id: string;
  method: "CASH" | "MPESA" | "ON_ACCOUNT";
  amount: string;
  mpesaReference?: string;
  mpesaPhone?: string;
};

export default function CheckoutModal({
  isOpen,
  onClose,
  onSuccess,
  cart,
  subtotal,
  tax,
  total,
}: CheckoutModalProps) {
  const [isSubmitting, setIsSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [receipt, setReceipt] = useState<any>(null);

  const [customers, setCustomers] = useState<Customer[]>([]);
  const [selectedCustomerId, setSelectedCustomerId] = useState("");

  const [rows, setRows] = useState<PaymentRow[]>([
    { id: "row-1", method: "CASH", amount: "" },
  ]);

  const [mpesaWaiting, setMpesaWaiting] = useState(false);
  const [mpesaOrderId, setMpesaOrderId] = useState<string | null>(null);
  const pollRef = useRef<number | null>(null);

  useEffect(() => {
    if (isOpen) {
      api.get("/customers").then((res) => setCustomers(res.data));
      setRows([{ id: `row-${Date.now()}`, method: "CASH", amount: "" }]);
      setSelectedCustomerId("");
      setError(null);
      setReceipt(null);
      setMpesaWaiting(false);
      setMpesaOrderId(null);
    }
  }, [isOpen]);

  useEffect(() => {
    return () => {
      if (pollRef.current) window.clearInterval(pollRef.current);
    };
  }, []);

  if (!isOpen) return null;

  const selectedCustomer = customers.find((c) => c.id === selectedCustomerId);
  const customerBalance = selectedCustomer ? Number(selectedCustomer.store_credit_balance) : 0;
  const customerLimit = selectedCustomer ? Number(selectedCustomer.credit_limit) : 0;

  // --- MATH ---
  const rowsTotal = rows.reduce((s, r) => s + (Number(r.amount) || 0), 0);

  const cashRow = rows.find((r) => r.method === "CASH");
  const cashGiven = cashRow ? (Number(cashRow.amount) || 0) : 0;

  const nonCashTotal = rows
    .filter((r) => r.method !== "CASH")
    .reduce((s, r) => s + (Number(r.amount) || 0), 0);

  const remainingForCash = Math.max(0, total - nonCashTotal);
  const change = cashGiven > remainingForCash ? cashGiven - remainingForCash : 0;

  const isOverpayingNonCash = nonCashTotal > total + 0.01;
  const isUnderpaying = (nonCashTotal + cashGiven) < total - 0.01;
  const totalProvided = nonCashTotal + cashGiven;

  const totalAccount = rows
    .filter((r) => r.method === "ON_ACCOUNT")
    .reduce((s, r) => s + (Number(r.amount) || 0), 0);
  const newAccountBalance = customerBalance + totalAccount;
  const accountOverLimit = newAccountBalance > customerLimit && totalAccount > 0;

  // --- HELPERS ---
  const updateRow = (id: string, field: keyof PaymentRow, value: string) => {
    setRows((rs) => rs.map((r) => (r.id === id ? { ...r, [field]: value } : r)));
  };

  const addRow = () => {
    const usedMethods = rows.map((r) => r.method);
    let method: PaymentRow["method"] = "MPESA";
    if (usedMethods.includes("MPESA")) method = "ON_ACCOUNT";

    const remainingNow = total - totalProvided;
    setRows([
      ...rows,
      {
        id: `row-${Date.now()}`,
        method,
        amount: remainingNow > 0 ? remainingNow.toFixed(2) : "",
      },
    ]);
  };

  const removeRow = (id: string) => {
    if (rows.length <= 1) return;
    setRows((rs) => rs.filter((r) => r.id !== id));
  };

  // --- CHECKOUT ---
  const handleCheckout = async () => {
    if (isUnderpaying) {
      setError("Payment provided is less than total.");
      return;
    }

    if (rows.some((r) => r.method === "ON_ACCOUNT") && !selectedCustomerId) {
      setError("Please select a customer for the 'Charge to Account' payment.");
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

    const mpesaRow = rows.find((r) => r.method === "MPESA");
    if (mpesaRow) {
      const hasReference = mpesaRow.mpesaReference && mpesaRow.mpesaReference.trim().length === 10;
      const hasStkPhone = mpesaRow.mpesaPhone && mpesaRow.mpesaPhone.trim().length >= 10;

      if (!hasReference && !hasStkPhone) {
        setError("For M-Pesa, enter a 10-char code OR a phone number for STK Push.");
        return;
      }
    }

    setError(null);
    setIsSubmitting(true);

    try {
      const checkoutItems = cart.map((line) => ({
        product_id: line.product_id,
        tier_id: line.tier.id,
        quantity: line.quantity,
      }));

      const checkoutRes = await api.post("/pos/checkout", {
        cart_session_id: `sess-${Date.now()}`,
        customer_id: selectedCustomerId || null,
        discount_total: "0",
        items: checkoutItems,
      });

      const orderId = checkoutRes.data.order_id;

      const stkRow = mpesaRow && mpesaRow.mpesaPhone && !mpesaRow.mpesaReference;
      if (stkRow) {
        await api.post(`/pos/orders/${orderId}/mpesa-stk-push`, {
          phone: stkRow.mpesaPhone,
        });
        setMpesaOrderId(orderId);
        setMpesaWaiting(true);
        startPolling(orderId);
        return;
      }

      await processDirectPayments(orderId);

    } catch (err: any) {
      setError(err.response?.data?.detail || "Checkout failed");
      setIsSubmitting(false);
    }
  };

  const processDirectPayments = async (orderId: string) => {
    try {
      for (const row of rows) {
        if (!row.amount || Number(row.amount) === 0) continue;

        if (row.method === "CASH") {
          // Send full cash given so backend stores change
          await api.post(`/pos/orders/${orderId}/pay`, {
            method: "CASH",
            amount: Number(row.amount).toString(),
            idempotency_key: `pay-${orderId}-cash-${Date.now()}`,
          });
        } else if (row.method === "ON_ACCOUNT") {
          await api.post(`/pos/orders/${orderId}/pay`, {
            method: "ON_ACCOUNT",
            amount: row.amount,
            idempotency_key: `pay-${orderId}-credit-${Date.now()}`,
          });
        } else if (row.method === "MPESA" && row.mpesaReference) {
          await api.post(`/pos/orders/${orderId}/pay`, {
            method: "MPESA",
            amount: row.amount,
            payment_reference: row.mpesaReference,
            idempotency_key: `mpesa-${row.mpesaReference}`,
          });
        }
      }

      const receiptRes = await api.get(`/pos/orders/${orderId}/receipt`);
      setReceipt(receiptRes.data);
    } catch (err: any) {
      setError(err.response?.data?.detail || "Payment recording failed");
    } finally {
      setIsSubmitting(false);
    }
  };

  const startPolling = (orderId: string) => {
    let attempts = 0;
    pollRef.current = window.setInterval(async () => {
      attempts++;
      try {
        const res = await api.get(`/pos/orders/${orderId}/mpesa-status`);
        const data = res.data;

        if (data.status === "SUCCESS") {
          window.clearInterval(pollRef.current!);
          const receiptRes = await api.get(`/pos/orders/${orderId}/receipt`);
          setReceipt(receiptRes.data);
          setMpesaWaiting(false);
          setIsSubmitting(false);
        } else if (data.status === "FAILED" || data.status === "CANCELLED") {
          window.clearInterval(pollRef.current!);
          setError(`M-Pesa ${data.status.toLowerCase()}. ${data.result_desc || ""}`);
          setMpesaWaiting(false);
          setIsSubmitting(false);
        } else if (data.status === "RECONCILIATION_REQUIRED") {
          window.clearInterval(pollRef.current!);
          setError("Payment received but requires manual reconciliation. Contact support.");
          setMpesaWaiting(false);
          setIsSubmitting(false);
        }

        if (attempts > 60) {
          window.clearInterval(pollRef.current!);
          setError("M-Pesa confirmation timed out.");
          setMpesaWaiting(false);
          setIsSubmitting(false);
        }
      } catch (err) { /* Ignore and retry */ }
    }, 3000);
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
        <div className="ajx-receipt">
          <div className="ajx-receipt-header">
            <CheckCircle2 size={48} />
            <h2>Payment Successful</h2>
            <p>{receipt.order_code}</p>
          </div>
          <div className="ajx-receipt-body">
            <div className="ajx-receipt-org">
              <h3>{receipt.organization_name}</h3>
              <p>{receipt.branch_name} Branch</p>
              {receipt.organization_phone && (
                <p style={{ fontSize: "0.75rem", marginTop: "0.25rem" }}>Tel: {receipt.organization_phone}</p>
              )}
              {receipt.organization_address && (
                <p style={{ fontSize: "0.75rem" }}>{receipt.organization_address}</p>
              )}
              {receipt.organization_tax_pin && (
                <p style={{ fontSize: "0.75rem" }}>PIN: {receipt.organization_tax_pin}</p>
              )}
            </div>

            <div className="ajx-receipt-meta">
              <span>Cashier: {receipt.cashier_name}</span>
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
                  <span>{Number(line.quantity)} × {line.product_name}</span>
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
                  <span>- KES {Number(receipt.discount_total).toLocaleString()}</span>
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
                <div className="ajx-receipt-payment-row" style={{ fontSize: "0.75rem" }}>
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
            </div>
          </div>
          <div className="ajx-receipt-actions">
            <button onClick={() => window.print()} className="ajx-btn ajx-btn-secondary">
              <Printer size={16} /> Print
            </button>
            <button onClick={handleCloseReceipt} className="ajx-btn ajx-btn-primary">
              Next Sale
            </button>
          </div>
        </div>
      </div>
    );
  }

  // ============================================================
  // M-PESA WAITING VIEW
  // ============================================================
  if (mpesaWaiting) {
    return (
      <div className="ajx-checkout-overlay">
        <div className="ajx-checkout">
          <div className="ajx-checkout-body">
            <div className="ajx-mpesa-waiting">
              <div className="ajx-mpesa-waiting-icon">
                <Smartphone size={28} />
              </div>
              <h3>Waiting for Customer</h3>
              <p>
                An M-Pesa prompt has been sent to the customer's phone.
                <br />
                They should enter their M-Pesa PIN to complete the payment.
              </p>
            </div>
            <div style={{ textAlign: "center", color: "#64748b", fontSize: "0.8125rem" }}>
              <Loader2 className="animate-spin" style={{ display: "inline-block", marginRight: "0.5rem" }} size={16} />
              Checking status every 3 seconds...
            </div>
            {error && <div className="ajx-pos-error">{error}</div>}
          </div>
          <div className="ajx-checkout-actions">
            <button onClick={() => {
              if (pollRef.current) window.clearInterval(pollRef.current);
              setMpesaWaiting(false);
              setMpesaOrderId(null);
              setError(null);
              setIsSubmitting(false);
            }} className="ajx-btn ajx-btn-secondary">
              Cancel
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
    <div className="ajx-checkout-overlay">
      <div className="ajx-checkout">
        <div className="ajx-checkout-header">
          <h2 className="ajx-checkout-title">Checkout</h2>
          <button onClick={onClose} className="ajx-checkout-close">
            <X size={20} />
          </button>
        </div>

        <div className="ajx-checkout-body">
          {error && <div className="ajx-pos-error">{error}</div>}

          <div className="ajx-total-display">
            <div className="ajx-total-label">Total Due</div>
            <div className="ajx-total-value">
              KES {total.toLocaleString(undefined, { minimumFractionDigits: 2 })}
            </div>
          </div>

          <div className="ajx-field">
            <label>
              <User size={14} style={{ display: "inline", marginRight: "0.25rem", verticalAlign: "-2px" }} />
              Customer
            </label>
            <select
              value={selectedCustomerId}
              onChange={(e) => setSelectedCustomerId(e.target.value)}
            >
              <option value="">Walk-in customer (no customer)</option>
              {customers.map((c) => (
                <option key={c.id} value={c.id}>
                  {c.name} — owed {Number(c.store_credit_balance).toLocaleString()} / limit {Number(c.credit_limit).toLocaleString()}
                </option>
              ))}
            </select>
          </div>

          <div className="ajx-split-container">
            {rows.map((row) => (
              <div key={row.id} className="ajx-split-row">
                <div className="ajx-split-row-method">
                  <select
                    value={row.method}
                    onChange={(e) => updateRow(row.id, "method", e.target.value as any)}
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
                    placeholder={row.method === "CASH" ? "Cash given..." : "0.00"}
                    value={row.amount}
                    onChange={(e) => updateRow(row.id, "amount", e.target.value)}
                  />
                </div>
                {rows.length > 1 && (
                  <button className="ajx-split-row-remove" onClick={() => removeRow(row.id)}>
                    <Trash2 size={16} />
                  </button>
                )}
              </div>
            ))}

            {rows.map((row) => {
              if (row.method !== "MPESA") return null;
              return (
                <div key={`${row.id}-mpesa`} style={{ display: "flex", flexDirection: "column", gap: "0.5rem", padding: "0.75rem", background: "#f8fafc", borderRadius: "8px", border: "1px solid #e2e8f0" }}>
                  <div className="ajx-field">
                    <label style={{ fontSize: "0.75rem" }}>M-Pesa Reference (10 chars)</label>
                    <input
                      type="text"
                      maxLength={10}
                      value={row.mpesaReference || ""}
                      onChange={(e) => updateRow(row.id, "mpesaReference", e.target.value.toUpperCase())}
                      placeholder="e.g. QWE123XYZ9"
                      style={{ padding: "0.5rem" }}
                    />
                  </div>
                  <div className="ajx-field">
                    <label style={{ fontSize: "0.75rem" }}>OR — Phone for STK Push</label>
                    <input
                      type="tel"
                      value={row.mpesaPhone || ""}
                      onChange={(e) => updateRow(row.id, "mpesaPhone", e.target.value)}
                      placeholder="e.g. 0712345678"
                      style={{ padding: "0.5rem" }}
                    />
                  </div>
                </div>
              );
            })}

            <button className="ajx-split-add" onClick={addRow}>
              <Plus size={14} /> Add Another Payment Method
            </button>

            <div className={`ajx-split-total ${isUnderpaying ? "short" : "exact"}`}>
              <span>
                {isUnderpaying
                  ? `Remaining: KES ${(total - totalProvided).toFixed(2)}`
                  : "✓ Amount fully covered"}
              </span>
              <span className="ajx-split-total-amount">
                {totalProvided.toLocaleString(undefined, { minimumFractionDigits: 2 })} /{" "}
                {total.toLocaleString(undefined, { minimumFractionDigits: 2 })}
              </span>
            </div>

            {change > 0 && (
              <div className="ajx-split-total exact" style={{ background: "#eff6ff", borderColor: "#bfdbfe", color: "#1e40af", marginTop: "0.5rem" }}>
                <span style={{ fontWeight: 600 }}>Change Due:</span>
                <span className="ajx-split-total-amount">
                  KES {change.toLocaleString(undefined, { minimumFractionDigits: 2 })}
                </span>
              </div>
            )}

            {accountOverLimit && (
              <div className="ajx-pos-error" style={{ marginTop: "0.5rem" }}>
                Credit limit exceeded. New balance would be KES{" "}
                {newAccountBalance.toFixed(2)} against a limit of{" "}
                {customerLimit.toFixed(2)}.
              </div>
            )}
          </div>
        </div>

        <div className="ajx-checkout-actions">
          <button onClick={onClose} className="ajx-btn ajx-btn-secondary" disabled={isSubmitting}>
            Cancel
          </button>
          <button
            onClick={handleCheckout}
            className="ajx-btn ajx-btn-success"
            disabled={isSubmitting || isUnderpaying || accountOverLimit || (rows.some((r) => r.method === "ON_ACCOUNT") && !selectedCustomerId)}
          >
            {isSubmitting ? (
              <Loader2 size={18} className="animate-spin" />
            ) : (
              <>
                <Wallet size={18} /> Complete Payment
              </>
            )}
          </button>
        </div>
      </div>
    </div>
  );
}