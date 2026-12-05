
import { useAuthStore } from "@/lib/auth";
import { format } from "date-fns";
import { Calendar, ChevronDown, Globe } from "lucide-react";
import { useEffect, useRef, useState } from "react";

import {
    PRESETS,
    formatDisplayRange,
    type DateRange,
    type DateRangePreset,
    type ReportsFilterState,
} from "../lib/useReportsFilter";

interface Props {
    state: ReportsFilterState;
    onChange: (next: {
        preset: DateRangePreset;
        branchId: string | null;
        custom?: DateRange;
    }) => void;
    branches?: { id: string; name: string }[];
    showBranchSelector?: boolean;
}

export default function ReportsFilterBar({
    state,
    onChange,
    branches = [],
    showBranchSelector = true,
}: Props) {
    const { user } = useAuthStore();

    const [presetOpen, setPresetOpen] = useState(false);
    const [branchOpen, setBranchOpen] = useState(false);
    const [customOpen, setCustomOpen] = useState(false);

    const [customFrom, setCustomFrom] = useState(state.range.from);
    const [customTo, setCustomTo] = useState(state.range.to);

    const presetRef = useRef<HTMLDivElement>(null);
    const branchRef = useRef<HTMLDivElement>(null);

    const isOwner = user?.role === "OWNER";
    const canSelectBranch = showBranchSelector && isOwner;

    const today = format(new Date(), "yyyy-MM-dd");

    useEffect(() => {
        const handleOutsideClick = (event: MouseEvent) => {
            const target = event.target as Node;

            if (presetRef.current && !presetRef.current.contains(target)) {
                setPresetOpen(false);
            }

            if (branchRef.current && !branchRef.current.contains(target)) {
                setBranchOpen(false);
            }
        };

        const handleEscape = (event: KeyboardEvent) => {
            if (event.key === "Escape") {
                setPresetOpen(false);
                setBranchOpen(false);
                setCustomOpen(false);
            }
        };

        document.addEventListener("mousedown", handleOutsideClick);
        document.addEventListener("keydown", handleEscape);

        return () => {
            document.removeEventListener("mousedown", handleOutsideClick);
            document.removeEventListener("keydown", handleEscape);
        };
    }, []);

    const handlePresetSelect = (preset: DateRangePreset) => {
        setPresetOpen(false);

        if (preset === "custom") {
            setCustomFrom(state.range.from);
            setCustomTo(state.range.to);
            setCustomOpen(true);
            return;
        }

        onChange({
            preset,
            branchId: state.branchId,
        });
    };

    const applyCustom = () => {
        if (!customFrom || !customTo) return;
        if (customFrom > customTo) return;
        if (customFrom > today || customTo > today) return;

        onChange({
            preset: "custom",
            branchId: state.branchId,
            custom: {
                from: customFrom,
                to: customTo,
            },
        });

        setCustomOpen(false);
    };

    const handleBranchSelect = (branchId: string | null) => {
        setBranchOpen(false);

        onChange({
            preset: state.preset,
            branchId,
            custom:
                state.preset === "custom"
                    ? state.range
                    : undefined,
        });
    };

    const branchLabel = !state.branchId
        ? "All Branches"
        : branches.find((branch) => branch.id === state.branchId)?.name ||
        "Selected Branch";

    const invalidCustomRange =
        !customFrom ||
        !customTo ||
        customFrom > customTo ||
        customFrom > today ||
        customTo > today;

    return (
        <div className="reports-filter-bar">
            <div className="reports-filter-row">
                {/* DATE RANGE SELECTOR */}
                <div className="reports-filter-group" ref={presetRef}>
                    <button
                        type="button"
                        className="reports-filter-btn reports-date-filter-btn"
                        onClick={() => {
                            setPresetOpen((open) => !open);
                            setBranchOpen(false);
                        }}
                        aria-haspopup="listbox"
                        aria-expanded={presetOpen}
                    >
                        <Calendar size={16} />

                        <span className="reports-filter-label">
                            {state.label}
                        </span>

                        <span className="reports-filter-dates">
                            {formatDisplayRange(state.range)}
                        </span>

                        <ChevronDown
                            size={14}
                            className={presetOpen ? "rotated" : ""}
                        />
                    </button>

                    {presetOpen && (
                        <div
                            className="reports-filter-menu"
                            role="listbox"
                            aria-label="Select reporting period"
                        >
                            {PRESETS.map((preset) => (
                                <button
                                    type="button"
                                    key={preset.key}
                                    role="option"
                                    aria-selected={
                                        state.preset === preset.key
                                    }
                                    className={`reports-filter-item ${state.preset === preset.key
                                            ? "active"
                                            : ""
                                        }`}
                                    onClick={() =>
                                        handlePresetSelect(preset.key)
                                    }
                                >
                                    {preset.label}
                                </button>
                            ))}
                        </div>
                    )}
                </div>

                {/* BRANCH SELECTOR */}
                {canSelectBranch && (
                    <div className="reports-filter-group" ref={branchRef}>
                        <button
                            type="button"
                            className="reports-filter-btn reports-branch-filter-btn"
                            onClick={() => {
                                setBranchOpen((open) => !open);
                                setPresetOpen(false);
                            }}
                            aria-haspopup="listbox"
                            aria-expanded={branchOpen}
                        >
                            <Globe size={16} />

                            <span className="reports-filter-label">
                                {branchLabel}
                            </span>

                            <ChevronDown
                                size={14}
                                className={branchOpen ? "rotated" : ""}
                            />
                        </button>

                        {branchOpen && (
                            <div
                                className="reports-filter-menu"
                                role="listbox"
                                aria-label="Select branch"
                            >
                                <button
                                    type="button"
                                    role="option"
                                    aria-selected={state.branchId === null}
                                    className={`reports-filter-item ${state.branchId === null
                                            ? "active"
                                            : ""
                                        }`}
                                    onClick={() =>
                                        handleBranchSelect(null)
                                    }
                                >
                                    All Branches
                                </button>

                                {branches.map((branch) => (
                                    <button
                                        type="button"
                                        key={branch.id}
                                        role="option"
                                        aria-selected={
                                            state.branchId === branch.id
                                        }
                                        className={`reports-filter-item ${state.branchId === branch.id
                                                ? "active"
                                                : ""
                                            }`}
                                        onClick={() =>
                                            handleBranchSelect(branch.id)
                                        }
                                    >
                                        {branch.name}
                                    </button>
                                ))}
                            </div>
                        )}
                    </div>
                )}
            </div>

            {/* COMPARISON PERIOD */}
            <div className="reports-filter-comparison">
                <span className="reports-comparison-label">
                    Compared with previous period:
                </span>

                <span className="reports-comparison-dates">
                    {formatDisplayRange(state.comparison)}
                </span>
            </div>

            {/* CUSTOM DATE MODAL */}
            {customOpen && (
                <div
                    className="reports-custom-modal-backdrop"
                    onClick={() => setCustomOpen(false)}
                >
                    <div
                        className="reports-custom-modal"
                        role="dialog"
                        aria-modal="true"
                        aria-labelledby="reports-custom-title"
                        onClick={(event) => event.stopPropagation()}
                    >
                        <div className="reports-custom-header">
                            <div>
                                <h3 id="reports-custom-title">
                                    Custom Date Range
                                </h3>

                                <p>
                                    Select the reporting period you want
                                    to analyse.
                                </p>
                            </div>

                            <button
                                type="button"
                                className="reports-custom-close"
                                onClick={() => setCustomOpen(false)}
                                aria-label="Close date range dialog"
                            >
                                ×
                            </button>
                        </div>

                        <div className="reports-custom-fields">
                            <label htmlFor="reports-custom-from">
                                From

                                <input
                                    id="reports-custom-from"
                                    type="date"
                                    value={customFrom}
                                    max={today}
                                    onChange={(event) =>
                                        setCustomFrom(event.target.value)
                                    }
                                />
                            </label>

                            <label htmlFor="reports-custom-to">
                                To

                                <input
                                    id="reports-custom-to"
                                    type="date"
                                    value={customTo}
                                    min={customFrom || undefined}
                                    max={today}
                                    onChange={(event) =>
                                        setCustomTo(event.target.value)
                                    }
                                />
                            </label>
                        </div>

                        {customFrom && customTo && customFrom > customTo && (
                            <p className="reports-custom-error">
                                The start date must be on or before the end
                                date.
                            </p>
                        )}

                        {(customFrom > today || customTo > today) && (
                            <p className="reports-custom-error">
                                Future dates cannot be used in reports.
                            </p>
                        )}

                        <div className="reports-custom-actions">
                            <button
                                type="button"
                                onClick={() => setCustomOpen(false)}
                            >
                                Cancel
                            </button>

                            <button
                                type="button"
                                onClick={applyCustom}
                                disabled={invalidCustomRange}
                                className="primary"
                            >
                                Apply Date Range
                            </button>
                        </div>
                    </div>
                </div>
            )}
        </div>
    );
}
