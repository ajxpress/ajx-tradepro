import { api } from "@/lib/api";
import { Check, Edit, Plus, X } from "lucide-react";
import { useEffect, useState } from "react";

type Plan = {
    id: string;
    name: string;
    description: string | null;
    price: string;
    duration_days: number;
    is_active: boolean;
};

export default function PlansPage() {
    const [plans, setPlans] = useState<Plan[]>([]);
    const [loading, setLoading] = useState(true);
    const [editing, setEditing] = useState<Partial<Plan> | null>(null);

    const load = async () => {
        setLoading(true);
        try {
            const res = await api.get("/subscriptions/plans?active_only=false");
            setPlans(res.data);
        } finally {
            setLoading(false);
        }
    };

    useEffect(() => { load(); }, []);

    const save = async () => {
        if (!editing?.name || !editing.price) return;
        const payload = {
            name: editing.name,
            description: editing.description || null,
            price: Number(editing.price),
            duration_days: Number(editing.duration_days || 30),
        };
        if (editing.id) {
            await api.put(`/subscriptions/plans/${editing.id}`, payload);
        } else {
            await api.post("/subscriptions/plans", payload);
        }
        setEditing(null);
        load();
    };

    const toggleActive = async (plan: Plan) => {
        const endpoint = plan.is_active ? "deactivate" : "activate";
        await api.patch(`/subscriptions/plans/${plan.id}/${endpoint}`);
        load();
    };

    return (
        <div className="p-8">
            <div className="flex justify-between items-start mb-8">
                <div>
                    <h1 className="text-3xl font-extrabold text-white">Subscription Plans</h1>
                    <p className="text-sm text-slate-500 mt-1">Define pricing tiers available to tenants.</p>
                </div>
                <button
                    onClick={() => setEditing({ duration_days: 30, is_active: true })}
                    className="flex items-center gap-2 px-4 py-2 bg-amber-500 hover:bg-amber-400 text-black rounded-lg text-sm font-bold"
                >
                    <Plus size={14} /> New Plan
                </button>
            </div>

            <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
                {loading ? (
                    <div className="col-span-3 text-slate-500">Loading...</div>
                ) : plans.map(plan => (
                    <div key={plan.id} className={`bg-[#0f131c] border ${plan.is_active ? "border-slate-800" : "border-slate-900 opacity-60"} rounded-xl p-6`}>
                        <div className="flex justify-between items-start mb-4">
                            <div>
                                <h3 className="text-lg font-bold text-white">{plan.name}</h3>
                                <p className="text-xs text-slate-500">{plan.duration_days} days</p>
                            </div>
                            <span className={`text-[10px] font-bold uppercase px-2 py-1 rounded-full ${plan.is_active ? "bg-emerald-500/20 text-emerald-400" : "bg-slate-500/20 text-slate-500"}`}>
                                {plan.is_active ? "Active" : "Inactive"}
                            </span>
                        </div>
                        <p className="text-2xl font-extrabold text-amber-500 mb-2">KSh {Number(plan.price).toLocaleString()}</p>
                        {plan.description && <p className="text-xs text-slate-500 mb-4">{plan.description}</p>}
                        <div className="flex gap-2 pt-4 border-t border-slate-800">
                            <button
                                onClick={() => setEditing(plan)}
                                className="flex-1 py-2 bg-slate-800 hover:bg-slate-700 rounded-lg text-xs font-bold text-slate-300 flex items-center justify-center gap-1"
                            >
                                <Edit size={12} /> Edit
                            </button>
                            <button
                                onClick={() => toggleActive(plan)}
                                className="flex-1 py-2 bg-slate-800 hover:bg-slate-700 rounded-lg text-xs font-bold text-slate-300 flex items-center justify-center gap-1"
                            >
                                {plan.is_active ? <X size={12} /> : <Check size={12} />} {plan.is_active ? "Disable" : "Enable"}
                            </button>
                        </div>
                    </div>
                ))}
            </div>

            {editing && (
                <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/70 p-4">
                    <div className="bg-[#0f131c] border border-slate-800 rounded-xl w-full max-w-md p-6 space-y-4">
                        <h2 className="text-xl font-bold text-white">{editing.id ? "Edit Plan" : "New Plan"}</h2>

                        <input
                            value={editing.name || ""}
                            onChange={(e) => setEditing({ ...editing, name: e.target.value })}
                            placeholder="Plan name"
                            className="w-full bg-slate-900 border border-slate-700 rounded-lg p-3 text-sm text-white placeholder-slate-500 focus:outline-none focus:border-amber-500"
                        />
                        <input
                            value={editing.description || ""}
                            onChange={(e) => setEditing({ ...editing, description: e.target.value })}
                            placeholder="Description (optional)"
                            className="w-full bg-slate-900 border border-slate-700 rounded-lg p-3 text-sm text-white placeholder-slate-500 focus:outline-none focus:border-amber-500"
                        />
                        <div className="grid grid-cols-2 gap-3">
                            <input
                                type="number"
                                value={editing.price || ""}
                                onChange={(e) => setEditing({ ...editing, price: e.target.value })}
                                placeholder="Price (KSh)"
                                className="w-full bg-slate-900 border border-slate-700 rounded-lg p-3 text-sm text-white placeholder-slate-500 focus:outline-none focus:border-amber-500"
                            />
                            <input
                                type="number"
                                value={editing.duration_days || ""}
                                onChange={(e) => setEditing({ ...editing, duration_days: Number(e.target.value) })}
                                placeholder="Days"
                                className="w-full bg-slate-900 border border-slate-700 rounded-lg p-3 text-sm text-white placeholder-slate-500 focus:outline-none focus:border-amber-500"
                            />
                        </div>

                        <div className="flex gap-2 pt-2">
                            <button onClick={() => setEditing(null)} className="flex-1 py-2 bg-slate-800 hover:bg-slate-700 rounded-lg text-sm text-slate-300">Cancel</button>
                            <button onClick={save} className="flex-1 py-2 bg-amber-500 hover:bg-amber-400 text-black rounded-lg text-sm font-bold">Save</button>
                        </div>
                    </div>
                </div>
            )}
        </div>
    );
}