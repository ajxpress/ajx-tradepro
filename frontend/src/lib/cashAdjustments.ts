import { api } from "./api";

export type AdjustmentType =
    | "PETTY_CASH"
    | "BANK_DEPOSIT"
    | "OWNER_DRAW"
    | "CASH_INJECTION"
    | "OTHER";

export interface CashAdjustment {
    id: string;
    organization_id: string;
    branch_id: string;
    session_id: string | null;
    shift_id: string | null;
    adjustment_type: AdjustmentType;
    amount: string;
    reason: string;
    recorded_by_user_id: string;
    recorded_at: string;
}

export interface CreateAdjustmentPayload {
    branch_id: string;
    session_id?: string;
    shift_id?: string;
    adjustment_type: AdjustmentType;
    amount: number;
    reason: string;
}

export const ADJUSTMENT_LABELS: Record<AdjustmentType, string> = {
    PETTY_CASH: "Petty Cash",
    BANK_DEPOSIT: "Bank Deposit",
    OWNER_DRAW: "Owner Draw",
    CASH_INJECTION: "Cash Injection",
    OTHER: "Other",
};

// Human explanation of the direction each type moves cash. Used in the modal
// to show "this will reduce your drawer by X" previews.
export const ADJUSTMENT_DIRECTION: Record<AdjustmentType, "OUT" | "IN" | "BOTH"> = {
    PETTY_CASH: "OUT",
    BANK_DEPOSIT: "OUT",
    OWNER_DRAW: "OUT",
    CASH_INJECTION: "IN",
    OTHER: "BOTH",
};

export async function createAdjustment(
    payload: CreateAdjustmentPayload
): Promise<CashAdjustment> {
    const { data } = await api.post<CashAdjustment>(
        "/cash-adjustments",
        payload
    );
    return data;
}

export async function listAdjustments(params: {
    branch_id?: string;
    session_id?: string;
    shift_id?: string;
    adjustment_type?: AdjustmentType;
}): Promise<CashAdjustment[]> {
    const qs = new URLSearchParams();
    if (params.branch_id) qs.set("branch_id", params.branch_id);
    if (params.session_id) qs.set("session_id", params.session_id);
    if (params.shift_id) qs.set("shift_id", params.shift_id);
    if (params.adjustment_type) qs.set("adjustment_type", params.adjustment_type);
    const { data } = await api.get<CashAdjustment[]>(
        `/cash-adjustments?${qs.toString()}`
    );
    return data;
}

export async function getAdjustment(
    adjustmentId: string
): Promise<CashAdjustment> {
    const { data } = await api.get<CashAdjustment>(
        `/cash-adjustments/${adjustmentId}`
    );
    return data;
}