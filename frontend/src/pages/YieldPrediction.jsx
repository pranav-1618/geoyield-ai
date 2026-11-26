import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { useLocation } from "react-router-dom";
import { ResponsiveContainer, BarChart, Bar as ReBar, XAxis, YAxis, Tooltip, CartesianGrid } from "recharts";
import { Database, RotateCcw, Sparkles, TrendingUp } from "lucide-react";
import { api, cleanPayload } from "../services/api.js";
import { STATES, SOIL_TYPES } from "../data/locations.js";
import { PageHeader, Field, NumberInput, Alert, Spinner, List, SpeakButton, EmptyState, Badge } from "../components/ui.jsx";
import { Card, CardContent, CardHeader, CardTitle, CardDescription } from "../components/ui/card.jsx";
import { Button } from "../components/ui/button.jsx";
import { Input, Select } from "../components/ui/input.jsx";
import { SearchableSelect } from "../components/ui/searchable-select.jsx";
import { CardSkeleton } from "../components/ui/skeleton.jsx";
import { AnimatedCounter, PageTransition } from "../components/ui/animated.jsx";
import { useLang } from "../i18n/LanguageContext.jsx";
import { useSpeechText, useVoiceEvents } from "../voice/VoiceContext.jsx";
import { useRelang } from "../i18n/useRelang.js";
import FeedbackBox from "../components/FeedbackBox.jsx";
import { useToast } from "../components/ToastProvider.jsx";

const SEASON_KEY = {
  Kharif: "season.kharif",
  Rabi: "season.rabi",
  Summer: "season.summer",
  "Whole Year": "season.whole",
  Autumn: "season.autumn",
  Winter: "season.winter",
};
const INPUT_KEY = {
  state: "common.state",
  district: "common.district",
  crop: "common.crop",
  season: "common.season",
  area_acres: "yield.area",
};

const INIT = {
  state: "",
  district: "",
  crop: "",
  season: "",
  area_value: "1",
  area_unit: "acre",
  variety: "",
  sowing_date: "",
  irrigation: "",
  soil_type: "",
  n_level: "",
  p_level: "",
  k_level: "",
};

const pretty = (s = "") => (s ? s.charAt(0).toUpperCase() + s.slice(1).toLowerCase() : "");

function matchOption(list, wanted) {
  if (!wanted || !list?.length) return "";
  const w = wanted.trim().toLowerCase();
  return list.find((item) => item.trim().toLowerCase() === w) || "";
}

