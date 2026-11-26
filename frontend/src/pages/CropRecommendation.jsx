import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { ResponsiveContainer, BarChart, Bar as ReBar, XAxis, YAxis, Tooltip, CartesianGrid } from "recharts";
import { CloudSun, MapPin, RotateCcw, Sparkles, Sprout } from "lucide-react";
import { api, cleanPayload } from "../services/api.js";
import { PageHeader, Field, NumberInput, Alert, Bar, Spinner, List, SpeakButton, EmptyState, Badge, cap } from "../components/ui.jsx";
import { Card, CardContent, CardHeader, CardTitle, CardDescription } from "../components/ui/card.jsx";
import { Button } from "../components/ui/button.jsx";
import { Select } from "../components/ui/input.jsx";
import { CardSkeleton } from "../components/ui/skeleton.jsx";
import { PageTransition } from "../components/ui/animated.jsx";
import LocationFields from "../components/LocationFields.jsx";
import { SOIL_TYPES, SEASONS } from "../data/locations.js";
import { useLang } from "../i18n/LanguageContext.jsx";
import { useSpeechText, useVoiceEvents } from "../voice/VoiceContext.jsx";
import { useRelang } from "../i18n/useRelang.js";
import { fetchWeather } from "../services/weather.js";
import FeedbackBox from "../components/FeedbackBox.jsx";
import { useToast } from "../components/ToastProvider.jsx";

const FEAT_KEY = {
  N: "crop.N",
  P: "crop.P",
  K: "crop.K",
  ph: "crop.ph",
  temperature: "crop.temp",
  humidity: "crop.hum",
  rainfall: "crop.rain",
};

const NUM = ["N", "P", "K", "ph", "temperature", "humidity", "rainfall"];
const INIT = {
  state: "",
  district: "",
  village: "",
  soil_type: "",
  season: "",
  N: "",
  P: "",
  K: "",
  ph: "",
  temperature: "",
  humidity: "",
  rainfall: "",
  n_level: "",
  p_level: "",
  k_level: "",
  water: "",
  irrigation: "",
  last_crop: "",
};
const EXAMPLE = { N: "90", P: "42", K: "43", ph: "6.5", temperature: "21", humidity: "82", rainfall: "203" };

