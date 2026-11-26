import { useCallback, useEffect, useRef, useState } from "react";
import { FlaskConical, RotateCcw, Sparkles } from "lucide-react";
import { api, cleanPayload } from "../services/api.js";
import { PageHeader, Field, NumberInput, Alert, Spinner, List, Badge, SpeakButton, EmptyState, cap } from "../components/ui.jsx";
import { Card, CardContent, CardHeader, CardTitle, CardDescription } from "../components/ui/card.jsx";
import { Button } from "../components/ui/button.jsx";
import { Select } from "../components/ui/input.jsx";
import { CardSkeleton } from "../components/ui/skeleton.jsx";
import { PageTransition } from "../components/ui/animated.jsx";
import LocationFields from "../components/LocationFields.jsx";
import { SOIL_TYPES } from "../data/locations.js";
import { useLang } from "../i18n/LanguageContext.jsx";
import { useSpeechText, useVoiceEvents } from "../voice/VoiceContext.jsx";
import { useRelang } from "../i18n/useRelang.js";
import { useToast } from "../components/ToastProvider.jsx";

const NUM = ["ph", "N", "P", "K"];
const INIT = {
  crop: "",
  soil_type: "",
  ph: "",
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
  const [v, setV] = useState(INIT);
  const [custom, setCustom] = useState(["", "", ""]);
  const [lists, setLists] = useState({ fertilizers: [], crops: [] });
  const [problems, setProblems] = useState([]);
  const [res, setRes] = useState(null);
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
    setRes(null);
    setError("");
    lastRun.current = null;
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

  function example() {
    setV((p) => ({
      ...p,
      crop: "rice",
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
    setRes(null);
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
      setRes(result);
      toast({ kind: "success", title: t("toast.predSuccess") });
    } catch (err) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  }

  const [tone, labelKey] = res ? VERDICT[res.verdict] || ["gray", "fert.cannot"] : [];
  const speech =
    res && res.verdict !== "cannot_evaluate"
      ? t("fert.speak", {
          f: res.fertilizer,
          c: res.crop_label,
          v: t(labelKey),
          r: res.reasons.slice(-1)[0] || "",
          alt: res.alternative ? t("fert.speakAlt", { a: res.alternative.fertilizer }) : "",
        })
      : "";
  useSpeechText(speech);

  return (
    <PageTransition>
      <PageHeader
        icon={<FlaskConical className="h-5 w-5" />}
        title={t("fert.title")}
        subtitle={t("fert.sub")}
        badge="Soil Nutrient Matching"
      />

      <div className="mx-auto grid max-w-[1320px] gap-6 px-4 py-6 sm:px-6 sm:py-8 lg:grid-cols-[1.08fr_1fr] lg:items-start">
        <Card>
          <CardHeader>
            <CardTitle>{t("fert.cropSoil")}</CardTitle>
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
                <Field label={t("fert.ph")} tooltip="Optimal pH for most crops is 6.0 to 7.5">
                  <NumberInput min={3} max={10} value={v.ph} onChange={set("ph")} />
                </Field>
                <Field label={t("fert.N")} hint={t("fert.fromTest")}>
                  <NumberInput min={0} max={300} value={v.N} onChange={set("N")} />
                </Field>
                <Field label={t("fert.P")}>
                  <NumberInput min={0} max={300} value={v.P} onChange={set("P")} />
                </Field>
                <Field label={t("fert.K")}>
                  <NumberInput min={0} max={400} value={v.K} onChange={set("K")} />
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

              <div className="flex flex-wrap items-center gap-2.5 pt-2">
                <Button type="submit" size="lg" disabled={busy}>
                  <Sparkles className="h-4 w-4" />
                  {busy ? t("fert.evaluating") : t("fert.btn")}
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

        <div className="space-y-4">
          {busy && (
            <div className="space-y-3">
              <Spinner text={t("fert.evaluating")} />
              <CardSkeleton lines={4} />
            </div>
          )}
          <Alert title={t("common.problem")}>{error}</Alert>
          {!res && !busy && !error && (
            <EmptyState
              icon={<FlaskConical className="h-6 w-6" />}
              title={t("fert.title")}
              description={t("common.resultsHere")}
            />
          )}
          {res && res.verdict === "cannot_evaluate" && (
            <Alert kind="warn" title={t("fert.cannot")}>{res.explanation}</Alert>
          )}
          {res && res.verdict !== "cannot_evaluate" && (
            <div className="space-y-4">
              <Card>
                <CardContent className="space-y-4 p-6">
                  <div className="flex flex-wrap items-start justify-between gap-3">
                    <div>
                      <div className="text-xs font-semibold uppercase tracking-wider text-muted-foreground">
                        {t("fert.for", { f: res.fertilizer, c: cap(res.crop_label) })}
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
                    <h4 className="text-xs font-semibold uppercase tracking-wide text-muted-foreground">
                      {t("fert.soilStatus")}
                    </h4>
                    <div className="grid grid-cols-3 gap-3">
                      {Object.entries(res.soil_status).map(([k, s]) => (
                        <div key={k} className="rounded-xl border bg-secondary/45 p-3 text-center">
                          <div className="text-xs text-muted-foreground">{t(NUT_KEY[k])}</div>
                          <div className={`mt-0.5 text-base font-bold capitalize ${STATUS_COLOR[s] || ""}`}>
                            {t("fert." + s)}
                          </div>
                        </div>
                      ))}
                    </div>
                  </div>

                  <div className="space-y-1 border-t pt-4">
                    <h4 className="text-xs font-semibold uppercase tracking-wide text-muted-foreground">{t("fert.why")}</h4>
                    <List items={res.reasons} />
                  </div>

                  {res.ph_note && <Alert kind="warn">{res.ph_note}</Alert>}
                  {res.estimated?.length > 0 && <Alert kind="warn">{t("crop.estNote")}</Alert>}
                  {res.problem_note && (
                    <Alert kind="info" className="mb-0">
                      {t("prob." + res.problem_note.group, { name: res.problem_note.name })}
                      {res.problem_note.missing ? " " + t("prob.missing", { nut: t(NUT_KEY[res.problem_note.missing]) }) : ""}
                    </Alert>
                  )}
                </CardContent>
              </Card>

              {res.alternative && (
                <Card className="border-primary/40 bg-gradient-to-br from-emerald-500/10 via-card to-card">
                  <CardContent className="space-y-1.5 p-5">
                    <div className="text-xs font-semibold uppercase tracking-wider text-primary">{t("fert.alt")}</div>
                    <h3 className="text-xl font-bold text-foreground">
                      {res.alternative.fertilizer}{" "}
                      <span className="text-sm font-semibold text-muted-foreground">
                        ({res.alternative.npk.join("-")})
                      </span>
                    </h3>
                    <p className="text-sm text-muted-foreground">{res.alternative.why}</p>
                  </CardContent>
                </Card>
              )}

              <Card>
                <CardContent className="space-y-3 p-5">
                  <h4 className="text-xs font-semibold uppercase tracking-wide text-muted-foreground">{t("fert.use")}</h4>
                  <List items={res.guidance} tone="ok" />
                  <p className="text-xs text-muted-foreground">{t("fert.src", { s: res.npk_source, m: res.method })}</p>
                </CardContent>
              </Card>
            </div>
          )}
        </div>
      </div>
    </PageTransition>
  );
}
