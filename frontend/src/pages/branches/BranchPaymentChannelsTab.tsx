import { useEffect, useState } from "react";
import { extractErrorMessage } from "../../lib/api";
import {
    listPaymentChannels,
    replacePaymentChannels,
    type PaymentChannel,
    type PaymentMethod,
} from "../../lib/branchPaymentChannels";

interface Props {
    branchId: string;
}

const METHOD_OPTIONS: { value: PaymentMethod; label: string }[] = [
    { value: "CASH", label: "Cash" },
    { value: "MPESA", label: "M-Pesa" },
    { value: "CARD", label: "Card" },
    { value: "BANK_TRANSFER", label: "Bank Transfer" },
];

const DETAIL_PRESETS: Partial<Record<PaymentMethod, string[]>> = {
    MPESA: ["TILL", "PAYBILL", "POCHI"],
};

function newChannel(): PaymentChannel {
    return {
        id: `ch_${Math.random().toString(36).slice(2, 8)}`,
        method: "MPESA",
        detail: "TILL",
        display_name: "M-Pesa Till",
        enabled: true,
    };
}

export default function BranchPaymentChannelsTab({ branchId }: Props) {
    const [channels, setChannels] = useState<PaymentChannel[]>([]);
    const [loading, setLoading] = useState(true);
    const [saving, setSaving] = useState(false);
    const [error, setError] = useState<string | null>(null);
    const [success, setSuccess] = useState<string | null>(null);

    useEffect(() => {
        let cancelled = false;
        (async () => {
            setLoading(true);
            setError(null);
            try {
                const res = await listPaymentChannels(branchId);
                if (!cancelled) setChannels(res.channels);
            } catch (err) {
                if (!cancelled)
                    setError(extractErrorMessage(err, "Failed to load payment channels"));
            } finally {
                if (!cancelled) setLoading(false);
            }
        })();
        return () => {
            cancelled = true;
        };
    }, [branchId]);

    function update(index: number, patch: Partial<PaymentChannel>) {
        setChannels((prev) =>
            prev.map((c, i) => (i === index ? { ...c, ...patch } : c))
        );
        setSuccess(null);
    }

    function remove(index: number) {
        setChannels((prev) => prev.filter((_, i) => i !== index));
        setSuccess(null);
    }

    function add() {
        setChannels((prev) => [...prev, newChannel()]);
        setSuccess(null);
    }

    async function save() {
        setSaving(true);
        setError(null);
        setSuccess(null);
        try {
            const res = await replacePaymentChannels(branchId, channels);
            setChannels(res.channels);
            setSuccess("Saved.");
        } catch (err) {
            setError(extractErrorMessage(err, "Save failed"));
        } finally {
            setSaving(false);
        }
    }

    const cashCount = channels.filter((c) => c.method === "CASH").length;

    if (loading) {
        return (
            <div className="p-6 text-sm text-gray-500">Loading payment channels…</div>
        );
    }

    return (
        <div className="p-6 max-w-5xl">
            <div className="flex items-start justify-between gap-4 mb-4">
                <div>
                    <h2 className="text-lg font-semibold text-gray-900">
                        Payment Channels
                    </h2>
                    <p className="text-sm text-gray-500 mt-1">
                        Configure which payment methods this branch uses. Sessions and POS
                        will only show channels you enable.
                    </p>
                </div>
                <button
                    type="button"
                    onClick={add}
                    className="shrink-0 px-3 py-1.5 text-sm rounded bg-blue-600 text-white hover:bg-blue-700"
                >
                    + Add Channel
                </button>
            </div>

            {error && (
                <div className="mb-4 px-3 py-2 rounded bg-red-50 border border-red-200 text-red-700 text-sm">
                    {error}
                </div>
            )}
            {success && (
                <div className="mb-4 px-3 py-2 rounded bg-green-50 border border-green-200 text-green-700 text-sm">
                    {success}
                </div>
            )}

            {channels.length === 0 ? (
                <div className="p-6 border border-dashed border-gray-300 rounded text-center text-sm text-gray-500">
                    No channels configured. Click <strong>+ Add Channel</strong> to start.
                </div>
            ) : (
                <div className="overflow-x-auto border border-gray-200 rounded">
                    <table className="w-full text-sm">
                        <thead className="bg-gray-50 text-gray-600">
                            <tr>
                                <th className="text-left p-2 font-medium">Method</th>
                                <th className="text-left p-2 font-medium">Detail</th>
                                <th className="text-left p-2 font-medium">Display Name</th>
                                <th className="text-center p-2 font-medium">Enabled</th>
                                <th className="text-right p-2 font-medium">Actions</th>
                            </tr>
                        </thead>
                        <tbody>
                            {channels.map((ch, idx) => {
                                const presets = DETAIL_PRESETS[ch.method] ?? [];
                                const isOnlyCash = ch.method === "CASH" && cashCount === 1;
                                return (
                                    <tr key={ch.id} className="border-t border-gray-200">
                                        <td className="p-2">
                                            <select
                                                value={ch.method}
                                                disabled={isOnlyCash}
                                                onChange={(e) => {
                                                    const method = e.target.value as PaymentMethod;
                                                    update(idx, {
                                                        method,
                                                        detail: method === "CASH" ? null : ch.detail,
                                                    });
                                                }}
                                                className="border border-gray-300 rounded px-2 py-1 bg-white disabled:bg-gray-100"
                                            >
                                                {METHOD_OPTIONS.map((o) => (
                                                    <option key={o.value} value={o.value}>
                                                        {o.label}
                                                    </option>
                                                ))}
                                            </select>
                                        </td>
                                        <td className="p-2">
                                            {ch.method === "CASH" ? (
                                                <span className="text-gray-400">—</span>
                                            ) : (
                                                <>
                                                    <input
                                                        list={`presets-${idx}`}
                                                        value={ch.detail ?? ""}
                                                        onChange={(e) =>
                                                            update(idx, { detail: e.target.value || null })
                                                        }
                                                        placeholder="e.g. TILL"
                                                        className="border border-gray-300 rounded px-2 py-1 w-32"
                                                    />
                                                    <datalist id={`presets-${idx}`}>
                                                        {presets.map((p) => (
                                                            <option key={p} value={p} />
                                                        ))}
                                                    </datalist>
                                                </>
                                            )}
                                        </td>
                                        <td className="p-2">
                                            <input
                                                value={ch.display_name}
                                                onChange={(e) =>
                                                    update(idx, { display_name: e.target.value })
                                                }
                                                className="border border-gray-300 rounded px-2 py-1 w-full"
                                            />
                                        </td>
                                        <td className="p-2 text-center">
                                            <input
                                                type="checkbox"
                                                checked={ch.enabled}
                                                onChange={(e) =>
                                                    update(idx, { enabled: e.target.checked })
                                                }
                                            />
                                        </td>
                                        <td className="p-2 text-right">
                                            <button
                                                type="button"
                                                onClick={() => remove(idx)}
                                                className="text-red-600 hover:underline text-xs"
                                            >
                                                Remove
                                            </button>
                                        </td>
                                    </tr>
                                );
                            })}
                        </tbody>
                    </table>
                </div>
            )}

            <div className="mt-4 flex justify-end">
                <button
                    type="button"
                    onClick={save}
                    disabled={saving || channels.length === 0}
                    className="px-4 py-2 rounded bg-green-600 text-white hover:bg-green-700 disabled:opacity-50 disabled:cursor-not-allowed"
                >
                    {saving ? "Saving…" : "Save Changes"}
                </button>
            </div>
        </div>
    );
}