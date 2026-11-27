import { useCallback, useEffect, useState } from "react";
import { api } from "../../lib/api";

// Types matching the backend pos_held.py schemas
export interface HeldOrderSummary {
    order_id: string;
    order_code: string;
    held_at: string;
    hold_expires_at: string;
    customer_name: string | null;
    item_count: number;
    total: number;
    note: string | null;
}

export interface HeldLineOut {
    product_id: string;
    product_name: string;
    tier_id: string;
    tier_name: string;
    price_type: string;
    quantity: number;
    unit_price: number;
    line_total: number;
    serial_number: string | null;
}

export interface HeldOrderDetail extends HeldOrderSummary {
    price_type: "RETAIL" | "WHOLESALE";
    lines: HeldLineOut[];
}

interface HeldOrdersDrawerProps {
    isOpen: boolean;
    onClose: () => void;
    onResume: (order: HeldOrderDetail) => void;
}

export function HeldOrdersDrawer({ isOpen, onClose, onResume }: HeldOrdersDrawerProps) {
    const [orders, setOrders] = useState<HeldOrderSummary[]>([]);
    const [loading, setLoading] = useState(false);
    const [error, setError] = useState<string | null>(null);
    const [actioningId, setActioningId] = useState<string | null>(null);

    const fetchHeldOrders = useCallback(async () => {
        setLoading(true);
        setError(null);
        try {
            const res = await api.get<HeldOrderSummary[]>("/pos/held");
            setOrders(Array.isArray(res.data) ? res.data : []);
        } catch (err: any) {
            console.error("Error fetching held orders:", err);
            setError(err.response?.data?.detail || "Failed to load held orders");
        } finally {
            setLoading(false);
        }
    }, []);

    useEffect(() => {
        if (isOpen) {
            fetchHeldOrders();
        }
    }, [isOpen, fetchHeldOrders]);

    const handleResume = async (id: string) => {
        setActioningId(id);
        try {
            const res = await api.post<HeldOrderDetail>(`/pos/held/${id}/resume`);
            onResume(res.data);
        } catch (err: any) {
            alert(err.response?.data?.detail || "Failed to resume order");
        } finally {
            setActioningId(null);
        }
    };

    const handleDiscard = async (id: string) => {
        if (!window.confirm("Are you sure you want to discard this held order?")) return;
        setActioningId(id);
        try {
            await api.delete(`/pos/held/${id}`);
            setOrders((prev) => prev.filter((o) => o.order_id !== id));
        } catch (err: any) {
            alert(err.response?.data?.detail || "Failed to discard order");
        } finally {
            setActioningId(null);
        }
    };

    if (!isOpen) return null;

    return (
        <>
            <div className="held-drawer-backdrop" onClick={onClose} />
            <div className="held-drawer-panel">
                <div className="held-drawer-header">
                    <h2>Held Orders</h2>
                    <button className="held-drawer-close" onClick={onClose}>&times;</button>
                </div>

                <div className="held-drawer-body">
                    {loading && <p style={{ color: "#64748b" }}>Loading held orders...</p>}
                    {error && <p style={{ color: "#ef4444" }}>{error}</p>}

                    {!loading && !error && orders.length === 0 && (
                        <div className="held-empty-state">
                            <p style={{ fontSize: "1.1rem", fontWeight: 500 }}>No held orders found.</p>
                            <p style={{ fontSize: "0.9rem" }}>Carts you hold will appear here.</p>
                        </div>
                    )}

                    <div className="held-orders-list">
                        {orders.map((order) => (
                            <div key={order.order_id} className="held-order-card">
                                <div className="held-card-header">
                                    <span className="held-card-code">{order.order_code}</span>
                                    <span className="held-card-total">KES {Number(order.total).toFixed(2)}</span>
                                </div>

                                <div className="held-card-details">
                                    <span>{order.item_count} items</span>
                                    {order.customer_name && <span>• {order.customer_name}</span>}
                                </div>

                                {order.note && <div className="held-card-note">"{order.note}"</div>}

                                <div className="held-card-footer">
                                    <button
                                        className="btn btn-outline-danger btn-sm"
                                        onClick={() => handleDiscard(order.order_id)}
                                        disabled={actioningId !== null}
                                        style={{ border: "1px solid #fca5a5", color: "#ef4444", padding: "6px 12px", borderRadius: "6px", background: "white", cursor: "pointer" }}
                                    >
                                        Discard
                                    </button>
                                    <button
                                        className="btn btn-primary btn-sm"
                                        onClick={() => handleResume(order.order_id)}
                                        disabled={actioningId !== null}
                                        style={{ background: "#2563eb", color: "white", padding: "6px 16px", borderRadius: "6px", border: "none", cursor: "pointer" }}
                                    >
                                        {actioningId === order.order_id ? "Loading..." : "Resume"}
                                    </button>
                                </div>
                            </div>
                        ))}
                    </div>
                </div>
            </div>
        </>
    );
}