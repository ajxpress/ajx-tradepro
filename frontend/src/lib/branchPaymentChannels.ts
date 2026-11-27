import { useEffect, useState } from "react";
import { api } from "./api";

export type PaymentMethod =
    | "CASH"
    | "MPESA"
    | "CARD"
    | "BANK_TRANSFER"
    | "STORE_CREDIT"
    | "ON_ACCOUNT";

export interface PaymentChannel {
    id: string;
    method: PaymentMethod;
    detail: string | null;
    display_name: string;
    enabled: boolean;
}

export interface PaymentChannelListResponse {
    branch_id: string;
    channels: PaymentChannel[];
}

const base = (branchId: string) => `/branches/${branchId}/payment-channels`;

export async function listPaymentChannels(
    branchId: string
): Promise<PaymentChannelListResponse> {
    const { data } = await api.get<PaymentChannelListResponse>(base(branchId));
    return data;
}

export async function replacePaymentChannels(
    branchId: string,
    channels: PaymentChannel[]
): Promise<PaymentChannelListResponse> {
    const { data } = await api.put<PaymentChannelListResponse>(base(branchId), {
        channels,
    });
    return data;
}

export async function addPaymentChannel(
    branchId: string,
    channel: PaymentChannel
): Promise<PaymentChannel> {
    const { data } = await api.post<PaymentChannel>(base(branchId), channel);
    return data;
}

export async function updatePaymentChannel(
    branchId: string,
    channelId: string,
    patch: Partial<Omit<PaymentChannel, "id">>
): Promise<PaymentChannel> {
    const { data } = await api.patch<PaymentChannel>(
        `${base(branchId)}/${channelId}`,
        patch
    );
    return data;
}

export async function deletePaymentChannel(
    branchId: string,
    channelId: string
): Promise<void> {
    await api.delete(`${base(branchId)}/${channelId}`);
}

// ============================================================
// M-Pesa Channels Hook (Phase M3)
// ------------------------------------------------------------
// Loads only the enabled M-Pesa channels configured for a branch.
// Used by the STK Push modal to populate the channel dropdown.
// ============================================================

export function useBranchMpesaChannels(
    branchId: string | null | undefined
) {
    const [channels, setChannels] = useState<PaymentChannel[]>([]);
    const [loading, setLoading] = useState(false);

    useEffect(() => {
        if (!branchId) {
            setChannels([]);
            return;
        }

        let cancelled = false;
        setLoading(true);

        (async () => {
            try {
                const res = await listPaymentChannels(branchId);
                if (cancelled) return;

                // Only enabled M-Pesa channels are relevant for STK Push.
                const mpesaOnly = res.channels.filter(
                    (c) => c.method === "MPESA" && c.enabled
                );
                setChannels(mpesaOnly);
            } catch {
                if (!cancelled) setChannels([]);
            } finally {
                if (!cancelled) setLoading(false);
            }
        })();

        return () => {
            cancelled = true;
        };
    }, [branchId]);

    return { channels, loading };
}