import { useCallback, useEffect, useMemo, useState } from "react";
import { Link } from "react-router-dom";
import { History as HistoryIcon, LayoutList, Table as TableIcon } from "lucide-react";
import { api } from "../services/api.js";
import { PageHeader, Alert, Badge, Spinner, Collapsible, EmptyState } from "../components/ui.jsx";
import { Card, CardContent } from "../components/ui/card.jsx";
import { Button } from "../components/ui/button.jsx";
import { TableSkeleton } from "../components/ui/skeleton.jsx";
import { PageTransition } from "../components/ui/animated.jsx";
import DataTable from "../components/DataTable.jsx";
import { useLang } from "../i18n/LanguageContext.jsx";

const TABS = [
  [null, "hist.all"],
  ["crop_recommendation", "hist.crop"],
  ["yield_prediction", "hist.yield"],
  ["crop_health", "hist.health"],
  ["fertilizer_evaluation", "hist.fert"],
  ["profit_comparison", "nav.profit"],
];

export default function History() {
  const { t } = useLang();
  const [mod, setMod] = useState(null);
  const [view, setView] = useState("table"); // table | cards
  const [items, setItems] = useState([]);
  const [selected, setSelected] = useState(null);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(true);

  const loadHistory = useCallback(() => {
    setBusy(true);
    setError("");
    api
      .history(mod, 100)
      .then((d) => setItems(d.items || []))
      .catch((e) => setError(e.message))
      .finally(() => setBusy(false));
  }, [mod]);

  useEffect(() => {
    loadHistory();
  }, [loadHistory]);

  const rows = useMemo(
    () =>
      items.map((r) => ({
        ...r,
        _rowId: `${r.module}-${r.id}`,
        moduleLabel: t("mod." + r.module),
        statusLabel: r.model_info?.status || "n/a",
        timestampMs: new Date(r.created_at).getTime() || 0,
      })),
    [items, t]
  );

  const columns = useMemo(
    () => [
      {
        key: "timestampMs",
        label: t("hist.colTime"),
        render: (r) => (
          <span className="whitespace-nowrap text-xs tabular-nums text-muted-foreground">
            {new Date(r.created_at).toLocaleString()}
          </span>
        ),
        csvValue: (r) => new Date(r.created_at).toISOString(),
      },
      {
        key: "moduleLabel",
        label: t("hist.colModule"),
        render: (r) => <span className="font-semibold text-foreground">{r.moduleLabel}</span>,
      },
      {
        key: "summary",
        label: t("hist.colSummary"),
        render: (r) => <span className="line-clamp-2 max-w-md text-xs sm:text-sm">{r.summary}</span>,
      },
      {
        key: "statusLabel",
        label: t("hist.colStatus"),
        render: (r) => (
          <Badge tone={r.statusLabel === "trained" ? "green" : "amber"}>{r.statusLabel}</Badge>
        ),
      },
      {
        key: "inspect",
        label: t("hist.colInspect"),
        sortable: false,
        render: (r) => (
          <Button
            type="button"
            variant="ghost"
            size="sm"
            onClick={(e) => {
              e.stopPropagation();
              setSelected((prev) => (prev?._rowId === r._rowId ? null : r));
            }}
          >
            {selected?._rowId === r._rowId ? t("hist.hide") : t("hist.showWord")}
          </Button>
        ),
        csvValue: (r) => JSON.stringify(r.inputs || {}),
      },
    ],
    [t, selected]
  );

  return (
    <PageTransition>
      <PageHeader
        icon={<HistoryIcon className="h-5 w-5" />}
        title={t("hist.title")}
        subtitle={t("hist.sub")}
        badge="SQLite Audit Log"
      />

      <div className="mx-auto max-w-[1320px] space-y-5 px-4 py-6 sm:px-6 sm:py-8">
        <div className="flex flex-wrap items-center justify-between gap-3">
          {/* Module Filter Pills */}
          <div className="flex flex-wrap gap-1.5 rounded-2xl border bg-secondary/45 p-1">
            {TABS.map(([k, key]) => (
              <button
                key={key}
                type="button"
                onClick={() => {
                  setMod(k);
                  setSelected(null);
                }}
                className={`rounded-xl px-3.5 py-1.5 text-xs font-semibold transition ${
                  mod === k
                    ? "bg-primary text-primary-foreground shadow-sm"
                    : "text-muted-foreground hover:text-foreground"
                }`}
              >
                {t(key)}
              </button>
            ))}
          </div>

          {/* View Mode Toggle */}
          <div className="inline-flex rounded-xl border bg-secondary/45 p-1">
            <button
              type="button"
              onClick={() => setView("table")}
              className={`inline-flex items-center gap-1.5 rounded-lg px-3 py-1.5 text-xs font-semibold transition ${
                view === "table" ? "bg-card text-foreground shadow-sm" : "text-muted-foreground"
              }`}
            >
              <TableIcon className="h-3.5 w-3.5" />
              {t("hist.tableView")}
            </button>
            <button
              type="button"
              onClick={() => setView("cards")}
              className={`inline-flex items-center gap-1.5 rounded-lg px-3 py-1.5 text-xs font-semibold transition ${
                view === "cards" ? "bg-card text-foreground shadow-sm" : "text-muted-foreground"
              }`}
            >
              <LayoutList className="h-3.5 w-3.5" />
              {t("hist.cardView")}
            </button>
          </div>
        </div>

        {busy && (
          <div className="space-y-4">
            <Spinner text={t("common.loading")} />
            <TableSkeleton rows={6} cols={4} />
          </div>
        )}

        <Alert title={t("common.problem")} onRetry={loadHistory}>
          {error}
        </Alert>

        {!busy && !error && rows.length === 0 && (
          <EmptyState
            icon={<HistoryIcon className="h-6 w-6" />}
            title={t("hist.none")}
            description="Run a crop recommendation, yield prediction, or fertilizer check to populate your history."
            action={
              <Button asChild size="sm">
                <Link to="/yield-prediction">{t("nav.yield")}</Link>
              </Button>
            }
          />
        )}

        {!busy && !error && rows.length > 0 && view === "table" && (
          <div className="space-y-4">
            <Card>
              <CardContent className="p-5">
                <DataTable
                  data={rows}
                  columns={columns}
                  searchKeys={["moduleLabel", "summary", "statusLabel"]}
                  searchPlaceholder="Search history summaries or models…"
                  defaultSort={{ key: "timestampMs", dir: "desc" }}
                  pageSize={8}
                  exportFilename="geoyield-analysis-history.csv"
                  onRowClick={(row) => setSelected((prev) => (prev?._rowId === row._rowId ? null : row))}
                />
              </CardContent>
            </Card>

            {selected && (
              <Card className="border-primary/30">
                <CardContent className="space-y-4 p-5">
                  <div className="flex flex-wrap items-center justify-between gap-2 border-b pb-3">
                    <div>
                      <h3 className="text-base font-bold text-foreground">{selected.moduleLabel}</h3>
                      <p className="text-xs text-muted-foreground">{selected.summary}</p>
                    </div>
                    <Button type="button" variant="outline" size="sm" onClick={() => setSelected(null)}>
                      {t("hist.hide")}
                    </Button>
                  </div>
                  <div className="grid gap-4 lg:grid-cols-2">
                    <div>
                      <h4 className="mb-1.5 text-xs font-semibold uppercase tracking-wide text-muted-foreground">
                        {t("hist.inputs")}
                      </h4>
                      <pre className="max-h-72 overflow-auto rounded-xl bg-slate-950 p-4 text-xs text-emerald-100">
                        {JSON.stringify(selected.inputs, null, 2)}
                      </pre>
                    </div>
                    <div>
                      <h4 className="mb-1.5 text-xs font-semibold uppercase tracking-wide text-muted-foreground">
                        {t("hist.result")}
                      </h4>
                      <pre className="max-h-72 overflow-auto rounded-xl bg-slate-950 p-4 text-xs text-sky-100">
                        {JSON.stringify(selected.result, null, 2)}
                      </pre>
                    </div>
                  </div>
                </CardContent>
              </Card>
            )}
          </div>
        )}

        {!busy && !error && rows.length > 0 && view === "cards" && (
          <div className="space-y-3">
            {rows.map((r) => (
              <Card key={r._rowId}>
                <CardContent className="space-y-2 p-5">
                  <div className="flex flex-wrap items-start justify-between gap-3">
                    <div>
                      <h3 className="text-base font-bold text-foreground">{r.moduleLabel}</h3>
                      <p className="text-sm text-muted-foreground">{r.summary}</p>
                    </div>
                    <div className="text-right">
                      <div className="text-xs text-muted-foreground">
                        {new Date(r.created_at).toLocaleString()}
                      </div>
                      <Badge className="mt-1" tone={r.statusLabel === "trained" ? "green" : "amber"}>
                        {r.statusLabel}
                      </Badge>
                    </div>
                  </div>
                  <Collapsible title={t("hist.show")}>
                    <div className="grid gap-3 lg:grid-cols-2">
                      <div>
                        <h4 className="mb-1 font-semibold">{t("hist.inputs")}</h4>
                        <pre className="max-h-60 overflow-auto rounded-lg bg-slate-950 p-3 text-xs text-emerald-100">
                          {JSON.stringify(r.inputs, null, 2)}
                        </pre>
                      </div>
                      <div>
                        <h4 className="mb-1 font-semibold">{t("hist.result")}</h4>
                        <pre className="max-h-60 overflow-auto rounded-lg bg-slate-950 p-3 text-xs text-sky-100">
                          {JSON.stringify(r.result, null, 2)}
                        </pre>
                      </div>
                    </div>
                  </Collapsible>
                </CardContent>
              </Card>
            ))}
          </div>
        )}
      </div>
    </PageTransition>
  );
}
