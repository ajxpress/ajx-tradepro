import { AlertTriangle, CheckCircle2, Loader2, X } from "lucide-react";
import { useEffect, useRef, useState } from "react";
import {
    extractErrorMessage,
    getMpesaStatus,
    sendMpesaStkPush,
    type MpesaStatusResponse,
} from "../lib/api";
import {
    useBranchMpesaChannels,
    type PaymentChannel as BranchChannel,
} from "../lib/branchPaymentChannels";

interface Props {
    isOpen: boolean;
    onClose: () => void;
    orderId: string;
    branchId: string;
    orderTotal: number; // amount to charge via STK (full or split portion)
    initialPhone?: string;
    onSuccess: () => void; // called after confirmed payment
}

type Phase =
    | "form"           // user picks channel + enters phone
    | "sending"        // POST in flight
    | "waiting"        // polling every 3s
    | "success"
    | "failed"
    | "timeout";       // 90s elapsed, no final result

const POLL_INTERVAL_MS = 3000;
const TIMEOUT_MS = 90_000;

export default function MpesaStkModal({
    isOpen,
    onClose,
    orderId,
    branchId,
    orderTotal,
    initialPhone,
    onSuccess,
}: Props) {
    const { channels, loading: channelsLoading } = useBranchMpesaChannels(branchId);

    const [phase, setPhase] = useState<Phase>("form");
    const [phone, setPhone] = useState("");
    const [channelId, setChannelId] = useState<string>("");
    const [accountNumber, setAccountNumber] = useState("");
    const [error, setError] = useState<string | null>(null);
    const [attemptId, setAttemptId] = useState<string | null>(null);
    const [lastStatus, setLastStatus] = useState<MpesaStatusResponse | null>(null);
    const [elapsed, setElapsed] = useState(0);
    const [checkingStatus, setCheckingStatus] = useState(false);

    // Refs for cleanup
    const pollTimerRef = useRef<number | null>(null);
    const timeoutTimerRef = useRef<number | null>(null);
    const tickTimerRef = useRef<number | null>(null);
    const successTimerRef = useRef<number | null>(null);
    const cancelledRef = useRef(false);

    // Auto-pick first M-Pesa channel (or recover if current channel was removed)
    useEffect(() => {
        if (channels.length > 0 && !channels.some((c) => c.id === channelId)) {
            setChannelId(channels[0].id);
        }
    }, [channels, channelId]);

    // Reset state when modal opens
    useEffect(() => {
        if (isOpen) {
            clearAllTimers();
            setPhase("form");
            setPhone(initialPhone?.trim() || "");
            setAccountNumber("");
            setError(null);
            setAttemptId(null);
            setLastStatus(null);
            setElapsed(0);
            setCheckingStatus(false);
            cancelledRef.current = false;
        }
    }, [isOpen, initialPhone]);

    // Cleanup all timers
    function clearAllTimers() {
        if (pollTimerRef.current) {
            window.clearInterval(pollTimerRef.current);
            pollTimerRef.current = null;
        }
        if (timeoutTimerRef.current) {
            window.clearTimeout(timeoutTimerRef.current);
            timeoutTimerRef.current = null;
        }
        if (tickTimerRef.current) {
            window.clearInterval(tickTimerRef.current);
            tickTimerRef.current = null;
        }
        if (successTimerRef.current) {
            window.clearTimeout(successTimerRef.current);
            successTimerRef.current = null;
        }
    }

    // Cleanup on unmount
    useEffect(() => {
        return () => {
            cancelledRef.current = true;
            clearAllTimers();
        };
    }, []);

    const selectedChannel: BranchChannel | undefined = channels.find(
        (c) => c.id === channelId
    );
    const isPaybill = selectedChannel?.detail?.toUpperCase() === "PAYBILL";

    function scheduleSuccessCallback(delayMs: number) {
        if (successTimerRef.current) {
            window.clearTimeout(successTimerRef.current);
        }
        successTimerRef.current = window.setTimeout(() => {
            if (!cancelledRef.current) {
                onSuccess();
                onClose();
            }
        }, delayMs);
    }

    async function handleSend() {
        setError(null);

        const trimmed = phone.trim();
        if (!trimmed) {
            setError("Enter the customer's phone number.");
            return;
        }
        if (!channelId) {
            setError("Select an M-Pesa channel first.");
            return;
        }
        if (isPaybill && !accountNumber.trim()) {
            setError("Paybill requires an account number.");
            return;
        }

        setPhase("sending");
        try {
            const channelType =
                (selectedChannel?.detail?.toUpperCase() as "TILL" | "PAYBILL" | "POCHI") ||
                "TILL";

            const res = await sendMpesaStkPush(orderId, {
                phone: trimmed,
                channel_type: channelType,
                account_number: isPaybill ? accountNumber.trim() : undefined,
            });

            if (cancelledRef.current) return;

            setAttemptId(res.mpesa_attempt_id);
            setPhase("waiting");
            startPolling();
        } catch (err: any) {
            if (cancelledRef.current) return;
            setPhase("form");
            setError(extractErrorMessage(err, "Failed to send STK Push."));
        }
    }

    function startPolling() {
        clearAllTimers();
        setElapsed(0);

        // Start elapsed ticker
        const startedAt = Date.now();
        tickTimerRef.current = window.setInterval(() => {
            setElapsed(Math.floor((Date.now() - startedAt) / 1000));
        }, 1000);

        // Poll every 3s
        pollTimerRef.current = window.setInterval(async () => {
            if (cancelledRef.current) return;
            try {
                const status = await getMpesaStatus(orderId);
                if (cancelledRef.current) return;
                setLastStatus(status);

                if (status.status === "SUCCESS") {
                    clearAllTimers();
                    setPhase("success");
                    scheduleSuccessCallback(1500);
                    return;
                }

                if (
                    status.status === "FAILED" ||
                    status.status === "CANCELLED" ||
                    status.status === "RECONCILIATION_REQUIRED"
                ) {
                    clearAllTimers();
                    setPhase("failed");
                    setError(
                        status.result_desc ||
                        (status.status === "CANCELLED"
                            ? "Customer cancelled or the request timed out."
                            : status.status === "RECONCILIATION_REQUIRED"
                                ? "Payment status is uncertain. Verify with M-Pesa before retrying."
                                : "M-Pesa rejected the payment.")
                    );
                    return;
                }
            } catch {
                // Silent — transient poll errors should not abort polling
            }
        }, POLL_INTERVAL_MS);

        // Hard timeout
        timeoutTimerRef.current = window.setTimeout(() => {
            if (cancelledRef.current) return;
            clearAllTimers();
            setPhase("timeout");
        }, TIMEOUT_MS);
    }

    async function handleCheckStatus() {
        if (checkingStatus) return;
        setError(null);
        setCheckingStatus(true);
        try {
            const status = await getMpesaStatus(orderId);
            if (cancelledRef.current) return;
            setLastStatus(status);

            if (status.status === "SUCCESS") {
                clearAllTimers();
                setPhase("success");
                scheduleSuccessCallback(1000);
            } else if (status.status === "PENDING") {
                // Restart polling
                setPhase("waiting");
                startPolling();
            } else {
                clearAllTimers();
                setPhase("failed");
                setError(
                    status.result_desc ||
                    (status.status === "RECONCILIATION_REQUIRED"
                        ? "Payment status is uncertain. Verify with M-Pesa before retrying."
                        : "M-Pesa payment did not complete.")
                );
            }
        } catch (err: any) {
            if (cancelledRef.current) return;
            setError(extractErrorMessage(err, "Could not check status."));
        } finally {
            if (!cancelledRef.current) {
                setCheckingStatus(false);
            }
        }
    }

    function handleClose() {
        cancelledRef.current = true;
        clearAllTimers();
        onClose();
    }

    if (!isOpen) return null;

    const remainingSeconds = Math.max(0, 90 - elapsed);

    return (
        <div className="fixed inset-0 z-[1200] flex items-center justify-center bg-black/50 p-4">
            <div className="bg-white rounded-xl shadow-xl w-full max-w-md">
                {/* Header */}
                <div className="p-5 border-b border-slate-200 flex items-center justify-between">
                    <div>
                        <h2 className="text-lg font-bold text-slate-900">M-Pesa Payment</h2>
                        <p className="text-sm text-slate-500">
                            Amount to charge: KES {orderTotal.toFixed(2)}
                        </p>
                    </div>
                    <button
                        onClick={handleClose}
                        className="p-2 hover:bg-slate-100 rounded-full"
                        aria-label="Close"
                    >
                        <X size={20} />
                    </button>
                </div>

                {/* Body */}
                <div className="p-5 space-y-4">
                    {error && (
                        <div className="px-3 py-2 rounded bg-red-50 border border-red-200 text-red-700 text-sm">
                            {error}
                        </div>
                    )}

                    {phase === "form" && (
                        <>
                            {channelsLoading ? (
                                <div className="text-sm text-slate-500">Loading channels…</div>
                            ) : channels.length === 0 ? (
                                <div className="px-3 py-2 rounded bg-amber-50 border border-amber-200 text-amber-800 text-sm">
                                    No M-Pesa channels are configured for this branch. Ask your
                                    manager to add one in Branch Settings.
                                </div>
                            ) : (
                                <>
                                    <div>
                                        <label className="block text-sm font-medium text-slate-700 mb-1">
                                            M-Pesa Channel
                                        </label>
                                        <select
                                            value={channelId}
                                            onChange={(e) => setChannelId(e.target.value)}
                                            className="w-full rounded-md border border-slate-300 px-3 py-2 text-sm focus:ring-2 focus:ring-blue-500 outline-none"
                                        >
                                            {channels.map((c) => (
                                                <option key={c.id} value={c.id}>
                                                    {c.display_name}
                                                </option>
                                            ))}
                                        </select>
                                    </div>

                                    {isPaybill && (
                                        <div>
                                            <label className="block text-sm font-medium text-slate-700 mb-1">
                                                Account Number
                                            </label>
                                            <input
                                                type="text"
                                                value={accountNumber}
                                                onChange={(e) => setAccountNumber(e.target.value)}
                                                placeholder="e.g. INV-12345"
                                                className="w-full rounded-md border border-slate-300 px-3 py-2 text-sm focus:ring-2 focus:ring-blue-500 outline-none"
                                            />
                                        </div>
                                    )}

                                    <div>
                                        <label className="block text-sm font-medium text-slate-700 mb-1">
                                            Customer Phone
                                        </label>
                                        <input
                                            type="tel"
                                            value={phone}
                                            onChange={(e) => setPhone(e.target.value)}
                                            placeholder="e.g. 0712 345 678"
                                            className="w-full rounded-md border border-slate-300 px-3 py-2 text-sm focus:ring-2 focus:ring-blue-500 outline-none"
                                        />
                                        <p className="text-xs text-slate-500 mt-1">
                                            Accepted: 07XX, 01XX, 254XXX, +254XXX
                                        </p>
                                    </div>
                                </>
                            )}
                        </>
                    )}

                    {phase === "sending" && (
                        <div className="flex items-center gap-3 text-slate-700">
                            <Loader2 size={20} className="animate-spin" />
                            <span>Sending STK Push to customer…</span>
                        </div>
                    )}

                    {phase === "waiting" && (
                        <div className="space-y-3">
                            <div className="flex items-center gap-3 text-slate-700">
                                <Loader2 size={20} className="animate-spin text-blue-600" />
                                <span className="font-medium">
                                    Waiting for customer to enter PIN…
                                </span>
                            </div>
                            <p className="text-sm text-slate-500">
                                They have up to <strong>{remainingSeconds}s</strong> remaining.
                                Check their phone — the STK prompt should have appeared.
                            </p>
                            <div className="w-full bg-slate-100 rounded-full h-1.5 overflow-hidden">
                                <div
                                    className="bg-blue-600 h-1.5 transition-all"
                                    style={{ width: `${Math.min(100, (elapsed / 90) * 100)}%` }}
                                />
                            </div>
                            {attemptId && (
                                <p className="text-xs text-slate-400 font-mono break-all">
                                    Attempt: {attemptId}
                                </p>
                            )}
                        </div>
                    )}

                    {phase === "success" && (
                        <div className="flex items-center gap-3 text-green-700">
                            <CheckCircle2 size={24} />
                            <div>
                                <p className="font-semibold">Payment confirmed!</p>
                                {lastStatus?.receipt_number && (
                                    <p className="text-sm text-slate-600">
                                        Receipt:{" "}
                                        <span className="font-mono">
                                            {lastStatus.receipt_number}
                                        </span>
                                    </p>
                                )}
                            </div>
                        </div>
                    )}

                    {phase === "failed" && (
                        <div className="flex items-start gap-3 text-red-700">
                            <AlertTriangle size={20} className="shrink-0 mt-0.5" />
                            <div>
                                <p className="font-semibold">Payment did not complete</p>
                                {lastStatus?.result_code && (
                                    <p className="text-xs text-slate-500 font-mono mt-1">
                                        Code: {lastStatus.result_code}
                                    </p>
                                )}
                            </div>
                        </div>
                    )}

                    {phase === "timeout" && (
                        <div className="flex items-start gap-3 text-amber-800">
                            <AlertTriangle size={20} className="shrink-0 mt-0.5" />
                            <div>
                                <p className="font-semibold">Still waiting…</p>
                                <p className="text-sm mt-1">
                                    No confirmation from Safaricom after 90 seconds. The customer
                                    may not have received the prompt, or their phone may be off.
                                    You can check the status again, or fall back to entering the
                                    M-Pesa code manually.
                                </p>
                            </div>
                        </div>
                    )}
                </div>

                {/* Footer */}
                <div className="p-4 border-t border-slate-200 flex justify-end gap-2 bg-slate-50 rounded-b-xl">
                    {phase === "form" && (
                        <>
                            <button
                                onClick={handleClose}
                                className="px-4 py-2 text-sm font-medium text-slate-600 hover:bg-slate-200 rounded-lg"
                            >
                                Cancel
                            </button>
                            <button
                                onClick={handleSend}
                                disabled={channels.length === 0}
                                className="px-4 py-2 text-sm font-medium text-white bg-blue-600 hover:bg-blue-700 rounded-lg disabled:opacity-50"
                            >
                                Send STK Push
                            </button>
                        </>
                    )}

                    {phase === "waiting" && (
                        <button
                            onClick={handleClose}
                            className="px-4 py-2 text-sm font-medium text-slate-600 hover:bg-slate-200 rounded-lg"
                        >
                            Cancel waiting
                        </button>
                    )}

                    {phase === "timeout" && (
                        <>
                            <button
                                onClick={handleClose}
                                className="px-4 py-2 text-sm font-medium text-slate-600 hover:bg-slate-200 rounded-lg"
                            >
                                Close
                            </button>
                            <button
                                onClick={handleCheckStatus}
                                disabled={checkingStatus}
                                className="px-4 py-2 text-sm font-medium text-white bg-amber-600 hover:bg-amber-700 rounded-lg disabled:opacity-50 flex items-center gap-2"
                            >
                                {checkingStatus && <Loader2 size={14} className="animate-spin" />}
                                Check Status Again
                            </button>
                        </>
                    )}

                    {phase === "failed" && (
                        <button
                            onClick={() => {
                                setPhase("form");
                                setError(null);
                            }}
                            className="px-4 py-2 text-sm font-medium text-white bg-blue-600 hover:bg-blue-700 rounded-lg"
                        >
                            Try Again
                        </button>
                    )}
                </div>
            </div>
        </div>
    );
}