export default function CropRecommendation() {
  const { t, lang } = useLang();
  const { toast } = useToast();
  const [v, setV] = useState(INIT);
  const [res, setRes] = useState(null);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const lastRun = useRef(null);
  const hid = useRef(null);
  if (res?.history_id) hid.current = res.history_id;

  const [wxBusy, setWxBusy] = useState(false);
  const [wxMsg, setWxMsg] = useState("");
  const [mode, setMode] = useState("dont");
  const [area, setArea] = useState(null);
  const [areaBusy, setAreaBusy] = useState(false);
  const [cropList, setCropList] = useState([]);

  useEffect(() => {
    api.fertilizers().then((r) => setCropList(r.crops)).catch(() => {});
  }, [lang]);

  async function liveWeather() {
    setWxBusy(true);
    setWxMsg("");
    try {
      const w = await fetchWeather(v.district, v.state);
      setV((p) => ({
        ...p,
        temperature: String(w.temperature),
        humidity: String(w.humidity),
        rainfall: String(w.rainfall),
      }));
      setWxMsg(t("crop.wxOk", { place: w.place }));
      toast({ kind: "success", title: t("toast.wxLoaded", { place: w.place }) });
    } catch {
      setWxMsg(t("crop.wxFail"));
      toast({ kind: "warn", title: t("crop.wxFail") });
    } finally {
      setWxBusy(false);
    }
  }

  async function loadArea() {
    if (!v.state) {
      setArea({ error: t("crop.areaFail") });
      return;
    }
    setAreaBusy(true);
    try {
      const r = await api.areaCrops(v.state, v.district, v.season);
      setArea(r.crops.length ? { crops: r.crops } : { error: t("crop.areaFail") });
    } catch (err) {
      setArea({ error: err.message });
    } finally {
      setAreaBusy(false);
    }
  }

  const set = (k) => (val) => setV((p) => ({ ...p, [k]: val }));
  const sel = (k) => ({ value: v[k], onChange: (e) => set(k)(e.target.value) });

  const reset = useCallback(() => {
    setV(INIT);
    setRes(null);
    setError("");
    setWxMsg("");
    setArea(null);
    lastRun.current = null;
    hid.current = null;
  }, []);

  useRelang(lastRun, setRes);

  const onFill = useCallback((f) => {
    const keys = Object.keys(f).filter((k) => NUM.includes(k));
    setV((p) => {
      const n = { ...p };
      keys.forEach((k) => {
        n[k] = String(f[k]);
      });
      return n;
    });
    return keys;
  }, []);
  useVoiceEvents({ onFill, onReset: reset });

  async function submit(e) {
    e.preventDefault();
    setBusy(true);
    setError("");
    setRes(null);
    hid.current = null;
    const payload = { ...cleanPayload(v, NUM), top_k: 3 };
    if (mode === "dont") {
      delete payload.N;
      delete payload.P;
      delete payload.K;
    } else {
      delete payload.n_level;
      delete payload.p_level;
      delete payload.k_level;
    }
    if (mode === "dont" && !payload.soil_type && !payload.n_level && !payload.p_level && !payload.k_level) {
      setError(t("crop.needSoil"));
      setBusy(false);
      return;
    }
    lastRun.current = (re) => api.recommendCrop({ ...payload, relocalize: !!re });
    try {
      const result = await lastRun.current(false);
      setRes(result);
      toast({ kind: "success", title: t("toast.predSuccess") });
    } catch (err) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  }

  const importanceData = useMemo(() => {
    if (!res?.model_metrics?.feature_importance) return [];
    return Object.entries(res.model_metrics.feature_importance)
      .sort((a, b) => b[1] - a[1])
      .map(([k, val]) => ({
        feature: t(FEAT_KEY[k] || k),
        weight: Number((val * 100).toFixed(1)),
      }));
  }, [res, t]);

  const speech = res
    ? t("crop.speak", {
        crop: res.recommendations[0].crop_label,
        p: Math.round(res.recommendations[0].model_probability * 100),
        others:
          res.recommendations.length > 1
            ? t("crop.speakOthers", {
                list: res.recommendations
                  .slice(1)
                  .map((r) => r.crop_label)
                  .join(", "),
              })
            : "",
      }) +
      " " +
      res.notes[res.notes.length - 1]
    : "";
  useSpeechText(speech);

  return (
    <PageTransition>
      <PageHeader
        icon={<Sprout className="h-5 w-5" />}
        title={t("crop.title")}
        subtitle={t("crop.sub")}
        badge="RandomForest Classifier"
      />

      <div className="mx-auto grid max-w-[1320px] gap-6 px-4 py-6 sm:px-6 sm:py-8 lg:grid-cols-[1.08fr_1fr] lg:items-start">
        <Card>
          <CardHeader>
            <CardTitle>{t("crop.farm")}</CardTitle>
            <CardDescription>{t("soil.tip")}</CardDescription>
          </CardHeader>
          <CardContent>
            <form className="space-y-6" onSubmit={submit}>
              <div className="grid gap-4 sm:grid-cols-2">
                <LocationFields value={v} onChange={(loc) => setV((p) => ({ ...p, ...loc }))} />
                <Field label={t("common.soilType")} hint={t("crop.soilHint")}>
                  <Select {...sel("soil_type")}>
                    <option value="">{t("common.select")}</option>
                    {SOIL_TYPES.map(([val, k]) => (
                      <option key={val} value={val}>
                        {t(k)}
                      </option>
                    ))}
                  </Select>
                </Field>
                <Field label={t("common.season")} hint={t("crop.seasonHint")} tooltip={t("crop.seasonHint")}>
                  <Select {...sel("season")}>
                    <option value="">{t("common.select")}</option>
                    {SEASONS.map(([val, k]) => (
                      <option key={val} value={val}>
                        {t(k)}
                      </option>
                    ))}
                  </Select>
                </Field>
              </div>

              {/* Soil Nutrients Mode Toggle */}
              <div className="space-y-3 border-t pt-5">
                <h4 className="text-sm font-semibold text-foreground">{t("crop.soilTitle")}</h4>
                <div className="inline-flex flex-wrap gap-2 rounded-xl border bg-secondary/45 p-1">
                  <button
                    type="button"
                    onClick={() => setMode("dont")}
                    className={`rounded-lg px-3 py-1.5 text-xs font-semibold transition ${
                      mode === "dont" ? "bg-primary text-primary-foreground shadow-sm" : "text-muted-foreground hover:text-foreground"
                    }`}
                  >
                    {t("crop.modeDont")}
                  </button>
                  <button
                    type="button"
                    onClick={() => setMode("know")}
                    className={`rounded-lg px-3 py-1.5 text-xs font-semibold transition ${
                      mode === "know" ? "bg-primary text-primary-foreground shadow-sm" : "text-muted-foreground hover:text-foreground"
                    }`}
                  >
                    {t("crop.modeKnow")}
                  </button>
                </div>

                {mode === "dont" && (
                  <div className="space-y-3 rounded-xl border bg-secondary/25 p-4">
                    <p className="text-xs text-muted-foreground">{t("crop.dontHelp")}</p>
                    <div className="grid gap-3 sm:grid-cols-3">
                      {[
                        ["n_level", "crop.N"],
                        ["p_level", "crop.P"],
                        ["k_level", "crop.K"],
                      ].map(([k, lab]) => (
                        <Field key={k} label={t(lab)}>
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
                )}

                <div className="flex flex-wrap items-center gap-2 pt-1">
                  <Button type="button" variant="outline" size="sm" disabled={areaBusy} onClick={loadArea}>
                    <MapPin className="h-3.5 w-3.5" />
                    {t("crop.areaBtn")}
                  </Button>
                </div>
                {area && (
                  <div className="rounded-xl border bg-secondary/30 p-3 text-xs">
                    <p className="text-muted-foreground">{area.error || t("crop.areaNote")}</p>
                    {area.crops && <List items={area.crops} tone="ok" />}
                  </div>
                )}
              </div>

              {/* Weather & Soil Values */}
              <div className="space-y-4 border-t pt-5">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <h4 className="text-sm font-semibold text-foreground">{t("crop.values")}</h4>
                  <Button type="button" variant="outline" size="sm" disabled={wxBusy || !v.state} onClick={liveWeather}>
                    <CloudSun className="h-4 w-4 text-sky-500" />
                    {wxBusy ? t("common.analysing") : t("crop.wxBtn")}
                  </Button>
                </div>
                {wxMsg && <p className="text-xs text-muted-foreground">{wxMsg}</p>}

                <div className="grid gap-4 sm:grid-cols-2">
                  {mode === "know" && (
                    <>
                      <Field label={t("crop.N")} tooltip="kg/ha available Nitrogen">
                        <NumberInput min={0} max={300} value={v.N} onChange={set("N")} />
                      </Field>
                      <Field label={t("crop.P")} tooltip="kg/ha available Phosphorus">
                        <NumberInput min={0} max={300} value={v.P} onChange={set("P")} />
                      </Field>
                      <Field label={t("crop.K")} tooltip="kg/ha available Potassium">
                        <NumberInput min={0} max={400} value={v.K} onChange={set("K")} />
                      </Field>
                    </>
                  )}
                  <Field label={t("crop.ph")} hint={t("crop.phHint")} tooltip={t("crop.phHint")}>
                    <NumberInput min={3} max={10} value={v.ph} onChange={set("ph")} />
                  </Field>
                  <Field label={t("crop.temp")} required>
                    <NumberInput required min={0} max={55} value={v.temperature} onChange={set("temperature")} />
                  </Field>
                  <Field label={t("crop.hum")} required>
                    <NumberInput required min={0} max={100} value={v.humidity} onChange={set("humidity")} />
                  </Field>
                  <Field label={t("crop.rain")}>
                    <NumberInput min={0} max={500} value={v.rainfall} onChange={set("rainfall")} />
                  </Field>
                  <Field label={t("crop.water")} hint={t("crop.waterHint")}>
                    <Select {...sel("water")}>
                      <option value="">{t("lvl.none")}</option>
                      <option value="low">{t("lvl.low")}</option>
                      <option value="medium">{t("lvl.med")}</option>
                      <option value="high">{t("lvl.high")}</option>
                    </Select>
                  </Field>
                  <Field label={t("crop.irrig")}>
                    <Select {...sel("irrigation")}>
                      <option value="">{t("lvl.none")}</option>
                      <option value="rainfed">{t("crop.rainfed")}</option>
                      <option value="irrigated">{t("crop.irrigated")}</option>
                    </Select>
                  </Field>
                  <Field label={t("crop.lastCrop")}>
                    <Select {...sel("last_crop")}>
                      <option value="">{t("crop.lastNone")}</option>
                      {cropList.map((c) => (
                        <option key={c.code} value={c.code}>
                          {c.label}
                        </option>
                      ))}
                    </Select>
                  </Field>
                </div>
              </div>

              <div className="flex flex-wrap items-center gap-2.5 pt-2">
                <Button type="submit" size="lg" disabled={busy}>
                  <Sparkles className="h-4 w-4" />
                  {busy ? t("common.analysing") : t("crop.btn")}
                </Button>
                <Button
                  type="button"
                  variant="outline"
                  onClick={() => {
                    setMode("know");
                    setV((p) => ({ ...p, ...EXAMPLE }));
                  }}
                >
                  {t("common.example")}
                </Button>
                <Button type="button" variant="ghost" onClick={reset}>
                  <RotateCcw className="h-4 w-4" />
                  {t("common.reset")}
                </Button>
              </div>
            </form>
          </CardContent>
        </Card>

        {/* Results Panel */}
        <div className="space-y-4">
          {busy && (
            <div className="space-y-3">
              <Spinner />
              <CardSkeleton lines={5} />
            </div>
          )}

          <Alert title={t("crop.couldNot")}>{error}</Alert>

          {!res && !busy && !error && (
            <EmptyState
              icon={<Sprout className="h-6 w-6" />}
              title={t("crop.title")}
              description={t("common.resultsHere")}
            />
          )}

          {res && (
            <div className="space-y-4">
              {res.estimated?.length > 0 && <Alert kind="warn">{t("crop.estNote")}</Alert>}
              {res.regional_applied && <Alert kind="info">{t("crop.regNote")}</Alert>}
              {res.low_confidence && (
                <Alert kind="warn" title={t("crop.warnTitle")}>
                  {res.notes.slice(0, 2).filter(Boolean).join(" ")}
                </Alert>
              )}

              <div>
                <SpeakButton text={speech} />
              </div>

              {res.recommendations.map((r, i) => (
                <Card
                  key={r.crop}
                  className={i === 0 ? "border-primary/40 bg-gradient-to-br from-emerald-500/10 via-card to-card" : ""}
                >
                  <CardContent className="space-y-3 p-5">
                    <div className="flex items-center justify-between gap-3">
                      <h3 className="text-lg font-bold text-foreground">
                        {i + 1}. {cap(r.crop_label)}
                      </h3>
                      {i === 0 && <Badge tone="green">{t("crop.best")}</Badge>}
                    </div>

                    <Bar label={t("crop.prob")} value={r.model_probability} />
                    {res.regional_applied && <Bar label={t("crop.adj")} value={r.adjusted_probability} tone="navy" />}

                    {r.rotation && (
                      <List items={[t("rot." + r.rotation)]} tone={r.rotation === "repeat" ? "warn" : "ok"} />
                    )}
                    {r.regional && <List items={[r.regional.text]} tone={r.regional.ok ? "ok" : "warn"} />}

                    <div>
                      <h4 className="text-xs font-semibold uppercase tracking-wide text-muted-foreground">{t("crop.why")}</h4>
                      <List items={r.reasons} tone="ok" />
                    </div>

                    {r.warnings.length > 0 && (
                      <div>
                        <h4 className="text-xs font-semibold uppercase tracking-wide text-muted-foreground">{t("crop.check")}</h4>
                        <List items={r.warnings} tone="warn" />
                      </div>
                    )}
                  </CardContent>
                </Card>
              ))}

              {/* Model Metrics & Feature Importance Chart */}
              <Card>
                <CardHeader>
                  <CardTitle className="text-base">{t("crop.perf")}</CardTitle>
                </CardHeader>
                <CardContent className="space-y-4">
                  <Bar label={t("crop.acc")} value={res.model_metrics.test_accuracy} />
                  <Bar label={t("crop.f1")} value={res.model_metrics.test_macro_f1} tone="navy" />
                  <p className="text-xs text-muted-foreground">{t("crop.metricsNote")}</p>

                  {importanceData.length > 0 && (
                    <div className="space-y-2 border-t pt-4">
                      <h4 className="text-sm font-semibold text-foreground">{t("crop.importance")}</h4>
                      <div className="h-[210px] w-full">
                        <ResponsiveContainer width="100%" height="100%">
                          <BarChart data={importanceData} layout="vertical" margin={{ top: 4, right: 20, left: 10, bottom: 0 }}>
                            <CartesianGrid strokeDasharray="3 3" horizontal={false} stroke="hsl(var(--border))" />
                            <XAxis type="number" unit="%" tick={{ fontSize: 11, fill: "hsl(var(--muted-foreground))" }} />
                            <YAxis type="category" dataKey="feature" width={115} tick={{ fontSize: 11, fill: "hsl(var(--foreground))" }} axisLine={false} tickLine={false} />
                            <Tooltip
                              formatter={(val) => [`${val}%`, "Importance"]}
                              contentStyle={{ borderRadius: "10px", fontSize: "12px", backgroundColor: "hsl(var(--card))", borderColor: "hsl(var(--border))" }}
                            />
                            <ReBar dataKey="weight" fill="#16a34a" radius={[0, 6, 6, 0]} barSize={16} />
                          </BarChart>
                        </ResponsiveContainer>
                      </div>
                    </div>
                  )}

                  <div className="border-t pt-3">
                    <h4 className="text-xs font-semibold uppercase tracking-wide text-muted-foreground">{t("crop.notes")}</h4>
                    <List items={res.notes} />
                  </div>
                </CardContent>
              </Card>

              {hid.current && (
                <FeedbackBox key={hid.current} module="crop_recommendation" historyId={hid.current} kind="crop" />
              )}
            </div>
          )}
        </div>
      </div>
    </PageTransition>
  );
}
