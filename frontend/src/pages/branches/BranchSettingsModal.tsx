import { api, extractErrorMessage } from "@/lib/api";
import { Loader2, Plus, Save, Trash2, X } from "lucide-react";
import { useEffect, useState } from "react";
import BranchPaymentChannelsTab from "./BranchPaymentChannelsTab";

type ReceiptSettings = {
    header_text?: string;
    footer_text?: string;
    show_tax_pin?: boolean;
    show_cashier_name?: boolean;
    paper_size?: "80mm" | "A4";
    phone?: string;
    email?: string;
    address?: string;
};

type MpesaEnvironment = "sandbox" | "production";

type MpesaChannel = {
    id: string; // e.g., ch_till01
    type: "TILL" | "PAYBILL" | "POCHI";
    shortcode: string; // Store Number (TILL) | Paybill Number (PAYBILL) | Phone Number (POCHI)
    till_number?: string; // Buy Goods Till Number (PartyB) when different from Store Number
    account_number?: string; // Optional default Account Reference (PAYBILL)
    passkey?: string; // Leave blank to keep saved passkey
    has_passkey?: boolean;
};

type MpesaConfig = {
    enabled: boolean;
    environment: MpesaEnvironment;
    consumer_key: string;
    consumer_secret?: string;
    has_consumer_secret?: boolean;
    channels: MpesaChannel[];
};

type BranchSettings = ReceiptSettings & {
    mpesa?: Partial<MpesaConfig> & {
        consumer_secret_encrypted?: string;
        channels?: (Partial<MpesaChannel> & { passkey_encrypted?: string })[];
    };
    [key: string]: unknown;
};

interface BranchSettingsModalProps {
    isOpen: boolean;
    onClose: () => void;
    branchId: string;
    branchName: string;
    initialSettings: BranchSettings | null;
    onSave: () => void;
}

type Tab = "receipt" | "payment_channels" | "mpesa_api";

const inputClass =
    "w-full rounded-md border border-slate-300 px-3 py-2 text-sm focus:ring-2 focus:ring-blue-500 outline-none";

const defaultReceiptSettings: ReceiptSettings = {
    header_text: "",
    footer_text: "Thank you for shopping!",
    show_tax_pin: true,
    show_cashier_name: true,
    paper_size: "80mm",
    phone: "",
    email: "",
    address: "",
};

const defaultMpesaConfig: MpesaConfig = {
    enabled: false,
    environment: "sandbox",
    consumer_key: "",
    consumer_secret: "",
    has_consumer_secret: false,
    channels: [],
};

function getReceiptSettings(source?: Record<string, unknown> | null): ReceiptSettings {
    return {
        header_text: (source?.header_text as string) || "",
        footer_text: (source?.footer_text as string) || "Thank you for shopping!",
        show_tax_pin: (source?.show_tax_pin as boolean | undefined) ?? true,
        show_cashier_name:
            (source?.show_cashier_name as boolean | undefined) ?? true,
        paper_size: (source?.paper_size as "80mm" | "A4") || "80mm",
        phone: (source?.phone as string) || "",
        email: (source?.email as string) || "",
        address: (source?.address as string) || "",
    };
}

