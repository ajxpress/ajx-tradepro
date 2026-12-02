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

    useEffect(() => {
        const onClick = (e: MouseEvent) => {
            if (presetRef.current && !presetRef.current.contains(e.target as Node)) {
                setPresetOpen(false);
            }
            if (branchRef.current && !branchRef.current.contains(e.target as Node)) {
                setBranchOpen(false);
            }
        };
        document.addEventListener("mousedown", onClick);
        return () => document.removeEventListener("mousedown", onClick);
    }, []);

    const handlePresetSelect = (preset: DateRangePreset) => {
        setPresetOpen(false);
        if (preset === "custom") {
            setCustomFrom(state.range.from);
            setCustomTo(state.range.to);
            setCustomOpen(true);
            return;
        }
        onChange({ preset, branchId: state.branchId });
    };

    const applyCustom = () => {
        if (!customFrom || !customTo || customFrom > customTo) return;
        onChange({
            preset: "custom",
            branchId: state.branchId,
            custom: { from: customFrom, to: customTo },
        });
        setCustomOpen(false);
    };

    const handleBranchSelect = (branchId: string | null) => {
        setBranchOpen(false);
        onChange({
            preset: state.preset,
            branchId,
            custom: state.preset === "custom" ? state.range : undefined,
        });
    };

    const branchLabel = !state.branchId
        ? "All Branches"
        : branches.find((b) => b.id === state.branchId)?.name || "Branch";

    return (
        <div className="reports-filter-bar">
            <div className="reports-filter-row">
                <div className="reports-filter-group" ref={presetRef}>
                    <button
                        className="reports-filter-btn"
                        onClick={() => setPresetOpen((o) => !o)}
                        aria-haspopup="listbox"
                        aria-expanded={presetOpen}
                    >
                        <Calendar size={16} />
                        <span>{state.label}</span>
                        <span className="reports-filter-dates">
                            {formatDisplayRange(state.range)}
                        </span>
                        <ChevronDown size={14} className={presetOpen ? "rotated" : ""} />
                    </button>

                    {presetOpen && (
                        <div className="reports-filter-menu" role="listbox">
                            {PRESETS.map((p) => (
                                <button
                                    key={p.key}
                                    role="option"
                                    aria-selected={state.preset === p.key}
                                    className={`reports-filter-item ${state.preset === p.key ? "active" : ""
                                        }`}
                                    onClick={() => handlePresetSelect(p.key)}
                                >
                                    {p.label}
                                </button>
                            ))}
                        </div>
                    )}
                </div>

                {canSelectBranch && (
                    <div className="reports-filter-group" ref={branchRef}>
                        <button
                            className="reports-filter-btn"
                            onClick={() => setBranchOpen((o) => !o)}
                        >
                            <Globe size={16} />
                            <span>{branchLabel}</span>
                            <ChevronDown size={14} className={branchOpen ? "rotated" : ""} />
                        </button>
                        {branchOpen && (
                            <div className="reports-filter-menu">
                                <button
                                    className={`reports-filter-item ${state.branchId === null ? "active" : ""
                                        }`}
                                    onClick={() => handleBranchSelect(null)}
                                >
                                    All Branches
                                </button>
                                {branches.map((b) => (
                                    <button
                                        key={b.id}
                                        className={`reports-filter-item ${state.branchId === b.id ? "active" : ""
                                            }`}
                                        onClick={() => handleBranchSelect(b.id)}
                                    >
                                        {b.name}
                                    </button>
                                ))}
                            </div>
                        )}
                    </div>
                )}
            </div>

            <div className="reports-filter-comparison">
                vs previous period:{" "}
                {formatDisplayRange(state.comparison)}
            </div>

            {customOpen && (
                <div
                    className="reports-custom-modal-backdrop"
                    onClick={() => setCustomOpen(false)}
                >
                    <div
                        className="reports-custom-modal"
                        onClick={(e) => e.stopPropagation()}
                    >
                        <h3>Custom Date Range</h3>
                        <div className="reports-custom-fields">
                            <label>
                                From
                                <input
                                    type="date"
                                    value={customFrom}
                                    max={customTo}
                                    onChange={(e) => setCustomFrom(e.target.value)}
                                />
                            </label>
                            <label>
                                To
                                <input
                                    type="date"
                                    value={customTo}
                                    min={customFrom}
                                    max={format(new Date(), "yyyy-MM-dd")}
                                    onChange={(e) => setCustomTo(e.target.value)}
                                />
                            </label>
                        </div>
                        {customFrom && customTo && customFrom > customTo && (
                            <p className="reports-custom-error">
                                "From" date must be on or before "To" date.
                            </p>
                        )}
                        <div className="reports-custom-actions">
                            <button onClick={() => setCustomOpen(false)}>Cancel</button>
                            <button
                                onClick={applyCustom}
                                disabled={!customFrom || !customTo || customFrom > customTo}
                                className="primary"
                            >
                                Apply
                            </button>
                        </div>
                    </div>
                </div>
            )}
        </div>
    );
}