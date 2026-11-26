import { cva } from "class-variance-authority";
import { cn } from "../../lib/utils.js";

const badgeVariants = cva(
  "inline-flex items-center gap-1 rounded-full border px-2.5 py-0.5 text-xs font-semibold transition-colors",
  {
    variants: {
      tone: {
        green:
          "border-emerald-500/25 bg-emerald-500/15 text-emerald-700 dark:bg-emerald-500/20 dark:text-emerald-300",
        amber:
          "border-amber-500/25 bg-amber-500/15 text-amber-800 dark:bg-amber-500/20 dark:text-amber-300",
        red:
          "border-red-500/25 bg-red-500/15 text-red-700 dark:bg-red-500/20 dark:text-red-300",
        blue:
          "border-sky-500/25 bg-sky-500/15 text-sky-700 dark:bg-sky-500/20 dark:text-sky-300",
        gray:
          "border-border bg-secondary text-muted-foreground",
      },
    },
    defaultVariants: {
      tone: "gray",
    },
  }
);

export function Badge({ tone = "gray", className, children, ...props }) {
  return (
    <span className={cn(badgeVariants({ tone }), className)} {...props}>
      {children}
    </span>
  );
}
