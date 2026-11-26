import { useCallback, useEffect, useRef, useState } from "react";
import {
  BookOpen,
  CheckCircle2,
  ChevronDown,
  ChevronUp,
  CloudRain,
  FileUp,
  FlaskConical,
  IndianRupee,
  Leaf,
  RotateCcw,
  ShieldAlert,
  Sparkles,
} from "lucide-react";
import { api, cleanPayload } from "../services/api.js";
import { PageHeader, Field, NumberInput, Alert, Spinner, List, Badge, SpeakButton, EmptyState, cap } from "../components/ui.jsx";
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
import { useToast } from "../components/ToastProvider.jsx";

const NUM = ["ph", "ec", "organic_carbon", "N", "P", "K", "area"];
const INIT = {
  crop: "",
  variety: "",
  season: "",
  cultivation_method: "",
  sowing_date: "",
  growth_stage: "",
  irrigation: "irrigated",
  area: "1",
  area_unit: "acre",
  soil_type: "",
  ph: "",
  ec: "",
  organic_carbon: "",
  N: "",
  P: "",
  K: "",
  p_unit: "elemental_p_kg_ha",
  k_unit: "elemental_k_kg_ha",
  state: "",
  district: "",
  subdistrict: "",
  village: "",
  fertilizer: "",
  n_level: "",
  p_level: "",
  k_level: "",
  problem: "",
};
const INIT_MICRO = { S: "", Zn: "", B: "", Fe: "", Mn: "", Cu: "" };
const INIT_INM = { fym: "", vermicompost: "", compost: "", green_manure: "", biofertilizers: [] };
const INIT_PRICES = { urea: "", dap: "", mop: "", ssp: "", npk_20_20_0_13: "" };

const OTHER = "__other__";
const VERDICT = {
  suitable: ["green", "fert.suitable"],
  potentially_suitable: ["amber", "fert.potential"],
  unsuitable: ["red", "fert.unsuitable"],
  cannot_evaluate: ["gray", "fert.cannot"],
};
const EVIDENCE_TONE = {
  "Fully verified": "green",
  "Source-linked": "green",
  "Partially verified": "amber",
  Provisional: "amber",
  "Insufficient evidence": "red",
};
const NUT_KEY = { N: "fert.nitrogen", P: "fert.phosphorus", K: "fert.potassium" };
const STATUS_COLOR = {
  low: "text-amber-600 dark:text-amber-400",
  high: "text-red-600 dark:text-red-400",
  adequate: "text-emerald-600 dark:text-emerald-400",
};

