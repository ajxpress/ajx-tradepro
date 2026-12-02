import { api } from "./api";

export type CashierShiftStatus =
    | "OPEN"
    | "PENDING_APPROVAL"
    | "CLOSED"
    | "CLOSED_AUTO_UNRECONCILED";

export type CashierShiftCloseType = "MANUAL" | "FORCE" | "AUTO";

export interface CashierShift {
    id: string;
    session_id: string;
    user_id: string;
    cashier_name?: string;
    status: CashierShiftStatus;
    opening_cash: string;
    expected_cash: string | null;
    actual_cash: string | null;
    variance: string | null;
    opened_at: string;
    closed_at: string | null;
    close_type: CashierShiftCloseType;
    close_reason: string | null;
    approved_by_user_id: string | null;
    approved_at: string | null;
    approval_notes: string | null;
    notes: string | null;
}

export interface CurrentShiftResponse {
    shift: CashierShift | null;
    expected_cash: string | null;
}

export async function openShift(
    branchId: string,
    openingCash: number
): Promise<CashierShift> {
    const { data } = await api.post<CashierShift>("/cashier-shifts/open", {
        branch_id: branchId,
        opening_cash: openingCash,
    });
    return data;
}

export async function getCurrentShift(
    branchId?: string
): Promise<CurrentShiftResponse> {
    const url = branchId
        ? `/cashier-shifts/current?branch_id=${branchId}`
        : "/cashier-shifts/current";
    const { data } = await api.get<CurrentShiftResponse>(url);
    return data;
}

export async function closeShift(
    shiftId: string,
    actualCash: number,
    notes?: string
): Promise<CashierShift> {
    const { data } = await api.post<CashierShift>(
        `/cashier-shifts/${shiftId}/close`,
        { actual_cash: actualCash, notes }
    );
    return data;
}

export async function forceCloseShift(
    shiftId: string,
    actualCash: number,
    reason: string,
    notes?: string
): Promise<CashierShift> {
    const { data } = await api.post<CashierShift>(
        `/cashier-shifts/${shiftId}/force-close`,
        { actual_cash: actualCash, reason, notes }
    );
    return data;
}

export async function reconcileShift(
    shiftId: string,
    actualCash: number,
    notes?: string
): Promise<CashierShift> {
    const { data } = await api.post<CashierShift>(
        `/cashier-shifts/${shiftId}/reconcile`,
        { actual_cash: actualCash, notes }
    );
    return data;
}

export async function approveShift(
    shiftId: string,
    notes?: string
): Promise<CashierShift> {
    const { data } = await api.post<CashierShift>(
        `/cashier-shifts/${shiftId}/approve`,
        { notes }
    );
    return data;
}

export async function listActiveShifts(
    branchId?: string
): Promise<CashierShift[]> {
    const url = branchId
        ? `/cashier-shifts/active?branch_id=${branchId}`
        : "/cashier-shifts/active";
    const { data } = await api.get<CashierShift[]>(url);
    return data;
}

export async function getShiftDetail(
    shiftId: string
): Promise<CurrentShiftResponse> {
    const { data } = await api.get<CurrentShiftResponse>(
        `/cashier-shifts/${shiftId}`
    );
    return data;
}