export default function YieldPrediction() {
  const { t } = useLang();
  const { toast } = useToast();
  const location = useLocation();
  const prefill = location.state?.prefill;

  const [v, setV] = useState(INIT);
  const [opts, setOpts] = useState({ crops: [], seasons: [], states: [], districts: {} });
  const [geoDistricts, setGeoDistricts] = useState([]);
  const [optsLoading, setOptsLoading] = useState(true);
  const [res, setRes] = useState(null);
  const [error, setError] = useState("");
  const [fieldErrors, setFieldErrors] = useState({});
  const [unavailable, setUnavailable] = useState("");
  const [busy, setBusy] = useState(false);

  const lastRun = useRef(null);
  const hid = useRef(null);
  const prefillApplied = useRef(false);
  if (res?.history_id) hid.current = res.history_id;

  const loadOptions = useCallback(async () => {
    setOptsLoading(true);
    setError("");
    try {
      const data = await api.yieldOptions();
      setOpts(data);
    } catch (e) {
      setError(e.message);
    } finally {
      setOptsLoading(false);
    }
  }, []);

  useEffect(() => {
    loadOptions();
  }, [loadOptions]);

  // Fetch full official LGD district list for selected state (includes newly gazetted & aliases)
  useEffect(() => {
    if (!v.state) {
      setGeoDistricts([]);
      return;
    }
    api
      .geoDistricts(v.state)
      .then((d) => setGeoDistricts(d?.districts?.map((x) => x.name) || []))
      .catch(() => setGeoDistricts(opts.districts[v.state] || []));
  }, [v.state, opts.districts]);

  useEffect(() => {
    if (!prefill || prefillApplied.current || opts.states.length === 0) return;
    prefillApplied.current = true;
    const matchedState = matchOption(opts.states.length ? opts.states : STATES, prefill.state);
    const matchedDistrict = matchedState ? matchOption(opts.districts[matchedState], prefill.district) || prefill.district : "";
    const matchedCrop = matchOption(opts.crops, prefill.crop);
    const matchedSeason = matchOption(opts.seasons, prefill.season);
    setV((prev) => ({
      ...prev,
      state: matchedState || prev.state,
      district: matchedDistrict || prev.district,
      crop: matchedCrop || prev.crop,
      season: matchedSeason || prev.season,
      soil_type: prefill.soil_type || prev.soil_type,
    }));
  }, [prefill, opts]);

  const set = (k) => (val) => {
    setV((p) => ({ ...p, [k]: val }));
    setFieldErrors((fe) => ({ ...fe, [k]: undefined }));
  };
  const sel = (k) => ({ value: v[k], onChange: (e) => set(k)(e.target.value) });

  const stateList = useMemo(() => (opts.states?.length ? opts.states : STATES), [opts.states]);
  const districtList = useMemo(() => {
    const combined = new Set([...(geoDistricts || []), ...(opts.districts[v.state] || [])]);
    return Array.from(combined).sort();
  }, [geoDistricts, opts.districts, v.state]);

  const reset = useCallback(() => {
    setV(INIT);
    setRes(null);
    setError("");
    setFieldErrors({});
    setUnavailable("");
    lastRun.current = null;
    hid.current = null;
  }, []);

  useRelang(lastRun, setRes);

  const onFill = useCallback((f) => {
    const allowed = ["state", "district", "crop", "season", "area_value", "area_unit", "variety", "irrigation", "soil_type", "n_level", "p_level", "k_level", "N", "P", "K", "ph", "temperature", "humidity", "rainfall"];
    const applied = [];
    setV((p) => {
      const n = { ...p };
      if (f?.area_acres !== undefined && f?.area_value === undefined) {
        n.area_value = String(f.area_acres);
        n.area_unit = "acre";
        applied.push("area_value");
      }
      for (const [k, val] of Object.entries(f || {})) {
        if (!allowed.includes(k) || val === undefined || val === null) continue;
        if (k === "crop" && opts.crops?.length) {
          const match = opts.crops.find((c) => c.toLowerCase() === String(val).toLowerCase())
            || opts.crops.find((c) => c.toLowerCase().includes(String(val).toLowerCase()));
          n.crop = match || String(val);
        } else {
          n[k] = String(val);
        }
        applied.push(k);
      }
      return n;
    });
    return applied;
  }, [opts.crops]);

  const onApplyResult = useCallback((mod, data) => {
    if (mod !== "yield_prediction" || !data) return false;
    setRes(data);
    setError("");
    setFieldErrors({});
    return true;
  }, []);

  useVoiceEvents({
    path: "/yield-prediction",
    formState: v,
    results: { yield_prediction: res },
    onFill,
    onReset: reset,
    onApplyResult,
    onSubmit: () => document.querySelector('form button[type="submit"]')?.click(),
  });

  function example() {
    const state = stateList.includes("Telangana") ? "Telangana" : stateList[0] || "";
    const dist = (opts.districts[state] || [])[0] || "Nalgonda";
    setFieldErrors({});
    setV({
      ...INIT,
      state,
      district: dist,
      crop: opts.crops.includes("Rice") ? "Rice" : opts.crops[0] || "",
      season: opts.seasons.includes("Kharif") ? "Kharif" : opts.seasons[0] || "",
      area_value: "2.5",
      area_unit: "acre",
      irrigation: "irrigated",
      soil_type: "Black soil (Regur)",
      n_level: "medium",
      p_level: "medium",
      k_level: "high",
    });
  }

  function validate() {
    const errs = {};
    if (!v.state) errs.state = t("common.required");
    if (!v.district) errs.district = t("common.required");
    if (!v.crop) errs.crop = t("common.required");
    if (!v.season) errs.season = t("common.required");
    const areaNum = Number(v.area_value);
    if (!v.area_value || !Number.isFinite(areaNum) || areaNum <= 0) {
      errs.area_acres = "Area must be greater than 0";
    }
    setFieldErrors(errs);
    return Object.keys(errs).length === 0;
  }

  async function submit(e) {
    e.preventDefault();
    if (!validate()) return;
    setBusy(true);
    setError("");
    setRes(null);
    setUnavailable("");
    hid.current = null;
    const rawArea = Number(v.area_value);
    const areaAcres = v.area_unit === "hectare" ? rawArea * 2.47105 : rawArea;
    const payload = cleanPayload({ ...v, area_acres: areaAcres }, ["area_acres"]);
    delete payload.area_value;
    lastRun.current = (re) => api.predictYield({ ...payload, relocalize: !!re });
    try {
      const result = await lastRun.current(false);
      setRes(result);
      toast({ kind: "success", title: t("toast.predSuccess") });
    } catch (err) {
      err.status === 503 ? setUnavailable(err.message) : setError(err.message);
    } finally {
      setBusy(false);
    }
  }

  const r2CompareData = useMemo(() => {
    if (!res?.metrics) return [];
    return [
      { name: "Baseline Avg", score: Number(((res.metrics.baseline_crop_average_R2 || 0) * 100).toFixed(1)) },
      { name: res.model_name || "GeoYield Model", score: Number(((res.metrics.R2 || 0) * 100).toFixed(1)) },
    ];
  }, [res]);

  const speech = res
    ? t("yield.speak", {
        crop: v.crop,
        y: res.predicted_yield,
        area: v.area_value,
        tot: res.expected_total_production,
      })
    : "";
  useSpeechText(speech);

  return (
    <PageTransition>
      <PageHeader
        icon={<TrendingUp className="h-5 w-5" />}
        title={t("yield.title")}
        subtitle={t("yield.sub")}
        badge={res?.model_name ? `${res.model_name} (Quantile P10–P90)` : "Pan-India Yield Regressor"}
      />

      <div className="mx-auto grid max-w-[1320px] gap-6 px-4 py-6 sm:px-6 sm:py-8 lg:grid-cols-[1.05fr_1fr] lg:items-start">
        <Card>
          <CardHeader>
            <CardTitle>{t("yield.select")}</CardTitle>
            <CardDescription>{t("yield.note")}</CardDescription>
          </CardHeader>
          <CardContent>
            {optsLoading ? (
              <CardSkeleton lines={5} />
            ) : (
              <form className="space-y-6" onSubmit={submit} noValidate>
                <div className="grid gap-4 sm:grid-cols-2">
                  <Field label={t("common.state")} required error={fieldErrors.state}>
                    <SearchableSelect
                      options={stateList}
                      value={v.state}
                      onChange={(st) => {
                        setV((p) => ({ ...p, state: st, district: "" }));
                        setFieldErrors((fe) => ({ ...fe, state: undefined, district: undefined }));
                      }}
                      placeholder={t("common.selectState")}
                      searchPlaceholder="Search state / UT..."
                    />
                  </Field>

                  <Field label={t("common.district")} required error={fieldErrors.district}>
                    <SearchableSelect
                      options={districtList}
                      value={v.district}
                      disabled={!v.state}
                      onChange={set("district")}
                      placeholder={v.state ? t("common.selectDistrict") : t("common.selectStateFirst")}
                      searchPlaceholder="Search district..."
                    />
                  </Field>

                  <Field label={t("common.crop")} required error={fieldErrors.crop}>
                    <SearchableSelect
                      options={opts.crops}
                      value={v.crop}
                      onChange={set("crop")}
                      placeholder={t("common.select")}
                      searchPlaceholder="Search crop..."
                    />
                  </Field>

                  <Field label={t("common.season")} required error={fieldErrors.season}>
                    <Select required {...sel("season")}>
                      <option value="">{t("common.select")}</option>
                      {opts.seasons.map((s) => (
                        <option key={s} value={s}>
                          {SEASON_KEY[s] ? t(SEASON_KEY[s]) : s}
                        </option>
                      ))}
                    </Select>
                  </Field>

                  <Field
                    label={t("yield.area")}
                    hint="Predicts tonnes/ha and tonnes/acre (no artificial scaling multiplier)"
                    required
                    error={fieldErrors.area_acres}
                    className="sm:col-span-2"
                  >
                    <div className="flex gap-2">
                      <NumberInput required min={0.01} value={v.area_value} onChange={set("area_value")} />
                      <Select value={v.area_unit} onChange={(e) => set("area_unit")(e.target.value)} className="w-32 shrink-0">
                        <option value="acre">Acres</option>
                        <option value="hectare">Hectares</option>
                      </Select>
                    </div>
                  </Field>

                  <Field label="Crop Variety (Optional)">
                    <Input value={v.variety} onChange={(e) => set("variety")(e.target.value)} placeholder="e.g. BPT-5204, HD-2967" />
                  </Field>
                  <Field label="Irrigation Regime (Optional)">
                    <Select {...sel("irrigation")}>
                      <option value="">Not specified</option>
                      <option value="irrigated">Irrigated</option>
                      <option value="partially_irrigated">Partially Irrigated</option>
                      <option value="rainfed">Rainfed</option>
                    </Select>
                  </Field>
                </div>

                <div className="space-y-3 border-t pt-5">
                  <div className="flex items-center justify-between">
                    <h4 className="text-sm font-semibold text-foreground">{t("yield.soilSection")}</h4>
                    <Badge tone="gray">{t("common.optional")}</Badge>
                  </div>
                  <p className="text-xs text-muted-foreground">{t("yield.soilNote")}</p>

                  <div className="grid gap-4 sm:grid-cols-2">
                    <Field label={t("common.soilType")}>
                      <Select {...sel("soil_type")}>
                        <option value="">{t("common.select")}</option>
                        {SOIL_TYPES.map(([val, k]) => (
                          <option key={val} value={val}>
                            {t(k)}
                          </option>
                        ))}
                      </Select>
                    </Field>
                    {[
                      ["n_level", "crop.N"],
                      ["p_level", "crop.P"],
                      ["k_level", "crop.K"],
                    ].map(([k, lab]) => (
                      <Field key={k} label={t(lab)} tooltip="Soil Health Card rating (Low / Medium / High)">
                        <Select {...sel(k)}>
                          <option value="">{t("lvl.none")}</option>
                          <option value="low">{t("lvl.low")}</option>
                          <option value="medium">{t("lvl.med")}</option>
                          <option value="high">{t("lvl.high")}</option>
                        </Select>
                      </Field>
                    ))}
                  </div>
                </div>

                <div className="flex flex-wrap items-center gap-2.5 pt-2">
                  <Button type="submit" size="lg" disabled={busy}>
                    <Sparkles className="h-4 w-4" />
                    {busy ? t("yield.predicting") : t("yield.btn")}
                  </Button>
                  <Button type="button" variant="outline" onClick={example}>
                    {t("common.example")}
                  </Button>
                  <Button type="button" variant="ghost" onClick={reset}>
                    <RotateCcw className="h-4 w-4" />
                    {t("common.reset")}
                  </Button>
                </div>
              </form>
            )}
          </CardContent>
        </Card>

        {/* Results Column */}
        <div className="space-y-4">
          {busy && (
            <div className="space-y-3">
              <Spinner text={t("yield.predicting")} />
              <CardSkeleton lines={4} />
            </div>
          )}

          <Alert title={t("yield.couldNot")} onRetry={opts.states.length === 0 ? loadOptions : undefined}>
            {error}
          </Alert>
          {unavailable && <Alert kind="warn" title={t("yield.notTrained")}>{unavailable}</Alert>}

          {!res && !busy && !error && !unavailable && (
            <EmptyState icon={<TrendingUp className="h-6 w-6" />} title={t("yield.title")} description={t("common.resultsHere")} />
          )}

          {res && (
            <div className="space-y-4">
              <Card className="border-primary/30 bg-gradient-to-br from-emerald-500/10 via-card to-card">
                <CardContent className="space-y-4 p-6">
                  <div className="flex flex-wrap items-start justify-between gap-3">
                    <div>
                      <div className="text-xs font-semibold uppercase tracking-wider text-muted-foreground">{t("yield.predicted")}</div>
                      <div className="mt-1 flex items-baseline gap-2">
                        <span className="text-4xl font-extrabold text-primary sm:text-5xl">
                          <AnimatedCounter value={res.predicted_yield} decimals={3} />
                        </span>
                        <span className="text-sm font-medium text-muted-foreground">t/acre</span>
                        <span className="text-sm font-semibold text-foreground/80">
                          ({res.predicted_yield_t_ha} t/ha)
                        </span>
                      </div>
                      {res.lower_bound !== undefined && (
                        <div className="mt-1.5 text-xs text-muted-foreground">
                          Expected 80% Range (P10–P90):{" "}
                          <strong className="text-foreground">
                            {res.lower_bound} – {res.upper_bound} t/acre
                          </strong>{" "}
                          ({res.lower_bound_t_ha} – {res.upper_bound_t_ha} t/ha)
                        </div>
                      )}
                    </div>
                    <div className="flex flex-wrap gap-1.5">
                      <Badge tone="green">{v.crop}</Badge>
                      {res.confidence && <Badge tone={res.confidence === "High" ? "green" : "amber"}>{res.confidence}</Badge>}
                    </div>
                  </div>

                  <div className="rounded-xl border bg-background/70 px-4 py-3 text-sm">
                    Total expected production for {v.area_value} {v.area_unit}:{" "}
                    <b className="text-base text-foreground tabular-nums">
                      {res.expected_total_production} {t("yield.tonnes")}
                    </b>
                    {res.expected_total_production_range && (
                      <span className="ml-2 text-xs text-muted-foreground">
                        (Range: {res.expected_total_production_range[0]} – {res.expected_total_production_range[1]} t)
                      </span>
                    )}
                  </div>

                  {res.historical_district_evidence && (
                    <div className="rounded-xl border bg-background p-3.5 text-xs space-y-1">
                      <div className="font-semibold text-foreground flex items-center gap-1.5">
                        <Database className="h-3.5 w-3.5 text-primary" />
                        Historical DES Evidence ({res.historical_evidence_scope || "district"} level)
                      </div>
                      <div className="text-muted-foreground">
                        Mean Historical Yield: <b>{res.historical_district_evidence.mean_yield_t_ha ?? "-"} t/ha</b> · Recent Avg:{" "}
                        <b>{res.historical_district_evidence.recent_yield_t_ha ?? "-"} t/ha</b> · Recorded Years:{" "}
                        <b>
                          {res.historical_district_evidence.min_year}–{res.historical_district_evidence.max_year}
                        </b>{" "}
                        ({res.historical_district_evidence.records} records)
                      </div>
                    </div>
                  )}

                  <List items={res.warnings} tone="warn" />
                  <List items={res.management_notes} tone="ok" />
                  <SpeakButton text={speech} />
                </CardContent>
              </Card>

              <Card>
                <CardHeader>
                  <CardTitle className="text-base">Model Drivers & Generalization Validation</CardTitle>
                </CardHeader>
                <CardContent className="space-y-5">
                  <div className="divide-y">
                    {Object.entries(res.inputs_used).map(([k, val]) => (
                      <div key={k} className="flex items-center justify-between py-2 text-sm">
                        <span className="text-muted-foreground">{t(INPUT_KEY[k] || k)}</span>
                        <b className="font-semibold text-foreground">
                          {k === "season" && SEASON_KEY[val]
                            ? t(SEASON_KEY[val])
                            : k === "district"
                            ? pretty(String(val))
                            : String(val)}
                        </b>
                      </div>
                    ))}
                  </div>

                  {res.major_factors?.length > 0 && (
                    <div className="space-y-2 border-t pt-4">
                      <h4 className="text-xs font-semibold uppercase text-muted-foreground">Major Feature Importance Drivers</h4>
                      <div className="flex flex-wrap gap-2">
                        {res.major_factors.map((f) => (
                          <Badge key={f.factor} tone="blue">
                            {f.factor}: {(f.importance_weight * 100).toFixed(1)}%
                          </Badge>
                        ))}
                      </div>
                    </div>
                  )}

                  {res.metrics && (
                    <div className="space-y-3 border-t pt-4">
                      <h4 className="text-sm font-semibold text-foreground">
                        {t("yield.acc")} ({res.metrics.selected_model || res.model_name})
                      </h4>
                      <div className="grid grid-cols-2 gap-2.5 sm:grid-cols-4">
                        <div className="rounded-xl border bg-secondary/45 p-3 text-center">
                          <div className="text-[11px] uppercase text-muted-foreground">Temporal MAE</div>
                          <div className="mt-0.5 text-lg font-bold tabular-nums">{res.metrics.MAE}</div>
                        </div>
                        <div className="rounded-xl border bg-secondary/45 p-3 text-center">
                          <div className="text-[11px] uppercase text-muted-foreground">RMSE</div>
                          <div className="mt-0.5 text-lg font-bold tabular-nums">{res.metrics.RMSE}</div>
                        </div>
                        <div className="rounded-xl border bg-secondary/45 p-3 text-center">
                          <div className="text-[11px] uppercase text-muted-foreground">Temporal R²</div>
                          <div className="mt-0.5 text-lg font-bold text-primary tabular-nums">{res.metrics.R2}</div>
                        </div>
                        <div className="rounded-xl border bg-secondary/45 p-3 text-center">
                          <div className="text-[11px] uppercase text-muted-foreground">Unseen Dist R²</div>
                          <div className="mt-0.5 text-lg font-bold tabular-nums">{res.metrics.geographic_holdout?.R2 ?? "-"}</div>
                        </div>
                      </div>

                      {r2CompareData.length > 0 && (
                        <div className="h-[140px] w-full pt-1">
                          <ResponsiveContainer width="100%" height="100%">
                            <BarChart data={r2CompareData} layout="vertical" margin={{ top: 4, right: 20, left: 10, bottom: 0 }}>
                              <CartesianGrid strokeDasharray="3 3" horizontal={false} stroke="hsl(var(--border))" />
                              <XAxis type="number" domain={[0, 100]} tick={{ fontSize: 11, fill: "hsl(var(--muted-foreground))" }} unit="%" />
                              <YAxis type="category" dataKey="name" width={135} tick={{ fontSize: 11, fill: "hsl(var(--foreground))" }} axisLine={false} tickLine={false} />
                              <Tooltip
                                formatter={(val) => [`${val}% R²`, "Variance Explained"]}
                                contentStyle={{ borderRadius: "10px", fontSize: "12px", backgroundColor: "hsl(var(--card))", borderColor: "hsl(var(--border))" }}
                              />
                              <ReBar dataKey="score" fill="#16a34a" radius={[0, 6, 6, 0]} barSize={18} />
                            </BarChart>
                          </ResponsiveContainer>
                        </div>
                      )}

                      <p className="text-xs text-muted-foreground">
                        {res.metrics.split} · Baseline crop-avg R²: {res.metrics.baseline_crop_average_R2} · Empirical 80% Interval Coverage (PICP):{" "}
                        {res.metrics.prediction_interval_80_coverage ? `${(res.metrics.prediction_interval_80_coverage * 100).toFixed(1)}%` : "-"}
                      </p>
                    </div>
                  )}

                  {res.soil_suitability && (
                    <div className="space-y-2 border-t pt-4">
                      <h4 className="text-sm font-semibold text-foreground">{t("yield.soilTitle")}</h4>
                      {res.soil_suitability.available ? (
                        <List items={res.soil_suitability.lines} tone={res.soil_suitability.ok ? "ok" : "warn"} />
                      ) : (
                        <p className="text-xs text-muted-foreground">{t("yield.soilNA")}</p>
                      )}
                    </div>
                  )}

                  <Alert kind="warn" className="mb-0">{res.disclaimer}</Alert>
                </CardContent>
              </Card>

              {hid.current && <FeedbackBox key={hid.current} module="yield_prediction" historyId={hid.current} kind="yield" />}
            </div>
          )}
        </div>
      </div>
    </PageTransition>
  );
}
