import { api } from "@/lib/api";
import { format } from "date-fns";
import { Calendar, Eye, Printer, Search, X } from "lucide-react";
import { useEffect, useState } from "react";
import "./OrdersPage.css";

type Order = {
    id: string;
    order_code: string;
    created_at: string;
    status: string;
    total: string;
    cashier_name?: string;
    customer_name?: string;
};

export default function OrdersPage() {
    const [search, setSearch] = useState("");
    const [statusFilter, setStatusFilter] = useState("ALL");

    // Date Filter State
    const [datePreset, setDatePreset] = useState("today"); // "today", "month", "custom", "all"
    const [fromDate, setFromDate] = useState("");
    const [toDate, setToDate] = useState("");

    // Orders State
    const [orders, setOrders] = useState<Order[]>([]);
    const [isLoading, setIsLoading] = useState(true);

    // Receipt State
    const [receiptData, setReceiptData] = useState<any>(null);
    const [isReceiptLoading, setIsReceiptLoading] = useState(false);

    const fetchOrders = async () => {
        setIsLoading(true);
        try {
            let params = new URLSearchParams();
            params.append("limit", "100");

            if (datePreset === "custom" && fromDate && toDate) {
                params.append("from_date", fromDate);
                params.append("to_date", toDate);
            } else if (datePreset !== "all" && datePreset !== "custom") {
                const today = new Date();
                const yyyy = today.getFullYear();
                const mm = String(today.getMonth() + 1).padStart(2, "0");
                const dd = String(today.getDate()).padStart(2, "0");

                if (datePreset === "today") {
                    params.append("from_date", `${yyyy}-${mm}-${dd}`);
                    params.append("to_date", `${yyyy}-${mm}-${dd}`);
                } else if (datePreset === "month") {
                    params.append("from_date", `${yyyy}-${mm}-01`);
                    params.append("to_date", `${yyyy}-${mm}-${dd}`);
                }
            }

            const res = await api.get(`/pos/orders?${params.toString()}`);
            setOrders(res.data);
        } catch (err) {
            console.error(err);
        } finally {
            setIsLoading(false);
        }
    };

    // Fetch orders whenever date preset changes
    useEffect(() => {
        fetchOrders();
    }, [datePreset]);

    const filtered = orders.filter((o) => {
        const matchesSearch =
            o.order_code.toLowerCase().includes(search.toLowerCase()) ||
            (o.customer_name || "").toLowerCase().includes(search.toLowerCase());
        const matchesStatus = statusFilter === "ALL" || o.status === statusFilter;
        return matchesSearch && matchesStatus;
    });

    const handleViewReceipt = async (orderId: string) => {
        setIsReceiptLoading(true);
        try {
            const res = await api.get(`/pos/orders/${orderId}/receipt`);
            setReceiptData(res.data);
        } catch (err: any) {
            alert(err.response?.data?.detail || "Failed to load receipt. Only paid orders have receipts.");
        } finally {
            setIsReceiptLoading(false);
        }
    };

    const getStatusColor = (status: string) => {
        switch (status) {
            case "PAID": return "bg-emerald-100 text-emerald-700";
            case "PENDING_PAYMENT": return "bg-amber-100 text-amber-700";
            case "PARTIALLY_PAID": return "bg-blue-100 text-blue-700";
            case "CANCELLED": return "bg-red-100 text-red-700";
            default: return "bg-slate-100 text-slate-700";
        }
    };

    return (
        <div className="space-y-6">
            <div className="flex justify-between items-center">
                <div>
                    <h1 className="text-2xl font-bold text-slate-900">Orders</h1>
                    <p className="text-sm text-slate-500">All transactions from your branch.</p>
                </div>
            </div>

            {/* Filters Container */}
            <div className="bg-white p-4 rounded-xl border border-slate-200 shadow-sm space-y-4">
                {/* Date Filter Row */}
                <div className="flex flex-wrap gap-2">
                    <button
                        onClick={() => setDatePreset("today")}
                        className={`px-4 py-2 text-sm font-medium rounded-lg transition-colors ${datePreset === "today" ? "bg-blue-100 text-blue-700" : "text-slate-600 hover:bg-slate-50"}`}
                    >
                        Today
                    </button>
                    <button
                        onClick={() => setDatePreset("month")}
                        className={`px-4 py-2 text-sm font-medium rounded-lg transition-colors ${datePreset === "month" ? "bg-blue-100 text-blue-700" : "text-slate-600 hover:bg-slate-50"}`}
                    >
                        This Month
                    </button>
                    <button
                        onClick={() => setDatePreset("all")}
                        className={`px-4 py-2 text-sm font-medium rounded-lg transition-colors ${datePreset === "all" ? "bg-blue-100 text-blue-700" : "text-slate-600 hover:bg-slate-50"}`}
                    >
                        All Time
                    </button>
                    <button
                        onClick={() => setDatePreset("custom")}
                        className={`flex items-center gap-2 px-4 py-2 text-sm font-medium rounded-lg transition-colors ${datePreset === "custom" ? "bg-blue-100 text-blue-700" : "text-slate-600 hover:bg-slate-50"}`}
                    >
                        <Calendar size={16} /> Custom Range
                    </button>
                </div>

                {/* Custom Range Inputs */}
                {datePreset === "custom" && (
                    <div className="flex items-center gap-3 p-3 bg-slate-50 rounded-lg border border-slate-200">
                        <input
                            type="date"
                            value={fromDate}
                            onChange={(e) => setFromDate(e.target.value)}
                            className="border border-slate-300 rounded-lg px-3 py-1.5 text-sm"
                        />
                        <span className="text-slate-500 text-sm">to</span>
                        <input
                            type="date"
                            value={toDate}
                            onChange={(e) => setToDate(e.target.value)}
                            className="border border-slate-300 rounded-lg px-3 py-1.5 text-sm"
                        />
                        <button onClick={fetchOrders} className="px-4 py-1.5 bg-blue-600 text-white text-sm font-medium rounded-lg hover:bg-blue-700">
                            Apply
                        </button>
                    </div>
                )}

                {/* Search & Status */}
                <div className="flex flex-col md:flex-row gap-4">
                    <div className="relative flex-1">
                        <Search className="absolute left-3 top-1/2 -translate-y-1/2 text-slate-400" size={18} />
                        <input
                            type="text"
                            placeholder="Search by Order Code or Customer..."
                            value={search}
                            onChange={(e) => setSearch(e.target.value)}
                            className="w-full pl-10 pr-4 py-2 rounded-lg border border-slate-300 focus:outline-none focus:ring-2 focus:ring-blue-500"
                        />
                    </div>
                    <select
                        value={statusFilter}
                        onChange={(e) => setStatusFilter(e.target.value)}
                        className="px-4 py-2 rounded-lg border border-slate-300 focus:outline-none focus:ring-2 focus:ring-blue-500"
                    >
                        <option value="ALL">All Statuses</option>
                        <option value="PAID">Paid</option>
                        <option value="PENDING_PAYMENT">Pending Payment</option>
                        <option value="CANCELLED">Cancelled</option>
                    </select>
                </div>
            </div>

            {/* Table */}
            <div className="bg-white rounded-xl border border-slate-200 shadow-sm overflow-hidden">
                <table className="w-full text-sm">
                    <thead className="bg-slate-50 border-b border-slate-200">
                        <tr>
                            <th className="px-4 py-3 text-left font-semibold text-slate-600">Order Code</th>
                            <th className="px-4 py-3 text-left font-semibold text-slate-600">Date</th>
                            <th className="px-4 py-3 text-left font-semibold text-slate-600">Customer</th>
                            <th className="px-4 py-3 text-left font-semibold text-slate-600">Cashier</th>
                            <th className="px-4 py-3 text-right font-semibold text-slate-600">Total</th>
                            <th className="px-4 py-3 text-center font-semibold text-slate-600">Status</th>
                            <th className="px-4 py-3 text-right font-semibold text-slate-600">Actions</th>
                        </tr>
                    </thead>
                    <tbody className="divide-y divide-slate-100">
                        {isLoading && (
                            <tr><td colSpan={7} className="p-8 text-center text-slate-500">Loading orders...</td></tr>
                        )}
                        {!isLoading && filtered.length === 0 && (
                            <tr><td colSpan={7} className="p-8 text-center text-slate-500">No orders found.</td></tr>
                        )}
                        {filtered.map((order) => (
                            <tr key={order.id} className="hover:bg-slate-50 transition-colors">
                                <td className="px-4 py-3 font-bold text-slate-900">{order.order_code}</td>
                                <td className="px-4 py-3 text-slate-600">
                                    {format(new Date(order.created_at), "dd MMM yyyy, HH:mm")}
                                </td>
                                <td className="px-4 py-3 text-slate-600">{order.customer_name || "Walk-in"}</td>
                                <td className="px-4 py-3 text-slate-600">{order.cashier_name || "—"}</td>
                                <td className="px-4 py-3 text-right font-semibold text-slate-900">
                                    KES {Number(order.total).toLocaleString()}
                                </td>
                                <td className="px-4 py-3 text-center">
                                    <span className={`px-2 py-1 text-[10px] font-bold uppercase tracking-widest rounded-full ${getStatusColor(order.status)}`}>
                                        {order.status.replace("_", " ")}
                                    </span>
                                </td>
                                <td className="px-4 py-3 text-right">
                                    <div className="flex justify-end gap-2">
                                        <button
                                            onClick={() => handleViewReceipt(order.id)}
                                            disabled={isReceiptLoading || order.status !== "PAID"}
                                            className="p-1.5 text-blue-600 hover:bg-blue-50 rounded disabled:opacity-30 disabled:cursor-not-allowed"
                                            title={order.status !== "PAID" ? "Receipt only available for paid orders" : "View Receipt"}
                                        >
                                            <Eye size={16} />
                                        </button>
                                    </div>
                                </td>
                            </tr>
                        ))}
                    </tbody>
                </table>
            </div>

            {/* Receipt Modal */}
            {receiptData && (
                <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/50 p-4">
                    <div className={`print-receipt bg-white rounded-xl shadow-xl w-full ${receiptData.paper_size === "A4" ? "max-w-[210mm]" : "max-w-[80mm]"} max-h-[90vh] flex flex-col`}>

                        <div className="p-4 border-b border-slate-200 flex justify-between items-center bg-slate-50 rounded-t-xl print-hide">
                            <h3 className="font-bold text-slate-800">Receipt - {receiptData.order_code}</h3>
                            <button onClick={() => setReceiptData(null)} className="p-1 text-slate-400 hover:text-slate-700">
                                <X size={20} />
                            </button>
                        </div>

                        <div className="p-6 overflow-y-auto font-mono text-sm">
                            <div className="text-center mb-6">
                                {receiptData.header_text && (
                                    <p className="text-sm font-semibold mb-2">{receiptData.header_text}</p>
                                )}
                                <h2 className="text-lg font-bold uppercase">{receiptData.organization_name}</h2>
                                <p className="text-slate-600">{receiptData.branch_name} Branch</p>
                                {receiptData.organization_phone && (
                                    <p className="text-xs text-slate-500 mt-1">Tel: {receiptData.organization_phone}</p>
                                )}
                                {receiptData.organization_address && (
                                    <p className="text-xs text-slate-500">{receiptData.organization_address}</p>
                                )}
                                {receiptData.organization_tax_pin && receiptData.show_tax_pin && (
                                    <p className="text-xs text-slate-500">PIN: {receiptData.organization_tax_pin}</p>
                                )}
                            </div>

                            <div className="flex justify-between text-xs text-slate-500 border-b border-dashed border-slate-300 pb-2 mb-2">
                                <span>Order: {receiptData.order_code}</span>
                                <span>{format(new Date(receiptData.created_at), "dd MMM yyyy, HH:mm")}</span>
                            </div>
                            {receiptData.show_cashier_name && (
                                <div className="text-xs text-slate-500 mb-4">Cashier: {receiptData.cashier_name}</div>
                            )}

                            <div className="space-y-3 mb-4">
                                {receiptData.lines.map((line: any, i: number) => (
                                    <div key={i} className="flex justify-between">
                                        <div className="flex-1 pr-2">
                                            <div className="font-medium text-slate-900">{line.product_name}</div>
                                            <div className="text-xs text-slate-500">
                                                {Number(line.quantity)} × KES {Number(line.final_unit_price).toLocaleString()} ({line.price_type})
                                            </div>
                                        </div>
                                        <div className="font-medium text-slate-900 text-right">
                                            KES {Number(line.line_total).toLocaleString()}
                                        </div>
                                    </div>
                                ))}
                            </div>

                            <div className="border-t border-dashed border-slate-300 pt-2 space-y-1">
                                <div className="flex justify-between text-slate-600">
                                    <span>Subtotal</span>
                                    <span>KES {Number(receiptData.subtotal).toLocaleString()}</span>
                                </div>
                                {Number(receiptData.discount_total) > 0 && (
                                    <div className="flex justify-between text-green-600">
                                        <span>Discount</span>
                                        <span>- KES {Number(receiptData.discount_total).toLocaleString()}</span>
                                    </div>
                                )}
                                <div className="flex justify-between text-slate-600">
                                    <span>Tax</span>
                                    <span>KES {Number(receiptData.tax_total).toLocaleString()}</span>
                                </div>
                                <div className="flex justify-between text-base font-bold pt-2 border-t border-slate-300 text-slate-900">
                                    <span>TOTAL</span>
                                    <span>KES {Number(receiptData.total).toLocaleString()}</span>
                                </div>
                            </div>

                            <div className="mt-4 pt-2 border-t border-dashed border-slate-300 space-y-1">
                                <div className="flex justify-between text-sm font-medium text-slate-900">
                                    <span>Paid ({receiptData.payment_method})</span>
                                    <span>KES {Number(receiptData.paid).toLocaleString()}</span>
                                </div>
                                {Number(receiptData.change) > 0 && (
                                    <div className="flex justify-between text-blue-600">
                                        <span>Change</span>
                                        <span>KES {Number(receiptData.change).toLocaleString()}</span>
                                    </div>
                                )}
                                {Number(receiptData.credit_charged) > 0 && (
                                    <div className="flex justify-between text-orange-600">
                                        <span>Charged to account</span>
                                        <span>KES {Number(receiptData.credit_charged).toLocaleString()}</span>
                                    </div>
                                )}
                            </div>

                            {receiptData.footer_text && (
                                <div className="text-center text-xs text-slate-500 mt-6 pt-4 border-t border-slate-200">
                                    {receiptData.footer_text}
                                </div>
                            )}
                        </div>

                        <div className="p-4 border-t border-slate-200 flex justify-end gap-2 bg-slate-50 rounded-b-xl print-hide">
                            <button onClick={() => window.print()} className="px-4 py-2 text-sm font-medium text-slate-700 bg-white border border-slate-300 rounded-lg hover:bg-slate-50 flex items-center gap-2">
                                <Printer size={16} /> Print
                            </button>
                            <button onClick={() => setReceiptData(null)} className="px-4 py-2 text-sm font-medium text-white bg-blue-600 rounded-lg hover:bg-blue-700">
                                Close
                            </button>
                        </div>
                    </div>
                </div>
            )}
        </div>
    );
}