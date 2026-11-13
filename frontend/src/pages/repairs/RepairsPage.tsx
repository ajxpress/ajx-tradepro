import { useEffect, useState } from "react";
import { api } from "@/lib/api";
import { Plus, Wrench, ChevronRight } from "lucide-react";
import RepairFormModal from "./RepairFormModal";
import { useAuthStore } from "@/lib/auth";
import RepairDetailDrawer from "./RepairDetailDrawer";

type Repair = {
  id: string;
  repair_number: string;
  reported_issue: string;
  status: string;
  is_under_warranty: boolean;
  product_id: string;
  serial_number_id: string | null;
  created_at: string;
  received_at: string;
  total_cost: string;
  labor_cost: string;
  parts_cost: string;
};

const COLUMNS = [
  { key: "RECEIVED", label: "Received", color: "bg-slate-100 text-slate-700" },
  { key: "DIAGNOSING", label: "Diagnosing", color: "bg-blue-100 text-blue-700" },
  { key: "AWAITING_PARTS", label: "Awaiting Parts", color: "bg-yellow-100 text-yellow-700" },
  { key: "IN_PROGRESS", label: "In Progress", color: "bg-orange-100 text-orange-700" },
  { key: "READY", label: "Ready", color: "bg-green-100 text-green-700" },
  { key: "DELIVERED", label: "Delivered", color: "bg-purple-100 text-purple-700" },
];

export default function RepairsPage() {
  const { user } = useAuthStore();
  const [repairs, setRepairs] = useState<Repair[]>([]);
  const [isLoading, setIsLoading] = useState(true);
  const [selectedRepair, setSelectedRepair] = useState<Repair | null>(null);
  const [isFormOpen, setIsFormOpen] = useState(false);

  const fetchRepairs = async () => {
    try {
      setIsLoading(true);
      const res = await api.get("/repairs");
      setRepairs(res.data);
    } catch (err) {
      console.error("Failed to fetch repairs", err);
    } finally {
      setIsLoading(false);
    }
  };

  useEffect(() => {
    fetchRepairs();
  }, []);

  const repairsByStatus = (status: string) => repairs.filter((r) => r.status === status);

  return (
    <div className="space-y-6">
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold text-slate-900">Repairs Board</h1>
          <p className="text-sm text-slate-500">Track device repairs from intake to delivery.</p>
        </div>
        <button
          className="flex items-center justify-center px-4 py-2 bg-blue-600 text-white rounded-md text-sm font-medium hover:bg-blue-700 transition-colors"
          onClick={() => setIsFormOpen(true)}
        >
          <Plus className="h-4 w-4 mr-2" />
          New Repair
        </button>
      </div>

      {isLoading ? (
        <div className="text-center py-20 text-slate-500">Loading repairs...</div>
      ) : repairs.length === 0 ? (
        <div className="bg-white rounded-xl border border-slate-200 p-12 text-center shadow-sm">
          <Wrench className="h-12 w-12 mx-auto text-slate-300 mb-3" />
          <p className="text-slate-500">No repairs yet. Create one to get started.</p>
        </div>
      ) : (
        <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 xl:grid-cols-6 gap-4">
          {COLUMNS.map((col) => {
            const items = repairsByStatus(col.key);
            return (
              <div key={col.key} className="flex flex-col">
                <div className="flex items-center justify-between mb-3">
                  <h3 className="font-semibold text-slate-900 text-sm">{col.label}</h3>
                  <span className={`px-2 py-0.5 rounded-full text-xs font-medium ${col.color}`}>
                    {items.length}
                  </span>
                </div>
                <div className="space-y-2 min-h-[200px]">
                  {items.map((repair) => (
                    <div
                      key={repair.id}
                      onClick={() => setSelectedRepair(repair)}
                      className="bg-white border border-slate-200 rounded-lg p-3 cursor-pointer hover:shadow-md hover:border-blue-400 transition-all"
                    >
                      <div className="flex justify-between items-start">
                        <span className="text-xs font-mono text-slate-500">
                          {repair.repair_number}
                        </span>
                        {repair.is_under_warranty && (
                          <span className="text-[10px] font-bold bg-green-100 text-green-700 px-1.5 py-0.5 rounded">
                            WARRANTY
                          </span>
                        )}
                      </div>
                      <p className="text-sm font-medium text-slate-900 mt-1 truncate">
                        {repair.reported_issue}
                      </p>
                      <div className="flex items-center justify-between mt-2">
                        <span className="text-xs text-slate-500">
                          {new Date(repair.received_at || repair.created_at).toLocaleDateString()}
                        </span>
                        <ChevronRight className="h-4 w-4 text-slate-400" />
                      </div>
                    </div>
                  ))}
                  {items.length === 0 && (
                    <div className="text-center text-xs text-slate-400 py-4">
                      No items
                    </div>
                  )}
                </div>
              </div>
            );
          })}
        </div>
      )}

      {/* Intake Modal */}
      <RepairFormModal
        isOpen={isFormOpen}
        onClose={() => setIsFormOpen(false)}
        onSuccess={fetchRepairs}
        branchId={user?.branch_id || null}
      />

      {/* Repair Detail Drawer */}
      <RepairDetailDrawer
        repair={selectedRepair}
        onClose={() => setSelectedRepair(null)}
        onUpdate={() => {
          fetchRepairs();
          // If we're editing, refresh the selected repair too
          if (selectedRepair) {
             // Slight delay to allow backend commit
             setTimeout(() => {
               api.get(`/repairs/${selectedRepair.id}`).then(res => setSelectedRepair(res.data));
             }, 300);
          }
        }}
      />

    </div>
  );
}