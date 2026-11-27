import { api } from "@/lib/api";
import { AlertTriangle, Info, Save } from "lucide-react";
import { useEffect, useState } from "react";

type Config = {
    mpesa_method: string;
    mpesa_display_name: string;
    mpesa_number: string | null;
    mpesa_account_number: string | null;
    mpesa_instructions: string | null;
    payment_cancellation_hours: number;
};

const METHOD_OPTIONS = [
    { value: "TILL", label: "Buy Goods (Till)" },
    { value: "POCHI", label: "Pochi la Biashara" },
    { value: "PAYBILL", label: "Paybill" },
];

function getNumberLabel(method: string): string {
    if (method === "POCHI") return "Phone Number";
    if (method === "PAYBILL") return "Paybill Number";
    return "Till Number";
}

function getNumberPlaceholder(method: string): string {
    if (method === "POCHI") return "e.g. 0712345678";
    if (method === "PAYBILL") return "e.g. 400200";
    return "e.g. 1803235";
}

function getMenuDescription(method: string): string {
    if (method === "POCHI") return "M-Pesa → Send Money → Pochi La Biashara";
    if (method === "PAYBILL") return "M-Pesa → Lipa na M-Pesa → Pay Bill";
    return "M-Pesa → Lipa na M-Pesa → Buy Goods and Services";
}

