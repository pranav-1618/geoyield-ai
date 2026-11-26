import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { ResponsiveContainer, BarChart, Bar as ReBar, XAxis, YAxis, Tooltip, CartesianGrid } from "recharts";
import {
  AlertTriangle,
  CloudRain,
  CloudSun,
  Columns,
  Database,
  Droplets,
  MapPin,
  RotateCcw,
  ShieldCheck,
  Sparkles,
  Sprout,
  Thermometer,
} from "lucide-react";
import { api, cleanPayload } from "../services/api.js";
import { fetchClimateIntelligence, fetchWeather } from "../services/weather.js";
import {
  PageHeader,
  Field,
  NumberInput,
  Alert,
  Bar,
  Spinner,
  List,
  SpeakButton,
  EmptyState,
  Badge,
  Collapsible,
  cap,
} from "../components/ui.jsx";
import { Card, CardContent, CardHeader, CardTitle, CardDescription } from "../components/ui/card.jsx";
import { Button } from "../components/ui/button.jsx";
import { Input, Select } from "../components/ui/input.jsx";
import { CardSkeleton } from "../components/ui/skeleton.jsx";
import { PageTransition } from "../components/ui/animated.jsx";
import LocationFields from "../components/LocationFields.jsx";
import { SOIL_TYPES, SEASONS } from "../data/locations.js";
import { useLang } from "../i18n/LanguageContext.jsx";
import { useSpeechText, useVoiceEvents } from "../voice/VoiceContext.jsx";
import { useRelang } from "../i18n/useRelang.js";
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

const NUM = ["N", "P", "K", "ph", "ec", "organic_carbon", "soil_moisture", "temperature", "humidity", "rainfall", "seasonal_rainfall_mm", "farm_size", "latitude", "longitude"];
const INIT = {
  state: "",
  district: "",
  subdistrict: "",
  village: "",
  latitude: "",
  longitude: "",
  soil_type: "",
  season: "",
  sowing_date: "",
  N: "",
  P: "",
  K: "",
  nutrient_scale: "shc_kg_ha",
  ph: "",
  ec: "",
  organic_carbon: "",
  soil_moisture: "",
  micronutrients: "",
  temperature: "",
  humidity: "",
  rainfall: "",
  seasonal_rainfall_mm: "",
  n_level: "",
  p_level: "",
  k_level: "",
  water: "",
  irrigation: "",
  water_source: "",
  last_crop: "",
  last_harvest_date: "",
  farm_size: "",
  farm_size_unit: "acre",
};
const EXAMPLE = { N: "90", P: "42", K: "43", nutrient_scale: "model_index", ph: "6.5", temperature: "21", humidity: "82", rainfall: "203" };

const CONF_TONE = {
  High: "green",
  Moderate: "blue",
  Low: "amber",
};

