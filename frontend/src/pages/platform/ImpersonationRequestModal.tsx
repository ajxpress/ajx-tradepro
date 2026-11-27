import { api } from "@/lib/api";
import { Clock, X } from "lucide-react";
import { useState } from "react";

interface Props {
    orgId: string;
    orgName: string;
    ownerUserId: string;
    ownerName: string;
    onClose: () => void;
}

const DURATION_OPTIONS = [
    { label: "30 minutes", hours: 0.5 },
    { label: "1 hour", hours: 1 },
    { label: "3 hours", hours: 3 },
    { label: "6 hours", hours: 6 },
    { label: "12 hours", hours: 12 },
    { label: "1 day", hours: 24 },
];

export default function ImpersonationRequestModal({ orgId, orgName, ownerUserId, ownerName, onClose }: Props) {
    const [durationOption, setDurationOption] = useState<number | "custom" | "until_ended">(1);
    const [customHours, setCustomHours] = useState("2");
    const [reason, setReason] = useState("");
    const [submitting, setSubmitting] = useState(false);
    const [error, setError] = useState<string | null>(null);
    const [sent, setSent] = useState(false);

    const submit = async () => {
        setSubmitting(true);
        setError(null);
        try {
            let payload: any = {
                target_user_id: ownerUserId,
                reason: reason || null,
            };
            if (durationOption === "until_ended") {
                payload.until_ended = true;
            } else if (durationOption === "custom") {
                payload.duration_hours = Math.max(1, Math.round(Number(customHours)));
            } else {
                payload.duration_hours = durationOption;
            }

            await api.post("/impersonation/request", payload);
            setSent(true);
            setTimeout(onClose, 2000);
        } catch (err: any) {
            setError(err.response?.data?.detail || "Failed to send request");
        } finally {
            setSubmitting(false);
        }
    };

    if (sent) {
        return (
            <div className="fixed inset-0 z-[60] flex items-center justify-center bg-black/70 p-4">
                <div className="bg-[#0f131c] border border-slate-800 rounded-xl w-full max-w-md p-6 text-center">
                    <div className="h-12 w-12 rounded-full bg-emerald-500/20 mx-auto mb-4 flex items-center justify-center">
                        <Clock size={20} className="text-emerald-400" />
                    </div>
                    <h2 className="text-lg font-bold text-white mb-2">Request Sent</h2>
                    <p className="text-sm text-slate-400">
                        Waiting for <strong className="text-white">{ownerName}</strong> to accept. You'll be notified when they respond.
                    </p>
                </div>
            </div>
        );
    }

    return (
        <div className="fixed inset-0 z-[60] flex items-center justify-center bg-black/70 p-4">
            <div className="bg-[#0f131c] border border-slate-800 rounded-xl w-full max-w-md p-6">
                <div className="flex justify-between items-start mb-4">
                    <div>
                        <h2 className="text-xl font-bold text-white">Request Impersonation</h2>
                        <p className="text-xs text-slate-500 mt-1">
                            {orgName} · as {ownerName}
                        </p>
                    </div>
                    <button onClick={onClose} className="text-slate-500 hover:text-white">
                        <X size={20} />
                    </button>
                </div>

                <div className="bg-amber-500/10 border border-amber-500/30 rounded-lg p-3 mb-4">
                    <p className="text-xs text-amber-400">
                        ⚠️ The owner must approve this request. Your actions will be logged.
                    </p>
                </div>

                {error && <div className="bg-red-500/20 border border-red-500/30 rounded-lg p-2 mb-4 text-xs text-red-400">{error}</div>}

                <div className="mb-4">
                    <label className="block text-[10px] uppercase tracking-widest text-slate-500 font-bold mb-2">
                        Duration
                    </label>
                    <div className="grid grid-cols-3 gap-2">
                        {DURATION_OPTIONS.map((opt) => (
                            <button
                                key={opt.hours}
                                onClick={() => setDurationOption(opt.hours)}
                                className={`py-2 rounded-lg text-xs font-bold ${durationOption === opt.hours ? "bg-amber-500 text-black" : "bg-slate-800 text-slate-400 hover:bg-slate-700"}`}
                            >
                                {opt.label}
                            </button>
                        ))}
                        <button
                            onClick={() => setDurationOption("custom")}
                            className={`py-2 rounded-lg text-xs font-bold ${durationOption === "custom" ? "bg-amber-500 text-black" : "bg-slate-800 text-slate-400 hover:bg-slate-700"}`}
                        >
                            Custom
                        </button>
                        <button
                            onClick={() => setDurationOption("until_ended")}
                            className={`col-span-2 py-2 rounded-lg text-xs font-bold ${durationOption === "until_ended" ? "bg-amber-500 text-black" : "bg-slate-800 text-slate-400 hover:bg-slate-700"}`}
                        >
                            Until I exit
                        </button>
                    </div>

                    {durationOption === "custom" && (
                        <div className="mt-2">
                            <input
                                type="number"
                                min="1"
                                max="168"
                                value={customHours}
                                onChange={(e) => setCustomHours(e.target.value)}
                                placeholder="Hours"
                                className="w-full bg-slate-900 border border-slate-700 rounded-lg px-3 py-2 text-sm text-white focus:outline-none focus:border-amber-500"
                            />
                        </div>
                    )}
                </div>

                <div className="mb-4">
                    <label className="block text-[10px] uppercase tracking-widest text-slate-500 font-bold mb-2">
                        Reason (visible to owner)
                    </label>
                    <textarea
                        value={reason}
                        onChange={(e) => setReason(e.target.value)}
                        rows={3}
                        placeholder="e.g. Fixing POS discount bug"
                        className="w-full bg-slate-900 border border-slate-700 rounded-lg p-3 text-sm text-white placeholder-slate-500 focus:outline-none focus:border-amber-500 resize-none"
                    />
                </div>

                <div className="flex gap-2">
                    <button onClick={onClose} className="flex-1 py-2 bg-slate-800 hover:bg-slate-700 rounded-lg text-sm text-slate-300">
                        Cancel
                    </button>
                    <button
                        onClick={submit}
                        disabled={submitting}
                        className="flex-1 py-2 bg-amber-500 hover:bg-amber-400 text-black rounded-lg text-sm font-bold disabled:opacity-50"
                    >
                        {submitting ? "Sending..." : "Send Request"}
                    </button>
                </div>
            </div>
        </div>
    );
}