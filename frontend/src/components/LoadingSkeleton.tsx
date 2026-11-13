export function TableSkeleton({ rows = 5 }: { rows?: number }) {
    return (
        <div className="bg-white border border-slate-200 rounded-xl shadow-sm overflow-hidden animate-pulse">
            <div className="bg-slate-50 border-b border-slate-200 px-6 py-4 flex gap-6">
                <div className="h-4 bg-slate-200 rounded w-32"></div>
                <div className="h-4 bg-slate-200 rounded w-24"></div>
                <div className="h-4 bg-slate-200 rounded w-20"></div>
                <div className="h-4 bg-slate-200 rounded w-28"></div>
            </div>
            {Array.from({ length: rows }).map((_, i) => (
                <div key={i} className="px-6 py-4 border-b border-slate-100 flex gap-6 items-center">
                    <div className="h-4 bg-slate-200 rounded w-48"></div>
                    <div className="h-4 bg-slate-200 rounded w-24"></div>
                    <div className="h-6 bg-slate-200 rounded-full w-20"></div>
                    <div className="h-4 bg-slate-200 rounded w-16"></div>
                </div>
            ))}
        </div>
    );
}

export function PageHeaderSkeleton() {
    return (
        <div className="flex justify-between items-center animate-pulse">
            <div>
                <div className="h-8 w-48 bg-slate-200 rounded"></div>
                <div className="h-4 w-72 bg-slate-200 rounded mt-2"></div>
            </div>
            <div className="h-10 w-32 bg-slate-200 rounded"></div>
        </div>
    );
}

export function KPICardsSkeleton({ count = 3 }: { count?: number }) {
    return (
        <div className={`grid grid-cols-1 md:grid-cols-${count} gap-6 animate-pulse`}>
            {Array.from({ length: count }).map((_, i) => (
                <div key={i} className="bg-white p-6 rounded-xl border border-slate-200 shadow-sm h-32">
                    <div className="h-4 bg-slate-200 rounded w-24"></div>
                    <div className="h-8 bg-slate-200 rounded w-32 mt-4"></div>
                </div>
            ))}
        </div>
    );
}

export function CardSkeleton({ height = "h-64" }: { height?: string }) {
    return (
        <div className={`bg-white rounded-xl border border-slate-200 shadow-sm ${height} animate-pulse`}></div>
    );
}