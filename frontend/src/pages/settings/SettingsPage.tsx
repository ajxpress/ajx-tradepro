import { api, extractErrorMessage } from "@/lib/api";
import { useAuthStore } from "@/lib/auth";
import { AlertCircle, CheckCircle, Loader2, Lock, Save } from "lucide-react";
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
    discount_policy: { role_max_percent: Record<string, string> };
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
        discount_policy: { role_max_percent: { CASHIER: "5", MANAGER: "30", OWNER: "100" } },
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
                discount_policy: {
                    role_max_percent: {
                        CASHIER: String(res.data.settings.discount_policy?.role_max_percent?.CASHIER ?? "5"),
                        MANAGER: String(res.data.settings.discount_policy?.role_max_percent?.MANAGER ?? "30"),
                        OWNER: String(res.data.settings.discount_policy?.role_max_percent?.OWNER ?? "100"),
                    },
                },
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

                {/* Discount authorization */}
                <div className="bg-white rounded-xl border border-slate-200 shadow-sm p-6 space-y-4">
                    <h2 className="font-semibold text-slate-900 border-b border-slate-100 pb-2">Discount Limits</h2>
                    <div className="grid grid-cols-1 sm:grid-cols-3 gap-4">
                        {(["CASHIER", "MANAGER", "OWNER"] as const).map((role) => (
                            <div key={role}>
                                <label className="block text-sm font-medium text-slate-700 mb-1">{role} maximum (%)</label>
                                <input
                                    type="number"
                                    min="0"
                                    max="100"
                                    step="0.01"
                                    value={settings.discount_policy.role_max_percent[role]}
                                    onChange={(e) => setSettings({
                                        ...settings,
                                        discount_policy: {
                                            role_max_percent: {
                                                ...settings.discount_policy.role_max_percent,
                                                [role]: e.target.value,
                                            },
                                        },
                                    })}
                                    disabled={!isOwner}
                                    className="w-full rounded-md border border-slate-300 px-3 py-2 text-sm disabled:bg-slate-50"
                                />
                            </div>
                        ))}
                    </div>
                    <p className="text-xs text-slate-500">Discounts above the cashier or manager limit require approval from another authorized manager.</p>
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

            {/* ============================================================
                Change Password Section — outside the settings form
                because it uses a different API endpoint (/users/me/change-password)
                and triggers a full logout on success.
                ============================================================ */}
            <ChangePasswordSection />
        </div>
    );
}

// ---------------------------------------------------------------------------
// Change Password — self-service section
// ---------------------------------------------------------------------------
function ChangePasswordSection() {
    const { logout } = useAuthStore();
    const [currentPw, setCurrentPw] = useState("");
    const [newPw, setNewPw] = useState("");
    const [confirmPw, setConfirmPw] = useState("");
    const [submitting, setSubmitting] = useState(false);
    const [error, setError] = useState<string | null>(null);
    const [success, setSuccess] = useState(false);

    const handleSubmit = async (e: React.FormEvent) => {
        e.preventDefault();
        setError(null);

        if (newPw.length < 8) {
            setError("New password must be at least 8 characters");
            return;
        }
        if (newPw !== confirmPw) {
            setError("Passwords do not match");
            return;
        }
        if (currentPw === newPw) {
            setError("New password must differ from the current password");
            return;
        }

        setSubmitting(true);
        try {
            await api.post("/users/me/change-password", {
                current_password: currentPw,
                new_password: newPw,
            });
            setSuccess(true);
            // Give user 1.5s to read the confirmation, then force a clean logout.
            // The server has already invalidated all existing tokens by bumping token_version.
            setTimeout(() => logout(), 1500);
        } catch (err: any) {
            setError(extractErrorMessage(err, "Failed to change password"));
        } finally {
            setSubmitting(false);
        }
    };

    if (success) {
        return (
            <div className="bg-emerald-50 border border-emerald-200 rounded-xl p-6 text-center">
                <CheckCircle size={32} className="text-emerald-600 mx-auto mb-3" />
                <h3 className="text-lg font-bold text-slate-900 mb-2">Password updated</h3>
                <p className="text-sm text-slate-600">
                    You will be logged out shortly. Please sign in with your new password.
                </p>
            </div>
        );
    }

    return (
        <div className="bg-white rounded-xl border border-slate-200 shadow-sm p-6">
            <div className="flex items-center gap-2 mb-4 pb-2 border-b border-slate-100">
                <Lock size={20} className="text-blue-600" />
                <h2 className="font-semibold text-slate-900">Change Password</h2>
            </div>
            <p className="text-sm text-slate-500 mb-6">
                After changing your password, you will be logged out of all active sessions —
                including this one. Sign in again with your new password.
            </p>

            <form onSubmit={handleSubmit} className="space-y-4 max-w-md">
                {error && (
                    <div className="bg-red-50 border border-red-200 rounded-lg p-3 text-sm text-red-700 flex items-center gap-2">
                        <AlertCircle size={16} /> {error}
                    </div>
                )}

                <div>
                    <label className="block text-sm font-medium text-slate-700 mb-1">Current Password</label>
                    <input
                        type="password"
                        required
                        value={currentPw}
                        onChange={(e) => setCurrentPw(e.target.value)}
                        className="w-full rounded-md border border-slate-300 px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-blue-500"
                    />
                </div>

                <div>
                    <label className="block text-sm font-medium text-slate-700 mb-1">New Password</label>
                    <input
                        type="password"
                        required
                        minLength={8}
                        value={newPw}
                        onChange={(e) => setNewPw(e.target.value)}
                        className="w-full rounded-md border border-slate-300 px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-blue-500"
                    />
                    <p className="text-xs text-slate-500 mt-1">At least 8 characters</p>
                </div>

                <div>
                    <label className="block text-sm font-medium text-slate-700 mb-1">Confirm New Password</label>
                    <input
                        type="password"
                        required
                        minLength={8}
                        value={confirmPw}
                        onChange={(e) => setConfirmPw(e.target.value)}
                        className="w-full rounded-md border border-slate-300 px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-blue-500"
                    />
                </div>

                <button
                    type="submit"
                    disabled={submitting}
                    className="flex items-center gap-2 px-4 py-2 bg-blue-600 hover:bg-blue-700 text-white rounded-lg font-semibold disabled:opacity-50"
                >
                    {submitting && <Loader2 size={16} className="animate-spin" />}
                    {submitting ? "Updating..." : "Update Password"}
                </button>
            </form>
        </div>
    );
}