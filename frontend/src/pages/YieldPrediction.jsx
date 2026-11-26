import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { useLocation } from "react-router-dom";
import { ResponsiveContainer, BarChart, Bar as ReBar, XAxis, YAxis, Tooltip, CartesianGrid } from "recharts";
import { RotateCcw, Sparkles, TrendingUp } from "lucide-react";
import { api, cleanPayload } from "../services/api.js";
import { PageHeader, Field, NumberInput, Alert, Spinner, List, SpeakButton, EmptyState, Badge } from "../components/ui.jsx";
import { Card, CardContent, CardHeader, CardTitle, CardDescription } from "../components/ui/card.jsx";
import { Button } from "../components/ui/button.jsx";
import { Select } from "../components/ui/input.jsx";
import { CardSkeleton } from "../components/ui/skeleton.jsx";
import { AnimatedCounter, PageTransition } from "../components/ui/animated.jsx";
import { useLang } from "../i18n/LanguageContext.jsx";
import { useSpeechText, useVoiceEvents } from "../voice/VoiceContext.jsx";
import { useRelang } from "../i18n/useRelang.js";
import { SOIL_TYPES } from "../data/locations.js";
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
  area_acres: "1",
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

  // Apply prefill if navigated from the Geospatial Yield Map
  useEffect(() => {
    if (!prefill || prefillApplied.current || opts.states.length === 0) return;
    prefillApplied.current = true;
    const matchedState = matchOption(opts.states, prefill.state);
    const matchedDistrict = matchedState ? matchOption(opts.districts[matchedState], prefill.district) : "";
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
  const districts = opts.districts[v.state] || [];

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
    if (f.area_acres === undefined) return [];
    setV((p) => ({ ...p, area_acres: String(f.area_acres) }));
    return ["area_acres"];
  }, []);
  useVoiceEvents({ onFill, onReset: reset });

  function example() {
    const state = opts.states.includes("Telangana") ? "Telangana" : opts.states[0] || "";
    setFieldErrors({});
    setV({
      ...INIT,
      state,
      district: (opts.districts[state] || [])[0] || "",
      crop: opts.crops.includes("Rice") ? "Rice" : opts.crops[0] || "",
      season: opts.seasons.includes("Kharif") ? "Kharif" : opts.seasons[0] || "",
      area_acres: "2.5",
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
    const areaNum = Number(v.area_acres);
    if (!v.area_acres || !Number.isFinite(areaNum) || areaNum <= 0) {
      errs.area_acres = "Area must be greater than 0 acres";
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
    const payload = cleanPayload(v, ["area_acres"]);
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
      { name: "Baseline Avg", score: Number((res.metrics.baseline_crop_average_R2 * 100).toFixed(1)) },
      { name: "GeoYield Model", score: Number((res.metrics.R2 * 100).toFixed(1)) },
    ];
  }, [res]);

  const speech = res
    ? t("yield.speak", {
        crop: v.crop,
        y: res.predicted_yield,
        area: v.area_acres,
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
        badge="Scikit-learn Regression"
      />

      <div className="mx-auto grid max-w-[1320px] gap-6 px-4 py-6 sm:px-6 sm:py-8 lg:grid-cols-[1.05fr_1fr] lg:items-start">
        {/* Form Card */}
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
                    <Select
                      required
                      value={v.state}
                      onChange={(e) => {
                        setV((p) => ({ ...p, state: e.target.value, district: "" }));
                        setFieldErrors((fe) => ({ ...fe, state: undefined, district: undefined }));
                      }}
                    >
                      <option value="">{t("common.selectState")}</option>
                      {opts.states.map((s) => (
                        <option key={s} value={s}>
                          {s}
                        </option>
                      ))}
                    </Select>
                  </Field>

                  <Field label={t("common.district")} required error={fieldErrors.district}>
                    <Select required {...sel("district")} disabled={!v.state}>
                      <option value="">
                        {v.state ? t("common.selectDistrict") : t("common.selectStateFirst")}
                      </option>
                      {districts.map((d) => (
                        <option key={d} value={d}>
                          {pretty(d)}
                        </option>
                      ))}
                    </Select>
                  </Field>

                  <Field label={t("common.crop")} required error={fieldErrors.crop}>
                    <Select required {...sel("crop")}>
                      <option value="">{t("common.select")}</option>
                      {opts.crops.map((c) => (
                        <option key={c} value={c}>
                          {c}
                        </option>
                      ))}
                    </Select>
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
                    hint={t("yield.areaHint")}
                    tooltip="Total cultivated area in acres. Output automatically converts to total harvest tonnes."
                    required
                    error={fieldErrors.area_acres}
                    className="sm:col-span-2"
                  >
                    <NumberInput required min={0.01} value={v.area_acres} onChange={set("area_acres")} />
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
                      <Field key={k} label={t(lab)} tooltip="Check your Soil Health Card level (Low / Medium / High)">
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
            <EmptyState
              icon={<TrendingUp className="h-6 w-6" />}
              title={t("yield.title")}
              description={t("common.resultsHere")}
            />
          )}

          {res && (
            <div className="space-y-4">
              {/* Primary Prediction Card */}
              <Card className="border-primary/30 bg-gradient-to-br from-emerald-500/10 via-card to-card">
                <CardContent className="space-y-4 p-6">
                  <div className="flex items-start justify-between gap-3">
                    <div>
                      <div className="text-xs font-semibold uppercase tracking-wider text-muted-foreground">
                        {t("yield.predicted")}
                      </div>
                      <div className="mt-1 flex items-baseline gap-2">
                        <span className="text-4xl font-extrabold text-primary sm:text-5xl">
                          <AnimatedCounter value={res.predicted_yield} decimals={3} />
                        </span>
                        <span className="text-sm font-medium text-muted-foreground">{t("yield.unit")}</span>
                      </div>
                    </div>
                    <Badge tone="green">{v.crop}</Badge>
                  </div>

                  <div className="rounded-xl border bg-background/70 px-4 py-3 text-sm">
                    {t("yield.total", { area: v.area_acres })}{" "}
                    <b className="text-base text-foreground tabular-nums">
                      {res.expected_total_production} {t("yield.tonnes")}
                    </b>
                  </div>

                  <List items={res.warnings} tone="warn" />
                  <SpeakButton text={speech} />
                </CardContent>
              </Card>

              {/* Model Breakdown & Accuracy Visualization */}
              <Card>
                <CardHeader>
                  <CardTitle className="text-base">{t("yield.inputs")}</CardTitle>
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

                  {res.metrics && (
                    <div className="space-y-3 border-t pt-4">
                      <h4 className="text-sm font-semibold text-foreground">{t("yield.acc")}</h4>
                      <div className="grid grid-cols-3 gap-2.5">
                        <div className="rounded-xl border bg-secondary/45 p-3 text-center">
                          <div className="text-[11px] uppercase text-muted-foreground">MAE</div>
                          <div className="mt-0.5 text-lg font-bold tabular-nums">{res.metrics.MAE}</div>
                        </div>
                        <div className="rounded-xl border bg-secondary/45 p-3 text-center">
                          <div className="text-[11px] uppercase text-muted-foreground">RMSE</div>
                          <div className="mt-0.5 text-lg font-bold tabular-nums">{res.metrics.RMSE}</div>
                        </div>
                        <div className="rounded-xl border bg-secondary/45 p-3 text-center">
                          <div className="text-[11px] uppercase text-muted-foreground">R²</div>
                          <div className="mt-0.5 text-lg font-bold text-primary tabular-nums">{res.metrics.R2}</div>
                        </div>
                      </div>

                      {r2CompareData.length > 0 && (
                        <div className="h-[140px] w-full pt-1">
                          <ResponsiveContainer width="100%" height="100%">
                            <BarChart data={r2CompareData} layout="vertical" margin={{ top: 4, right: 20, left: 10, bottom: 0 }}>
                              <CartesianGrid strokeDasharray="3 3" horizontal={false} stroke="hsl(var(--border))" />
                              <XAxis type="number" domain={[0, 100]} tick={{ fontSize: 11, fill: "hsl(var(--muted-foreground))" }} unit="%" />
                              <YAxis type="category" dataKey="name" width={105} tick={{ fontSize: 11, fill: "hsl(var(--foreground))" }} axisLine={false} tickLine={false} />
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
                        {t("yield.base", { r2: res.metrics.baseline_crop_average_R2 })} {t("yield.testNote")}
                      </p>
                    </div>
                  )}

                  {res.soil_suitability && (
                    <div className="space-y-2 border-t pt-4">
                      <h4 className="text-sm font-semibold text-foreground">{t("yield.soilTitle")}</h4>
                      {res.soil_suitability.available ? (
                        <List
                          items={res.soil_suitability.lines}
                          tone={res.soil_suitability.ok ? "ok" : "warn"}
                        />
                      ) : (
                        <p className="text-xs text-muted-foreground">{t("yield.soilNA")}</p>
                      )}
                      {res.soil_suitability.estimated && (
                        <p className="text-xs text-muted-foreground">{t("crop.estNote")}</p>
                      )}
                    </div>
                  )}

                  <Alert kind="warn" className="mb-0">{res.disclaimer}</Alert>
                </CardContent>
              </Card>

              {hid.current && (
                <FeedbackBox key={hid.current} module="yield_prediction" historyId={hid.current} kind="yield" />
              )}
            </div>
          )}
        </div>
      </div>
    </PageTransition>
  );
}
