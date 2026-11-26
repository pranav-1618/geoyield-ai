import { useCallback, useEffect, useMemo, useState } from "react";
import { CheckCircle2, ExternalLink, FileText, Landmark, Search } from "lucide-react";
import { api } from "../services/api.js";
import { PageHeader, Field, Alert, Spinner, Badge, EmptyState } from "../components/ui.jsx";
import { Card, CardContent, CardHeader, CardTitle, CardDescription } from "../components/ui/card.jsx";
import { Input, Select } from "../components/ui/input.jsx";
import { SearchableSelect } from "../components/ui/searchable-select.jsx";
import { CardSkeleton } from "../components/ui/skeleton.jsx";
import { PageTransition, StaggerGrid, StaggerItem } from "../components/ui/animated.jsx";
import { useLang } from "../i18n/LanguageContext.jsx";
import { useVoiceEvents } from "../voice/VoiceContext.jsx";
import { STATES } from "../data/locations.js";

export default function Schemes() {
  const { t, lang } = useLang();
  const [state, setState] = useState("");
  const [district, setDistrict] = useState("");
  const [districts, setDistricts] = useState([]);
  const [crop, setCrop] = useState("");
  const [season, setSeason] = useState("");
  const [landholding, setLandholding] = useState("");
  const [irrigation, setIrrigation] = useState("");
  const [query, setQuery] = useState("");
  const [opts, setOpts] = useState({ crops: [], seasons: [] });
  const [data, setData] = useState(null);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(true);

  useEffect(() => {
    api.yieldOptions().then(setOpts).catch(() => {});
  }, []);

  useEffect(() => {
    if (!state) {
      setDistricts([]);
      return;
    }
    api
      .geoDistricts(state)
      .then((r) => setDistricts(r?.districts?.map((d) => d.name) || []))
      .catch(() => setDistricts([]));
  }, [state]);

  const loadSchemes = useCallback(() => {
    setBusy(true);
    setError("");
    api
      .schemes(state, crop, season, {
        district: district || undefined,
        landholding_category: landholding || undefined,
        irrigation_category: irrigation || undefined,
      })
      .then(setData)
      .catch((e) => setError(e.message))
      .finally(() => setBusy(false));
  }, [state, district, crop, season, landholding, irrigation, lang]);

  useEffect(() => {
    loadSchemes();
  }, [loadSchemes]);

  const onFill = useCallback((f) => {
    const applied = [];
    if (f?.state) {
      setState(String(f.state));
      applied.push("state");
    }
    if (f?.district) {
      setDistrict(String(f.district));
      applied.push("district");
    }
    if (f?.crop) {
      const match = opts.crops?.find((c) => c.toLowerCase() === String(f.crop).toLowerCase());
      setCrop(match || String(f.crop));
      applied.push("crop");
    }
    if (f?.season) {
      setSeason(String(f.season));
      applied.push("season");
    }
    if (f?.landholding_category) {
      setLandholding(String(f.landholding_category));
      applied.push("landholding_category");
    }
    if (f?.irrigation) {
      setIrrigation(String(f.irrigation));
      applied.push("irrigation");
    }
    return applied;
  }, [opts.crops]);

  const onReset = useCallback(() => {
    setState("");
    setDistrict("");
    setCrop("");
    setSeason("");
    setLandholding("");
    setIrrigation("");
    setQuery("");
  }, []);

  useVoiceEvents({
    path: "/schemes",
    formState: { state, district, crop, season, landholding, irrigation },
    results: { schemes: data },
    onFill,
    onReset,
    onApplyResult: (mod, d) => {
      if (mod !== "schemes" || !d) return false;
      setData(d);
      return true;
    },
  });

  const filteredSchemes = useMemo(() => {
    const list = data?.schemes || [];
    const q = query.trim().toLowerCase();
    if (!q) return list;
    return list.filter(
      (s) =>
        s.name?.toLowerCase().includes(q) ||
        s.benefit?.toLowerCase().includes(q) ||
        s.eligibility?.toLowerCase().includes(q) ||
        s.how?.toLowerCase().includes(q)
    );
  }, [data, query]);

  return (
    <PageTransition>
      <PageHeader
        icon={<Landmark className="h-5 w-5" />}
        title={t("sch.title")}
        subtitle="Pan-India Central & State Agricultural Schemes with eligibility, required documents, official links & verification dates."
        badge={data?.last_verified_date ? `Verified ${data.last_verified_date}` : "Policy & Subsidies"}
      />

      <div className="mx-auto max-w-[1320px] space-y-6 px-4 py-6 sm:px-6 sm:py-8">
        <Card>
          <CardHeader className="pb-3">
            <CardTitle className="text-base">{t("sch.pick")}</CardTitle>
          </CardHeader>
          <CardContent>
            <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
              <Field label={t("common.state")}>
                <SearchableSelect
                  options={STATES}
                  value={state}
                  onChange={(st) => {
                    setState(st);
                    setDistrict("");
                  }}
                  placeholder={t("common.selectState")}
                  searchPlaceholder="Search all 28 States & 8 UTs..."
                  allowClear
                />
              </Field>
              <Field label={t("common.district")}>
                <SearchableSelect
                  options={districts}
                  value={district}
                  disabled={!state}
                  onChange={setDistrict}
                  placeholder={state ? t("common.selectDistrict") : t("common.selectStateFirst")}
                  searchPlaceholder="Search district..."
                  allowClear
                />
              </Field>
              <Field label={t("common.crop")}>
                <SearchableSelect
                  options={opts.crops}
                  value={crop}
                  onChange={setCrop}
                  placeholder={t("common.select")}
                  searchPlaceholder="Search crop..."
                  allowClear
                />
              </Field>
              <Field label={t("common.season")}>
                <Select value={season} onChange={(e) => setSeason(e.target.value)}>
                  <option value="">{t("common.select")}</option>
                  {["Kharif", "Rabi", "Summer"].map((s) => (
                    <option key={s} value={s}>
                      {t("season." + s.toLowerCase())}
                    </option>
                  ))}
                </Select>
              </Field>
              <Field label="Landholding Category">
                <Select value={landholding} onChange={(e) => setLandholding(e.target.value)}>
                  <option value="">All Categories</option>
                  <option value="marginal">Marginal (&lt; 1 ha)</option>
                  <option value="small">Small (1 – 2 ha)</option>
                  <option value="medium">Medium (2 – 10 ha)</option>
                  <option value="large">Large (&gt; 10 ha)</option>
                  <option value="tenant">Tenant / Sharecropper</option>
                </Select>
              </Field>
              <Field label="Farming / Irrigation Category">
                <Select value={irrigation} onChange={(e) => setIrrigation(e.target.value)}>
                  <option value="">All Types</option>
                  <option value="rainfed">Rainfed</option>
                  <option value="irrigated">Irrigated</option>
                  <option value="horticulture">Horticulture</option>
                  <option value="organic">Organic / Natural Farming</option>
                </Select>
              </Field>
              <Field label={t("common.search")} className="sm:col-span-2 lg:col-span-3">
                <div className="relative">
                  <Search className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-muted-foreground" />
                  <Input
                    value={query}
                    onChange={(e) => setQuery(e.target.value)}
                    placeholder="Search PM-KISAN, PMFBY, Rythu Bharosa, Namo Shetkari, KCC, SHC..."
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
          <EmptyState icon={<Landmark className="h-6 w-6" />} title={t("common.noRows")} description="Try clearing filters or selecting All Categories." />
        )}

        <StaggerGrid className="grid gap-5 md:grid-cols-2">
          {filteredSchemes.map((s) => (
            <StaggerItem key={s.id}>
              <Card className="h-full transition-all hover:border-primary/40 hover:shadow-card">
                <CardHeader>
                  <div className="flex flex-wrap items-start justify-between gap-2">
                    <CardTitle className="text-lg">{s.name}</CardTitle>
                    <div className="flex flex-wrap gap-1.5">
                      {s.state_scheme ? <Badge tone="green">{t("sch.stateTag")}</Badge> : <Badge tone="blue">Central Scheme</Badge>}
                      {s.last_verified_date && <Badge tone="gray">Verified {s.last_verified_date}</Badge>}
                    </div>
                  </div>
                  {s.relevance && (
                    <CardDescription className="mt-2 rounded-xl border border-emerald-500/20 bg-emerald-500/10 px-3 py-2 text-xs font-medium text-emerald-800 dark:text-emerald-200">
                      <b>{t("sch.forYou")}:</b> {s.relevance}
                    </CardDescription>
                  )}
                </CardHeader>
                <CardContent className="space-y-3 text-sm">
                  <p className="leading-relaxed text-foreground/90">{s.benefit}</p>

                  {s.eligibility && (
                    <div className="rounded-xl border bg-background p-3 text-xs space-y-1">
                      <div className="font-semibold text-foreground flex items-center gap-1.5">
                        <CheckCircle2 className="h-3.5 w-3.5 text-emerald-600" />
                        Eligibility Criteria
                      </div>
                      <p className="text-muted-foreground">{s.eligibility}</p>
                    </div>
                  )}

                  {s.required_documents?.length > 0 && (
                    <div className="space-y-1.5">
                      <div className="text-xs font-semibold uppercase tracking-wide text-muted-foreground flex items-center gap-1">
                        <FileText className="h-3.5 w-3.5" /> Required Documents
                      </div>
                      <div className="flex flex-wrap gap-1.5">
                        {s.required_documents.map((doc) => (
                          <Badge key={doc} tone="gray">
                            {doc}
                          </Badge>
                        ))}
                      </div>
                    </div>
                  )}

                  <div className="rounded-xl border bg-secondary/35 p-3.5">
                    <h4 className="mb-1 text-xs font-semibold uppercase tracking-wide text-muted-foreground">{t("sch.how")}</h4>
                    <p className="text-xs leading-relaxed text-foreground">{s.how}</p>
                  </div>

                  <div className="flex flex-wrap items-center justify-between gap-2 text-xs text-muted-foreground pt-1">
                    <div className="flex items-center gap-1.5">
                      <span>{t("sch.where")}:</span>
                      {s.link?.startsWith("http") ? (
                        <a href={s.link} target="_blank" rel="noreferrer" className="inline-flex items-center gap-1 font-semibold text-primary hover:underline">
                          {s.link}
                          <ExternalLink className="h-3 w-3" />
                        </a>
                      ) : (
                        <span className="font-medium text-foreground">{s.link}</span>
                      )}
                    </div>
                    <span className="text-[11px] text-emerald-700 dark:text-emerald-300 font-medium">{s.eligibility_status}</span>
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
