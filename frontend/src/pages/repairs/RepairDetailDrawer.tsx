import { useState, useEffect } from "react";
import { api } from "@/lib/api";
import { X, Wrench, Package, CheckCircle2, Loader2 } from "lucide-react";

type Repair = any; // Using any for brevity, but this matches our backend RepairResponse

interface RepairDetailDrawerProps {
  repair: Repair | null;
  onClose: () => void;
  onUpdate: () => void;
}

const STATUSES = [
  "RECEIVED",
  "DIAGNOSING",
  "AWAITING_PARTS",
  "IN_PROGRESS",
  "READY",
  "DELIVERED",
];

export default function RepairDetailDrawer({ repair, onClose, onUpdate }: RepairDetailDrawerProps) {
  const [isUpdating, setIsUpdating] = useState(false);
  const [isAddingPart, setIsAddingPart] = useState(false);
  const [error, setError] = useState<string | null>(null);

  // Form state
  const [diagnosis, setDiagnosis] = useState("");
  const [laborCost, setLaborCost] = useState("0");
  const [status, setStatus] = useState("");
  
  // Part state
  const [products, setProducts] = useState<any[]>([]);
  const [selectedProductId, setSelectedProductId] = useState("");
  const [partQty, setPartQty] = useState("1");

  // Delivery state
  const [amountPaid, setAmountPaid] = useState("0");

  useEffect(() => {
    if (repair) {
      setDiagnosis(repair.diagnosis || "");
      setLaborCost(repair.labor_cost || "0");
      setStatus(repair.status);
      setAmountPaid(repair.total_cost || "0");
      
      // Load products for the "Add Part" dropdown
      api.get("/products").then((res) => {
        setProducts(res.data);
        if (res.data.length > 0) setSelectedProductId(res.data[0].id);
      });
    }
  }, [repair]);

  if (!repair) return null;

  const handleUpdateStatus = async (newStatus: string) => {
    setIsUpdating(true);
    setError(null);
    try {
      await api.patch(`/repairs/${repair.id}`, {
        status: newStatus,
        diagnosis,
        labor_cost: laborCost,
      });
      onUpdate(); // Refresh the board
    } catch (err: any) {
      setError(err.response?.data?.detail || "Failed to update");
    } finally {
      setIsUpdating(false);
    }
  };

  const handleAddPart = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!selectedProductId) return;
    
    setIsAddingPart(true);
    setError(null);
    try {
      await api.post(`/repairs/${repair.id}/parts`, {
        product_id: selectedProductId,
        quantity: partQty,
      });
      setPartQty("1");
      onUpdate(); // Refresh the board
    } catch (err: any) {
      setError(err.response?.data?.detail || "Failed to add part");
    } finally {
      setIsAddingPart(false);
    }
  };

  const handleDeliver = async () => {
    setIsUpdating(true);
    setError(null);
    try {
      await api.post(`/repairs/${repair.id}/deliver`, {
        amount_paid: amountPaid,
      });
      onUpdate();
      onClose();
    } catch (err: any) {
      setError(err.response?.data?.detail || "Failed to deliver");
    } finally {
      setIsUpdating(false);
    }
  };

  return (
    <div className="fixed inset-0 z-50 flex justify-end bg-black/50">
      <div className="w-full max-w-lg bg-white h-full flex flex-col shadow-2xl animate-in slide-in-from-right duration-200">
        
        {/* Header */}
        <div className="px-6 py-4 border-b border-slate-200 flex items-center justify-between bg-slate-50">
          <div>
            <h2 className="text-lg font-bold text-slate-900">{repair.repair_number}</h2>
            <p className="text-xs text-slate-500">Received: {new Date(repair.received_at).toLocaleString()}</p>
          </div>
          <button onClick={onClose} className="p-2 hover:bg-slate-200 rounded-md transition-colors">
            <X className="h-5 w-5" />
          </button>
        </div>

        {/* Scrollable Content */}
        <div className="flex-1 overflow-y-auto p-6 space-y-6">
          
          {error && (
            <div className="bg-red-50 text-red-600 p-3 rounded-md text-sm border border-red-100">
              {error}
            </div>
          )}

          {/* Warranty Banner */}
          {repair.is_under_warranty && (
            <div className="bg-green-50 border border-green-200 p-3 rounded-lg flex items-center text-green-800 text-sm font-medium">
              <CheckCircle2 className="h-5 w-5 mr-2 text-green-600" />
              This device is under warranty. Parts will be expensed.
            </div>
          )}

          {/* Issue & Diagnosis */}
          <div className="space-y-4">
            <div>
              <label className="block text-sm font-medium text-slate-700 mb-1">Reported Issue</label>
              <p className="text-sm text-slate-900 bg-slate-50 p-3 rounded-md border border-slate-100">{repair.reported_issue}</p>
            </div>
            <div>
              <label className="block text-sm font-medium text-slate-700 mb-1">Diagnosis</label>
              <textarea
                value={diagnosis}
                onChange={(e) => setDiagnosis(e.target.value)}
                rows={2}
                placeholder="Enter tech diagnosis..."
                className="w-full rounded-md border border-slate-300 px-3 py-2 text-sm focus:ring-2 focus:ring-blue-500 focus:outline-none"
              />
            </div>
          </div>

          {/* Status & Labor */}
          <div className="grid grid-cols-2 gap-4">
            <div>
              <label className="block text-sm font-medium text-slate-700 mb-1">Status</label>
              <select
                value={status}
                onChange={(e) => setStatus(e.target.value)}
                className="w-full rounded-md border border-slate-300 px-3 py-2 text-sm focus:ring-2 focus:ring-blue-500 focus:outline-none"
              >
                {STATUSES.map((s) => (
                  <option key={s} value={s}>{s.replace(/_/g, " ")}</option>
                ))}
              </select>
            </div>
            <div>
              <label className="block text-sm font-medium text-slate-700 mb-1">Labor Cost (KES)</label>
              <input
                type="number"
                value={laborCost}
                onChange={(e) => setLaborCost(e.target.value)}
                className="w-full rounded-md border border-slate-300 px-3 py-2 text-sm focus:ring-2 focus:ring-blue-500 focus:outline-none"
              />
            </div>
          </div>
          
          <button
            onClick={() => handleUpdateStatus(status)}
            disabled={isUpdating}
            className="w-full py-2 bg-slate-900 text-white rounded-md text-sm font-medium hover:bg-slate-800 disabled:opacity-50 flex justify-center items-center"
          >
            {isUpdating ? <Loader2 className="h-4 w-4 animate-spin" /> : "Save Updates"}
          </button>

          {/* Parts Used */}
          <div className="border-t border-slate-200 pt-4">
            <h3 className="font-semibold text-slate-900 text-sm uppercase tracking-wider mb-3">Parts Used</h3>
            
            {repair.parts?.length > 0 ? (
              <ul className="space-y-2 mb-4">
                {repair.parts.map((part: any) => (
                  <li key={part.id} className="flex justify-between text-sm bg-slate-50 p-2 rounded">
                    <span>{part.quantity} x Part {part.product_id.slice(0,6)}</span>
                    <span className="font-medium">KES {Number(part.line_total).toLocaleString()}</span>
                  </li>
                ))}
              </ul>
            ) : (
              <p className="text-sm text-slate-500 mb-4">No parts added yet.</p>
            )}

            <form onSubmit={handleAddPart} className="flex space-x-2">
              <select
                value={selectedProductId}
                onChange={(e) => setSelectedProductId(e.target.value)}
                className="flex-1 rounded-md border border-slate-300 px-2 py-1.5 text-sm focus:outline-none"
              >
                {products.map((p) => (
                  <option key={p.id} value={p.id}>{p.name}</option>
                ))}
              </select>
              <input
                type="number"
                value={partQty}
                onChange={(e) => setPartQty(e.target.value)}
                className="w-20 rounded-md border border-slate-300 px-2 py-1.5 text-sm focus:outline-none"
              />
              <button
                type="submit"
                disabled={isAddingPart}
                className="px-3 py-1.5 bg-blue-100 text-blue-700 rounded-md text-sm font-medium hover:bg-blue-200 disabled:opacity-50 flex items-center"
              >
                {isAddingPart ? <Loader2 className="h-4 w-4 animate-spin" /> : <Package className="h-4 w-4" />}
              </button>
            </form>
          </div>

          {/* Cost Summary */}
          <div className="bg-slate-50 p-4 rounded-lg border border-slate-200 space-y-2">
            <div className="flex justify-between text-sm">
              <span className="text-slate-500">Labor</span>
              <span>KES {Number(repair.labor_cost).toLocaleString()}</span>
            </div>
            <div className="flex justify-between text-sm">
              <span className="text-slate-500">Parts</span>
              <span>KES {Number(repair.parts_cost).toLocaleString()}</span>
            </div>
            <div className="flex justify-between font-bold text-lg pt-2 border-t border-slate-200 mt-2">
              <span>Total Cost</span>
              <span>KES {Number(repair.total_cost).toLocaleString()}</span>
            </div>
          </div>
        </div>

        {/* Footer */}
        {status !== "DELIVERED" ? (
          <div className="p-4 border-t border-slate-200 bg-white">
            <button
              onClick={handleDeliver}
              disabled={isUpdating}
              className="w-full py-3 bg-green-600 text-white rounded-lg font-bold hover:bg-green-700 disabled:opacity-50 flex justify-center items-center"
            >
              {isUpdating ? <Loader2 className="h-5 w-5 animate-spin" /> : "Mark as Delivered"}
            </button>
          </div>
        ) : (
          <div className="p-4 border-t border-slate-200 bg-green-50 text-center text-green-800 font-medium">
            Delivered & Paid
          </div>
        )}
      </div>
    </div>
  );
}