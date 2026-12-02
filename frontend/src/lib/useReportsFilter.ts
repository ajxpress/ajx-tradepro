import {
    endOfMonth,
    format,
    startOfMonth,
    startOfWeek,
    startOfYear,
    subDays,
    subMonths,
    subYears
} from "date-fns";

export type DateRangePreset =
    | "today"
    | "yesterday"
    | "this_week"
    | "last_7_days"
    | "this_month"
    | "last_month"
    | "last_30_days"
    | "last_3_months"
    | "last_6_months"
    | "this_year"
    | "custom";

export interface DateRange {
    from: string; // yyyy-MM-dd
    to: string;
}

export interface ReportsFilterState {
    preset: DateRangePreset;
    range: DateRange;
    comparison: DateRange;
    branchId: string | null; // null = all branches (owner only)
    label: string; // human-readable label, e.g. "This Month"
}

const STORAGE_KEY = "ajx_reports_filter";

export const PRESETS: { key: DateRangePreset; label: string }[] = [
    { key: "today", label: "Today" },
    { key: "yesterday", label: "Yesterday" },
    { key: "this_week", label: "This Week" },
    { key: "last_7_days", label: "Last 7 Days" },
    { key: "this_month", label: "This Month" },
    { key: "last_month", label: "Last Month" },
    { key: "last_30_days", label: "Last 30 Days" },
    { key: "last_3_months", label: "Last 3 Months" },
    { key: "last_6_months", label: "Last 6 Months" },
    { key: "this_year", label: "This Year" },
    { key: "custom", label: "Custom Range" },
];

function fmt(d: Date): string {
    return format(d, "yyyy-MM-dd");
}

/**
 * Compute the [from, to] date range for a preset.
 * Returns ISO date strings (yyyy-MM-dd) in the browser's local timezone.
 */
export function computeRange(
    preset: DateRangePreset,
    custom?: DateRange
): DateRange {
    const today = new Date();
    today.setHours(0, 0, 0, 0);

    switch (preset) {
        case "today":
            return { from: fmt(today), to: fmt(today) };
        case "yesterday": {
            const y = subDays(today, 1);
            return { from: fmt(y), to: fmt(y) };
        }
        case "this_week": {
            // ISO week: Monday start
            const start = startOfWeek(today, { weekStartsOn: 1 });
            return { from: fmt(start), to: fmt(today) };
        }
        case "last_7_days":
            return { from: fmt(subDays(today, 6)), to: fmt(today) };
        case "this_month": {
            const start = startOfMonth(today);
            return { from: fmt(start), to: fmt(today) };
        }
        case "last_month": {
            const lastMonthEnd = endOfMonth(subMonths(today, 1));
            const lastMonthStart = startOfMonth(lastMonthEnd);
            return { from: fmt(lastMonthStart), to: fmt(lastMonthEnd) };
        }
        case "last_30_days":
            return { from: fmt(subDays(today, 29)), to: fmt(today) };
        case "last_3_months":
            return { from: fmt(subDays(today, 89)), to: fmt(today) };
        case "last_6_months":
            return { from: fmt(subDays(today, 179)), to: fmt(today) };
        case "this_year": {
            const start = startOfYear(today);
            return { from: fmt(start), to: fmt(today) };
        }
        case "custom":
            return custom || { from: fmt(subDays(today, 29)), to: fmt(today) };
    }
}

/**
 * Compute the previous period that a preset compares against.
 *
 * Rules:
 *  - "today"        → "yesterday"
 *  - "this_week"    → previous week (same length)
 *  - "this_month"   → previous calendar month
 *  - "last_month"   → month before that
 *  - "this_year"    → previous calendar year (same date cut-off)
 *  - "last_N_days"  → the N days before the current range
 *  - "custom"       → same span, immediately preceding the from date
 */