export default function FertilizerEvaluation() {
  const { t, lang } = useLang();
  const { toast } = useToast();
  const [tab, setTab] = useState("recommend"); // "recommend" | "evaluate"
  const [v, setV] = useState(INIT);
  const [micro, setMicro] = useState(INIT_MICRO);
  const [inm, setInm] = useState(INIT_INM);
  const [prices, setPrices] = useState(INIT_PRICES);
  const [completedStages, setCompletedStages] = useState([]);
  const [showAdvanced, setShowAdvanced] = useState(false);
  const [showSourceMeta, setShowSourceMeta] = useState(false);

  const [reportDraft, setReportDraft] = useState(null);
  const [uploadingReport, setUploadingReport] = useState(false);

  const [custom, setCustom] = useState(["", "", ""]);
  const [lists, setLists] = useState({ fertilizers: [], crops: [], icar_pop_crops: [] });
  const [problems, setProblems] = useState([]);
  const [evalRes, setEvalRes] = useState(null);
  const [schedRes, setSchedRes] = useState(null);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const lastRun = useRef(null);

  const set = (k) => (val) => setV((p) => ({ ...p, [k]: val }));
  const sel = (k) => ({ value: v[k], onChange: (e) => set(k)(e.target.value) });

  useEffect(() => {
    api.fertilizers().then(setLists).catch((e) => setError(e.message));
  }, [lang]);

  useEffect(() => {
    api.problems().then((r) => setProblems(r.problems)).catch(() => {});
  }, [lang]);

  const reset = useCallback(() => {
    setV(INIT);
    setMicro(INIT_MICRO);
    setInm(INIT_INM);
    setPrices(INIT_PRICES);
    setCompletedStages([]);
    setReportDraft(null);
    setCustom(["", "", ""]);
    setEvalRes(null);
    setSchedRes(null);
    setError("");
    lastRun.current = null;
  }, []);

  useRelang(lastRun, tab === "evaluate" ? setEvalRes : setSchedRes);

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
    if (f?.fertilizer) setTab("evaluate");
    return applied;
  }, []);
  const onApplyResult = useCallback((mod, data) => {
    if (mod !== "fertilizer" || !data) return false;
    setTab("recommend");
    setSchedRes(data);
    setError("");
    return true;
  }, []);
  useVoiceEvents({
    path: "/fertilizer",
    formState: v,
    results: { fertilizer: schedRes || evalRes },
    onFill,
    onReset: reset,
    onApplyResult,
    onSubmit: () => document.querySelector('form button[type="submit"]')?.click(),
  });

  function example() {
    setV((p) => ({
      ...p,
      crop: "rice",
      state: "Telangana",
      district: "Karimnagar",
      season: "Kharif",
      cultivation_method: "transplanted",
      irrigation: "irrigated",
      area: "2",
      area_unit: "acre",
      soil_type: "Black soil",
      ph: "7.2",
      ec: "0.45",
      organic_carbon: "0.60",
      N: "180",
      P: "16",
      K: "100",
      fertilizer: "MOP (Muriate of Potash)",
    }));
    setPrices({ urea: "266.5", dap: "1350", mop: "1700", ssp: "450", npk_20_20_0_13: "1400" });
    setCompletedStages([]);
  }

  async function handleReportUpload(e) {
    const file = e.target.files?.[0];
    if (!file) return;
    setUploadingReport(true);
    setReportDraft(null);
    try {
      const res = await api.parseFertilizerReport(file);
      setReportDraft(res);
    } catch (err) {
      setReportDraft({ status: "error", message: err.message, extracted: {} });
    } finally {
      setUploadingReport(false);
      e.target.value = "";
    }
  }

  function confirmReportValues() {
    if (!reportDraft?.extracted) return;
    const ex = reportDraft.extracted;
    setV((p) => ({
      ...p,
      ...(ex.N !== undefined ? { N: String(ex.N) } : {}),
      ...(ex.P !== undefined ? { P: String(ex.P) } : {}),
      ...(ex.K !== undefined ? { K: String(ex.K) } : {}),
      ...(ex.ph !== undefined ? { ph: String(ex.ph) } : {}),
      ...(ex.ec !== undefined ? { ec: String(ex.ec) } : {}),
      ...(ex.organic_carbon !== undefined ? { organic_carbon: String(ex.organic_carbon) } : {}),
    }));
    setMicro((m) => ({
      ...m,
      ...(ex.S !== undefined ? { S: String(ex.S) } : {}),
      ...(ex.Zn !== undefined ? { Zn: String(ex.Zn) } : {}),
      ...(ex.B !== undefined ? { B: String(ex.B) } : {}),
    }));
    if (ex.S !== undefined || ex.Zn !== undefined || ex.B !== undefined) {
      setShowAdvanced(true);
    }
    toast({ kind: "success", title: "Soil report values applied to form for calculation" });
    setReportDraft(null);
  }

  function buildRecommendPayload(overrideCompletedStages) {
    const stagesToSend = overrideCompletedStages !== undefined ? overrideCompletedStages : completedStages;
    const secNut = {};
    const micNut = {};
    if (micro.S !== "") secNut.S = Number(micro.S);
    for (const k of ["Zn", "B", "Fe", "Mn", "Cu"]) {
      if (micro[k] !== "") micNut[k] = Number(micro[k]);
    }
    const inmPayload = {};
    for (const k of ["fym", "vermicompost", "compost", "green_manure"]) {
      if (inm[k] !== "") inmPayload[k] = Number(inm[k]);
    }
    if (inm.biofertilizers.length > 0) inmPayload.biofertilizers = inm.biofertilizers;

    const pricePayload = {};
    for (const [k, val] of Object.entries(prices)) {
      if (val !== "") pricePayload[k] = Number(val);
    }

    return cleanPayload(
      {
        ...v,
        has_soil_health_card: Boolean(v.N || v.P || v.K),
        completed_stages: stagesToSend,
        secondary_nutrients: Object.keys(secNut).length ? secNut : undefined,
        micronutrients: Object.keys(micNut).length ? micNut : undefined,
        inm_inputs: Object.keys(inmPayload).length ? { ...inmPayload, unit_scope: "per_ha" } : undefined,
        fertilizer_prices: Object.keys(pricePayload).length ? pricePayload : undefined,
      },
      NUM
    );
  }

  async function runRecommend(overrideCompletedStages) {
    setBusy(true);
    setError("");
    const payload = buildRecommendPayload(overrideCompletedStages);
    lastRun.current = (re) => api.recommendFertilizer({ ...payload, relocalize: !!re });
    try {
      const result = await lastRun.current(false);
      setSchedRes(result);
      toast({ kind: "success", title: t("toast.predSuccess") });
    } catch (err) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  }

  async function submit(e) {
    e.preventDefault();
    setEvalRes(null);
    if (tab === "recommend") {
      setSchedRes(null);
      await runRecommend();
      return;
    }

    setBusy(true);
    setError("");
    setSchedRes(null);
    const payload = cleanPayload(
      { ...v, fertilizer: v.fertilizer === OTHER ? "Custom fertilizer" : v.fertilizer },
      NUM
    );
    if (v.fertilizer === OTHER) {
      if (custom.some((c) => c === "")) {
        setError(t("fert.errCustom"));
        setBusy(false);
        return;
      }
      payload.custom_npk = custom.map(Number);
    }
    lastRun.current = (re) => api.evaluateFertilizer({ ...payload, relocalize: !!re });
    try {
      const result = await lastRun.current(false);
      setEvalRes(result);
      toast({ kind: "success", title: t("toast.predSuccess") });
    } catch (err) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  }

  async function toggleCompletedStage(stageName) {
    const next = completedStages.includes(stageName)
      ? completedStages.filter((s) => s !== stageName)
      : [...completedStages, stageName];
    setCompletedStages(next);
    if (schedRes) {
      await runRecommend(next);
    }
  }

  const [tone, labelKey] = evalRes ? VERDICT[evalRes.verdict] || ["gray", "fert.cannot"] : [];
  const speech =
    evalRes && evalRes.verdict !== "cannot_evaluate"
      ? t("fert.speak", {
          f: evalRes.fertilizer,
          c: evalRes.crop_label,
          v: t(labelKey),
          r: evalRes.reasons.slice(-1)[0] || "",
          alt: evalRes.alternative ? t("fert.speakAlt", { a: evalRes.alternative.fertilizer }) : "",
        })
      : schedRes
      ? `Recommended Urea ${schedRes.carriers_per_acre_kg?.urea_46_0_0} kg per acre, DAP ${schedRes.carriers_per_acre_kg?.dap_18_46_0} kg per acre, MOP ${schedRes.carriers_per_acre_kg?.mop_0_0_60} kg per acre.`
      : "";
  useSpeechText(speech);

  const primaryPlan = schedRes?.product_matching?.primary_plan;

  return (
    <PageTransition>
      <PageHeader
        icon={<FlaskConical className="h-5 w-5" />}
        title="Fertilizer Advisory & Soil Nutrient Intelligence"
        subtitle="ICAR/SAU Package-of-Practices dosage, commercial carrier matching, INM credits, stage tracking & weather-aware timing."
        badge="ICAR/PJTSAU + FCO"
      />

      <div className="mx-auto grid max-w-[1360px] gap-6 px-4 py-6 sm:px-6 sm:py-8 lg:grid-cols-[1.05fr_1.1fr] lg:items-start">
        <Card>
          <CardHeader>
            <div className="inline-flex flex-wrap gap-2 rounded-xl border bg-secondary/45 p-1 mb-2">
              <button
                type="button"
                onClick={() => {
                  setTab("recommend");
                  setError("");
                }}
                className={`rounded-lg px-3 py-1.5 text-xs font-semibold transition ${
                  tab === "recommend" ? "bg-primary text-primary-foreground shadow-sm" : "text-muted-foreground hover:text-foreground"
                }`}
              >
                ICAR / SAU Dosage & Split Schedule
              </button>
              <button
                type="button"
                onClick={() => {
                  setTab("evaluate");
                  setError("");
                }}
                className={`rounded-lg px-3 py-1.5 text-xs font-semibold transition ${
                  tab === "evaluate" ? "bg-primary text-primary-foreground shadow-sm" : "text-muted-foreground hover:text-foreground"
                }`}
              >
                Check Commercial Fertilizer Match
              </button>
            </div>
            <CardTitle>{tab === "recommend" ? "ICAR Package-of-Practices Nutrient Planner" : t("fert.cropSoil")}</CardTitle>
            <CardDescription>{t("soil.tip")}</CardDescription>
          </CardHeader>
          <CardContent>
            <form className="space-y-5" onSubmit={submit}>
              {tab === "recommend" && (
                <div className="rounded-xl border border-dashed border-primary/40 bg-primary/5 p-3.5 space-y-2">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <div className="flex items-center gap-2 text-xs font-semibold text-foreground">
                      <FileUp className="h-4 w-4 text-primary" />
                      Upload Soil Health Card / Lab Export (TXT, CSV, JSON, PDF)
                    </div>
                    <label className="cursor-pointer rounded-lg bg-primary px-3 py-1.5 text-xs font-semibold text-primary-foreground hover:opacity-90">
                      {uploadingReport ? "Parsing..." : "Choose File"}
                      <input
                        type="file"
                        accept=".txt,.csv,.json,.pdf,.png,.jpg,.jpeg"
                        className="hidden"
                        onChange={handleReportUpload}
                        disabled={uploadingReport}
                      />
                    </label>
                  </div>
                  {reportDraft && (
                    <div className="rounded-lg border bg-background p-3 text-xs space-y-2">
                      <p className="font-medium text-foreground">{reportDraft.message}</p>
                      {reportDraft.extracted && Object.keys(reportDraft.extracted).length > 0 && (
                        <>
                          <div className="flex flex-wrap gap-2">
                            {Object.entries(reportDraft.extracted).map(([k, val]) => (
                              <span key={k} className="rounded-md bg-secondary px-2 py-0.5 font-mono text-[11px]">
                                {k}: {String(val)}
                              </span>
                            ))}
                          </div>
                          {reportDraft.unit_assumption && <p className="text-[11px] text-muted-foreground">{reportDraft.unit_assumption}</p>}
                          <div className="flex gap-2">
                            <Button type="button" size="sm" onClick={confirmReportValues}>
                              Confirm & Apply Values
                            </Button>
                            <Button type="button" size="sm" variant="ghost" onClick={() => setReportDraft(null)}>
                              Dismiss
                            </Button>
                          </div>
                        </>
                      )}
                    </div>
                  )}
                </div>
              )}

              <div className="grid gap-4 sm:grid-cols-2">
                <Field label={t("common.crop")} required>
                  <Select required {...sel("crop")}>
                    <option value="">{t("fert.selectCrop")}</option>
                    {lists.crops.map((c) => (
                      <option key={c.code} value={c.code}>
                        {c.label}
                      </option>
                    ))}
                  </Select>
                </Field>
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

                <LocationFields value={v} onChange={(loc) => setV((p) => ({ ...p, ...loc }))} />

                {tab === "recommend" && (
                  <>
                    <Field label="Crop Area" required>
                      <div className="flex gap-2">
                        <NumberInput required min={0.01} value={v.area} onChange={set("area")} />
                        <Select value={v.area_unit} onChange={(e) => set("area_unit")(e.target.value)} className="w-28 shrink-0">
                          <option value="acre">Acres</option>
                          <option value="hectare">Hectares</option>
                        </Select>
                      </div>
                    </Field>
                    <Field label="Irrigation Regime">
                      <Select {...sel("irrigation")}>
                        <option value="irrigated">Irrigated (Standard RDF)</option>
                        <option value="rainfed">Rainfed (Reduced Safe Dose)</option>
                      </Select>
                    </Field>
                    <Field label="Season (Optional)">
                      <Select {...sel("season")}>
                        <option value="">{t("common.select")}</option>
                        {SEASONS.map(([val, k]) => (
                          <option key={val} value={val}>
                            {t(k)}
                          </option>
                        ))}
                      </Select>
                    </Field>
                    <Field label="Cultivation Method">
                      <Select {...sel("cultivation_method")}>
                        <option value="">Standard / Auto</option>
                        <option value="transplanted">Transplanted</option>
                        <option value="direct_seeded">Direct Seeded (DSR)</option>
                      </Select>
                    </Field>
                    <Field label="Sowing / Transplanting Date">
                      <Input type="date" value={v.sowing_date} onChange={(e) => set("sowing_date")(e.target.value)} />
                    </Field>
                    <Field label="Current Crop Growth Stage">
                      <Input value={v.growth_stage} onChange={(e) => set("growth_stage")(e.target.value)} placeholder="e.g. Basal, Active Tillering" />
                    </Field>
                  </>
                )}

                <Field label={t("fert.ph")} tooltip="Optimal pH for most crops is 6.0 to 7.5">
                  <NumberInput min={3} max={10.5} step="0.1" value={v.ph} onChange={set("ph")} />
                </Field>
                {tab === "recommend" && (
                  <>
                    <Field label="EC (dS/m) Optional">
                      <NumberInput min={0} max={20} step="0.01" value={v.ec} onChange={set("ec")} placeholder="e.g. 0.45" />
                    </Field>
                    <Field label="Organic Carbon (%) Optional">
                      <NumberInput min={0} max={5} step="0.01" value={v.organic_carbon} onChange={set("organic_carbon")} placeholder="e.g. 0.60" />
                    </Field>
                  </>
                )}
                <Field label={t("fert.N")} hint={t("fert.fromTest")}>
                  <NumberInput min={0} max={1000} value={v.N} onChange={set("N")} />
                </Field>
                <Field label={t("fert.P")}>
                  <div className="flex gap-2">
                    <NumberInput min={0} max={500} value={v.P} onChange={set("P")} />
                    {tab === "recommend" && (
                      <Select value={v.p_unit} onChange={(e) => set("p_unit")(e.target.value)} className="w-28 shrink-0 text-xs">
                        <option value="elemental_p_kg_ha">P (kg/ha)</option>
                        <option value="p2o5_kg_ha">P₂O₅ (kg/ha)</option>
                      </Select>
                    )}
                  </div>
                </Field>
                <Field label={t("fert.K")}>
                  <div className="flex gap-2">
                    <NumberInput min={0} max={1200} value={v.K} onChange={set("K")} />
                    {tab === "recommend" && (
                      <Select value={v.k_unit} onChange={(e) => set("k_unit")(e.target.value)} className="w-28 shrink-0 text-xs">
                        <option value="elemental_k_kg_ha">K (kg/ha)</option>
                        <option value="k2o_kg_ha">K₂O (kg/ha)</option>
                      </Select>
                    )}
                  </div>
                </Field>
              </div>

              <div className="space-y-3 rounded-xl border bg-secondary/25 p-4">
                <p className="text-xs text-muted-foreground">{t("crop.dontHelp")}</p>
                <div className="grid gap-3 sm:grid-cols-3">
                  {[
                    ["n_level", "fert.N"],
                    ["p_level", "fert.P"],
                    ["k_level", "fert.K"],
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

              {tab === "recommend" && (
                <div className="rounded-xl border bg-card">
                  <button
                    type="button"
                    onClick={() => setShowAdvanced((s) => !s)}
                    className="flex w-full items-center justify-between px-4 py-3 text-xs font-semibold text-foreground"
                  >
                    <span>Advanced: Secondary/Micronutrients, Organic Manures (INM) & Bag Prices</span>
                    {showAdvanced ? <ChevronUp className="h-4 w-4" /> : <ChevronDown className="h-4 w-4" />}
                  </button>
                  {showAdvanced && (
                    <div className="space-y-4 border-t p-4">
                      <div>
                        <p className="mb-2 text-xs font-semibold text-muted-foreground">Secondary & Micronutrients (ppm / mg/kg)</p>
                        <div className="grid grid-cols-3 gap-2.5 sm:grid-cols-6">
                          {Object.keys(INIT_MICRO).map((mk) => (
                            <Field key={mk} label={mk}>
                              <NumberInput
                                min={0}
                                step="0.01"
                                value={micro[mk]}
                                onChange={(val) => setMicro((p) => ({ ...p, [mk]: val }))}
                                placeholder="ppm"
                              />
                            </Field>
                          ))}
                        </div>
                      </div>

                      <div className="border-t pt-3">
                        <p className="mb-2 text-xs font-semibold text-muted-foreground">Organic Manures & INM (tonnes/hectare)</p>
                        <div className="grid gap-2.5 sm:grid-cols-4">
                          <Field label="FYM (t/ha)">
                            <NumberInput min={0} step="0.5" value={inm.fym} onChange={(val) => setInm((p) => ({ ...p, fym: val }))} />
                          </Field>
                          <Field label="Vermicompost">
                            <NumberInput min={0} step="0.5" value={inm.vermicompost} onChange={(val) => setInm((p) => ({ ...p, vermicompost: val }))} />
                          </Field>
                          <Field label="Compost">
                            <NumberInput min={0} step="0.5" value={inm.compost} onChange={(val) => setInm((p) => ({ ...p, compost: val }))} />
                          </Field>
                          <Field label="Green Manure">
                            <NumberInput min={0} step="0.5" value={inm.green_manure} onChange={(val) => setInm((p) => ({ ...p, green_manure: val }))} />
                          </Field>
                        </div>
                        <div className="mt-2.5 flex flex-wrap gap-3 text-xs">
                          {[
                            ["rhizobium", "Rhizobium (Pulses/Groundnut)"],
                            ["azospirillum", "Azospirillum / Azotobacter"],
                            ["psb", "PSB (Phosphate Solubilizer)"],
                          ].map(([bk, blab]) => (
                            <label key={bk} className="inline-flex items-center gap-1.5 cursor-pointer">
                              <input
                                type="checkbox"
                                checked={inm.biofertilizers.includes(bk)}
                                onChange={(e) =>
                                  setInm((p) => ({
                                    ...p,
                                    biofertilizers: e.target.checked
                                      ? [...p.biofertilizers, bk]
                                      : p.biofertilizers.filter((x) => x !== bk),
                                  }))
                                }
                              />
                              <span>{blab}</span>
                            </label>
                          ))}
                        </div>
                      </div>

                      <div className="border-t pt-3">
                        <p className="mb-2 text-xs font-semibold text-muted-foreground">Local Dealer Bag Prices (₹ / bag, optional)</p>
                        <div className="grid gap-2.5 sm:grid-cols-5">
                          {[
                            ["urea", "Urea (45kg)"],
                            ["dap", "DAP (50kg)"],
                            ["mop", "MOP (50kg)"],
                            ["ssp", "SSP (50kg)"],
                            ["npk_20_20_0_13", "20-20-0-13"],
                          ].map(([pk, plab]) => (
                            <Field key={pk} label={plab}>
                              <NumberInput
                                min={0}
                                step="1"
                                value={prices[pk]}
                                onChange={(val) => setPrices((p) => ({ ...p, [pk]: val }))}
                                placeholder="₹"
                              />
                            </Field>
                          ))}
                        </div>
                      </div>
                    </div>
                  )}
                </div>
              )}

              {tab === "evaluate" && (
                <>
                  <Field label={t("fert.problem")}>
                    <Select {...sel("problem")}>
                      <option value="">{t("fert.problemNone")}</option>
                      {problems.map((p) => (
                        <option key={p.id} value={p.id}>
                          {p.name}
                        </option>
                      ))}
                    </Select>
                  </Field>

                  <div className="space-y-4 border-t pt-5">
                    <h4 className="text-sm font-semibold text-foreground">{t("fert.yours")}</h4>
                    <Field label={t("fert.selected")} required>
                      <Select required {...sel("fertilizer")}>
                        <option value="">{t("fert.selectFert")}</option>
                        {lists.fertilizers.map((f) => (
                          <option key={f.name} value={f.name}>
                            {f.name} ({f.npk.join("-")})
                          </option>
                        ))}
                        <option value={OTHER}>{t("fert.other")}</option>
                      </Select>
                    </Field>

                    {v.fertilizer === OTHER && (
                      <div className="grid gap-3 sm:grid-cols-3">
                        {["N %", "P₂O₅ %", "K₂O %"].map((l, i) => (
                          <Field key={l} label={l} required>
                            <NumberInput
                              required
                              min={0}
                              max={100}
                              value={custom[i]}
                              onChange={(x) => setCustom((c) => c.map((y, j) => (j === i ? x : y)))}
                            />
                          </Field>
                        ))}
                      </div>
                    )}
                  </div>
                </>
              )}

              <div className="flex flex-wrap items-center gap-2.5 pt-2">
                <Button type="submit" size="lg" disabled={busy}>
                  <Sparkles className="h-4 w-4" />
                  {busy ? t("fert.evaluating") : tab === "recommend" ? "Calculate ICAR Schedule" : t("fert.btn")}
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
          </CardContent>
        </Card>

        {/* Results Column */}
        <div className="space-y-4">
          {busy && (
            <div className="space-y-3">
              <Spinner text={t("fert.evaluating")} />
              <CardSkeleton lines={4} />
            </div>
          )}
          <Alert title={t("common.problem")}>{error}</Alert>
          {!evalRes && !schedRes && !busy && !error && (
            <EmptyState icon={<FlaskConical className="h-6 w-6" />} title={t("fert.title")} description={t("common.resultsHere")} />
          )}

          {/* ICAR Schedule Results */}
          {schedRes && (
            <div className="space-y-4">
              <Card className="border-primary/35 bg-gradient-to-br from-emerald-500/10 via-card to-card">
                <CardHeader>
                  <div className="flex flex-wrap items-start justify-between gap-2">
                    <div>
                      <div className="flex flex-wrap items-center gap-2 mb-1">
                        <Badge tone={EVIDENCE_TONE[schedRes.evidence_classification] || "amber"}>
                          {schedRes.evidence_classification}
                        </Badge>
                        <span className="text-[11px] text-muted-foreground">{schedRes.geographical_specificity}</span>
                      </div>
                      <CardTitle className="text-lg">{schedRes.crop} — ICAR/SAU Fertilizer Plan</CardTitle>
                      <CardDescription>
                        {schedRes.irrigation_regime} · {schedRes.cultivation_method} · Area: {schedRes.area_acres} acres ({schedRes.area_hectares} ha)
                      </CardDescription>
                    </div>
                    <SpeakButton text={speech} />
                  </div>
                </CardHeader>
                <CardContent className="space-y-4">
                  {primaryPlan && (
                    <div className="grid gap-3 sm:grid-cols-3 text-center">
                      {primaryPlan.products.map((prod) => (
                        <div key={prod.product_id} className="rounded-xl border bg-background p-3">
                          <div className="text-xs font-medium text-muted-foreground">{prod.fertilizer}</div>
                          <div className="text-lg font-bold text-primary">{prod.kg_per_acre} kg/ac</div>
                          <div className="text-[11px] text-muted-foreground">{prod.kg_per_hectare} kg/ha</div>
                          <div className="mt-1.5 border-t pt-1.5 text-[11px]">
                            <div>
                              Apply: <b>{prod.exact_application_farm_kg} kg</b>
                            </div>
                            <div className="text-muted-foreground">
                              Buy: <b>{prod.bags_to_purchase} bag(s)</b> ({prod.bag_size_kg}kg)
                              {prod.approx_unused_kg > 0 ? ` · ${prod.approx_unused_kg}kg left` : ""}
                            </div>
                          </div>
                        </div>
                      ))}
                    </div>
                  )}

                  {schedRes.stage_tracking?.next_application && (
                    <div className="rounded-xl border border-emerald-500/30 bg-emerald-500/10 p-3 text-xs space-y-1">
                      <div className="font-semibold text-foreground flex items-center gap-1.5">
                        <CheckCircle2 className="h-4 w-4 text-emerald-600" />
                        Next Application Due: {schedRes.stage_tracking.next_application.stage} ({schedRes.stage_tracking.next_application.timing}
                        {schedRes.stage_tracking.next_application.calendar_date ? ` · ${schedRes.stage_tracking.next_application.calendar_date}` : ""})
                      </div>
                      <p className="text-muted-foreground">{schedRes.stage_tracking.next_application.method}</p>
                    </div>
                  )}

                  {schedRes.missing_information?.length > 0 && (
                    <Alert kind="warn" title="Missing Information (Using Conservative Baseline)">
                      Missing: {schedRes.missing_information.join(", ")}.
                    </Alert>
                  )}

                  {schedRes.warnings?.length > 0 && <List items={schedRes.warnings} tone="warn" />}
                </CardContent>
              </Card>

              {/* Nutrient Requirement Breakdown Table */}
              {schedRes.nutrient_breakdown?.length > 0 && (
                <Card>
                  <CardHeader className="pb-2">
                    <CardTitle className="text-base">Nutrient Requirement Breakdown (kg/ha)</CardTitle>
                  </CardHeader>
                  <CardContent className="overflow-x-auto">
                    <table className="w-full text-xs">
                      <thead>
                        <tr className="border-b text-left text-muted-foreground">
                          <th className="py-2 pr-2">Nutrient</th>
                          <th className="py-2 px-2">Baseline RDF</th>
                          <th className="py-2 px-2">Soil Status</th>
                          <th className="py-2 px-2">INM Credit</th>
                          <th className="py-2 px-2">Final Target</th>
                          <th className="py-2 pl-2">Remaining Due</th>
                        </tr>
                      </thead>
                      <tbody>
                        {schedRes.nutrient_breakdown.map((row) => (
                          <tr key={row.nutrient} className="border-b last:border-0">
                            <td className="py-2 pr-2 font-medium">{row.nutrient}</td>
                            <td className="py-2 px-2 tabular-nums">{row.baseline_rdf_kg_ha}</td>
                            <td className="py-2 px-2">
                              <span className="capitalize">{row.soil_status}</span>{" "}
                              <span className="text-[10px] text-muted-foreground">({row.provenance})</span>
                            </td>
                            <td className="py-2 px-2 tabular-nums">-{row.organic_credit_kg_ha}</td>
                            <td className="py-2 px-2 font-semibold tabular-nums">
                              {row.final_target_kg_ha} <span className="text-[10px] font-normal text-muted-foreground">({row.final_target_kg_acre}/ac)</span>
                            </td>
                            <td className="py-2 pl-2 font-semibold text-primary tabular-nums">{row.remaining_due_kg_ha}</td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </CardContent>
                </Card>
              )}

              {/* Split Application Schedule with Stage Completion Checkboxes */}
              {schedRes.split_schedule?.length > 0 && (
                <Card>
                  <CardHeader className="pb-2">
                    <CardTitle className="text-base">Split Application Schedule & Stage Completion Tracker</CardTitle>
                    <CardDescription className="text-xs">Check off completed stages to calculate remaining seasonal doses.</CardDescription>
                  </CardHeader>
                  <CardContent className="overflow-x-auto space-y-3">
                    <table className="w-full text-xs">
                      <thead>
                        <tr className="border-b text-left text-muted-foreground">
                          <th className="py-2 pr-2">Done</th>
                          <th className="py-2 px-2">Growth Stage & Timing</th>
                          <th className="py-2 px-2">Split % (N/P/K)</th>
                          <th className="py-2 px-2">Urea (kg/ac)</th>
                          <th className="py-2 px-2">DAP/SSP (kg/ac)</th>
                          <th className="py-2 pl-2">MOP (kg/ac)</th>
                        </tr>
                      </thead>
                      <tbody>
                        {schedRes.split_schedule.map((sp) => (
                          <tr
                            key={sp.stage}
                            className={`border-b last:border-0 ${
                              sp.completed ? "opacity-60 bg-secondary/25" : sp.is_requested_stage ? "bg-emerald-500/10 font-semibold" : ""
                            }`}
                          >
                            <td className="py-2 pr-2">
                              <input
                                type="checkbox"
                                checked={Boolean(sp.completed)}
                                onChange={() => toggleCompletedStage(sp.stage)}
                                aria-label={`Mark ${sp.stage} completed`}
                              />
                            </td>
                            <td className="py-2 px-2">
                              <div>{sp.stage}</div>
                              <div className="text-[10px] text-muted-foreground">
                                {sp.das_or_dat}
                                {sp.calendar_date ? ` · ${sp.calendar_date}` : ""}
                                {sp.status_label ? ` · ${sp.status_label}` : ""}
                              </div>
                            </td>
                            <td className="py-2 px-2 tabular-nums">
                              {sp.nutrient_share_pct.N}% / {sp.nutrient_share_pct.P}% / {sp.nutrient_share_pct.K}%
                            </td>
                            <td className="py-2 px-2 tabular-nums">{sp.kg_per_acre.urea}</td>
                            <td className="py-2 px-2 tabular-nums">{sp.kg_per_acre.dap || sp.kg_per_acre.ssp}</td>
                            <td className="py-2 pl-2 tabular-nums">{sp.kg_per_acre.mop}</td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                    {schedRes.stage_tracking?.remaining_bags && (
                      <div className="rounded-lg bg-secondary/35 p-2.5 text-[11px] text-muted-foreground">
                        Remaining farm bags needed: Urea {schedRes.stage_tracking.remaining_bags.urea_bags_45kg} (45kg) · DAP{" "}
                        {schedRes.stage_tracking.remaining_bags.dap_bags_50kg} · SSP {schedRes.stage_tracking.remaining_bags.ssp_bags_50kg} · MOP{" "}
                        {schedRes.stage_tracking.remaining_bags.mop_bags_50kg}
                      </div>
                    )}
                  </CardContent>
                </Card>
              )}

              {/* Commercial Plan Comparison & Cost Optimization */}
              {schedRes.product_matching?.all_plans?.length > 0 && (
                <Card>
                  <CardHeader className="pb-2">
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <CardTitle className="text-base flex items-center gap-1.5">
                        <IndianRupee className="h-4 w-4 text-primary" />
                        Fertilizer Carrier Comparison & Cost Optimization
                      </CardTitle>
                      {schedRes.product_matching.potential_savings_inr > 0 && (
                        <Badge tone="green">Potential savings: ₹{schedRes.product_matching.potential_savings_inr}</Badge>
                      )}
                    </div>
                  </CardHeader>
                  <CardContent className="space-y-3 text-xs">
                    {schedRes.product_matching.all_plans.map((plan) => (
                      <div
                        key={plan.plan_id}
                        className={`rounded-xl border p-3 space-y-1.5 ${
                          plan.plan_id === primaryPlan?.plan_id ? "border-primary/45 bg-primary/5" : "bg-background"
                        }`}
                      >
                        <div className="flex flex-wrap items-center justify-between gap-2">
                          <span className="font-semibold text-foreground">{plan.title}</span>
                          {plan.cost?.total_farm_cost_inr !== null ? (
                            <span className="font-bold text-primary">₹{plan.cost.total_farm_cost_inr} total</span>
                          ) : (
                            <span className="text-[11px] text-muted-foreground">Enter bag prices for cost</span>
                          )}
                        </div>
                        <p className="text-muted-foreground">{plan.rationale}</p>
                        {plan.application_suitability && (
                          <p className="text-[11px] text-foreground/85">{plan.application_suitability}</p>
                        )}
                        <div className="flex flex-wrap gap-2 pt-1">
                          {plan.products.map((r) => (
                            <span key={r.product_id} className="rounded-md bg-secondary px-2 py-0.5 text-[11px]">
                              {r.fertilizer} ({r.grade}): {r.exact_application_farm_kg} kg ({r.bags_to_purchase} bags)
                            </span>
                          ))}
                        </div>
                        {plan.surplus_or_deficit_kg_ha && (
                          <div className="text-[10px] text-muted-foreground">
                            Balance vs target (kg/ha): N {plan.surplus_or_deficit_kg_ha.N >= 0 ? "+" : ""}
                            {plan.surplus_or_deficit_kg_ha.N}, P₂O₅ {plan.surplus_or_deficit_kg_ha.P2O5 >= 0 ? "+" : ""}
                            {plan.surplus_or_deficit_kg_ha.P2O5}, K₂O {plan.surplus_or_deficit_kg_ha.K2O >= 0 ? "+" : ""}
                            {plan.surplus_or_deficit_kg_ha.K2O} · {plan.product_verification_status}
                          </div>
                        )}
                      </div>
                    ))}
                  </CardContent>
                </Card>
              )}

              {/* INM Organic Credit Card */}
              {schedRes.inm_comparison?.has_organic_inputs && (
                <Card>
                  <CardHeader className="pb-2">
                    <CardTitle className="text-base flex items-center gap-1.5">
                      <Leaf className="h-4 w-4 text-emerald-600" />
                      Integrated Nutrient Management (INM) Credits
                    </CardTitle>
                  </CardHeader>
                  <CardContent className="space-y-2 text-xs">
                    <p className="text-muted-foreground">{schedRes.inm_comparison.disclaimer}</p>
                    {schedRes.inm_comparison.biofertilizer_notes?.length > 0 && (
                      <List items={schedRes.inm_comparison.biofertilizer_notes} tone="ok" />
                    )}
                  </CardContent>
                </Card>
              )}

              {/* Soil-Fertilizer Interactions & Micronutrients */}
              {(schedRes.soil_intelligence?.soil_fertilizer_interactions?.length > 0 ||
                schedRes.soil_intelligence?.secondary_and_micronutrient_checks?.length > 0) && (
                <Card>
                  <CardHeader className="pb-2">
                    <CardTitle className="text-base flex items-center gap-1.5">
                      <ShieldAlert className="h-4 w-4 text-amber-500" />
                      Soil-Fertilizer Interaction & Micronutrient Intelligence
                    </CardTitle>
                  </CardHeader>
                  <CardContent className="space-y-3 text-xs">
                    {schedRes.soil_intelligence.secondary_and_micronutrient_checks?.map((mc) => (
                      <div key={mc.nutrient} className="rounded-lg border p-2.5 flex flex-wrap justify-between gap-2">
                        <div>
                          <b>{mc.label}</b>: {mc.value} {mc.unit} (Critical &lt; {mc.critical_threshold})
                          <div className="text-muted-foreground mt-0.5">{mc.action}</div>
                        </div>
                        <Badge tone={mc.status === "Deficient" ? "red" : "green"}>{mc.status}</Badge>
                      </div>
                    ))}
                    {schedRes.soil_intelligence.soil_fertilizer_interactions?.map((ix) => (
                      <div key={ix.topic} className="rounded-lg bg-secondary/35 p-2.5 space-y-1">
                        <div className="font-semibold text-foreground">{ix.topic}</div>
                        <div className="text-muted-foreground">{ix.impact}</div>
                        <div className="text-primary font-medium">{ix.action}</div>
                      </div>
                    ))}
                  </CardContent>
                </Card>
              )}

              {/* Weather-Aware Timing Advisory */}
              {schedRes.weather_advisory && (
                <Card>
                  <CardHeader className="pb-2">
                    <CardTitle className="text-base flex items-center gap-1.5">
                      <CloudRain className="h-4 w-4 text-sky-500" />
                      Weather-Aware Application Timing
                    </CardTitle>
                  </CardHeader>
                  <CardContent className="text-xs space-y-1.5">
                    {schedRes.weather_advisory.status === "available" ? (
                      <>
                        <div className="text-muted-foreground">
                          Source: {schedRes.weather_advisory.source} · Period: {schedRes.weather_advisory.valid_period} · 16d Rain:{" "}
                          {schedRes.weather_advisory.forecast_16d_rain_mm} mm
                        </div>
                        <p className="text-muted-foreground">{schedRes.weather_advisory.guidance}</p>
                      </>
                    ) : (
                      <p className="text-muted-foreground">{schedRes.weather_advisory.reason}</p>
                    )}
                  </CardContent>
                </Card>
              )}

              {/* Expandable Source Metadata & Verification */}
              <Card>
                <CardContent className="p-4 text-xs space-y-2">
                  <button
                    type="button"
                    onClick={() => setShowSourceMeta((s) => !s)}
                    className="flex w-full items-center justify-between font-semibold text-foreground"
                  >
                    <span className="flex items-center gap-1.5">
                      <BookOpen className="h-3.5 w-3.5 text-primary" />
                      Calculation Assumptions & Verified Source Citation
                    </span>
                    {showSourceMeta ? <ChevronUp className="h-4 w-4" /> : <ChevronDown className="h-4 w-4" />}
                  </button>
                  <List items={schedRes.calculation_assumptions} />
                  {showSourceMeta && schedRes.source_metadata && (
                    <div className="rounded-lg border bg-secondary/25 p-3 space-y-1 text-[11px]">
                      <div>
                        <b>Organization:</b> {schedRes.source_metadata.source_organization}
                      </div>
                      <div>
                        <b>Document:</b> {schedRes.source_metadata.document_title} ({schedRes.source_metadata.publication_year})
                      </div>
                      <div>
                        <b>Table Ref:</b> {schedRes.source_metadata.page_table_ref}
                      </div>
                      <div>
                        <b>Applicability:</b> {schedRes.source_metadata.applicability_conditions}
                      </div>
                      <div>
                        <b>KB Versions:</b> RDF {schedRes.source_metadata.rdf_kb_version} · FCO {schedRes.source_metadata.fertilizers_kb_version}
                      </div>
                    </div>
                  )}
                  <Alert kind="warn" className="mb-0">
                    {schedRes.verification_note}
                  </Alert>
                </CardContent>
              </Card>
            </div>
          )}

          {/* Suitability Evaluator Results */}
          {evalRes && evalRes.verdict === "cannot_evaluate" && <Alert kind="warn" title={t("fert.cannot")}>{evalRes.explanation}</Alert>}
          {evalRes && evalRes.verdict !== "cannot_evaluate" && (
            <div className="space-y-4">
              <Card>
                <CardContent className="space-y-4 p-6">
                  <div className="flex flex-wrap items-start justify-between gap-3">
                    <div>
                      <div className="text-xs font-semibold uppercase tracking-wider text-muted-foreground">
                        {t("fert.for", { f: evalRes.fertilizer, c: cap(evalRes.crop_label) })}
                      </div>
                      <div className="mt-2">
                        <Badge tone={tone} className="px-3.5 py-1 text-sm">
                          {t(labelKey)}
                        </Badge>
                      </div>
                    </div>
                    <SpeakButton text={speech} />
                  </div>

                  <div className="space-y-2 border-t pt-4">
                    <h4 className="text-xs font-semibold uppercase tracking-wide text-muted-foreground">{t("fert.soilStatus")}</h4>
                    <div className="grid grid-cols-3 gap-3">
                      {Object.entries(evalRes.soil_status).map(([k, s]) => (
                        <div key={k} className="rounded-xl border bg-secondary/45 p-3 text-center">
                          <div className="text-xs text-muted-foreground">{t(NUT_KEY[k])}</div>
                          <div className={`mt-0.5 text-base font-bold capitalize ${STATUS_COLOR[s] || ""}`}>{t("fert." + s)}</div>
                        </div>
                      ))}
                    </div>
                  </div>

                  <div className="space-y-1 border-t pt-4">
                    <h4 className="text-xs font-semibold uppercase tracking-wide text-muted-foreground">{t("fert.why")}</h4>
                    <List items={evalRes.reasons} />
                  </div>

                  {evalRes.ph_note && <Alert kind="warn">{evalRes.ph_note}</Alert>}
                  {evalRes.estimated?.length > 0 && <Alert kind="warn">{t("crop.estNote")}</Alert>}
                  {evalRes.problem_note && (
                    <Alert kind="info" className="mb-0">
                      {t("prob." + evalRes.problem_note.group, { name: evalRes.problem_note.name })}
                      {evalRes.problem_note.missing ? " " + t("prob.missing", { nut: t(NUT_KEY[evalRes.problem_note.missing]) }) : ""}
                    </Alert>
                  )}
                </CardContent>
              </Card>

              {evalRes.alternative && (
                <Card className="border-primary/40 bg-gradient-to-br from-emerald-500/10 via-card to-card">
                  <CardContent className="space-y-1.5 p-5">
                    <div className="text-xs font-semibold uppercase tracking-wider text-primary">{t("fert.alt")}</div>
                    <h3 className="text-xl font-bold text-foreground">
                      {evalRes.alternative.fertilizer}{" "}
                      <span className="text-sm font-semibold text-muted-foreground">({evalRes.alternative.npk.join("-")})</span>
                    </h3>
                    <p className="text-sm text-muted-foreground">{evalRes.alternative.why}</p>
                  </CardContent>
                </Card>
              )}

              <Card>
                <CardContent className="space-y-3 p-5">
                  <h4 className="text-xs font-semibold uppercase tracking-wide text-muted-foreground">{t("fert.use")}</h4>
                  <List items={evalRes.guidance} tone="ok" />
                  <p className="text-xs text-muted-foreground">{t("fert.src", { s: evalRes.npk_source, m: evalRes.method })}</p>
                </CardContent>
              </Card>
            </div>
          )}
        </div>
      </div>
    </PageTransition>
  );
}
