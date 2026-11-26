import { cn } from "../../lib/utils.js";

export function Skeleton({ className, ...props }) {
  return (
    <div
      className={cn("animate-pulse rounded-lg bg-muted/80", className)}
      {...props}
    />
  );
}

export function CardSkeleton({ lines = 3 }) {
  return (
    <div className="rounded-2xl border bg-card p-5 shadow-soft space-y-3">
      <Skeleton className="h-5 w-1/3" />
      {Array.from({ length: lines }).map((_, idx) => (
        <Skeleton key={idx} className={cn("h-4", idx === lines - 1 ? "w-2/3" : "w-full")} />
      ))}
    </div>
  );
}

export function TableSkeleton({ rows = 5, cols = 5 }) {
  return (
    <div className="rounded-2xl border bg-card p-5 shadow-soft space-y-3">
      <div className="flex justify-between gap-4">
        <Skeleton className="h-9 w-56" />
        <Skeleton className="h-9 w-28" />
      </div>
      <div className="space-y-2.5 pt-2">
        {Array.from({ length: rows }).map((_, r) => (
          <div key={r} className="grid gap-3" style={{ gridTemplateColumns: `repeat(${cols}, minmax(0, 1fr))` }}>
            {Array.from({ length: cols }).map((__, c) => (
              <Skeleton key={c} className="h-8 w-full" />
            ))}
          </div>
        ))}
      </div>
    </div>
  );
}
