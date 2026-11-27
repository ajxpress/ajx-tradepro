
import "./LoadingSkeleton.css";

type TableSkeletonProps = {
    rows?: number;
};

type KPICardsSkeletonProps = {
    count?: number;
};

type CardSkeletonProps = {
    height?: string;
};

export function TableSkeleton({ rows = 5 }: TableSkeletonProps) {
    return (
        <div
            className="ajx-skeleton-table ajx-skeleton-pulse"
            aria-label="Loading table"
            role="status"
        >
            <div className="ajx-skeleton-table-header">
                <div className="ajx-skeleton-line ajx-w-32" />
                <div className="ajx-skeleton-line ajx-w-24" />
                <div className="ajx-skeleton-line ajx-w-20" />
                <div className="ajx-skeleton-line ajx-w-28" />
            </div>

            {Array.from({ length: rows }).map((_, index) => (
                <div className="ajx-skeleton-table-row" key={index}>
                    <div className="ajx-skeleton-line ajx-w-48" />
                    <div className="ajx-skeleton-line ajx-w-24" />
                    <div className="ajx-skeleton-pill" />
                    <div className="ajx-skeleton-line ajx-w-16" />
                </div>
            ))}

            <span className="ajx-skeleton-sr-only">Loading table data...</span>
        </div>
    );
}

export function PageHeaderSkeleton() {
    return (
        <div
            className="ajx-skeleton-page-header ajx-skeleton-pulse"
            role="status"
            aria-label="Loading page"
        >
            <div className="ajx-skeleton-page-title-group">
                <div className="ajx-skeleton-line ajx-title-line" />
                <div className="ajx-skeleton-line ajx-subtitle-line" />
            </div>

            <div className="ajx-skeleton-button" />

            <span className="ajx-skeleton-sr-only">Loading page...</span>
        </div>
    );
}

export function KPICardsSkeleton({
    count = 3,
}: KPICardsSkeletonProps) {
    const safeCount = Math.max(1, Math.min(6, count));

    return (
        <div
            className={`ajx-skeleton-kpi-grid ajx-kpi-count-${safeCount} ajx-skeleton-pulse`}
            role="status"
            aria-label="Loading business statistics"
        >
            {Array.from({ length: safeCount }).map((_, index) => (
                <div className="ajx-skeleton-kpi-card" key={index}>
                    <div className="ajx-skeleton-kpi-top">
                        <div className="ajx-skeleton-line ajx-kpi-label" />
                        <div className="ajx-skeleton-icon" />
                    </div>

                    <div className="ajx-skeleton-line ajx-kpi-value" />
                    <div className="ajx-skeleton-line ajx-kpi-caption" />
                </div>
            ))}

            <span className="ajx-skeleton-sr-only">
                Loading business statistics...
            </span>
        </div>
    );
}

export function CardSkeleton({
    height = "h-64",
}: CardSkeletonProps) {
    return (
        <div
            className={`ajx-skeleton-card ajx-skeleton-pulse ${height}`}
            role="status"
            aria-label="Loading content"
        >
            <div className="ajx-skeleton-card-heading">
                <div className="ajx-skeleton-line ajx-card-title" />
                <div className="ajx-skeleton-line ajx-card-action" />
            </div>

            <div className="ajx-skeleton-card-content">
                <div className="ajx-skeleton-line ajx-card-content-line" />
                <div className="ajx-skeleton-line ajx-card-content-line short" />
                <div className="ajx-skeleton-line ajx-card-content-line medium" />
            </div>

            <span className="ajx-skeleton-sr-only">Loading content...</span>
        </div>
    );
}
