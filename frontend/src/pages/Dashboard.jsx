import { useCallback, useEffect, useMemo, useState } from "react";
import { Link } from "react-router-dom";
import {
  Activity,
  ArrowRight,
  CheckCircle2,
  Cpu,
  FlaskConical,
  IndianRupee,
  Landmark,
  Lightbulb,
  Sprout,
  Stethoscope,
  TrendingUp,
} from "lucide-react";
import { api } from "../services/api.js";
import { REGION_TELEMETRY } from "../data/mockTelemetry.js";
import { useLang } from "../i18n/LanguageContext.jsx";
import { Alert, Badge, EmptyState, List } from "../components/ui.jsx";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "../components/ui/card.jsx";
import { Button } from "../components/ui/button.jsx";
import { CardSkeleton } from "../components/ui/skeleton.jsx";
import { AnimatedCounter, PageTransition, StaggerGrid, StaggerItem } from "../components/ui/animated.jsx";
import YieldMap from "../components/YieldMap.jsx";
import { AnalyticsCharts } from "../components/AnalyticsCharts.jsx";
import DataTable from "../components/DataTable.jsx";

const MODULES = [
  { icon: Sprout, title: "nav.crop", desc: "dash.m1", to: "/crop-recommendation" },
  { icon: TrendingUp, title: "nav.yield", desc: "dash.m2", to: "/yield-prediction" },
  { icon: Stethoscope, title: "nav.health", desc: "dash.m3", to: "/crop-health" },
  { icon: FlaskConical, title: "nav.fertilizer", desc: "dash.m4", to: "/fertilizer" },
  { icon: IndianRupee, title: "nav.profit", desc: "dash.m5", to: "/profit" },
  { icon: Landmark, title: "nav.schemes", desc: "dash.m6", to: "/schemes" },
];

const tone = (s = "") => (s.startsWith("trained") ? "green" : s.startsWith("unavailable") ? "red" : "amber");
const statusKey = (s = "") => "status." + (s.startsWith("rule-based") ? "rule-based" : s.split(" ")[0]);

