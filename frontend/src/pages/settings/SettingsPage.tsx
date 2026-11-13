import { api } from "@/lib/api";
import { useAuthStore } from "@/lib/auth";
import { AlertCircle, Loader2, Save } from "lucide-react";
import { useEffect, useState } from "react";

type Settings = {
    phone: string;
    email: string;
    address: string;
    tax_pin: string;
    default_tax_rate: string;
    currency: string;
    receipt_header: string;
    receipt_footer: string;
    show_tax_pin: boolean;
    mpesa_paybill: string;
    mpesa_till: string;
};

export default function SettingsPage() {
    const { user } = useAuthStore();
    const [orgName, setOrgName] = useState("");
    const [settings, setSettings] = useState<Settings>({
        phone: "",
        email: "",
        address: "",
        tax_pin: "",
        default_tax_rate: "0",
        currency: "KES",
        receipt_header: "",
        receipt_footer: "Asante! Karibu tena.",
        show_tax_pin: true,
        mpesa_paybill: "",
        mpesa_till: "",
    });
    const [isLoading, setIsLoading] = useState(true);
    const [isSaving, setIsSaving] = useState(false);
    const [message, setMessage] = useState<string | null>(null);
    const [error, setError] = useState<string | null>(null);

    const isOwner = user?.role === "OWNER";

    useEffect(() => {
        api.get("/settings").then((res) => {
            setOrgName(res.data.name);
            setSettings({
                phone: res.data.settings.phone || "",
                email: res.data.settings.email || "",
                address: res.data.settings.address || "",
                tax_pin: res.data.settings.tax_pin || "",
                default_tax_rate: res.data.settings.default_tax_rate || "0",
                currency: res.data.settings.currency || "KES",
                receipt_header: res.data.settings.receipt_header || "",
                receipt_footer: res.data.settings.receipt_footer || "",
                show_tax_pin: res.data.settings.show_tax_pin ?? true,
                mpesa_paybill: res.data.settings.mpesa_paybill || "",
                mpesa_till: res.data.settings.mpesa_till || "",
            });
            setIsLoading(false);
        }).catch(() => setIsLoading(false));
    }, []);

    const handleSave = async (e: React.FormEvent) => {
        e.preventDefault();
        setError(null);
        setMessage(null);
        setIsSaving(true);
        try {
            await api.patch("/settings", settings);
            setMessage("Settings saved successfully");
            setTimeout(() => setMessage(null), 3000);
        } catch (err: any) {
            setError(err.response?.data?.detail || "Failed to save settings");
        } finally {
            setIsSaving(false);
        }
    };

    if (isLoading) return <div className="text-center py-20 text-slate-500">Loading settings...</div>;

    return (
        <div className="space-y-6 max-w-3xl">
            <div>
                <h1 className="text-2xl font-bold text-slate-900">Settings</h1>
                <p className="text-sm text-slate-500">
                    {isOwner ? "Configure your organization" : "View your organization settings"}
                </p>
            </div>

            {message && (
                <div className="bg-green-50 text-green-700 p-3 rounded-md text-sm border border-green-100">
                    {message}
                </div>
            )}
            {error && (
                <div className="bg-red-50 text-red-600 p-3 rounded-md text-sm border border-red-100 flex items-center">
                    <AlertCircle className="h-4 w-4 mr-2" /> {error}
                </div>
            )}

            <form onSubmit={handleSave} className="space-y-6">
                {/* Shop Identity */}
                <div className="bg-white rounded-xl border border-slate-200 shadow-sm p-6 space-y-4">
                    <h2 className="font-semibold text-slate-900 border-b border-slate-100 pb-2">
                        Shop Identity
                    </h2>

                    <div>
                        <label className="block text-sm font-medium text-slate-700 mb-1">Business Name</label>
                        <input
                            value={orgName}
                            disabled
                            className="w-full rounded-md border border-slate-300 px-3 py-2 text-sm bg-slate-50 text-slate-500"
                        />
                        <p className="text-xs text-slate-500 mt-1">Contact support to change business name.</p>
                    </div>

                    <div className="grid grid-cols-2 gap-4">
                        <div>
                            <label className="block text-sm font-medium text-slate-700 mb-1">Phone</label>
                            <input
                                value={settings.phone}
                                onChange={(e) => setSettings({ ...settings, phone: e.target.value })}
                                disabled={!isOwner}
                                placeholder="+254..."
                                className="w-full rounded-md border border-slate-300 px-3 py-2 text-sm focus:outline-none disabled:bg-slate-50"
                            />
                        </div>
                        <div>
                            <label className="block text-sm font-medium text-slate-700 mb-1">Email</label>
                            <input
                                value={settings.email}
                                onChange={(e) => setSettings({ ...settings, email: e.target.value })}
                                disabled={!isOwner}
                                placeholder="info@shop.com"
                                className="w-full rounded-md border border-slate-300 px-3 py-2 text-sm focus:outline-none disabled:bg-slate-50"
                            />
                        </div>
                    </div>

                    <div>
                        <label className="block text-sm font-medium text-slate-700 mb-1">Physical Address</label>
                        <input
                            value={settings.address}
                            onChange={(e) => setSettings({ ...settings, address: e.target.value })}
                            disabled={!isOwner}
                            placeholder="e.g. Tom Mboya Street, Nairobi"
                            className="w-full rounded-md border border-slate-300 px-3 py-2 text-sm focus:outline-none disabled:bg-slate-50"
                        />
                    </div>

                    <div>
                        <label className="block text-sm font-medium text-slate-700 mb-1">Tax PIN (KRA)</label>
                        <input
                            value={settings.tax_pin}
                            onChange={(e) => setSettings({ ...settings, tax_pin: e.target.value })}
                            disabled={!isOwner}
                            placeholder="e.g. P051234567X"
                            className="w-full rounded-md border border-slate-300 px-3 py-2 text-sm focus:outline-none disabled:bg-slate-50"
                        />
                    </div>
                </div>

                {/* Financial */}
                <div className="bg-white rounded-xl border border-slate-200 shadow-sm p-6 space-y-4">
                    <h2 className="font-semibold text-slate-900 border-b border-slate-100 pb-2">
                        Financial
                    </h2>

                    <div className="grid grid-cols-2 gap-4">
                        <div>
                            <label className="block text-sm font-medium text-slate-700 mb-1">Currency</label>
                            <input
                                value={settings.currency}
                                onChange={(e) => setSettings({ ...settings, currency: e.target.value })}
                                disabled={!isOwner}
                                className="w-full rounded-md border border-slate-300 px-3 py-2 text-sm focus:outline-none disabled:bg-slate-50"
                            />
                        </div>
                        <div>
                            <label className="block text-sm font-medium text-slate-700 mb-1">
                                Default Tax Rate
                            </label>
                            <input
                                type="number"
                                step="0.01"
                                min="0"
                                max="1"
                                value={settings.default_tax_rate}
                                onChange={(e) => setSettings({ ...settings, default_tax_rate: e.target.value })}
                                disabled={!isOwner}
                                className="w-full rounded-md border border-slate-300 px-3 py-2 text-sm focus:outline-none disabled:bg-slate-50"
                            />
                            <p className="text-xs text-slate-500 mt-1">0.16 = 16% VAT. 0 = No tax.</p>
                        </div>
                    </div>
                </div>

                {/* Receipt Branding */}
                <div className="bg-white rounded-xl border border-slate-200 shadow-sm p-6 space-y-4">
                    <h2 className="font-semibold text-slate-900 border-b border-slate-100 pb-2">
                        Receipt Customization
                    </h2>

                    <div>
                        <label className="block text-sm font-medium text-slate-700 mb-1">Header Text</label>
                        <input
                            value={settings.receipt_header}
                            onChange={(e) => setSettings({ ...settings, receipt_header: e.target.value })}
                            disabled={!isOwner}
                            placeholder="e.g. Welcome to our shop!"
                            className="w-full rounded-md border border-slate-300 px-3 py-2 text-sm focus:outline-none disabled:bg-slate-50"
                        />
                    </div>

                    <div>
                        <label className="block text-sm font-medium text-slate-700 mb-1">Footer Text</label>
                        <input
                            value={settings.receipt_footer}
                            onChange={(e) => setSettings({ ...settings, receipt_footer: e.target.value })}
                            disabled={!isOwner}
                            placeholder="Asante! Karibu tena."
                            className="w-full rounded-md border border-slate-300 px-3 py-2 text-sm focus:outline-none disabled:bg-slate-50"
                        />
                    </div>

                    <div className="flex items-center space-x-2">
                        <input
                            id="showTaxPin"
                            type="checkbox"
                            checked={settings.show_tax_pin}
                            onChange={(e) => setSettings({ ...settings, show_tax_pin: e.target.checked })}
                            disabled={!isOwner}
                            className="h-4 w-4 rounded border-slate-300 text-blue-600"
                        />
                        <label htmlFor="showTaxPin" className="text-sm text-slate-700">
                            Show Tax PIN on receipt
                        </label>
                    </div>
                </div>

                {/* M-Pesa (placeholder for next step) */}
                <div className="bg-white rounded-xl border border-slate-200 shadow-sm p-6 space-y-4">
                    <h2 className="font-semibold text-slate-900 border-b border-slate-100 pb-2">
                        M-Pesa Integration
                    </h2>

                    <div className="grid grid-cols-2 gap-4">
                        <div>
                            <label className="block text-sm font-medium text-slate-700 mb-1">Paybill Number</label>
                            <input
                                value={settings.mpesa_paybill}
                                onChange={(e) => setSettings({ ...settings, mpesa_paybill: e.target.value })}
                                disabled={!isOwner}
                                placeholder="e.g. 400200"
                                className="w-full rounded-md border border-slate-300 px-3 py-2 text-sm focus:outline-none disabled:bg-slate-50"
                            />
                        </div>
                        <div>
                            <label className="block text-sm font-medium text-slate-700 mb-1">Till Number</label>
                            <input
                                value={settings.mpesa_till}
                                onChange={(e) => setSettings({ ...settings, mpesa_till: e.target.value })}
                                disabled={!isOwner}
                                placeholder="e.g. 123456"
                                className="w-full rounded-md border border-slate-300 px-3 py-2 text-sm focus:outline-none disabled:bg-slate-50"
                            />
                        </div>
                    </div>
                    <p className="text-xs text-slate-500">
                        These will be used once M-Pesa STK push is enabled.
                    </p>
                </div>

                {isOwner && (
                    <div className="flex justify-end">
                        <button
                            type="submit"
                            disabled={isSaving}
                            className="flex items-center px-6 py-2.5 bg-blue-600 text-white rounded-md font-medium hover:bg-blue-700 disabled:opacity-50"
                        >
                            {isSaving ? <Loader2 className="h-4 w-4 mr-2 animate-spin" /> : <Save className="h-4 w-4 mr-2" />}
                            {isSaving ? "Saving..." : "Save Settings"}
                        </button>
                    </div>
                )}
            </form>
        </div>
    );
}