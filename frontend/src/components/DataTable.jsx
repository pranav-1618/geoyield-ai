import { useMemo, useState } from "react";
import { ArrowDown, ArrowUp, ArrowUpDown, ChevronLeft, ChevronRight, Download, FilterX, Search } from "lucide-react";
import { useLang } from "../i18n/LanguageContext.jsx";
import { cn } from "../lib/utils.js";
import { Button } from "./ui/button.jsx";
import { Input, Select } from "./ui/input.jsx";
import { EmptyState } from "./ui.jsx";
import { useToast } from "./ToastProvider.jsx";

function escapeCsvCell(val) {
  const s = val === null || val === undefined ? "" : String(val);
  if (/[",\n\r]/.test(s)) return `"${s.replace(/"/g, '""')}"`;
  return s;
}

/**
 * Reusable sortable, searchable, filterable, paginated data table with CSV export.
 */
export default function DataTable({
  data = [],
  columns = [],
  filters = [],
  searchKeys = [],
  searchPlaceholder,
  defaultSort = null,
  pageSize = 6,
  exportFilename = "geoyield-export.csv",
  onRowClick,
  emptyTitle,
  emptyDescription,
}) {
  const { t } = useLang();
  const { toast } = useToast();
  const [query, setQuery] = useState("");
  const [filterVals, setFilterVals] = useState({});
  const [sort, setSort] = useState(defaultSort);
  const [page, setPage] = useState(1);

  const hasActiveFilters = Boolean(query.trim()) || Object.values(filterVals).some(Boolean);

  const filtered = useMemo(() => {
    const q = query.trim().toLowerCase();
    return data.filter((row) => {
      for (const f of filters) {
        const active = filterVals[f.key];
        if (active && String(row[f.key] ?? "") !== active) return false;
      }
      if (!q) return true;
      const keys = searchKeys.length ? searchKeys : columns.map((c) => c.key);
      return keys.some((k) => String(row[k] ?? "").toLowerCase().includes(q));
    });
  }, [data, query, filterVals, filters, searchKeys, columns]);

  const sorted = useMemo(() => {
    if (!sort?.key) return filtered;
    const col = columns.find((c) => c.key === sort.key);
    const mult = sort.dir === "desc" ? -1 : 1;
    return [...filtered].sort((a, b) => {
      const av = col?.sortValue ? col.sortValue(a) : a[sort.key];
      const bv = col?.sortValue ? col.sortValue(b) : b[sort.key];
      if (av === bv) return 0;
      if (av === null || av === undefined) return 1;
      if (bv === null || bv === undefined) return -1;
      if (typeof av === "number" && typeof bv === "number") return (av - bv) * mult;
      return String(av).localeCompare(String(bv)) * mult;
    });
  }, [filtered, sort, columns]);

  const totalPages = Math.max(1, Math.ceil(sorted.length / pageSize));
  const safePage = Math.min(page, totalPages);
  const pageRows = useMemo(() => {
    const start = (safePage - 1) * pageSize;
    return sorted.slice(start, start + pageSize);
  }, [sorted, safePage, pageSize]);

  function toggleSort(key) {
    setPage(1);
    setSort((prev) => {
      if (!prev || prev.key !== key) return { key, dir: "asc" };
      if (prev.dir === "asc") return { key, dir: "desc" };
      return null;
    });
  }

  function exportCsv() {
    const header = columns.map((c) => escapeCsvCell(c.label)).join(",");
    const lines = sorted.map((row) =>
      columns
        .map((c) => {
          const raw = c.csvValue ? c.csvValue(row) : row[c.key];
          return escapeCsvCell(raw);
        })
        .join(",")
    );
    const csv = [header, ...lines].join("\r\n");
    const blob = new Blob([csv], { type: "text/csv;charset=utf-8;" });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = exportFilename;
    a.click();
    URL.revokeObjectURL(url);
    toast({
      kind: "success",
      title: t("toast.csvExported", { n: sorted.length }),
    });
  }

  function clearAll() {
    setQuery("");
    setFilterVals({});
    setPage(1);
  }

  const from = sorted.length === 0 ? 0 : (safePage - 1) * pageSize + 1;
  const to = Math.min(sorted.length, safePage * pageSize);

  return (
    <div className="space-y-3">
      {/* Toolbar */}
      <div className="flex flex-col gap-2.5 sm:flex-row sm:items-center sm:justify-between">
        <div className="flex flex-1 flex-wrap items-center gap-2">
          <div className="relative w-full sm:w-64">
            <Search className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-muted-foreground" />
            <Input
              value={query}
              onChange={(e) => {
                setQuery(e.target.value);
                setPage(1);
              }}
              placeholder={searchPlaceholder || t("common.search")}
              className="h-9 pl-9"
              aria-label={searchPlaceholder || t("common.search")}
            />
          </div>

          {filters.map((f) => (
            <Select
              key={f.key}
              value={filterVals[f.key] || ""}
              onChange={(e) => {
                setFilterVals((prev) => ({ ...prev, [f.key]: e.target.value }));
                setPage(1);
              }}
              className="h-9 w-auto min-w-[130px] text-xs sm:text-sm"
              aria-label={f.label}
            >
              <option value="">{f.label}: {t("common.all")}</option>
              {f.options.map((opt) => (
                <option key={opt.value ?? opt} value={opt.value ?? opt}>
                  {opt.label ?? opt}
                </option>
              ))}
            </Select>
          ))}

          {hasActiveFilters && (
            <Button type="button" variant="ghost" size="sm" onClick={clearAll}>
              <FilterX className="h-3.5 w-3.5" />
              {t("common.clearFilters")}
            </Button>
          )}
        </div>

        <Button type="button" variant="outline" size="sm" onClick={exportCsv} disabled={sorted.length === 0}>
          <Download className="h-3.5 w-3.5" />
          {t("common.exportCsv")}
        </Button>
      </div>

      {/* Table */}
      {sorted.length === 0 ? (
        <EmptyState
          icon={<Search className="h-5 w-5" />}
          title={emptyTitle || t("common.noRows")}
          description={emptyDescription}
          action={
            hasActiveFilters ? (
              <Button type="button" variant="outline" size="sm" onClick={clearAll}>
                {t("common.clearFilters")}
              </Button>
            ) : null
          }
        />
      ) : (
        <div className="overflow-x-auto rounded-2xl border bg-card">
          <table className="w-full border-collapse text-left text-sm">
            <thead>
              <tr className="border-b bg-secondary/45">
                {columns.map((col) => {
                  const active = sort?.key === col.key;
                  return (
                    <th
                      key={col.key}
                      className={cn(
                        "whitespace-nowrap px-4 py-3 text-xs font-semibold uppercase tracking-wider text-muted-foreground",
                        col.align === "right" && "text-right"
                      )}
                    >
                      {col.sortable !== false ? (
                        <button
                          type="button"
                          onClick={() => toggleSort(col.key)}
                          className={cn(
                            "inline-flex items-center gap-1.5 hover:text-foreground transition-colors",
                            col.align === "right" && "flex-row-reverse"
                          )}
                        >
                          <span>{col.label}</span>
                          {active ? (
                            sort.dir === "asc" ? (
                              <ArrowUp className="h-3.5 w-3.5 text-primary" />
                            ) : (
                              <ArrowDown className="h-3.5 w-3.5 text-primary" />
                            )
                          ) : (
                            <ArrowUpDown className="h-3 w-3 opacity-45" />
                          )}
                        </button>
                      ) : (
                        col.label
                      )}
                    </th>
                  );
                })}
              </tr>
            </thead>
            <tbody className="divide-y divide-border">
              {pageRows.map((row, idx) => (
                <tr
                  key={row.id ?? idx}
                  onClick={() => onRowClick?.(row)}
                  className={cn(
                    "transition-colors hover:bg-accent/40",
                    onRowClick && "cursor-pointer"
                  )}
                >
                  {columns.map((col) => (
                    <td
                      key={col.key}
                      className={cn(
                        "px-4 py-3 align-middle text-foreground",
                        col.align === "right" && "text-right tabular-nums",
                        col.cellClassName
                      )}
                    >
                      {col.render ? col.render(row) : row[col.key]}
                    </td>
                  ))}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}

      {/* Pagination */}
      {sorted.length > 0 && (
        <div className="flex flex-wrap items-center justify-between gap-2 text-xs text-muted-foreground">
          <span className="tabular-nums">
            {t("common.showing", { from, to, total: sorted.length })}
          </span>
          <div className="flex items-center gap-1.5">
            <Button
              type="button"
              variant="outline"
              size="sm"
              disabled={safePage <= 1}
              onClick={() => setPage((p) => Math.max(1, p - 1))}
            >
              <ChevronLeft className="h-3.5 w-3.5" />
              {t("common.prev")}
            </Button>
            <span className="px-2 font-medium tabular-nums text-foreground">
              {safePage} / {totalPages}
            </span>
            <Button
              type="button"
              variant="outline"
              size="sm"
              disabled={safePage >= totalPages}
              onClick={() => setPage((p) => Math.min(totalPages, p + 1))}
            >
              {t("common.next")}
              <ChevronRight className="h-3.5 w-3.5" />
            </Button>
          </div>
        </div>
      )}
    </div>
  );
}