const PROVENANCE_LABEL = {
  measured: ["Measured (Farmer / SHC Lab)", "green"],
  user_entered: ["User Entered", "blue"],
  government_dataset: ["SHC District Dataset (Not Farm Lab)", "blue"],
  weather_api: ["Weather / NASA POWER API", "blue"],
  qualitative_band_proxy: ["Qualitative Band Proxy (Not Lab)", "amber"],
  irrigation_model_proxy: ["Irrigation Proxy (ML Only)", "amber"],
  soil_type_proxy: ["Soil-Type Proxy (Not Lab)", "amber"],
  model_estimated: ["Estimated (Lower Confidence)", "amber"],
};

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
  const [climateIntel, setClimateIntel] = useState(null);
  const [mode, setMode] = useState("dont");
  const [area, setArea] = useState(null);
  const [areaBusy, setAreaBusy] = useState(false);
  const [soilReport, setSoilReport] = useState(null);
  const [cropList, setCropList] = useState([]);
  const [showCompare, setShowCompare] = useState(true);

  useEffect(() => {
    api.fertilizers().then((r) => setCropList(r.crops)).catch(() => {});
  }, [lang]);

  async function liveWeather() {
    if (!v.state) {
      setWxMsg("Select State / UT first.");
      return;
    }
    setWxBusy(true);
    setWxMsg("");
    try {
      const w = await fetchWeather(v.district, v.state, v.season, v.latitude, v.longitude);
      setClimateIntel(w.climate || null);
      setV((p) => ({
        ...p,
        temperature: w.temperature !== "" ? String(w.temperature) : p.temperature,
        humidity: w.humidity !== "" ? String(w.humidity) : p.humidity,
        rainfall: w.rainfall_last_30d_mm !== null && w.rainfall_last_30d_mm !== undefined ? String(w.rainfall_last_30d_mm) : p.rainfall,
        seasonal_rainfall_mm: w.seasonal_rainfall_mm !== null && w.seasonal_rainfall_mm !== undefined ? String(w.seasonal_rainfall_mm) : p.seasonal_rainfall_mm,
      }));
      setWxMsg(t("crop.wxOk", { place: w.place }));
      toast({ kind: "success", title: t("toast.wxLoaded", { place: w.place }) });
    } catch (err) {
      try {
        const c = await fetchClimateIntelligence({ state: v.state, district: v.district, season: v.season, latitude: v.latitude, longitude: v.longitude });
        setClimateIntel(c);
      } catch {
        setClimateIntel(null);
      }
      setWxMsg(err?.message || t("crop.wxFail"));
      toast({ kind: "warn", title: err?.message || t("crop.wxFail") });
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
      setArea(r.crops?.length ? { crops: r.crops, source: r.source } : { error: t("crop.areaFail") });
    } catch (err) {
      setArea({ error: err.message });
    } finally {
      setAreaBusy(false);
    }
  }

  async function checkSoilHealth() {
    try {
      const payload = cleanPayload(
        {
          state: v.state,
          district: v.district,
          soil_type: v.soil_type,
          has_soil_health_card: mode === "know",
          N: mode === "know" ? v.N : undefined,
          P: mode === "know" ? v.P : undefined,
          K: mode === "know" ? v.K : undefined,
          nutrient_scale: v.nutrient_scale,
          ph: v.ph,
          ec: v.ec,
          organic_carbon: v.organic_carbon,
          soil_moisture: v.soil_moisture,
          micronutrients: v.micronutrients,
          n_level: mode === "dont" ? v.n_level : undefined,
          p_level: mode === "dont" ? v.p_level : undefined,
          k_level: mode === "dont" ? v.k_level : undefined,
        },
        NUM
      );
      const out = await api.soilAnalyze(payload);
      setSoilReport(out);
    } catch (err) {
      toast({ kind: "warn", title: err.message });
    }
  }

  const set = (k) => (val) => setV((p) => ({ ...p, [k]: val }));
  const sel = (k) => ({ value: v[k], onChange: (e) => set(k)(e.target.value) });

  const reset = useCallback(() => {
    setV(INIT);
    setRes(null);
    setError("");
    setWxMsg("");
    setClimateIntel(null);
    setArea(null);
    setSoilReport(null);
    lastRun.current = null;
    hid.current = null;
  }, []);

  useRelang(lastRun, setRes);

  const onFill = useCallback((f) => {
    const allowed = Object.keys(INIT);
    const applied = [];
    setV((p) => {
      const n = { ...p };
      for (const [k, val] of Object.entries(f || {})) {
        if (allowed.includes(k) && val !== undefined && val !== null) {
          n[k] = String(val);
          applied.push(k);
        }
      }
      return n;
    });
    if (f?.soil_mode === "dont" || f?.soil_mode === "know") {
      setMode(f.soil_mode);
    } else if (f?.N !== undefined || f?.P !== undefined || f?.K !== undefined) {
      setMode("know");
    }
    return applied;
  }, []);

  const onApplyResult = useCallback((mod, data) => {
    if (mod !== "crop_recommendation" || !data) return false;
    setRes(data);
    setError("");
    if (data.climate_summary) setClimateIntel(data.climate_summary);
    return true;
  }, []);

  useVoiceEvents({
    path: "/crop-recommendation",
    formState: v,
    results: { crop_recommendation: res },
    onFill,
    onReset: reset,
    onApplyResult,
    onSubmit: () => document.querySelector('form button[type="submit"]')?.click(),
  });

  async function submit(e) {
    e.preventDefault();
    setBusy(true);
    setError("");
    setRes(null);
    hid.current = null;

    const payload = {
      ...cleanPayload(v, NUM),
      has_soil_health_card: mode === "know",
      use_climate_api: true,
      top_k: 5,
    };

    if (mode === "dont") {
      delete payload.N;
      delete payload.P;
      delete payload.K;
    } else {
      delete payload.n_level;
      delete payload.p_level;
      delete payload.k_level;
    }

    if (mode === "dont" && !payload.soil_type && !payload.n_level && !payload.p_level && !payload.k_level && !payload.state) {
      setError(t("crop.needSoil"));
      setBusy(false);
      return;
    }

    lastRun.current = (re) => api.recommendCrop({ ...payload, relocalize: !!re });
    try {
      const result = await lastRun.current(false);
      setRes(result);
      if (result.climate_summary) setClimateIntel(result.climate_summary);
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

  const topRec = res?.recommendations?.[0];
  const speech =
    res && topRec
      ? t("crop.speak", {
          crop: topRec.crop_label,
          p: Math.round(topRec.model_probability * 100),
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
        (res.notes?.[res.notes.length - 1] || "")
      : res?.insufficient_evidence_message || "";
  useSpeechText(speech);

  return (
    <PageTransition>
      <PageHeader
        icon={<Sprout className="h-5 w-5" />}
        title={t("crop.title")}
        subtitle={t("crop.sub")}
        badge={res?.model_name ? `${res.model_name} + ICAR Agronomy` : "Pan-India ML + Agronomic Rules"}
      />

      <div className="mx-auto grid max-w-[1320px] gap-6 px-4 py-6 sm:px-6 sm:py-8 lg:grid-cols-[1.08fr_1fr] lg:items-start">
        <Card>
          <CardHeader>
            <CardTitle>{t("crop.farm")}</CardTitle>
            <CardDescription>{t("soil.tip")}</CardDescription>
          </CardHeader>
          <CardContent>
            <form className="space-y-6" onSubmit={submit}>
              {/* 1. Geographical Location Across All India */}
              <div className="grid gap-4 sm:grid-cols-2">
                <LocationFields
                  value={v}
                  onChange={(loc) => setV((p) => ({ ...p, ...loc }))}
                  showSubdistrict
                  showCoords
                  showCoverage
                />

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

                <Field label="Proposed Sowing Date" hint="Optional — validates sowing window">
                  <Input type="date" value={v.sowing_date} onChange={(e) => set("sowing_date")(e.target.value)} />
                </Field>

                <Field label="Farm Area (Optional)" className="sm:col-span-2">
                  <div className="flex gap-2">
                    <NumberInput
                      min={0}
                      max={250000}
                      value={v.farm_size}
                      onChange={set("farm_size")}
                      placeholder="e.g. 2.5"
                      className="flex-1 min-w-0"
                    />
                    <Select
                      value={v.farm_size_unit}
                      onChange={(e) => set("farm_size_unit")(e.target.value)}
                      className="w-32 shrink-0"
                    >
                      <option value="acre">Acres</option>
                      <option value="hectare">Hectares</option>
                    </Select>
                  </div>
                </Field>
              </div>

              {/* 2. Soil Health Mode Toggle */}
              <div className="space-y-3 border-t pt-5">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <h4 className="text-sm font-semibold text-foreground">{t("crop.soilTitle")}</h4>
                  <Button type="button" variant="outline" size="sm" onClick={checkSoilHealth}>
                    <ShieldCheck className="h-3.5 w-3.5 text-emerald-600" />
                    Check Soil Health Status
                  </Button>
                </div>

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
                    I have a Soil Health Card / Lab Test
                  </button>
                </div>

                {mode === "dont" ? (
                  <div className="space-y-3 rounded-xl border bg-secondary/25 p-4">
                    <p className="text-xs text-muted-foreground">
                      {t("crop.dontHelp")} We only use verified regional soil data when imported for your district — we never guess fake numeric NPK scores.
                    </p>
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
                ) : (
                  <div className="space-y-3 rounded-xl border bg-secondary/20 p-4">
                    <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
                      <Field label="Nutrient Unit Scale">
                        <Select {...sel("nutrient_scale")}>
                          <option value="shc_kg_ha">SHC Standard (kg/ha)</option>
                          <option value="model_index">Direct Index (0-300)</option>
                        </Select>
                      </Field>
                      <Field label={t("crop.N")} tooltip="Available N (SHC kg/ha or model scale)">
                        <NumberInput min={0} max={1000} value={v.N} onChange={set("N")} placeholder="e.g. 280" />
                      </Field>
                      <Field label={t("crop.P")} tooltip="Available P (SHC kg/ha)">
                        <NumberInput min={0} max={500} value={v.P} onChange={set("P")} placeholder="e.g. 22" />
                      </Field>
                      <Field label={t("crop.K")} tooltip="Available K (SHC kg/ha)">
                        <NumberInput min={0} max={1200} value={v.K} onChange={set("K")} placeholder="e.g. 210" />
                      </Field>
                    </div>
                    <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
                      <Field label="EC (dS/m)" hint="Salinity (normal < 1.0)">
                        <NumberInput min={0} max={20} step="0.01" value={v.ec} onChange={set("ec")} placeholder="e.g. 0.45" />
                      </Field>
                      <Field label="Organic Carbon (%)" hint="SHC (>0.75% High)">
                        <NumberInput min={0} max={5} step="0.01" value={v.organic_carbon} onChange={set("organic_carbon")} placeholder="e.g. 0.62" />
                      </Field>
                      <Field label="Soil Moisture (%)" hint="Optional">
                        <NumberInput min={0} max={100} value={v.soil_moisture} onChange={set("soil_moisture")} placeholder="e.g. 28" />
                      </Field>
                      <Field label="Micronutrients (Optional)" hint="e.g. Zn deficient, B ok">
                        <Input value={v.micronutrients} onChange={(e) => set("micronutrients")(e.target.value)} placeholder="Zn, Fe, B notes" />
                      </Field>
                    </div>
                  </div>
                )}

                {soilReport && (
                  <Alert kind="info" title={`Soil Health Summary — ${soilReport.confidence}`}>
                    <div className="space-y-1.5 text-xs">
                      <div className="flex flex-wrap gap-1.5">
                        {Object.entries(soilReport.ratings || {}).map(([k, val]) => (
                          <Badge key={k} tone="gray">
                            {k}: {String(val)}
                          </Badge>
                        ))}
                      </div>
                      {soilReport.deficiencies?.slice(0, 3).map((df, idx) => (
                        <p key={idx} className="text-amber-800 dark:text-amber-300">
                          • <b>{df.parameter}:</b> {df.action}
                        </p>
                      ))}
                      {soilReport.recommendations?.slice(0, 2).map((rec, idx) => (
                        <p key={idx}>• {rec}</p>
                      ))}
                    </div>
                  </Alert>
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

              {/* 3. Smart Climate, Weather, Water & Crop Rotation */}
              <div className="space-y-4 border-t pt-5">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div>
                    <h4 className="text-sm font-semibold text-foreground">{t("crop.values")}</h4>
                    <p className="text-xs text-muted-foreground">
                      Weather auto-enriches from NASA POWER + Open-Meteo for your selected district/GPS if left blank.
                    </p>
                  </div>
                  <Button type="button" variant="outline" size="sm" disabled={wxBusy || !v.state} onClick={liveWeather}>
                    <CloudSun className="h-4 w-4 text-sky-500" />
                    {wxBusy ? t("common.analysing") : t("crop.wxBtn")}
                  </Button>
                </div>
                {wxMsg && <p className="text-xs text-muted-foreground">{wxMsg}</p>}

                {/* Live 3-Tier Climate Card when fetched */}
                {climateIntel && climateIntel.status === "ok" && (
                  <div className="rounded-xl border bg-sky-500/5 p-3.5 text-xs space-y-2.5">
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <span className="font-semibold text-foreground flex items-center gap-1.5">
                        <CloudRain className="h-4 w-4 text-sky-600" />
                        Coordinate-Verified Climate Intelligence —{" "}
                        {climateIntel.location?.place_label || [climateIntel.location?.district, climateIntel.location?.state].filter(Boolean).join(", ")}
                      </span>
                      <Badge tone="green">
                        {climateIntel.location?.precision === "farm_gps" ? "Farm GPS" : "District Centroid"} (
                        {climateIntel.location?.requested_lat}, {climateIntel.location?.requested_lng} ±{climateIntel.location?.tolerance_km} km)
                      </Badge>
                    </div>
                    <div className="grid gap-2.5 sm:grid-cols-3">
                      <div className="rounded-lg border bg-background p-2.5">
                        <div className="text-[10px] font-semibold uppercase text-muted-foreground">1. Live Weather (Open-Meteo)</div>
                        {climateIntel.live?.status === "available" ? (
                          <div className="mt-1 space-y-0.5">
                            <div className="font-semibold text-foreground">
                              {climateIntel.live.temperature_c}°C · {climateIntel.live.humidity_pct}% RH ({climateIntel.live.condition})
                            </div>
                            <div className="text-muted-foreground">
                              24h rain: {climateIntel.live.rainfall_24h_mm ?? "-"} mm · 30d observed: {climateIntel.live.rainfall_30d_mm ?? "-"} mm
                            </div>
                          </div>
                        ) : (
                          <div className="mt-1 text-amber-600">{climateIntel.live?.reason || "Unavailable (manual entry enabled)"}</div>
                        )}
                      </div>
                      <div className="rounded-lg border bg-background p-2.5">
                        <div className="text-[10px] font-semibold uppercase text-muted-foreground">2. Historical Climate (NASA POWER)</div>
                        {climateIntel.historical?.status === "available" ? (
                          <div className="mt-1 space-y-0.5">
                            <div className="font-semibold text-foreground">
                              {climateIntel.historical.selected_season} Normal:{" "}
                              {climateIntel.historical.selected_season_climate?.seasonal_rainfall_mm} mm
                            </div>
                            <div className="text-muted-foreground">
                              Seasonal Temp: {climateIntel.historical.selected_season_climate?.avg_temp_c}°C · Solar:{" "}
                              {climateIntel.historical.selected_season_climate?.avg_solar_kwh_m2_day} kWh/m²/d
                            </div>
                          </div>
                        ) : (
                          <div className="mt-1 text-amber-600">{climateIntel.historical?.reason || "Historical climatology unavailable"}</div>
                        )}
                      </div>
                      <div className="rounded-lg border bg-background p-2.5">
                        <div className="text-[10px] font-semibold uppercase text-muted-foreground">3. 16-Day Forecast & Risks</div>
                        {climateIntel.forecast?.status === "available" ? (
                          <div className="mt-1 space-y-0.5">
                            <div className="font-semibold text-foreground">
                              16d Expected Rain: {climateIntel.forecast.expected_rainfall_mm} mm ({climateIntel.forecast.rainy_days_count} rainy days)
                            </div>
                            <div className="text-muted-foreground">
                              Dry spell: {climateIntel.forecast.dry_spell_risk} · Heat risk: {climateIntel.forecast.heat_stress_risk}
                            </div>
                          </div>
                        ) : (
                          <div className="mt-1 text-amber-600">{climateIntel.forecast?.reason || "Forecast unavailable"}</div>
                        )}
                      </div>
                    </div>
                  </div>
                )}

                <div className="grid gap-4 sm:grid-cols-2">
                  <Field label={t("crop.ph")} hint={t("crop.phHint")} tooltip={t("crop.phHint")}>
                    <NumberInput min={3} max={10.5} step="0.1" value={v.ph} onChange={set("ph")} placeholder="e.g. 6.5" />
                  </Field>
                  <Field label={t("crop.temp")} hint="Auto-filled from location if blank">
                    <NumberInput min={-10} max={55} step="0.1" value={v.temperature} onChange={set("temperature")} placeholder="°C (optional)" />
                  </Field>
                  <Field label={t("crop.hum")} hint="Auto-filled from location if blank">
                    <NumberInput min={0} max={100} value={v.humidity} onChange={set("humidity")} placeholder="% (optional)" />
                  </Field>
                  <Field label="Recent 30-Day / Event Rainfall (mm)" hint="Distinct from seasonal rainfall normal">
                    <NumberInput min={0} max={2500} value={v.rainfall} onChange={set("rainfall")} placeholder="mm (optional)" />
                  </Field>
                  <Field label="Seasonal Rainfall Normal (mm)" hint="NASA POWER / local seasonal expectation">
                    <NumberInput min={0} max={4500} value={v.seasonal_rainfall_mm} onChange={set("seasonal_rainfall_mm")} placeholder="e.g. 850" />
                  </Field>
                  <Field label={t("crop.water")} hint={t("crop.waterHint")}>
                    <Select {...sel("water")}>
                      <option value="">{t("lvl.none")}</option>
                      <option value="low">{t("lvl.low")}</option>
                      <option value="medium">{t("lvl.med")}</option>
                      <option value="high">{t("lvl.high")}</option>
                    </Select>
                  </Field>
                  <Field label="Irrigation Availability" hint="Rain-fed vs assured irrigation">
                    <Select {...sel("irrigation")}>
                      <option value="">{t("lvl.none")}</option>
                      <option value="rainfed">{t("crop.rainfed")}</option>
                      <option value="irrigated">{t("crop.irrigated")}</option>
                      <option value="partially_irrigated">Partially Irrigated / Protective</option>
                    </Select>
                  </Field>
                  <Field label="Water Source (Optional)" hint="Primary source when irrigated">
                    <Select {...sel("water_source")}>
                      <option value="">Not specified</option>
                      <option value="Canal">Canal Irrigation</option>
                      <option value="Borewell">Borewell / Tube-well</option>
                      <option value="Open Well">Open Well</option>
                      <option value="Tank / Farm Pond">Tank / Farm Pond</option>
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
                  <Field label="Previous Harvest Date (Optional)">
                    <Input type="date" value={v.last_harvest_date} onChange={(e) => set("last_harvest_date")(e.target.value)} />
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
            <EmptyState icon={<Sprout className="h-6 w-6" />} title={t("crop.title")} description={t("common.resultsHere")} />
          )}

          {res && (
            <div className="space-y-4">
              {res.insufficient_evidence && (
                <Alert kind="error" title={res.recommendation_status || "Provisional — Insufficient Evidence"}>
                  <div className="space-y-1">
                    <p className="font-semibold">{res.insufficient_evidence_message}</p>
                    {res.data_completeness && (
                      <p className="text-xs">
                        Data completeness: <b>{res.data_completeness.pct}%</b>
                        {res.data_completeness.missing_inputs?.length > 0 &&
                          ` · Missing: ${res.data_completeness.missing_inputs.join(", ")}`}
                      </p>
                    )}
                    {res.ood_detected && <p className="text-xs">Out-of-distribution input distance: z = {res.ood_z_distance}</p>}
                  </div>
                </Alert>
              )}

              {!res.insufficient_evidence && res.estimated?.length > 0 && (
                <Alert kind="warn">
                  Estimated or fallback fields ({res.estimated.join(", ")}). Provide Soil Health Card values for higher accuracy.
                </Alert>
              )}

              {res.low_confidence && !res.insufficient_evidence && (
                <Alert kind="warn" title={t("crop.warnTitle")}>
                  {res.notes?.slice(0, 2).filter(Boolean).join(" ")}
                </Alert>
              )}

              {/* Provenance, Soil & Rainfall Consistency Card */}
              {res.input_provenance && (
                <Card>
                  <CardContent className="space-y-3 p-4">
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <div className="flex items-center gap-1.5 text-xs font-semibold uppercase tracking-wide text-muted-foreground">
                        <Database className="h-3.5 w-3.5 text-primary" />
                        Input Data Provenance (Measured vs API vs Proxy)
                      </div>
                      {res.data_completeness && (
                        <Badge tone={res.data_completeness.pct >= 75 ? "green" : "amber"}>
                          Completeness: {res.data_completeness.pct}%
                        </Badge>
                      )}
                    </div>
                    <div className="flex flex-wrap gap-1.5">
                      {Object.entries(res.input_provenance).map(([field, srcKey]) => {
                        if (srcKey === "not_provided") return null;
                        const [lbl, tone] = PROVENANCE_LABEL[srcKey] || [srcKey, "gray"];
                        return (
                          <Badge key={field} tone={tone}>
                            {field}: {lbl}
                          </Badge>
                        );
                      })}
                    </div>
                    {res.soil_provenance_details && (
                      <div className="grid gap-1.5 border-t pt-2 text-[11px] text-muted-foreground sm:grid-cols-2">
                        {Object.entries(res.soil_provenance_details).map(([k, info]) => (
                          <div key={k} className="rounded-lg border bg-muted/20 px-2.5 py-1.5">
                            <span className="font-semibold text-foreground">{k}:</span> {info.user_input}
                            {!info.is_measured && info.ml_proxy_value != null && (
                              <span className="text-amber-700 dark:text-amber-300"> (ML proxy: {info.ml_proxy_value}, not lab)</span>
                            )}
                          </div>
                        ))}
                      </div>
                    )}
                    {res.rainfall_summary && (
                      <div className="grid gap-1.5 border-t pt-2 text-[11px] text-muted-foreground sm:grid-cols-3">
                        <div className="rounded-lg border bg-muted/20 px-2.5 py-1.5">
                          <span className="font-semibold text-foreground">30d Observed:</span>{" "}
                          {res.rainfall_summary.observed_30d?.value_mm ?? "N/A"} mm ({res.rainfall_summary.observed_30d?.source})
                        </div>
                        <div className="rounded-lg border bg-muted/20 px-2.5 py-1.5">
                          <span className="font-semibold text-foreground">Seasonal Normal:</span>{" "}
                          {res.rainfall_summary.historical_seasonal_normal?.value_mm ?? "N/A"} mm (
                          {res.rainfall_summary.historical_seasonal_normal?.period})
                        </div>
                        <div className="rounded-lg border bg-muted/20 px-2.5 py-1.5">
                          <span className="font-semibold text-foreground">16d Forecast:</span>{" "}
                          {res.rainfall_summary.forecast_16d?.value_mm ?? "N/A"} mm ({res.rainfall_summary.forecast_16d?.valid_period})
                        </div>
                      </div>
                    )}
                  </CardContent>
                </Card>
              )}

              <div className="flex flex-wrap items-center justify-between gap-2">
                <SpeakButton text={speech} />
                {res.recommendations?.length > 1 && (
                  <Button type="button" size="sm" variant="outline" onClick={() => setShowCompare((s) => !s)}>
                    <Columns className="h-3.5 w-3.5" />
                    {showCompare ? "Hide Comparison Table" : "Compare Top Crops"}
                  </Button>
                )}
              </div>

              {/* Side-by-Side Comparison Matrix */}
              {showCompare && res.recommendations?.length > 1 && (
                <Card>
                  <CardHeader className="pb-2">
                    <CardTitle className="text-sm">Side-by-Side Recommendation Comparison</CardTitle>
                  </CardHeader>
                  <CardContent className="overflow-x-auto p-3 pt-0">
                    <table className="w-full text-xs">
                      <thead>
                        <tr className="border-b text-left text-muted-foreground">
                          <th className="py-2 pr-3">Crop</th>
                          <th className="py-2 px-2">ML Prob</th>
                          <th className="py-2 px-2">Agronomic Score</th>
                          <th className="py-2 px-2">Local DES</th>
                          <th className="py-2 px-2">Water</th>
                          <th className="py-2 pl-2">Confidence</th>
                        </tr>
                      </thead>
                      <tbody>
                        {res.recommendations.map((r) => (
                          <tr key={r.crop} className="border-b last:border-0">
                            <td className="py-2 pr-3 font-semibold">{cap(r.crop_label)}</td>
                            <td className="py-2 px-2 tabular-nums">{(r.model_probability * 100).toFixed(1)}%</td>
                            <td className="py-2 px-2 tabular-nums">{r.agronomic_suitability ?? "-"}%</td>
                            <td className="py-2 px-2">{r.local_cultivation_evidence?.recorded ? "Recorded" : "Unverified"}</td>
                            <td className="py-2 px-2">{r.water_requirement || "-"}</td>
                            <td className="py-2 pl-2">
                              <Badge tone={CONF_TONE[r.confidence_level] || "gray"}>{r.confidence_level}</Badge>
                            </td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </CardContent>
                </Card>
              )}

              {/* Individual Crop Recommendation Cards */}
              {res.recommendations.map((r, i) => (
                <Card
                  key={r.crop}
                  className={i === 0 ? "border-primary/40 bg-gradient-to-br from-emerald-500/10 via-card to-card" : ""}
                >
                  <CardContent className="space-y-3 p-5">
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <div>
                        <h3 className="text-lg font-bold text-foreground">
                          {i + 1}. {cap(r.crop_label)}
                        </h3>
                        <p className="text-[11px] text-muted-foreground">{r.data_source}</p>
                      </div>
                      <div className="flex flex-wrap items-center gap-1.5">
                        {i === 0 && <Badge tone="green">{t("crop.best")}</Badge>}
                        <Badge tone={CONF_TONE[r.confidence_level] || "gray"}>Confidence: {r.confidence_level}</Badge>
                      </div>
                    </div>

                    {/* Strictly Separate ML Probability vs Agronomic Suitability */}
                    <Bar label={`${t("crop.prob")} (Calibrated ML Model)`} value={r.model_probability} />
                    {r.agronomic_suitability !== null && r.agronomic_suitability !== undefined && (
                      <Bar
                        label="Agronomic Suitability (ICAR / FAO Rules)"
                        value={r.agronomic_suitability / 100}
                        text={`${r.agronomic_suitability}% (${r.agronomic_status || "checked"})`}
                        tone="navy"
                      />
                    )}

                    {/* Compatibility Pills */}
                    {r.compatibility && (
                      <div className="flex flex-wrap gap-1.5 pt-1 text-[11px]">
                        {r.compatibility.soil != null && (
                          <Badge tone={r.compatibility.soil >= 70 ? "green" : "amber"}>Soil: {r.compatibility.soil}%</Badge>
                        )}
                        {r.compatibility.climate != null && (
                          <Badge tone={r.compatibility.climate >= 70 ? "green" : "amber"}>Climate: {r.compatibility.climate}%</Badge>
                        )}
                        {r.compatibility.season != null && (
                          <Badge tone={r.compatibility.season >= 70 ? "green" : "amber"}>Season: {r.compatibility.season}%</Badge>
                        )}
                        {r.compatibility.water != null && (
                          <Badge tone={r.compatibility.water >= 70 ? "green" : "amber"}>Water Fit: {r.compatibility.water}%</Badge>
                        )}
                        <Badge tone="blue">Water Need: {r.water_requirement || "-"}</Badge>
                        {r.duration_days && (
                          <Badge tone="gray">
                            Duration: {r.duration_days[0]}–{r.duration_days[1]}d
                          </Badge>
                        )}
                      </div>
                    )}

                    {r.rotation && <List items={[t("rot." + r.rotation)]} tone={r.rotation === "repeat" ? "warn" : "ok"} />}
                    {r.local_cultivation_evidence?.note && (
                      <List
                        items={[r.local_cultivation_evidence.note]}
                        tone={r.local_cultivation_evidence.recorded ? "ok" : "warn"}
                      />
                    )}

                    {r.hard_failures?.length > 0 && (
                      <div className="rounded-lg border border-red-500/30 bg-red-500/10 p-2.5 text-xs text-red-700 dark:text-red-300">
                        <strong className="flex items-center gap-1">
                          <AlertTriangle className="h-3.5 w-3.5" /> Agronomic Constraint Failures:
                        </strong>
                        {r.hard_failures.map((hf, idx) => (
                          <div key={idx}>• {hf}</div>
                        ))}
                      </div>
                    )}

                    <div>
                      <h4 className="text-xs font-semibold uppercase tracking-wide text-muted-foreground">{t("crop.why")}</h4>
                      <List items={r.reasons} tone="ok" />
                    </div>

                    {r.warnings?.length > 0 && (
                      <div>
                        <h4 className="text-xs font-semibold uppercase tracking-wide text-muted-foreground">{t("crop.check")}</h4>
                        <List items={r.warnings} tone="warn" />
                      </div>
                    )}

                    {r.factor_contributions?.length > 0 && (
                      <Collapsible title={`Agronomic Score Breakdown (${r.agronomic_suitability ?? "-"}% · ${r.sowing_window_status || "Sowing"})`}>
                        <div className="space-y-1.5 text-xs">
                          {r.factor_contributions.map((fc) => (
                            <div key={fc.factor} className="flex flex-wrap items-center justify-between gap-2 rounded border px-2 py-1">
                              <span>
                                <b>{fc.label}</b> ({fc.weight_pct}%): <span className="text-muted-foreground">{fc.detail}</span>
                              </span>
                              <span className="tabular-nums font-semibold">
                                {fc.raw_score != null ? `${fc.raw_score}% (${fc.weighted_points} pts)` : "Missing"}
                              </span>
                            </div>
                          ))}
                        </div>
                      </Collapsible>
                    )}
                  </CardContent>
                </Card>
              ))}

              {/* Separate Perennial Orchard Pathway */}
              {res.perennial_orchard_recommendations?.length > 0 && (
                <Card>
                  <CardHeader className="pb-2">
                    <CardTitle className="text-sm">Perennial Orchard & Plantation Crops (Separate Pathway)</CardTitle>
                    <CardDescription className="text-xs">
                      Long-term multi-year orchards evaluated on establishment suitability, drainage, and perennial water commitment — never ranked as single-season annual crops.
                    </CardDescription>
                  </CardHeader>
                  <CardContent className="space-y-3">
                    {res.perennial_orchard_recommendations.map((po) => (
                      <div key={po.crop} className="rounded-xl border bg-background p-3.5 text-xs space-y-2">
                        <div className="flex flex-wrap items-center justify-between gap-2">
                          <span className="font-semibold text-sm text-foreground">{cap(po.crop_label)}</span>
                          <div className="flex flex-wrap gap-1.5">
                            <Badge tone="blue">{po.agronomic_suitability ?? "-"}% Establishment Fit</Badge>
                            <Badge tone={CONF_TONE[po.confidence_level] || "gray"}>Confidence: {po.confidence_level}</Badge>
                          </div>
                        </div>
                        {po.orchard_assessment && (
                          <div className="space-y-1 text-muted-foreground">
                            <div>
                              <b>Bearing / Lifespan:</b>{" "}
                              {po.orchard_assessment.years_to_bearing ? `${po.orchard_assessment.years_to_bearing[0]}–${po.orchard_assessment.years_to_bearing[1]} yrs to bearing` : "-"}{" "}
                              · Lifespan ~{po.orchard_assessment.orchard_lifespan_years || "-"} yrs
                            </div>
                            <div><b>Soil & Drainage:</b> {po.orchard_assessment.soil_depth_and_drainage}</div>
                            <div><b>Irrigation Commitment:</b> {po.orchard_assessment.irrigation_commitment}</div>
                            {po.orchard_assessment.management_note && (
                              <div><b>Management:</b> {po.orchard_assessment.management_note}</div>
                            )}
                          </div>
                        )}
                      </div>
                    ))}
                  </CardContent>
                </Card>
              )}

              {/* Major Indian Regional Crops Outside the 22-Crop ML Set */}
              {res.regional_icardes_crops?.length > 0 && (
                <Card>
                  <CardHeader className="pb-2">
                    <CardTitle className="text-sm">Other Major Regional Crops (ICAR/SAU + DES History)</CardTitle>
                    <CardDescription className="text-xs">
                      Evaluated across major Indian staples & pulses (e.g. Wheat, Jowar, Soyabean, Groundnut, Mustard) outside the 22-label benchmark set.
                    </CardDescription>
                  </CardHeader>
                  <CardContent className="grid gap-3 sm:grid-cols-2">
                    {res.regional_icardes_crops.map((rc) => (
                      <div key={rc.crop} className="rounded-xl border bg-background p-3 text-xs space-y-1.5">
                        <div className="flex items-center justify-between gap-2">
                          <span className="font-semibold text-foreground">{rc.crop_label}</span>
                          <Badge tone="blue">{rc.agronomic_suitability}% Agro Match</Badge>
                        </div>
                        <div className="text-muted-foreground">{rc.local_cultivation_evidence?.note}</div>
                        <div className="text-[11px] text-muted-foreground">Water: {rc.water_requirement} · Ref: {rc.data_source}</div>
                      </div>
                    ))}
                  </CardContent>
                </Card>
              )}

              {/* Honest Model Evaluation Benchmarks */}
              <Card>
                <CardHeader>
                  <CardTitle className="text-base">{t("crop.perf")} ({res.model_name || "ML Engine"})</CardTitle>
                  <CardDescription className="text-xs">
                    {res.model_metrics?.note || "Synthetic benchmark CV vs real-world regime & DES district validation shown separately."}
                  </CardDescription>
                </CardHeader>
                <CardContent className="space-y-4">
                  <Bar label="5-Fold Stratified Holdout Accuracy (Synthetic Benchmark)" value={res.model_metrics?.test_accuracy || 0} />
                  <Bar label="5-Fold Stratified Macro F1" value={res.model_metrics?.test_macro_f1 || 0} tone="navy" />
                  {res.model_metrics?.regime_group_cv_macro_f1 !== undefined && (
                    <Bar
                      label="Cross-Regime Group Holdout Macro F1 (Generalization Stress Test)"
                      value={res.model_metrics.regime_group_cv_macro_f1}
                      tone="amber"
                    />
                  )}
                  {res.model_metrics?.real_world_des_validation?.geographic_holdout_unseen_districts && (
                    <div className="rounded-lg border bg-muted/25 p-2.5 text-xs text-muted-foreground">
                      <strong>Real Pan-India DES Geographic Holdout (Unseen Districts):</strong> Macro F1 ={" "}
                      {(res.model_metrics.real_world_des_validation.geographic_holdout_unseen_districts.macro_f1 * 100).toFixed(1)}% ·
                      Temporal Holdout Macro F1 ={" "}
                      {res.model_metrics.real_world_des_validation.temporal_holdout_unseen_years
                        ? (res.model_metrics.real_world_des_validation.temporal_holdout_unseen_years.macro_f1 * 100).toFixed(1) + "%"
                        : "-"}
                    </div>
                  )}

                  {importanceData.length > 0 && (
                    <div className="space-y-2 border-t pt-4">
                      <h4 className="text-sm font-semibold text-foreground">{t("crop.importance")}</h4>
                      <div className="h-[210px] w-full">
                        <ResponsiveContainer width="100%" height="100%">
                          <BarChart data={importanceData} layout="vertical" margin={{ top: 4, right: 20, left: 10, bottom: 0 }}>
                            <CartesianGrid strokeDasharray="3 3" horizontal={false} stroke="hsl(var(--border))" />
                            <XAxis type="number" unit="%" tick={{ fontSize: 11, fill: "hsl(var(--muted-foreground))" }} />
                            <YAxis
                              type="category"
                              dataKey="feature"
                              width={115}
                              tick={{ fontSize: 11, fill: "hsl(var(--foreground))" }}
                              axisLine={false}
                              tickLine={false}
                            />
                            <Tooltip
                              formatter={(val) => [`${val}%`, "Importance"]}
                              contentStyle={{
                                borderRadius: "10px",
                                fontSize: "12px",
                                backgroundColor: "hsl(var(--card))",
                                borderColor: "hsl(var(--border))",
                              }}
                            />
                            <ReBar dataKey="weight" fill="#16a34a" radius={[0, 6, 6, 0]} barSize={16} />
                          </BarChart>
                        </ResponsiveContainer>
                      </div>
                    </div>
                  )}

                  <Collapsible title="Algorithm Selection Leaderboard & Audit">
                    <div className="space-y-2 text-xs">
                      {res.model_metrics?.model_comparison?.map((m) => (
                        <div key={m.model} className="flex flex-wrap items-center justify-between gap-2 rounded-lg border px-2.5 py-1.5">
                          <span className="font-semibold">{m.model}</span>
                          <span className="tabular-nums text-muted-foreground">
                            CV5 F1: {m.cv5_macro_f1} · Regime F1: {m.regime_group_cv_macro_f1} · LogLoss: {m.test_log_loss}
                          </span>
                        </div>
                      ))}
                      {res.model_metrics?.dataset_audit?.warning && (
                        <p className="text-amber-700 dark:text-amber-300">{res.model_metrics.dataset_audit.warning}</p>
                      )}
                    </div>
                  </Collapsible>

                  <div className="border-t pt-3">
                    <h4 className="text-xs font-semibold uppercase tracking-wide text-muted-foreground">{t("crop.notes")}</h4>
                    <List items={res.notes} />
                  </div>
                </CardContent>
              </Card>

              {hid.current && <FeedbackBox key={hid.current} module="crop_recommendation" historyId={hid.current} kind="crop" />}
            </div>
          )}
        </div>
      </div>
    </PageTransition>
  );
}
