import { api } from "@/lib/api";
import { AlertTriangle, Check, CheckCircle2, Copy, Loader2, X } from "lucide-react";
import { useState } from "react";

const EMPTY = {
    organization_name: "",
    organization_code: "",
    business_type: "GENERAL_RETAIL",
    contact_phone: "",
    contact_email: "",
    country: "",
    city: "",
    branch_name: "Main Branch",
    branch_code: "MAIN",
    owner_full_name: "",
    owner_username: "",
    start_trial: true,
    trial_days: 30,
    grace_period_days: 0,
};

interface Props {
    onClose: () => void;
    onSuccess: () => void;
}

export default function OnboardOrgModal({ onClose, onSuccess }: Props) {
    const [form, setForm] = useState(EMPTY);
    const [step, setStep] = useState(1);
    const [saving, setSaving] = useState(false);
    const [error, setError] = useState<string | null>(null);
    const [result, setResult] = useState<any>(null);

    const update = (k: string, v: any) => setForm({ ...form, [k]: v });

    const next = () => {
        setError(null);
        if (step === 1 && (!form.organization_name.trim() || !form.organization_code.trim())) {
            setError("Organization name and code are required.");
            return;
        }
        if (step === 2 && (!form.branch_name.trim() || !form.branch_code.trim())) {
            setError("Branch name and code are required.");
            return;
        }
        setStep(step + 1);
    };

    const prev = () => setStep(Math.max(1, step - 1));

    const submit = async () => {
        setError(null);
        if (!form.owner_full_name.trim()) {
            setError("Owner full name is required.");
            return;
        }
        if (form.owner_username.trim().length < 3) {
            setError("Owner username must be at least 3 characters.");
            return;
        }

        setSaving(true);
        try {
            const res = await api.post("/platform/onboard", {
                organization_name: form.organization_name.trim(),
                organization_code: form.organization_code.trim().toLowerCase(),
                business_type: form.business_type,
                contact_phone: form.contact_phone || null,
                contact_email: form.contact_email || null,
                country: form.country || null,
                city: form.city || null,
                branch_name: form.branch_name.trim(),
                branch_code: form.branch_code.trim().toUpperCase(),
                owner_full_name: form.owner_full_name.trim(),
                owner_username: form.owner_username.trim().toLowerCase(),
                start_trial: form.start_trial,
                trial_days: Number(form.trial_days),
                grace_period_days: Number(form.grace_period_days),
            });
            setResult(res.data);
        } catch (err: any) {
            setError(err.response?.data?.detail || "Unable to onboard organization.");
        } finally {
            setSaving(false);
        }
    };

    const copyCredentials = () => {
        if (!result?.credentials) return;
        const text =
            `AJX TradePro\n\n` +
            `Organization: ${result.organization.name}\n` +
            `Branch: ${result.branch.name}\n\n` +
            `Username: ${result.credentials.username}\n` +
            `Temporary PIN: ${result.credentials.temporary_pin}\n\n` +
            `PIN expires in ${result.credentials.expires_in_minutes} minutes.`;
        navigator.clipboard.writeText(text).then(() => { });
    };

    return (
        <div className="fixed inset-0 z-[60] flex items-center justify-center bg-black/70 p-4">
            <div className="bg-[#0f131c] border border-slate-800 rounded-xl w-full max-w-2xl max-h-[90vh] flex flex-col">
                <div className="p-6 border-b border-slate-800 flex justify-between items-start">
                    <div>
                        <p className="text-[10px] uppercase tracking-widest text-amber-500 font-bold mb-1">Platform Onboarding</p>
                        <h2 className="text-2xl font-extrabold text-white">Add Organization</h2>
                        <p className="text-xs text-slate-500 mt-1">Creates org, first branch, and owner account in one step.</p>
                    </div>
                    <button onClick={onClose} disabled={saving} className="text-slate-500 hover:text-white">
                        <X size={20} />
                    </button>
                </div>

                {!result ? (
                    <>
                        <div className="px-6 py-3 border-b border-slate-800 flex gap-4">
                            {[1, 2, 3].map((n) => (
                                <div
                                    key={n}
                                    className={`flex items-center gap-2 text-xs font-bold uppercase tracking-widest ${step === n ? "text-amber-500" : step > n ? "text-emerald-400" : "text-slate-500"
                                        }`}
                                >
                                    <div className={`h-5 w-5 rounded-full flex items-center justify-center text-[10px] ${step === n ? "bg-amber-500 text-black" : step > n ? "bg-emerald-500 text-black" : "bg-slate-800"
                                        }`}>
                                        {step > n ? <Check size={12} /> : n}
                                    </div>
                                    {n === 1 ? "Organization" : n === 2 ? "Branch" : "Owner"}
                                </div>
                            ))}
                        </div>

                        <div className="p-6 overflow-y-auto flex-1 space-y-4">
                            {error && (
                                <div className="bg-red-500/20 border border-red-500/30 rounded-lg p-3 text-sm text-red-400 flex items-center gap-2">
                                    <AlertTriangle size={16} /> {error}
                                </div>
                            )}

                            {step === 1 && (
                                <>
                                    <div>
                                        <label className="block text-[10px] uppercase tracking-widest text-slate-500 font-bold mb-2">Organization Name</label>
                                        <input
                                            value={form.organization_name}
                                            onChange={(e) => update("organization_name", e.target.value)}
                                            placeholder="e.g. Sunrise Traders"
                                            className="w-full bg-slate-900 border border-slate-700 rounded-lg px-3 py-2 text-sm text-white focus:outline-none focus:border-amber-500"
                                            autoFocus
                                        />
                                    </div>
                                    <div className="grid grid-cols-2 gap-3">
                                        <div>
                                            <label className="block text-[10px] uppercase tracking-widest text-slate-500 font-bold mb-2">Short Code</label>
                                            <input
                                                value={form.organization_code}
                                                onChange={(e) => update("organization_code", e.target.value.toLowerCase())}
                                                placeholder="sunrise"
                                                className="w-full bg-slate-900 border border-slate-700 rounded-lg px-3 py-2 text-sm text-white font-mono focus:outline-none focus:border-amber-500"
                                            />
                                        </div>
                                        <div>
                                            <label className="block text-[10px] uppercase tracking-widest text-slate-500 font-bold mb-2">Business Type</label>
                                            <select
                                                value={form.business_type}
                                                onChange={(e) => update("business_type", e.target.value)}
                                                className="w-full bg-slate-900 border border-slate-700 rounded-lg px-3 py-2 text-sm text-white focus:outline-none focus:border-amber-500"
                                            >
                                                <option value="GENERAL_RETAIL">General Retail</option>
                                                <option value="WHOLESALE_RETAIL">Wholesale / Retail</option>
                                                <option value="ELECTRONICS">Electronics</option>
                                                <option value="HARDWARE">Hardware</option>
                                                <option value="AGROVET">Agrovet</option>
                                                <option value="SUPERMARKET">Supermarket</option>
                                            </select>
                                        </div>
                                    </div>
                                    <div className="grid grid-cols-2 gap-3">
                                        <div>
                                            <label className="block text-[10px] uppercase tracking-widest text-slate-500 font-bold mb-2">Contact Phone</label>
                                            <input value={form.contact_phone} onChange={(e) => update("contact_phone", e.target.value)} placeholder="+254..." className="w-full bg-slate-900 border border-slate-700 rounded-lg px-3 py-2 text-sm text-white focus:outline-none focus:border-amber-500" />
                                        </div>
                                        <div>
                                            <label className="block text-[10px] uppercase tracking-widest text-slate-500 font-bold mb-2">Contact Email</label>
                                            <input type="email" value={form.contact_email} onChange={(e) => update("contact_email", e.target.value)} placeholder="owner@example.com" className="w-full bg-slate-900 border border-slate-700 rounded-lg px-3 py-2 text-sm text-white focus:outline-none focus:border-amber-500" />
                                        </div>
                                    </div>
                                </>
                            )}

                            {step === 2 && (
                                <>
                                    <div>
                                        <label className="block text-[10px] uppercase tracking-widest text-slate-500 font-bold mb-2">Branch Name</label>
                                        <input value={form.branch_name} onChange={(e) => update("branch_name", e.target.value)} placeholder="Main Branch" className="w-full bg-slate-900 border border-slate-700 rounded-lg px-3 py-2 text-sm text-white focus:outline-none focus:border-amber-500" autoFocus />
                                    </div>
                                    <div>
                                        <label className="block text-[10px] uppercase tracking-widest text-slate-500 font-bold mb-2">Branch Code</label>
                                        <input value={form.branch_code} onChange={(e) => update("branch_code", e.target.value.toUpperCase())} placeholder="MAIN" className="w-full bg-slate-900 border border-slate-700 rounded-lg px-3 py-2 text-sm text-white font-mono focus:outline-none focus:border-amber-500" />
                                    </div>
                                </>
                            )}

                            {step === 3 && (
                                <>
                                    <div>
                                        <label className="block text-[10px] uppercase tracking-widest text-slate-500 font-bold mb-2">Owner Full Name</label>
                                        <input value={form.owner_full_name} onChange={(e) => update("owner_full_name", e.target.value)} placeholder="John Kamau" className="w-full bg-slate-900 border border-slate-700 rounded-lg px-3 py-2 text-sm text-white focus:outline-none focus:border-amber-500" autoFocus />
                                    </div>
                                    <div>
                                        <label className="block text-[10px] uppercase tracking-widest text-slate-500 font-bold mb-2">Owner Username</label>
                                        <input value={form.owner_username} onChange={(e) => update("owner_username", e.target.value.toLowerCase())} placeholder="john_owner" className="w-full bg-slate-900 border border-slate-700 rounded-lg px-3 py-2 text-sm text-white font-mono focus:outline-none focus:border-amber-500" />
                                        <p className="text-[10px] text-slate-500 mt-1">Letters, numbers, underscores. Min 3 chars.</p>
                                    </div>

                                    <div className="flex items-center gap-3 bg-slate-900 border border-slate-800 rounded-lg p-3">
                                        <input
                                            type="checkbox"
                                            checked={form.start_trial}
                                            onChange={(e) => update("start_trial", e.target.checked)}
                                            className="h-4 w-4 accent-amber-500"
                                        />
                                        <div>
                                            <p className="text-sm font-semibold text-white">Start free trial</p>
                                            <p className="text-[10px] text-slate-500">Subscription starts in TRIAL state.</p>
                                        </div>
                                    </div>

                                    {form.start_trial && (
                                        <div className="grid grid-cols-2 gap-3">
                                            <div>
                                                <label className="block text-[10px] uppercase tracking-widest text-slate-500 font-bold mb-2">Trial Days</label>
                                                <input type="number" min="1" max="365" value={form.trial_days} onChange={(e) => update("trial_days", e.target.value)} className="w-full bg-slate-900 border border-slate-700 rounded-lg px-3 py-2 text-sm text-white focus:outline-none focus:border-amber-500" />
                                            </div>
                                            <div>
                                                <label className="block text-[10px] uppercase tracking-widest text-slate-500 font-bold mb-2">Grace Period (Days)</label>
                                                <input type="number" min="0" value={form.grace_period_days} onChange={(e) => update("grace_period_days", e.target.value)} className="w-full bg-slate-900 border border-slate-700 rounded-lg px-3 py-2 text-sm text-white focus:outline-none focus:border-amber-500" />
                                            </div>
                                        </div>
                                    )}
                                </>
                            )}
                        </div>

                        <div className="p-6 border-t border-slate-800 flex justify-between">
                            <button
                                onClick={step > 1 ? prev : onClose}
                                disabled={saving}
                                className="px-4 py-2 bg-slate-800 hover:bg-slate-700 rounded-lg text-sm text-slate-300"
                            >
                                {step > 1 ? "Back" : "Cancel"}
                            </button>
                            {step < 3 ? (
                                <button onClick={next} className="px-4 py-2 bg-amber-500 hover:bg-amber-400 text-black rounded-lg text-sm font-bold">
                                    Continue
                                </button>
                            ) : (
                                <button onClick={submit} disabled={saving} className="px-4 py-2 bg-amber-500 hover:bg-amber-400 text-black rounded-lg text-sm font-bold flex items-center gap-2">
                                    {saving ? <><Loader2 size={14} className="animate-spin" /> Creating...</> : <><Check size={14} /> Create Organization</>}
                                </button>
                            )}
                        </div>
                    </>
                ) : (
                    <>
                        <div className="p-6 flex-1 overflow-y-auto">
                            <div className="text-center mb-6">
                                <div className="h-16 w-16 rounded-full bg-emerald-500/20 flex items-center justify-center mx-auto mb-3">
                                    <CheckCircle2 size={32} className="text-emerald-400" />
                                </div>
                                <h3 className="text-xl font-bold text-white mb-1">Organization created</h3>
                                <p className="text-sm text-slate-500">Share these credentials with the owner.</p>
                            </div>

                            <div className="bg-slate-900 border border-slate-800 rounded-xl p-4 space-y-3">
                                <div className="flex justify-between">
                                    <span className="text-xs text-slate-500">Organization</span>
                                    <strong className="text-sm text-white">{result.organization.name}</strong>
                                </div>
                                <div className="flex justify-between">
                                    <span className="text-xs text-slate-500">Branch</span>
                                    <strong className="text-sm text-white">{result.branch.name}</strong>
                                </div>
                                <div className="flex justify-between">
                                    <span className="text-xs text-slate-500">Username</span>
                                    <strong className="text-sm font-mono text-white">{result.credentials.username}</strong>
                                </div>
                                <div className="flex justify-between items-center">
                                    <span className="text-xs text-slate-500">Temporary PIN</span>
                                    <strong className="text-2xl font-mono text-amber-500 tracking-widest">{result.credentials.temporary_pin}</strong>
                                </div>
                                <div className="flex justify-between">
                                    <span className="text-xs text-slate-500">Expires In</span>
                                    <strong className="text-sm text-white">{result.credentials.expires_in_minutes} minutes</strong>
                                </div>
                            </div>

                            <div className="mt-4 bg-amber-500/10 border border-amber-500/30 rounded-lg p-3 flex gap-2 items-start">
                                <AlertTriangle size={16} className="text-amber-400 flex-shrink-0 mt-0.5" />
                                <p className="text-xs text-amber-400">The PIN will not be shown again. Copy it now.</p>
                            </div>
                        </div>

                        <div className="p-6 border-t border-slate-800 flex justify-end gap-3">
                            <button onClick={copyCredentials} className="px-4 py-2 bg-slate-800 hover:bg-slate-700 rounded-lg text-sm text-slate-300 flex items-center gap-2">
                                <Copy size={14} /> Copy credentials
                            </button>
                            <button onClick={onSuccess} className="px-4 py-2 bg-amber-500 hover:bg-amber-400 text-black rounded-lg text-sm font-bold flex items-center gap-2">
                                <Check size={14} /> Done
                            </button>
                        </div>
                    </>
                )}
            </div>
        </div>
    );
}