export default function Dashboard() {
  const { t } = useLang();
  const [recent, setRecent] = useState([]);
  const [models, setModels] = useState(null);
  const [real, setReal] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  const loadDashboard = useCallback(async () => {
    setLoading(true);
    setError("");
    try {
      const [histRes, statusRes, fbRes] = await Promise.allSettled([
        api.history(null, 6),
        api.status(),
        api.feedbackSummary(),
      ]);

      if (histRes.status === "fulfilled") {
        setRecent(histRes.value.items || []);
      } else {
        setError(histRes.reason?.message || "Could not connect to backend");
      }

      if (statusRes.status === "fulfilled") {
        setModels(statusRes.value.models || null);
      }
      if (fbRes.status === "fulfilled") {
        setReal(fbRes.value || null);
      }
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    loadDashboard();
  }, [loadDashboard]);

  const activeModelsCount = useMemo(() => {
    if (!models) return 0;
    return Object.values(models).filter((m) => m.status && !m.status.startsWith("unavailable")).length;
  }, [models]);

  const totalModelsCount = models ? Object.keys(models).length : 4;

  const avgBenchmarkYield = useMemo(() => {
    const sum = REGION_TELEMETRY.reduce((acc, r) => acc + r.predictedYieldHa, 0);
    return sum / REGION_TELEMETRY.length;
  }, []);

  const feedbackRightPct = useMemo(() => {
    if (!real || !real.total) return null;
    const mods = Object.values(real.by_module || {});
    const right = mods.reduce((a, m) => a + (m.right || 0), 0);
    return Math.round((right / real.total) * 100);
  }, [real]);

  const tableColumns = useMemo(
    () => [
      { key: "district", label: t("common.district"), render: (r) => <span className="font-semibold">{r.district}</span> },
      { key: "state", label: t("common.state") },
      { key: "primaryCrop", label: t("common.crop"), render: (r) => <Badge tone="green">{r.primaryCrop}</Badge> },
      { key: "season", label: t("common.season") },
      {
        key: "predictedYieldHa",
        label: "Pred. Yield (t/ha)",
        align: "right",
        render: (r) => <span className="font-semibold text-primary">{r.predictedYieldHa.toFixed(2)}</span>,
      },
      {
        key: "actualYieldHa",
        label: "Actual (t/ha)",
        align: "right",
        render: (r) => <span>{r.actualYieldHa.toFixed(2)}</span>,
      },
      {
        key: "ndvi",
        label: "NDVI",
        align: "right",
        render: (r) => <Badge tone={r.ndvi >= 0.75 ? "green" : "amber"}>{r.ndvi.toFixed(2)}</Badge>,
      },
    ],
    [t]
  );

  const tableFilters = useMemo(
    () => [
      {
        key: "primaryCrop",
        label: t("common.crop"),
        options: Array.from(new Set(REGION_TELEMETRY.map((r) => r.primaryCrop))),
      },
      {
        key: "season",
        label: t("common.season"),
        options: Array.from(new Set(REGION_TELEMETRY.map((r) => r.season))),
      },
    ],
    [t]
  );

  return (
    <PageTransition>
      <div className="mx-auto max-w-[1320px] space-y-6 px-4 py-6 sm:px-6 sm:py-8">
        {/* Welcome Command Banner */}
        <section className="relative overflow-hidden rounded-3xl border bg-gradient-to-br from-emerald-950 via-emerald-900 to-teal-950 p-6 text-white shadow-card sm:p-8">
          <div
            className="pointer-events-none absolute inset-0 opacity-20"
            style={{
              backgroundImage: "radial-gradient(circle at 90% 10%, rgba(74,222,128,0.45), transparent 55%)",
            }}
          />
          <div className="relative flex flex-col gap-4 md:flex-row md:items-center md:justify-between">
            <div className="space-y-1.5">
              <h1 className="text-2xl font-bold tracking-tight text-white sm:text-3xl">{t("dash.welcome")}</h1>
              <p className="max-w-2xl text-sm text-emerald-100/80">{t("dash.sub")}</p>
            </div>
            <div className="flex flex-wrap items-center gap-2.5">
              <Button asChild className="bg-emerald-500 text-slate-950 hover:bg-emerald-400">
                <Link to="/crop-recommendation">
                  {t("dash.start")}
                  <ArrowRight className="h-4 w-4" />
                </Link>
              </Button>
              <Button
                asChild
                variant="outline"
                className="border-white/25 bg-white/10 text-white hover:bg-white/20 hover:text-white"
              >
                <Link to="/yield-prediction">{t("nav.yield")}</Link>
              </Button>
              <Button
                asChild
                variant="outline"
                className="border-white/25 bg-white/10 text-white hover:bg-white/20 hover:text-white"
              >
                <Link to="/data-coverage">Data Coverage</Link>
              </Button>
            </div>
          </div>
        </section>

        {/* 4 Animated KPI Summary Cards */}
        <StaggerGrid className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
          <StaggerItem>
            <Card>
              <CardContent className="p-5">
                <div className="flex items-center justify-between text-xs font-semibold uppercase tracking-wider text-muted-foreground">
                  <span>{t("dash.kpiTotal")}</span>
                  <Activity className="h-4 w-4 text-primary" />
                </div>
                <div className="mt-2 text-3xl font-extrabold text-foreground">
                  <AnimatedCounter value={recent.length} />
                </div>
                <p className="mt-1 text-xs text-muted-foreground">Recent SQLite history records</p>
              </CardContent>
            </Card>
          </StaggerItem>

          <StaggerItem>
            <Card>
              <CardContent className="p-5">
                <div className="flex items-center justify-between text-xs font-semibold uppercase tracking-wider text-muted-foreground">
                  <span>{t("dash.kpiModels")}</span>
                  <Cpu className="h-4 w-4 text-sky-500" />
                </div>
                <div className="mt-2 text-3xl font-extrabold text-foreground">
                  <AnimatedCounter value={activeModelsCount} />
                  <span className="text-lg font-medium text-muted-foreground"> / {totalModelsCount}</span>
                </div>
                <p className="mt-1 text-xs text-muted-foreground">
                  {models ? "Live ML & rule engines ready" : "Connect backend to inspect models"}
                </p>
              </CardContent>
            </Card>
          </StaggerItem>

          <StaggerItem>
            <Card>
              <CardContent className="p-5">
                <div className="flex items-center justify-between text-xs font-semibold uppercase tracking-wider text-muted-foreground">
                  <span>{t("dash.kpiAvgYield")}</span>
                  <TrendingUp className="h-4 w-4 text-emerald-500" />
                </div>
                <div className="mt-2 text-3xl font-extrabold text-foreground">
                  <AnimatedCounter value={avgBenchmarkYield} decimals={2} suffix=" t/ha" />
                </div>
                <p className="mt-1 text-xs text-muted-foreground">Across {REGION_TELEMETRY.length} benchmark districts</p>
              </CardContent>
            </Card>
          </StaggerItem>

          <StaggerItem>
            <Card>
              <CardContent className="p-5">
                <div className="flex items-center justify-between text-xs font-semibold uppercase tracking-wider text-muted-foreground">
                  <span>{t("dash.kpiConfidence")}</span>
                  <CheckCircle2 className="h-4 w-4 text-amber-500" />
                </div>
                <div className="mt-2 text-3xl font-extrabold text-foreground">
                  {feedbackRightPct !== null ? (
                    <AnimatedCounter value={feedbackRightPct} suffix="%" />
                  ) : (
                    <span className="text-muted-foreground">—</span>
                  )}
                </div>
                <p className="mt-1 text-xs text-muted-foreground">
                  {real?.total ? `From ${real.total} farmer responses` : "Submit field feedback on results"}
                </p>
              </CardContent>
            </Card>
          </StaggerItem>
        </StaggerGrid>

        {/* Interactive Geospatial Map */}
        <YieldMap />

        {/* Analytics Charts (Recharts) */}
        <section className="space-y-3">
          <h2 className="text-lg font-bold tracking-tight text-foreground">{t("dash.chartsTitle")}</h2>
          <AnalyticsCharts />
        </section>

        {/* Quick Module Launchers */}
        <StaggerGrid className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
          {MODULES.map(({ icon: Icon, title, desc, to }) => (
            <StaggerItem key={to}>
              <Link to={to} className="block h-full">
                <Card className="h-full transition-all hover:border-primary/40 hover:shadow-card">
                  <CardContent className="flex h-full flex-col justify-between p-5">
                    <div className="flex items-start gap-3.5">
                      <div className="flex h-10 w-10 shrink-0 items-center justify-center rounded-xl bg-accent text-primary">
                        <Icon className="h-5 w-5" />
                      </div>
                      <div>
                        <h3 className="text-base font-bold text-foreground">{t(title)}</h3>
                        <p className="mt-1 text-xs leading-relaxed text-muted-foreground">{t(desc)}</p>
                      </div>
                    </div>
                    <div className="mt-4 flex items-center justify-end text-xs font-semibold text-primary">
                      {t("common.open")}
                    </div>
                  </CardContent>
                </Card>
              </Link>
            </StaggerItem>
          ))}
        </StaggerGrid>

        {/* Regional Yield Explorer Data Table (Sortable, Filterable, Paginated, CSV Export) */}
        <Card>
          <CardHeader>
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div>
                <CardTitle>{t("dash.tableTitle")}</CardTitle>
                <CardDescription className="mt-0.5">
                  Sortable multi-district telemetry benchmark · Exportable to CSV
                </CardDescription>
              </div>
              <Badge tone="blue">{t("dash.demoBadge")}</Badge>
            </div>
          </CardHeader>
          <CardContent>
            <DataTable
              data={REGION_TELEMETRY}
              columns={tableColumns}
              filters={tableFilters}
              searchKeys={["district", "state", "primaryCrop", "season"]}
              searchPlaceholder="Search district, state, crop…"
              defaultSort={{ key: "predictedYieldHa", dir: "desc" }}
              pageSize={6}
              exportFilename="geoyield-regional-benchmarks.csv"
            />
          </CardContent>
        </Card>

        {/* Live Backend Activity & Model Health */}
        <div className="grid gap-5 lg:grid-cols-2">
          <Card>
            <CardHeader className="flex flex-row items-center justify-between">
              <div>
                <CardTitle>{t("dash.recent")}</CardTitle>
                <CardDescription>Live predictions stored in SQLite</CardDescription>
              </div>
              <Link to="/history" className="text-xs font-semibold text-primary hover:underline">
                {t("dash.viewAll")}
              </Link>
            </CardHeader>
            <CardContent className="space-y-3">
              {loading ? (
                <CardSkeleton lines={4} />
              ) : (
                <>
                  <Alert onRetry={loadDashboard}>{error}</Alert>
                  {!error && recent.length === 0 && (
                    <EmptyState
                      icon={<Activity className="h-5 w-5" />}
                      title={t("dash.none")}
                      action={
                        <Button asChild size="sm">
                          <Link to="/yield-prediction">{t("nav.yield")}</Link>
                        </Button>
                      }
                    />
                  )}
                  <div className="divide-y">
                    {recent.map((r) => (
                      <div key={r.module + r.id} className="flex items-start justify-between gap-4 py-3 first:pt-0 last:pb-0">
                        <div className="min-w-0">
                          <div className="text-sm font-semibold text-foreground">{t("mod." + r.module)}</div>
                          <div className="truncate text-xs text-muted-foreground">{r.summary}</div>
                        </div>
                        <div className="shrink-0 text-right text-[11px] tabular-nums text-muted-foreground">
                          {new Date(r.created_at).toLocaleDateString()}
                        </div>
                      </div>
                    ))}
                  </div>
                </>
              )}
            </CardContent>
          </Card>

          <Card>
            <CardHeader>
              <CardTitle>{t("dash.models")}</CardTitle>
              <CardDescription>FastAPI ML Registry &amp; Field Validation</CardDescription>
            </CardHeader>
            <CardContent className="space-y-4">
              {loading && !models ? (
                <CardSkeleton lines={3} />
              ) : !models ? (
                <p className="text-sm text-muted-foreground">{t("dash.checking")}</p>
              ) : (
                <div className="divide-y">
                  {Object.entries(models).map(([k, v]) => (
                    <div key={k} className="flex items-center justify-between py-2.5 first:pt-0 last:pb-0 text-sm">
                      <span className="font-medium text-foreground">{t("mod." + k)}</span>
                      <Badge tone={tone(v.status)}>{t(statusKey(v.status))}</Badge>
                    </div>
                  ))}
                </div>
              )}

              <div className="border-t pt-4">
                <h4 className="text-sm font-semibold text-foreground">{t("dash.real")}</h4>
                {(!real || real.total === 0) && (
                  <p className="mt-1 text-xs text-muted-foreground">{t("dash.realNone")}</p>
                )}
                {real &&
                  Object.entries(real.by_module || {})
                    .filter(([, m]) => m.count > 0)
                    .map(([k, m]) => (
                      <div key={k} className="flex items-center justify-between py-1.5 text-xs">
                        <span>{t("mod." + k)}</span>
                        <b>{t("dash.realRight", { n: m.count, p: m.percent_right })}</b>
                      </div>
                    ))}
                {real && real.yield_error && (
                  <p className="mt-1 text-xs text-muted-foreground">
                    {t("dash.realYield", {
                      e: real.yield_error.mean_pct_error,
                      n: real.yield_error.count,
                      w: real.yield_error.within_20_percent,
                    })}
                  </p>
                )}
              </div>

              <div className="border-t pt-4">
                <h4 className="mb-1 flex items-center gap-1.5 text-sm font-semibold text-foreground">
                  <Lightbulb className="h-4 w-4 text-amber-500" />
                  {t("dash.insights")}
                </h4>
                <List items={["i1", "i2", "i3", "i4"].map((k) => t("dash." + k))} />
              </div>
            </CardContent>
          </Card>
        </div>
      </div>
    </PageTransition>
  );
}
