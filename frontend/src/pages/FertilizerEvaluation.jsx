import { useCallback, useEffect, useRef, useState } from "react";
import { BookOpen, FlaskConical, RotateCcw, Sparkles } from "lucide-react";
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
  state: "",
  district: "",
  village: "",
  fertilizer: "",
  n_level: "",
  p_level: "",
  k_level: "",
  problem: "",
};
const OTHER = "__other__";
const VERDICT = {
  suitable: ["green", "fert.suitable"],
  potentially_suitable: ["amber", "fert.potential"],
  unsuitable: ["red", "fert.unsuitable"],
  cannot_evaluate: ["gray", "fert.cannot"],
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
      season: "Kharif",
      irrigation: "irrigated",
      area: "2",
      area_unit: "acre",
      ph: "6.5",
      N: "80",
      P: "20",
      K: "40",
      fertilizer: "MOP (Muriate of Potash)",
    }));
  }

  async function submit(e) {
    e.preventDefault();
    setBusy(true);
    setError("");
    setEvalRes(null);
    setSchedRes(null);

    if (tab === "recommend") {
      const payload = cleanPayload(
        {
          ...v,
          has_soil_health_card: Boolean(v.N || v.P || v.K),
        },
        NUM
      );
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
      return;
    }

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

  return (
    <PageTransition>
      <PageHeader
        icon={<FlaskConical className="h-5 w-5" />}
        title="Fertilizer Advisory & Soil Nutrient Intelligence"
        subtitle="ICAR/SAU Package-of-Practices dosage & split-application schedules plus commercial grade suitability verification."
        badge="ICAR PoP + SHC Grading"
      />

      <div className="mx-auto grid max-w-[1320px] gap-6 px-4 py-6 sm:px-6 sm:py-8 lg:grid-cols-[1.08fr_1fr] lg:items-start">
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
            <form className="space-y-6" onSubmit={submit}>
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
                    <Field label="Current Crop Growth Stage (Optional)">
                      <Input value={v.growth_stage} onChange={(e) => set("growth_stage")(e.target.value)} placeholder="e.g. Basal, Tillering, Flowering" />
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
                  <NumberInput min={0} max={500} value={v.P} onChange={set("P")} />
                </Field>
                <Field label={t("fert.K")}>
                  <NumberInput min={0} max={1200} value={v.K} onChange={set("K")} />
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
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <div>
                      <CardTitle className="text-lg">{schedRes.crop} — ICAR/SAU Fertilizer Plan</CardTitle>
                      <CardDescription>
                        {schedRes.irrigation_regime} · Area: {schedRes.area_acres} acres ({schedRes.area_hectares} ha)
                      </CardDescription>
                    </div>
                    <SpeakButton text={speech} />
                  </div>
                </CardHeader>
                <CardContent className="space-y-4">
                  <div className="grid grid-cols-3 gap-3 text-center">
                    <div className="rounded-xl border bg-background p-3">
                      <div className="text-xs text-muted-foreground">Urea (46-0-0)</div>
                      <div className="text-lg font-bold text-primary">{schedRes.carriers_per_acre_kg.urea_46_0_0} kg/ac</div>
                      <div className="text-[11px] text-muted-foreground">
                        {schedRes.carriers_per_hectare_kg.urea_46_0_0} kg/ha · {schedRes.bags_50kg_total_farm.urea_bags} bags (45kg)
                      </div>
                    </div>
                    <div className="rounded-xl border bg-background p-3">
                      <div className="text-xs text-muted-foreground">DAP (18-46-0)</div>
                      <div className="text-lg font-bold text-primary">{schedRes.carriers_per_acre_kg.dap_18_46_0} kg/ac</div>
                      <div className="text-[11px] text-muted-foreground">
                        {schedRes.carriers_per_hectare_kg.dap_18_46_0} kg/ha · {schedRes.bags_50kg_total_farm.dap_bags} bags (50kg)
                      </div>
                    </div>
                    <div className="rounded-xl border bg-background p-3">
                      <div className="text-xs text-muted-foreground">MOP (0-0-60)</div>
                      <div className="text-lg font-bold text-primary">{schedRes.carriers_per_acre_kg.mop_0_0_60} kg/ac</div>
                      <div className="text-[11px] text-muted-foreground">
                        {schedRes.carriers_per_hectare_kg.mop_0_0_60} kg/ha · {schedRes.bags_50kg_total_farm.mop_bags} bags (50kg)
                      </div>
                    </div>
                  </div>

                  <div className="rounded-xl border bg-background p-3 text-xs flex flex-wrap items-center justify-between gap-2">
                    <span>
                      Adjusted Nutrient Target: <b>N={schedRes.adjusted_nutrient_kg_acre.N}</b>, <b>P2O5={schedRes.adjusted_nutrient_kg_acre.P2O5}</b>,{" "}
                      <b>K2O={schedRes.adjusted_nutrient_kg_acre.K2O} kg/acre</b>
                    </span>
                    <span className="text-muted-foreground">({schedRes.source_citation})</span>
                  </div>

                  {schedRes.warnings?.length > 0 && <List items={schedRes.warnings} tone="warn" />}
                </CardContent>
              </Card>

              {schedRes.split_schedule?.length > 0 && (
                <Card>
                  <CardHeader className="pb-2">
                    <CardTitle className="text-base">Split Application Schedule by Crop Stage</CardTitle>
                  </CardHeader>
                  <CardContent className="overflow-x-auto">
                    <table className="w-full text-xs">
                      <thead>
                        <tr className="border-b text-left text-muted-foreground">
                          <th className="py-2 pr-2">Growth Stage</th>
                          <th className="py-2 px-2">Split % (N/P/K)</th>
                          <th className="py-2 px-2">Urea (kg/ac)</th>
                          <th className="py-2 px-2">DAP (kg/ac)</th>
                          <th className="py-2 pl-2">MOP (kg/ac)</th>
                        </tr>
                      </thead>
                      <tbody>
                        {schedRes.split_schedule.map((sp) => (
                          <tr key={sp.stage} className={`border-b last:border-0 ${sp.is_requested_stage ? "bg-emerald-500/10 font-semibold" : ""}`}>
                            <td className="py-2 pr-2">{sp.stage}</td>
                            <td className="py-2 px-2 tabular-nums">
                              {sp.nutrient_share_pct.N}% / {sp.nutrient_share_pct.P}% / {sp.nutrient_share_pct.K}%
                            </td>
                            <td className="py-2 px-2 tabular-nums">{sp.kg_per_acre.urea}</td>
                            <td className="py-2 px-2 tabular-nums">{sp.kg_per_acre.dap}</td>
                            <td className="py-2 pl-2 tabular-nums">{sp.kg_per_acre.mop}</td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </CardContent>
                </Card>
              )}

              <Card>
                <CardContent className="p-4 text-xs space-y-2">
                  <div className="font-semibold flex items-center gap-1.5 text-foreground">
                    <BookOpen className="h-3.5 w-3.5 text-primary" />
                    Calculation Assumptions & Source Citation
                  </div>
                  <List items={schedRes.calculation_assumptions} />
                  <p className="text-muted-foreground">{schedRes.alternative_p_source?.note} (SSP alt: {schedRes.alternative_p_source?.kg_per_acre} kg/ac)</p>
                  <Alert kind="warn" className="mb-0">{schedRes.verification_note}</Alert>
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
