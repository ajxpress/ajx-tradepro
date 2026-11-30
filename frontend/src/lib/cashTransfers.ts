import { api } from "./api";

export type TransferStatus = "PENDING" | "CONFIRMED" | "CANCELLED";

export interface CashTransfer {
    id: string;
    organization_id: string;
    branch_id: string;
    session_id: string;
    source_shift_id: string;
    target_shift_id: string;
    amount: string;
    reason: string | null;
    status: TransferStatus;
    initiated_by_user_id: string;
    initiated_at: string;
    confirmed_by_user_id: string | null;
    confirmed_at: string | null;
    cancelled_at: string | null;
    cancel_reason: string | null;
}

export interface CreateTransferPayload {
    branch_id: string;
    source_shift_id: string;
    target_shift_id: string;
    amount: number;
    reason?: string;
}

export async function createTransfer(
    payload: CreateTransferPayload
): Promise<CashTransfer> {
    const { data } = await api.post<CashTransfer>(
        "/cashier-transfers",
        payload
    );
    return data;
}

export async function listTransfers(params: {
    branch_id?: string;
    session_id?: string;
    status?: TransferStatus;
}): Promise<CashTransfer[]> {
    const qs = new URLSearchParams();
    if (params.branch_id) qs.set("branch_id", params.branch_id);
    if (params.session_id) qs.set("session_id", params.session_id);
    if (params.status) qs.set("status", params.status);
    const { data } = await api.get<CashTransfer[]>(
        `/cashier-transfers?${qs.toString()}`
    );
    return data;
}

export async function getTransfer(transferId: string): Promise<CashTransfer> {
    const { data } = await api.get<CashTransfer>(
        `/cashier-transfers/${transferId}`
    );
    return data;
}

export async function confirmTransfer(
    transferId: string
): Promise<CashTransfer> {
    const { data } = await api.post<CashTransfer>(
        `/cashier-transfers/${transferId}/confirm`
    );
    return data;
}

export async function cancelTransfer(
    transferId: string,
    reason?: string
): Promise<CashTransfer> {
    const { data } = await api.post<CashTransfer>(
        `/cashier-transfers/${transferId}/cancel`,
        { reason }
    );
    return data;
}