export default function PlatformSettingsPage() {
    const [config, setConfig] = useState<Config | null>(null);
    const [saving, setSaving] = useState(false);
    const [message, setMessage] = useState<string | null>(null);
    const [error, setError] = useState<string | null>(null);

    const load = async () => {
        try {
            const res = await api.get("/subscriptions/admin/payment-config");
            setConfig(res.data);
        } catch (err: any) {
            setError(err.response?.data?.detail || "Failed to load config");
        }
    };

    useEffect(() => {
        load();
    }, []);

    const save = async () => {
        if (!config) return;
        setSaving(true);
        setMessage(null);
        setError(null);

        // Client-side validation matching backend
        if (!config.mpesa_display_name.trim()) {
            setError("Display name is required");
            setSaving(false);
            return;
        }
        if (!config.mpesa_number || !config.mpesa_number.trim()) {
            setError(`${getNumberLabel(config.mpesa_method)} is required`);
            setSaving(false);
            return;
        }
        if (
            config.mpesa_method === "PAYBILL" &&
            (!config.mpesa_account_number || !config.mpesa_account_number.trim())
        ) {
            setError("Paybill Account Number is required for Paybill method");
            setSaving(false);
            return;
        }

        try {
            await api.put("/subscriptions/admin/payment-config", {
                mpesa_method: config.mpesa_method,
                mpesa_display_name: config.mpesa_display_name.trim(),
                mpesa_number: config.mpesa_number.trim(),
                mpesa_account_number:
                    config.mpesa_method === "PAYBILL" && config.mpesa_account_number
                        ? config.mpesa_account_number.trim()
                        : null,
                mpesa_instructions:
                    config.mpesa_instructions && config.mpesa_instructions.trim()
                        ? config.mpesa_instructions.trim()
                        : null,
                payment_cancellation_hours: config.payment_cancellation_hours,
            });
            setMessage("Saved successfully");
            setTimeout(() => setMessage(null), 3000);
            await load();
        } catch (err: any) {
            const detail = err.response?.data?.detail;
            setError(typeof detail === "string" ? detail : "Failed to save config");
        } finally {
            setSaving(false);
        }
    };

    if (!config) return <div className="p-8 text-slate-500">Loading...</div>;

    const previewInstruction = config.mpesa_instructions?.trim()
        ? config.mpesa_instructions
        : `Send Ksh 5,000.00 via ${getMenuDescription(config.mpesa_method)}. ${config.mpesa_method === "PAYBILL"
            ? `Paybill number: ${config.mpesa_number || "[number]"}. Account number: ${config.mpesa_account_number || "[account]"}.`
            : `Number: ${config.mpesa_number || "[number]"}.`
        } Name: ${config.mpesa_display_name || "[name]"}. Then submit the M-Pesa transaction code for verification.`;

    return (
        <div className="p-8 max-w-3xl">
            <h1 className="text-3xl font-extrabold text-white mb-1">Platform Settings</h1>
            <p className="text-sm text-slate-500 mb-8">
                M-Pesa receiver details shown to tenants on the Billing page.
            </p>

            {/* M-Pesa Method Selector */}
            <div className="bg-[#0f131c] border border-slate-800 rounded-xl p-6 space-y-5">
                <div>
                    <label className="block text-[10px] uppercase tracking-widest text-slate-500 font-bold mb-2">
                        M-Pesa Method
                    </label>
                    <div className="grid grid-cols-3 gap-2">
                        {METHOD_OPTIONS.map((opt) => (
                            <button
                                key={opt.value}
                                type="button"
                                onClick={() =>
                                    setConfig({ ...config, mpesa_method: opt.value })
                                }
                                className={`py-3 rounded-lg text-sm font-bold ${config.mpesa_method === opt.value
                                        ? "bg-amber-500 text-black"
                                        : "bg-slate-800 text-slate-400 hover:bg-slate-700"
                                    }`}
                            >
                                {opt.label}
                            </button>
                        ))}
                    </div>
                    <p className="text-[10px] text-slate-500 mt-2">
                        Menu path shown to tenants: <span className="font-mono text-slate-400">{getMenuDescription(config.mpesa_method)}</span>
                    </p>
                </div>

                {/* Display Name */}
                <div>
                    <label className="block text-[10px] uppercase tracking-widest text-slate-500 font-bold mb-2">
                        Display Name <span className="text-red-400">*</span>
                    </label>
                    <input
                        value={config.mpesa_display_name}
                        onChange={(e) =>
                            setConfig({ ...config, mpesa_display_name: e.target.value })
                        }
                        placeholder="e.g. AJX TradePro Ltd"
                        className="w-full bg-slate-900 border border-slate-700 rounded-lg px-3 py-2 text-sm text-white focus:outline-none focus:border-amber-500"
                    />
                    <p className="text-[10px] text-slate-500 mt-1">
                        The business name shown to tenants — usually the M-Pesa-registered name.
                    </p>
                </div>

                {/* Destination Number (label + placeholder change by method) */}
                <div>
                    <label className="block text-[10px] uppercase tracking-widest text-slate-500 font-bold mb-2">
                        {getNumberLabel(config.mpesa_method)} <span className="text-red-400">*</span>
                    </label>
                    <input
                        value={config.mpesa_number || ""}
                        onChange={(e) =>
                            setConfig({ ...config, mpesa_number: e.target.value })
                        }
                        placeholder={getNumberPlaceholder(config.mpesa_method)}
                        className="w-full bg-slate-900 border border-slate-700 rounded-lg px-3 py-2 text-sm text-white font-mono focus:outline-none focus:border-amber-500"
                    />
                </div>

                {/* Account Number — only for PAYBILL */}
                {config.mpesa_method === "PAYBILL" && (
                    <div>
                        <label className="block text-[10px] uppercase tracking-widest text-slate-500 font-bold mb-2">
                            Paybill Account Number <span className="text-red-400">*</span>
                        </label>
                        <input
                            value={config.mpesa_account_number || ""}
                            onChange={(e) =>
                                setConfig({ ...config, mpesa_account_number: e.target.value })
                            }
                            placeholder="e.g. 400200"
                            className="w-full bg-slate-900 border border-slate-700 rounded-lg px-3 py-2 text-sm text-white font-mono focus:outline-none focus:border-amber-500"
                        />
                    </div>
                )}

                {/* Custom Instructions (optional) */}
                <div>
                    <div className="flex justify-between items-start mb-2">
                        <label className="block text-[10px] uppercase tracking-widest text-slate-500 font-bold">
                            Custom Instructions <span className="text-slate-600 font-normal normal-case">(optional)</span>
                        </label>
                        {!config.mpesa_instructions?.trim() && (
                            <span className="text-[10px] text-emerald-400 font-bold uppercase tracking-widest">
                                Auto-generated
                            </span>
                        )}
                    </div>
                    <textarea
                        value={config.mpesa_instructions || ""}
                        onChange={(e) =>
                            setConfig({ ...config, mpesa_instructions: e.target.value })
                        }
                        rows={4}
                        placeholder="Leave blank to auto-generate based on your method and details. Or enter your own step-by-step instructions."
                        className="w-full bg-slate-900 border border-slate-700 rounded-lg px-3 py-2 text-sm text-white focus:outline-none focus:border-amber-500 resize-none"
                    />
                    <div className="flex items-start gap-2 mt-2">
                        <Info size={12} className="text-slate-500 flex-shrink-0 mt-0.5" />
                        <p className="text-[10px] text-slate-500">
                            If left blank, the instruction is auto-generated from the method and fields above.
                            If filled in, it fully replaces the auto-generated text on the tenant's Billing page.
                        </p>
                    </div>
                </div>

                {/* Live Preview */}
                <div>
                    <p className="block text-[10px] uppercase tracking-widest text-slate-500 font-bold mb-2">
                        Live Preview (what tenants will see)
                    </p>
                    <div className="bg-amber-500/10 border border-amber-500/20 rounded-lg p-3">
                        <p className="text-sm text-amber-100 leading-relaxed">
                            {previewInstruction}
                        </p>
                    </div>
                </div>

                {/* Cancellation Window */}
                <div>
                    <label className="block text-[10px] uppercase tracking-widest text-slate-500 font-bold mb-2">
                        Cancellation Window (hours)
                    </label>
                    <input
                        type="number"
                        min="1"
                        max="720"
                        value={config.payment_cancellation_hours}
                        onChange={(e) =>
                            setConfig({
                                ...config,
                                payment_cancellation_hours: Number(e.target.value),
                            })
                        }
                        className="w-full bg-slate-900 border border-slate-700 rounded-lg px-3 py-2 text-sm text-white focus:outline-none focus:border-amber-500"
                    />
                    <p className="text-[10px] text-slate-500 mt-1">
                        How long after payment approval an admin can reverse it.
                    </p>
                </div>

                {/* Save Button + Messages */}
                <div className="flex items-center gap-3 pt-4 border-t border-slate-800">
                    <button
                        onClick={save}
                        disabled={saving}
                        className="flex items-center gap-2 px-4 py-2 bg-amber-500 hover:bg-amber-400 text-black rounded-lg text-sm font-bold disabled:opacity-50"
                    >
                        <Save size={14} /> {saving ? "Saving..." : "Save Configuration"}
                    </button>
                    {message && (
                        <span className="text-xs font-bold text-emerald-400">{message}</span>
                    )}
                    {error && (
                        <span className="text-xs font-bold text-red-400 flex items-center gap-1">
                            <AlertTriangle size={12} /> {error}
                        </span>
                    )}
                </div>
            </div>

            {/* Warning about pending requests */}
            <div className="mt-4 bg-slate-900 border border-slate-800 rounded-lg p-3 flex gap-2 items-start">
                <AlertTriangle size={14} className="text-amber-400 flex-shrink-0 mt-0.5" />
                <p className="text-xs text-slate-400">
                    <strong className="text-white">Note:</strong> Changing these settings affects live tenant Billing pages immediately — including any
                    <strong className="text-white"> AWAITING_PAYMENT</strong> requests that tenants haven't yet paid. Amount and duration of existing requests stay frozen.
                </p>
            </div>
        </div>
    );
}