export function computeComparison(
    preset: DateRangePreset,
    range: DateRange
): DateRange {
    const from = new Date(range.from + "T00:00:00");
    const to = new Date(range.to + "T00:00:00");
    const span = Math.round((to.getTime() - from.getTime()) / 86400000) + 1;

    switch (preset) {
        case "today":
            return { from: fmt(subDays(from, 1)), to: fmt(subDays(from, 1)) };
        case "yesterday":
            return { from: fmt(subDays(from, 1)), to: fmt(subDays(from, 1)) };
        case "this_week": {
            const prevStart = subDays(from, 7);
            const prevEnd = subDays(to, 7);
            return { from: fmt(prevStart), to: fmt(prevEnd) };
        }
        case "this_month": {
            const prevMonthEnd = subDays(from, 1);
            const prevMonthStart = startOfMonth(prevMonthEnd);
            // clamp `to` to same day-of-month in previous month if shorter
            const candidateEnd = endOfMonth(prevMonthEnd);
            const desiredEnd =
                to.getDate() > candidateEnd.getDate() ? candidateEnd : new Date(
                    prevMonthStart.getFullYear(),
                    prevMonthStart.getMonth(),
                    Math.min(to.getDate(), candidateEnd.getDate())
                );
            return { from: fmt(prevMonthStart), to: fmt(desiredEnd) };
        }
        case "last_month": {
            const prevMonthEnd = subDays(from, 1);
            const prevMonthStart = startOfMonth(prevMonthEnd);
            return { from: fmt(prevMonthStart), to: fmt(prevMonthEnd) };
        }
        case "this_year": {
            const prevYear = subYears(from, 1);
            const prevYearEnd =
                to.getMonth() === 11 && to.getDate() === 31
                    ? new Date(prevYear.getFullYear(), 11, 31)
                    : new Date(
                        prevYear.getFullYear(),
                        to.getMonth(),
                        Math.min(
                            to.getDate(),
                            new Date(prevYear.getFullYear(), to.getMonth() + 1, 0).getDate()
                        )
                    );
            return { from: fmt(prevYear), to: fmt(prevYearEnd) };
        }
        case "last_7_days":
        case "last_30_days":
        case "last_3_months":
        case "last_6_months":
        case "custom": {
            const prevTo = subDays(from, 1);
            const prevFrom = subDays(prevTo, span - 1);
            return { from: fmt(prevFrom), to: fmt(prevTo) };
        }
    }
}

export function buildFilterState(
    preset: DateRangePreset,
    branchId: string | null,
    custom?: DateRange
): ReportsFilterState {
    const range = computeRange(preset, custom);
    const comparison = computeComparison(preset, range);
    const label = PRESETS.find((p) => p.key === preset)?.label || "Custom";
    return { preset, range, comparison, branchId, label };
}

export function loadStoredFilter(): {
    preset: DateRangePreset;
    branchId: string | null;
    custom?: DateRange;
} {
    try {
        const raw = localStorage.getItem(STORAGE_KEY);
        if (!raw) return { preset: "this_month", branchId: null };
        const parsed = JSON.parse(raw);
        return {
            preset: parsed.preset || "this_month",
            branchId: parsed.branchId ?? null,
            custom: parsed.custom,
        };
    } catch {
        return { preset: "this_month", branchId: null };
    }
}

export function persistFilter(state: {
    preset: DateRangePreset;
    branchId: string | null;
    custom?: DateRange;
}): void {
    try {
        localStorage.setItem(STORAGE_KEY, JSON.stringify(state));
    } catch {
        /* storage full or blocked — non-fatal */
    }
}

export function formatDisplayRange(range: DateRange): string {
    const from = new Date(range.from + "T00:00:00");
    const to = new Date(range.to + "T00:00:00");
    if (range.from === range.to) {
        return format(from, "MMM d, yyyy");
    }
    return `${format(from, "MMM d")} – ${format(to, "MMM d, yyyy")}`;
}