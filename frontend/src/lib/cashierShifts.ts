import { api } from "./api";

export interface CashierShift {
    id: string;
    session_id: string;
    user_id: string;
    status: "OPEN" | "CLOSED";
    opening_cash: string;
    expected_cash: string | null;
    actual_cash: string | null;
    variance: string | null;
    opened_at: string;
    closed_at: string | null;
    close_type: "MANUAL" | "AUTO";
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

export async function listActiveShifts(
    branchId?: string
): Promise<CashierShift[]> {
    const url = branchId
        ? `/cashier-shifts/active?branch_id=${branchId}`
        : "/cashier-shifts/active";
    const { data } = await api.get<CashierShift[]>(url);
    return data;
}