import { useCallback, useEffect, useMemo, useState } from "react";
import { ExternalLink, Landmark, Search } from "lucide-react";
import { api } from "../services/api.js";
import { PageHeader, Field, Alert, Spinner, Badge, EmptyState } from "../components/ui.jsx";
import { Card, CardContent, CardHeader, CardTitle, CardDescription } from "../components/ui/card.jsx";
import { Input, Select } from "../components/ui/input.jsx";
import { CardSkeleton } from "../components/ui/skeleton.jsx";
import { PageTransition, StaggerGrid, StaggerItem } from "../components/ui/animated.jsx";
import { useLang } from "../i18n/LanguageContext.jsx";
import { STATES } from "../data/locations.js";

export default function Schemes() {
  const { t, lang } = useLang();
  const [state, setState] = useState("");
  const [crop, setCrop] = useState("");
  const [season, setSeason] = useState("");
  const [query, setQuery] = useState("");
  const [opts, setOpts] = useState({ crops: [], seasons: [] });
  const [data, setData] = useState(null);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(true);

  useEffect(() => {
    api.yieldOptions().then(setOpts).catch(() => {});
  }, []);

  const loadSchemes = useCallback(() => {
    setBusy(true);
    setError("");
    api
      .schemes(state, crop, season)
      .then(setData)
      .catch((e) => setError(e.message))
      .finally(() => setBusy(false));
  }, [state, crop, season, lang]);

  useEffect(() => {
    loadSchemes();
  }, [loadSchemes]);

  const filteredSchemes = useMemo(() => {
    const list = data?.schemes || [];
    const q = query.trim().toLowerCase();
    if (!q) return list;
    return list.filter(
      (s) =>
        s.name?.toLowerCase().includes(q) ||
        s.benefit?.toLowerCase().includes(q) ||
        s.how?.toLowerCase().includes(q)
    );
  }, [data, query]);

  return (
    <PageTransition>
      <PageHeader
        icon={<Landmark className="h-5 w-5" />}
        title={t("sch.title")}
        subtitle={t("sch.sub")}
        badge="Policy & Subsidies"
      />

      <div className="mx-auto max-w-[1320px] space-y-6 px-4 py-6 sm:px-6 sm:py-8">
        <Card>
          <CardHeader className="pb-3">
            <CardTitle className="text-base">{t("sch.pick")}</CardTitle>
          </CardHeader>
          <CardContent>
            <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
              <Field label={t("common.state")}>
                <Select value={state} onChange={(e) => setState(e.target.value)}>
                  <option value="">{t("common.selectState")}</option>
                  {STATES.map((s) => (
                    <option key={s} value={s}>
                      {s}
                    </option>
                  ))}
                </Select>
              </Field>
              <Field label={t("common.crop")}>
                <Select value={crop} onChange={(e) => setCrop(e.target.value)}>
                  <option value="">{t("common.select")}</option>
                  {opts.crops.map((c) => (
                    <option key={c} value={c}>
                      {c}
                    </option>
                  ))}
                </Select>
              </Field>
              <Field label={t("common.season")}>
                <Select value={season} onChange={(e) => setSeason(e.target.value)}>
                  <option value="">{t("common.select")}</option>
                  {["Kharif", "Rabi"].map((s) => (
                    <option key={s} value={s}>
                      {t("season." + s.toLowerCase())}
                    </option>
                  ))}
                </Select>
              </Field>
              <Field label={t("common.search")}>
                <div className="relative">
                  <Search className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-muted-foreground" />
                  <Input
                    value={query}
                    onChange={(e) => setQuery(e.target.value)}
                    placeholder="PM-KISAN, insurance…"
                    className="pl-9"
                  />
                </div>
              </Field>
            </div>
          </CardContent>
        </Card>

        {busy && (
          <div className="space-y-4">
            <Spinner text={t("sch.loading")} />
            <div className="grid gap-4 md:grid-cols-2">
              <CardSkeleton lines={4} />
              <CardSkeleton lines={4} />
            </div>
          </div>
        )}

        <Alert title={t("common.problem")} onRetry={loadSchemes}>
          {error}
        </Alert>
        {data?.note && <Alert kind="warn">{data.note}</Alert>}

        {!busy && !error && filteredSchemes.length === 0 && (
          <EmptyState
            icon={<Landmark className="h-6 w-6" />}
            title={t("common.noRows")}
            description="Try clearing the search query or changing filters."
          />
        )}

        <StaggerGrid className="grid gap-5 md:grid-cols-2">
          {filteredSchemes.map((s) => (
            <StaggerItem key={s.id}>
              <Card className="h-full transition-all hover:border-primary/40 hover:shadow-card">
                <CardHeader>
                  <div className="flex items-start justify-between gap-2">
                    <CardTitle className="text-lg">{s.name}</CardTitle>
                    {s.state_scheme && <Badge tone="green">{t("sch.stateTag")}</Badge>}
                  </div>
                  {s.relevance && (
                    <CardDescription className="mt-2 rounded-xl border border-emerald-500/20 bg-emerald-500/10 px-3 py-2 text-xs font-medium text-emerald-800 dark:text-emerald-200">
                      <b>{t("sch.forYou")}:</b> {s.relevance}
                    </CardDescription>
                  )}
                </CardHeader>
                <CardContent className="space-y-3 text-sm">
                  <p className="leading-relaxed text-foreground/90">{s.benefit}</p>
                  <div className="rounded-xl border bg-secondary/35 p-3.5">
                    <h4 className="mb-1 text-xs font-semibold uppercase tracking-wide text-muted-foreground">
                      {t("sch.how")}
                    </h4>
                    <p className="text-xs leading-relaxed text-foreground">{s.how}</p>
                  </div>
                  <div className="flex items-center gap-1.5 text-xs text-muted-foreground">
                    <span>{t("sch.where")}:</span>
                    {s.link?.startsWith("http") ? (
                      <a
                        href={s.link}
                        target="_blank"
                        rel="noreferrer"
                        className="inline-flex items-center gap-1 font-semibold text-primary hover:underline"
                      >
                        {s.link}
                        <ExternalLink className="h-3 w-3" />
                      </a>
                    ) : (
                      <span className="font-medium text-foreground">{s.link}</span>
                    )}
                  </div>
                </CardContent>
              </Card>
            </StaggerItem>
          ))}
        </StaggerGrid>
      </div>
    </PageTransition>
  );
}
