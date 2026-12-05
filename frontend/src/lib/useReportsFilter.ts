
import {
    endOfMonth,
    format,
    isValid,
    startOfMonth,
    startOfWeek,
    startOfYear,
    subDays,
    subMonths,
    subYears,
} from "date-fns";

// -----------------------------------------------------------------------------
// Types
// -----------------------------------------------------------------------------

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
    from: string;
    to: string;
}

export interface ReportsFilterState {
    preset: DateRangePreset;
    range: DateRange;
    comparison: DateRange;
    branchId: string | null;
    label: string;
}

// -----------------------------------------------------------------------------
// Constants
// -----------------------------------------------------------------------------

const STORAGE_KEY = "ajx_reports_filter";

const DATE_PATTERN = /^\d{4}-\d{2}-\d{2}$/;

export const PRESETS: {
    key: DateRangePreset;
    label: string;
}[] = [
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

const VALID_PRESETS = new Set<string>(
    PRESETS.map((preset) => preset.key)
);

// -----------------------------------------------------------------------------
// Date Helpers
// -----------------------------------------------------------------------------

function getToday(): Date {
    const today = new Date();
    today.setHours(0, 0, 0, 0);
    return today;
}

function fmt(date: Date): string {
    return format(date, "yyyy-MM-dd");
}

function parseDate(value: string): Date | null {
    if (!DATE_PATTERN.test(value)) {
        return null;
    }

    const parsed = new Date(`${value}T00:00:00`);

    if (!isValid(parsed)) {
        return null;
    }

    // Reject impossible dates such as 2026-02-31.
    if (fmt(parsed) !== value) {
        return null;
    }

    return parsed;
}

function isValidDateRange(range: unknown): range is DateRange {
    if (!range || typeof range !== "object") {
        return false;
    }

    const candidate = range as Record<string, unknown>;

    if (
        typeof candidate.from !== "string" ||
        typeof candidate.to !== "string"
    ) {
        return false;
    }

    const from = parseDate(candidate.from);
    const to = parseDate(candidate.to);

    if (!from || !to) {
        return false;
    }

    if (candidate.from > candidate.to) {
        return false;
    }

    if (candidate.to > fmt(getToday())) {
        return false;
    }

    return true;
}

function getInclusiveSpan(range: DateRange): number {
    const from = parseDate(range.from);
    const to = parseDate(range.to);

    if (!from || !to) {
        return 1;
    }

    return Math.round(
        (to.getTime() - from.getTime()) / 86400000
    ) + 1;
}

// -----------------------------------------------------------------------------
// Compute Reporting Range
// -----------------------------------------------------------------------------

export function computeRange(
    preset: DateRangePreset,
    custom?: DateRange
): DateRange {
    const today = getToday();

    switch (preset) {
        case "today":
            return {
                from: fmt(today),
                to: fmt(today),
            };

        case "yesterday": {
            const yesterday = subDays(today, 1);

            return {
                from: fmt(yesterday),
                to: fmt(yesterday),
            };
        }

        case "this_week": {
            // ISO week starts Monday.
            const start = startOfWeek(today, {
                weekStartsOn: 1,
            });

            return {
                from: fmt(start),
                to: fmt(today),
            };
        }

        case "last_7_days":
            return {
                from: fmt(subDays(today, 6)),
                to: fmt(today),
            };

        case "this_month": {
            const start = startOfMonth(today);

            return {
                from: fmt(start),
                to: fmt(today),
            };
        }

        case "last_month": {
            const previousMonth = subMonths(today, 1);
            const start = startOfMonth(previousMonth);
            const end = endOfMonth(previousMonth);

            return {
                from: fmt(start),
                to: fmt(end),
            };
        }

        case "last_30_days":
            return {
                from: fmt(subDays(today, 29)),
                to: fmt(today),
            };

        // Rolling 90 days, including today.
        case "last_3_months":
            return {
                from: fmt(subDays(today, 89)),
                to: fmt(today),
            };

        // Rolling 180 days, including today.
        case "last_6_months":
            return {
                from: fmt(subDays(today, 179)),
                to: fmt(today),
            };

        case "this_year": {
            const start = startOfYear(today);

            return {
                from: fmt(start),
                to: fmt(today),
            };
        }

        case "custom": {
            if (custom && isValidDateRange(custom)) {
                return {
                    from: custom.from,
                    to: custom.to,
                };
            }

            return {
                from: fmt(subDays(today, 29)),
                to: fmt(today),
            };
        }

        default:
            return {
                from: fmt(startOfMonth(today)),
                to: fmt(today),
            };
    }
}

// -----------------------------------------------------------------------------
// Compute Previous Comparison Period
// -----------------------------------------------------------------------------

export function computeComparison(
    preset: DateRangePreset,
    range: DateRange
): DateRange {
    const parsedFrom = parseDate(range.from);
    const parsedTo = parseDate(range.to);

    if (
        !parsedFrom ||
        !parsedTo ||
        range.from > range.to
    ) {
        const fallback = computeRange("this_month");

        return computeComparison(
            "this_month",
            fallback
        );
    }

    const from = parsedFrom;
    const to = parsedTo;

    const span = getInclusiveSpan(range);

    switch (preset) {
        case "today": {
            const previous = subDays(from, 1);

            return {
                from: fmt(previous),
                to: fmt(previous),
            };
        }

        case "yesterday": {
            const previous = subDays(from, 1);

            return {
                from: fmt(previous),
                to: fmt(previous),
            };
        }

        case "this_week": {
            const previousStart = subDays(from, 7);
            const previousEnd = subDays(to, 7);

            return {
                from: fmt(previousStart),
                to: fmt(previousEnd),
            };
        }

        case "this_month": {
            const previousMonthEnd = subDays(from, 1);
            const previousMonthStart = startOfMonth(
                previousMonthEnd
            );

            const lastDay = endOfMonth(
                previousMonthEnd
            ).getDate();

            const desiredDay = Math.min(
                to.getDate(),
                lastDay
            );

            const comparisonEnd = new Date(
                previousMonthStart.getFullYear(),
                previousMonthStart.getMonth(),
                desiredDay
            );

            return {
                from: fmt(previousMonthStart),
                to: fmt(comparisonEnd),
            };
        }

        case "last_month": {
            const previousMonthEnd = subDays(from, 1);
            const previousMonthStart = startOfMonth(
                previousMonthEnd
            );

            return {
                from: fmt(previousMonthStart),
                to: fmt(previousMonthEnd),
            };
        }

        case "this_year": {
            const previousYearStart = subYears(from, 1);

            const previousYearEnd = new Date(
                previousYearStart.getFullYear(),
                to.getMonth(),
                Math.min(
                    to.getDate(),
                    new Date(
                        previousYearStart.getFullYear(),
                        to.getMonth() + 1,
                        0
                    ).getDate()
                )
            );

            return {
                from: fmt(previousYearStart),
                to: fmt(previousYearEnd),
            };
        }

        case "last_7_days":
        case "last_30_days":
        case "last_3_months":
        case "last_6_months":
        case "custom": {
            const previousEnd = subDays(from, 1);

            const previousStart = subDays(
                previousEnd,
                span - 1
            );

            return {
                from: fmt(previousStart),
                to: fmt(previousEnd),
            };
        }

        default: {
            const previousEnd = subDays(from, 1);

            return {
                from: fmt(subDays(previousEnd, span - 1)),
                to: fmt(previousEnd),
            };
        }
    }
}

// -----------------------------------------------------------------------------
// Build Filter State
// -----------------------------------------------------------------------------

export function buildFilterState(
    preset: DateRangePreset,
    branchId: string | null,
    custom?: DateRange
): ReportsFilterState {
    const safePreset: DateRangePreset =
        VALID_PRESETS.has(preset)
            ? preset
            : "this_month";

    const range = computeRange(
        safePreset,
        custom
    );

    const comparison = computeComparison(
        safePreset,
        range
    );

    const label =
        PRESETS.find(
            (item) => item.key === safePreset
        )?.label || "This Month";

    return {
        preset: safePreset,
        range,
        comparison,
        branchId:
            typeof branchId === "string" && branchId.trim()
                ? branchId
                : null,
        label,
    };
}

// -----------------------------------------------------------------------------
// Load Stored Filter
// -----------------------------------------------------------------------------

export function loadStoredFilter(): {
    preset: DateRangePreset;
    branchId: string | null;
    custom?: DateRange;
} {
    const fallback = {
        preset: "this_month" as DateRangePreset,
        branchId: null,
    };

    try {
        const raw = localStorage.getItem(STORAGE_KEY);

        if (!raw) {
            return fallback;
        }

        const parsed: unknown = JSON.parse(raw);

        if (
            !parsed ||
            typeof parsed !== "object" ||
            Array.isArray(parsed)
        ) {
            return fallback;
        }

        const stored = parsed as Record<string, unknown>;

        const preset =
            typeof stored.preset === "string" &&
                VALID_PRESETS.has(stored.preset)
                ? (stored.preset as DateRangePreset)
                : "this_month";

        const branchId =
            typeof stored.branchId === "string" &&
                stored.branchId.trim()
                ? stored.branchId
                : null;

        if (preset === "custom") {
            if (!isValidDateRange(stored.custom)) {
                return {
                    preset: "this_month",
                    branchId,
                };
            }

            return {
                preset: "custom",
                branchId,
                custom: {
                    from: stored.custom.from,
                    to: stored.custom.to,
                },
            };
        }

        return {
            preset,
            branchId,
        };
    } catch {
        return fallback;
    }
}

// -----------------------------------------------------------------------------
// Persist Filter
// -----------------------------------------------------------------------------

export function persistFilter(state: {
    preset: DateRangePreset;
    branchId: string | null;
    custom?: DateRange;
}): void {
    try {
        const safePreset = VALID_PRESETS.has(state.preset)
            ? state.preset
            : "this_month";

        const safeBranchId =
            typeof state.branchId === "string" &&
                state.branchId.trim()
                ? state.branchId
                : null;

        const stored: {
            preset: DateRangePreset;
            branchId: string | null;
            custom?: DateRange;
        } = {
            preset: safePreset,
            branchId: safeBranchId,
        };

        if (
            safePreset === "custom" &&
            state.custom &&
            isValidDateRange(state.custom)
        ) {
            stored.custom = {
                from: state.custom.from,
                to: state.custom.to,
            };
        }

        localStorage.setItem(
            STORAGE_KEY,
            JSON.stringify(stored)
        );
    } catch {
        // Storage may be full, unavailable or blocked.
        // Reporting filters should continue working.
    }
}

// -----------------------------------------------------------------------------
// Display Date Range
// -----------------------------------------------------------------------------

export function formatDisplayRange(
    range: DateRange
): string {
    const from = parseDate(range.from);
    const to = parseDate(range.to);

    if (!from || !to) {
        return "Invalid date range";
    }

    if (range.from === range.to) {
        return format(from, "MMM d, yyyy");
    }

    return `${format(from, "MMM d")} – ${format(to, "MMM d, yyyy")}`;
}