export default function BranchSettingsModal({
    isOpen,
    onClose,
    branchId,
    branchName,
    initialSettings,
    onSave,
}: BranchSettingsModalProps) {
    const [isSaving, setIsSaving] = useState(false);
    const [isLoadingMpesa, setIsLoadingMpesa] = useState(false);
    const [error, setError] = useState<string | null>(null);
    const [activeTab, setActiveTab] = useState<Tab>("receipt");

    const [settings, setSettings] = useState<ReceiptSettings>(defaultReceiptSettings);
    const [mpesaForm, setMpesaForm] = useState<MpesaConfig>(defaultMpesaConfig);

    useEffect(() => {
        if (!isOpen) return;
        let cancelled = false;

        const loadBranchSettings = async () => {
            setError(null);
            setIsLoadingMpesa(true);

            const suppliedSettings = (initialSettings || {}) as BranchSettings;
            setSettings(getReceiptSettings(suppliedSettings));

            const populateMpesa = (mpesaSource: any) => {
                setMpesaForm({
                    ...defaultMpesaConfig,
                    enabled: mpesaSource?.enabled ?? false,
                    environment:
                        mpesaSource?.environment === "production"
                            ? "production"
                            : "sandbox",
                    consumer_key: mpesaSource?.consumer_key || "",
                    consumer_secret: "", // Never populate secrets
                    has_consumer_secret: Boolean(
                        mpesaSource?.consumer_secret_encrypted ||
                        mpesaSource?.has_consumer_secret
                    ),
                    channels: (mpesaSource?.channels || []).map((c: any) => ({
                        id: c.id || `ch_${Math.random().toString(36).slice(2, 6)}`,
                        type: c.type || "TILL",
                        shortcode: c.shortcode || "",
                        till_number: c.till_number || "",
                        account_number: c.account_number || "",
                        passkey: "", // Never populate passkeys
                        has_passkey: Boolean(c.passkey_encrypted || c.has_passkey),
                    })),
                });
            };

            populateMpesa(suppliedSettings.mpesa);

            try {
                const response = await api.get(`/branches/${branchId}`);
                if (cancelled) return;

                const branch = response.data || {};
                const fetchedSettings = (branch.settings || {}) as BranchSettings;
                const effectiveSettings =
                    Object.keys(fetchedSettings).length > 0
                        ? fetchedSettings
                        : suppliedSettings;

                setSettings(getReceiptSettings(effectiveSettings));
                populateMpesa(effectiveSettings.mpesa || branch.mpesa);
            } catch (err: any) {
                if (!cancelled) {
                    setError(extractErrorMessage(err, "Could not load settings."));
                }
            } finally {
                if (!cancelled) setIsLoadingMpesa(false);
            }
        };

        loadBranchSettings();
        return () => {
            cancelled = true;
        };
    }, [isOpen, branchId, initialSettings]);

    useEffect(() => {
        if (isOpen) setActiveTab("receipt");
    }, [isOpen]);

    if (!isOpen) return null;

    const handleSaveReceipt = async () => {
        setIsSaving(true);
        setError(null);
        try {
            // Send only receipt keys so Payment Channels and M-Pesa settings are never overwritten
            await api.patch(`/branches/${branchId}`, { settings });
            onSave();
            onClose();
        } catch (err: any) {
            setError(extractErrorMessage(err, "Failed to save receipt settings"));
        } finally {
            setIsSaving(false);
        }
    };

    const handleSaveMpesa = async () => {
        setIsSaving(true);
        setError(null);
        try {
            const channelsPayload = mpesaForm.channels.map((ch) => ({
                id: ch.id,
                type: ch.type,
                shortcode: ch.shortcode.trim(),
                till_number:
                    ch.type === "TILL" ? ch.till_number?.trim() || undefined : undefined,
                account_number:
                    ch.type === "PAYBILL"
                        ? ch.account_number?.trim() || undefined
                        : undefined,
                // Blank passkey tells backend to preserve the existing encrypted passkey
                passkey:
                    ch.type === "POCHI" ? undefined : ch.passkey?.trim() || undefined,
            }));

            const mpesaPayload: Record<string, unknown> = {
                enabled: mpesaForm.enabled,
                environment: mpesaForm.environment,
                consumer_key: mpesaForm.consumer_key.trim(),
                channels: channelsPayload,
            };

            if (mpesaForm.consumer_secret?.trim()) {
                mpesaPayload.consumer_secret = mpesaForm.consumer_secret.trim();
            }

            // Send only mpesa slice so Receipt and Payment Channels settings are never overwritten
            await api.patch(`/branches/${branchId}`, {
                settings: { mpesa: mpesaPayload },
            });

            onSave();
            onClose();
        } catch (err: any) {
            setError(extractErrorMessage(err, "Failed to save M-Pesa API settings"));
        } finally {
            setIsSaving(false);
        }
    };

    const addMpesaChannel = () => {
        setMpesaForm((prev) => ({
            ...prev,
            channels: [
                ...prev.channels,
                {
                    id: `ch_${Math.random().toString(36).slice(2, 6)}`,
                    type: "TILL",
                    shortcode: "",
                    till_number: "",
                    passkey: "",
                    account_number: "",
                    has_passkey: false,
                },
            ],
        }));
    };

    const updateMpesaChannel = (
        id: string,
        field: keyof MpesaChannel,
        value: string
    ) => {
        setMpesaForm((prev) => ({
            ...prev,
            channels: prev.channels.map((c) =>
                c.id === id ? { ...c, [field]: value } : c
            ),
        }));
    };

    const removeMpesaChannel = (id: string) => {
        setMpesaForm((prev) => ({
            ...prev,
            channels: prev.channels.filter((c) => c.id !== id),
        }));
    };

    const tabClass = (tab: Tab) =>
        `px-3 sm:px-4 py-2 text-sm font-medium rounded-t-md whitespace-nowrap transition-colors ${activeTab === tab
            ? "bg-white border border-b-white border-slate-200 text-blue-700 -mb-px"
            : "text-slate-600 hover:text-slate-900 hover:bg-slate-50"
        }`;

    return (
        <div className="fixed inset-0 z-[100] flex items-center justify-center bg-black/50 p-4">
            <div className="bg-white rounded-xl shadow-xl w-full max-w-2xl max-h-[90vh] flex flex-col">
                <div className="p-6 border-b border-slate-200 flex justify-between items-center">
                    <div>
                        <h2 className="text-xl font-bold text-slate-900">Branch Settings</h2>
                        <p className="text-sm text-slate-500">For branch: {branchName}</p>
                    </div>
                    <button type="button" onClick={onClose} className="p-2 hover:bg-slate-100 rounded-full">
                        <X size={20} />
                    </button>
                </div>

                <div className="px-4 sm:px-6 pt-4 border-b border-slate-200 flex gap-1 overflow-x-auto">
                    <button type="button" onClick={() => setActiveTab("receipt")} className={tabClass("receipt")}>
                        Receipt & Contact
                    </button>
                    <button type="button" onClick={() => setActiveTab("payment_channels")} className={tabClass("payment_channels")}>
                        Payment Channels
                    </button>
                    <button type="button" onClick={() => setActiveTab("mpesa_api")} className={tabClass("mpesa_api")}>
                        M-Pesa API
                    </button>
                </div>

                <div className="p-6 space-y-6 overflow-y-auto">
                    {error && (
                        <div className="bg-red-50 text-red-600 p-3 rounded text-sm">
                            {error}
                        </div>
                    )}

                    {activeTab === "receipt" && (
                        <>
                            {/* Keep your existing Receipt Tab UI here */}
                        </>
                    )}

                    {activeTab === "payment_channels" && (
                        <BranchPaymentChannelsTab branchId={branchId} />
                    )}

                    {activeTab === "mpesa_api" && (
                        <div className="space-y-5">
                            <div>
                                <h3 className="text-sm font-bold text-slate-800 uppercase tracking-wider">
                                    M-Pesa Daraja API
                                </h3>
                                <p className="text-sm text-slate-500 mt-1">
                                    Configure Daraja credentials and specific Till/Paybill numbers for this branch.
                                </p>
                            </div>

                            {isLoadingMpesa && (
                                <div className="flex items-center gap-2 text-sm text-slate-500">
                                    <Loader2 size={16} className="animate-spin" /> Loading configuration...
                                </div>
                            )}

                            <label className="flex items-center gap-3 rounded-lg border border-slate-200 p-3 cursor-pointer">
                                <input
                                    type="checkbox"
                                    checked={mpesaForm.enabled}
                                    onChange={(e) =>
                                        setMpesaForm({ ...mpesaForm, enabled: e.target.checked })
                                    }
                                    className="rounded border-slate-300 text-blue-600 focus:ring-blue-500"
                                />
                                <span>
                                    <span className="block text-sm font-medium text-slate-800">
                                        Enable M-Pesa STK Push
                                    </span>
                                    <span className="block text-xs text-slate-500">
                                        Allow this branch to initiate customer phone payment prompts.
                                    </span>
                                </span>
                            </label>

                            <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
                                <div>
                                    <label className="block text-sm font-medium text-slate-700 mb-1">
                                        Environment
                                    </label>
                                    <select
                                        value={mpesaForm.environment}
                                        onChange={(e) =>
                                            setMpesaForm({
                                                ...mpesaForm,
                                                environment: e.target.value as MpesaEnvironment,
                                            })
                                        }
                                        className={inputClass}
                                    >
                                        <option value="sandbox">Sandbox</option>
                                        <option value="production">Production</option>
                                    </select>
                                </div>
                                <div>
                                    <label className="block text-sm font-medium text-slate-700 mb-1">
                                        Consumer Key
                                    </label>
                                    <input
                                        type="text"
                                        value={mpesaForm.consumer_key}
                                        onChange={(e) =>
                                            setMpesaForm({
                                                ...mpesaForm,
                                                consumer_key: e.target.value,
                                            })
                                        }
                                        className={inputClass}
                                        placeholder="Daraja consumer key"
                                    />
                                </div>
                                <div className="sm:col-span-2">
                                    <label className="block text-sm font-medium text-slate-700 mb-1">
                                        Consumer Secret{" "}
                                        {mpesaForm.has_consumer_secret && (
                                            <span className="text-xs font-normal text-green-600">
                                                (Saved)
                                            </span>
                                        )}
                                    </label>
                                    <input
                                        type="password"
                                        value={mpesaForm.consumer_secret || ""}
                                        onChange={(e) =>
                                            setMpesaForm({
                                                ...mpesaForm,
                                                consumer_secret: e.target.value,
                                            })
                                        }
                                        className={inputClass}
                                        placeholder={
                                            mpesaForm.has_consumer_secret
                                                ? "Leave blank to keep the saved secret"
                                                : "Enter Daraja consumer secret"
                                        }
                                    />
                                </div>
                            </div>

                            <div className="border-t border-slate-200 pt-4 mt-4">
                                <div className="flex justify-between items-center mb-3">
                                    <h4 className="text-sm font-semibold text-slate-800">
                                        M-Pesa STK Channels (Till / Paybill / Pochi)
                                    </h4>
                                    <button
                                        type="button"
                                        onClick={addMpesaChannel}
                                        className="text-blue-600 hover:bg-blue-50 px-2 py-1 rounded text-sm flex items-center gap-1"
                                    >
                                        <Plus size={14} /> Add Channel
                                    </button>
                                </div>

                                {mpesaForm.channels.length === 0 ? (
                                    <div className="text-center p-4 border border-dashed border-slate-300 rounded text-sm text-slate-500">
                                        No STK channels added yet.
                                    </div>
                                ) : (
                                    <div className="space-y-4">
                                        {mpesaForm.channels.map((ch) => (
                                            <div
                                                key={ch.id}
                                                className="p-3 border border-slate-200 rounded-lg bg-slate-50 relative"
                                            >
                                                <button
                                                    type="button"
                                                    onClick={() => removeMpesaChannel(ch.id)}
                                                    className="absolute top-3 right-3 text-red-500 hover:bg-red-50 p-1 rounded"
                                                >
                                                    <Trash2 size={16} />
                                                </button>

                                                <div className="grid grid-cols-1 sm:grid-cols-2 gap-3 mt-1 pr-8">
                                                    <div>
                                                        <label className="block text-xs font-medium text-slate-600 mb-1">
                                                            Type
                                                        </label>
                                                        <select
                                                            value={ch.type}
                                                            onChange={(e) =>
                                                                updateMpesaChannel(
                                                                    ch.id,
                                                                    "type",
                                                                    e.target.value
                                                                )
                                                            }
                                                            className={inputClass}
                                                        >
                                                            <option value="TILL">Buy Goods (Till)</option>
                                                            <option value="PAYBILL">Paybill</option>
                                                            <option value="POCHI">Pochi la Biashara</option>
                                                        </select>
                                                    </div>

                                                    <div>
                                                        <label className="block text-xs font-medium text-slate-600 mb-1">
                                                            {ch.type === "TILL"
                                                                ? "Store Number (Head Office)"
                                                                : ch.type === "PAYBILL"
                                                                    ? "Paybill Number"
                                                                    : "Pochi Phone Number"}
                                                        </label>
                                                        <input
                                                            type="text"
                                                            value={ch.shortcode}
                                                            onChange={(e) =>
                                                                updateMpesaChannel(
                                                                    ch.id,
                                                                    "shortcode",
                                                                    e.target.value
                                                                )
                                                            }
                                                            className={inputClass}
                                                            placeholder={
                                                                ch.type === "TILL"
                                                                    ? "e.g. 4117234"
                                                                    : ch.type === "PAYBILL"
                                                                        ? "e.g. 400200 or 174379"
                                                                        : "e.g. 0712 345 678"
                                                            }
                                                        />
                                                    </div>

                                                    {ch.type === "TILL" && (
                                                        <div className="sm:col-span-2">
                                                            <label className="block text-xs font-medium text-slate-600 mb-1">
                                                                Till Number (Buy Goods Till)
                                                            </label>
                                                            <input
                                                                type="text"
                                                                value={ch.till_number || ""}
                                                                onChange={(e) =>
                                                                    updateMpesaChannel(
                                                                        ch.id,
                                                                        "till_number",
                                                                        e.target.value
                                                                    )
                                                                }
                                                                className={inputClass}
                                                                placeholder="e.g. 9876543 (leave blank only if same as Store Number)"
                                                            />
                                                        </div>
                                                    )}

                                                    {ch.type === "PAYBILL" && (
                                                        <div className="sm:col-span-2">
                                                            <label className="block text-xs font-medium text-slate-600 mb-1">
                                                                Default Account Number (Optional)
                                                            </label>
                                                            <input
                                                                type="text"
                                                                value={ch.account_number || ""}
                                                                onChange={(e) =>
                                                                    updateMpesaChannel(
                                                                        ch.id,
                                                                        "account_number",
                                                                        e.target.value
                                                                    )
                                                                }
                                                                className={inputClass}
                                                                placeholder="e.g. INV-123"
                                                            />
                                                        </div>
                                                    )}

                                                    {ch.type === "POCHI" ? (
                                                        <div className="sm:col-span-2 rounded-md border border-amber-200 bg-amber-50 px-3 py-2 text-xs text-amber-800">
                                                            Safaricom&apos;s public Daraja STK Push API does not support Pochi la Biashara directly. Cashiers should record Pochi payments using the manual 10-character M-Pesa code at checkout.
                                                        </div>
                                                    ) : (
                                                        <div className="sm:col-span-2">
                                                            <label className="block text-xs font-medium text-slate-600 mb-1">
                                                                Passkey{" "}
                                                                {ch.has_passkey && (
                                                                    <span className="font-normal text-green-600">
                                                                        (Saved)
                                                                    </span>
                                                                )}
                                                            </label>
                                                            <input
                                                                type="password"
                                                                value={ch.passkey || ""}
                                                                onChange={(e) =>
                                                                    updateMpesaChannel(
                                                                        ch.id,
                                                                        "passkey",
                                                                        e.target.value
                                                                    )
                                                                }
                                                                className={inputClass}
                                                                placeholder={
                                                                    ch.has_passkey
                                                                        ? "Leave blank to keep saved"
                                                                        : "Enter Daraja passkey"
                                                                }
                                                            />
                                                        </div>
                                                    )}
                                                </div>
                                            </div>
                                        ))}
                                    </div>
                                )}
                            </div>
                        </div>
                    )}
                </div>

                <div className="p-6 border-t border-slate-200 flex justify-end gap-3 bg-slate-50 rounded-b-xl">
                    <button
                        type="button"
                        onClick={onClose}
                        className="px-4 py-2 text-sm font-medium text-slate-600 hover:bg-slate-200 rounded-lg transition-colors"
                    >
                        {activeTab === "receipt" ? "Cancel" : "Close"}
                    </button>

                    {(activeTab === "receipt" || activeTab === "mpesa_api") && (
                        <button
                            type="button"
                            onClick={activeTab === "receipt" ? handleSaveReceipt : handleSaveMpesa}
                            disabled={isSaving || (activeTab === "mpesa_api" && isLoadingMpesa)}
                            className="px-4 py-2 text-sm font-medium text-white bg-blue-600 hover:bg-blue-700 rounded-lg flex items-center gap-2 disabled:opacity-50 transition-colors"
                        >
                            {isSaving ? (
                                <Loader2 size={16} className="animate-spin" />
                            ) : (
                                <Save size={16} />
                            )}
                            {activeTab === "mpesa_api"
                                ? "Save M-Pesa Settings"
                                : "Save Settings"}
                        </button>
                    )}
                </div>
            </div>
        </div>
    );
}