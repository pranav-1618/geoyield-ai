import { useCallback, useEffect, useRef, useState } from "react";
import * as Tabs from "@radix-ui/react-tabs";
import { Camera, ClipboardList, RotateCcw, Sparkles, Stethoscope, UploadCloud } from "lucide-react";
import { api } from "../services/api.js";
import { PageHeader, Field, Alert, Bar, Spinner, List, Collapsible, Badge, SpeakButton, EmptyState } from "../components/ui.jsx";
import { Card, CardContent, CardHeader, CardTitle, CardDescription } from "../components/ui/card.jsx";
import { Button } from "../components/ui/button.jsx";
import { Input, Textarea } from "../components/ui/input.jsx";
import { CardSkeleton } from "../components/ui/skeleton.jsx";
import { PageTransition } from "../components/ui/animated.jsx";
import { useLang } from "../i18n/LanguageContext.jsx";
import { useSpeechText, useVoiceEvents } from "../voice/VoiceContext.jsx";
import { useRelang } from "../i18n/useRelang.js";
import { useToast } from "../components/ToastProvider.jsx";

const SYMPTOMS = [
  ["yellow leaves", "sym.yellow"],
  ["brown spots", "sym.brown"],
  ["leaf curling", "sym.curl"],
  ["white patches", "sym.white"],
  ["stunted growth", "sym.stunt"],
  ["drying leaves", "sym.dry"],
  ["wilting", "sym.wilt"],
  ["purple leaves", "sym.purple"],
  ["brown edges", "sym.edges"],
  ["mosaic", "sym.mosaic"],
];
const MAX_MB = 5;
const pretty = (s = "") => s.replace(/_+/g, " ");

function ImageTab() {
  const { t } = useLang();
  const { toast } = useToast();
  const [file, setFile] = useState(null);
  const [preview, setPreview] = useState("");
  const [crop, setCrop] = useState("");
  const [res, setRes] = useState(null);
  const [error, setError] = useState("");
  const [unavailable, setUnavailable] = useState("");
  const [busy, setBusy] = useState(false);
  const [dragOver, setDragOver] = useState(false);
  const lastRun = useRef(null);
  useRelang(lastRun, setRes);

  useEffect(() => {
    return () => {
      if (preview) URL.revokeObjectURL(preview);
    };
  }, [preview]);

  const reset = useCallback(() => {
    setFile(null);
    setPreview("");
    setCrop("");
    setRes(null);
    setError("");
    setUnavailable("");
    lastRun.current = null;
  }, []);
  useVoiceEvents({
    path: "/crop-health",
    formState: { crop },
    results: { crop_health: res },
    onFill: (f) => {
      const applied = [];
      if (f?.crop) {
        setCrop(String(f.crop));
        applied.push("crop");
      }
      return applied;
    },
    onReset: reset,
    onSubmit: () => document.querySelector('form button[type="submit"]')?.click(),
  });

  function handleFile(f) {
    setRes(null);
    setError("");
    setUnavailable("");
    if (!f) return;
    if (!["image/jpeg", "image/png"].includes(f.type)) {
      setError(t("health.errType"));
      setFile(null);
      setPreview("");
      return;
    }
    if (f.size > MAX_MB * 1024 * 1024) {
      setError(t("health.errSize", { mb: MAX_MB }));
      setFile(null);
      setPreview("");
      return;
    }
    setFile(f);
    setPreview(URL.createObjectURL(f));
  }

  async function submit(e) {
    e.preventDefault();
    if (!file) {
      setError(t("health.errChoose"));
      return;
    }
    setBusy(true);
    setError("");
    setRes(null);
    setUnavailable("");
    lastRun.current = (re) => api.healthImage(file, crop, !!re);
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

  const speech = res
    ? t("health.speakImg", {
        label: pretty(res.predicted_label),
        p: Math.round(res.confidence * 100),
        warn: res.low_confidence ? res.warning : "",
      })
    : "";
  useSpeechText(speech);

  return (
    <div className="grid gap-6 lg:grid-cols-[1.05fr_1fr] lg:items-start">
      <Card>
        <CardHeader>
          <CardTitle>{t("health.upload")}</CardTitle>
          <CardDescription>{t("health.tip")}</CardDescription>
        </CardHeader>
        <CardContent>
          <form className="space-y-5" onSubmit={submit}>
            <Field label={t("health.cropOpt")}>
              <Input
                value={crop}
                placeholder="e.g. Rice, Tomato, Maize"
                onChange={(e) => setCrop(e.target.value)}
              />
            </Field>

            <Field label={t("health.image", { mb: MAX_MB })}>
              <label
                onDragOver={(e) => {
                  e.preventDefault();
                  setDragOver(true);
                }}
                onDragLeave={() => setDragOver(false)}
                onDrop={(e) => {
                  e.preventDefault();
                  setDragOver(false);
                  handleFile(e.dataTransfer.files?.[0]);
                }}
                className={`flex cursor-pointer flex-col items-center justify-center rounded-2xl border-2 border-dashed p-6 text-center transition ${
                  dragOver
                    ? "border-primary bg-accent/50"
                    : "border-border bg-secondary/30 hover:border-primary/50"
                }`}
              >
                <UploadCloud className="mb-2 h-8 w-8 text-primary" />
                <span className="text-sm font-medium text-foreground">
                  {file ? file.name : "Drop leaf photo here or click to browse"}
                </span>
                <span className="mt-1 text-xs text-muted-foreground">JPG or PNG · Max {MAX_MB} MB</span>
                <input
                  key={preview ? "has" : "none"}
                  type="file"
                  accept="image/jpeg,image/png"
                  onChange={(e) => handleFile(e.target.files?.[0])}
                  className="sr-only"
                />
              </label>
            </Field>

            {preview && (
              <div className="overflow-hidden rounded-xl border bg-secondary/30 p-2">
                <img className="mx-auto max-h-64 rounded-lg object-contain" src={preview} alt={t("health.preview")} />
              </div>
            )}

            <div className="flex flex-wrap items-center gap-2.5">
              <Button type="submit" size="lg" disabled={busy || !file}>
                <Sparkles className="h-4 w-4" />
                {busy ? t("common.analysing") : t("health.btnImage")}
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
            <Spinner />
            <CardSkeleton lines={4} />
          </div>
        )}
        <Alert title={t("common.problem")}>{error}</Alert>
        {unavailable && <Alert kind="warn" title={t("health.imgNot")}>{unavailable}</Alert>}
        {!res && !busy && !error && !unavailable && (
          <EmptyState
            icon={<Camera className="h-6 w-6" />}
            title={t("health.tabImage")}
            description={t("common.resultsHere")}
          />
        )}
        {res && (
          <div className="space-y-4">
            {res.low_confidence && <Alert kind="warn" title={t("health.lowConf")}>{res.warning}</Alert>}
            <Card>
              <CardContent className="space-y-4 p-6">
                <div>
                  <div className="text-xs font-semibold uppercase tracking-wider text-muted-foreground">
                    {t("health.predicted")}
                  </div>
                  <h3 className="mt-1 text-2xl font-bold capitalize text-foreground">
                    {pretty(res.predicted_label)}
                  </h3>
                </div>

                <Bar
                  label={t("health.confidence")}
                  value={res.confidence}
                  tone={res.low_confidence ? "amber" : "green"}
                />

                {res.top_predictions?.length > 1 && (
                  <div className="space-y-2 border-t pt-3">
                    <h4 className="text-xs font-semibold uppercase tracking-wide text-muted-foreground">
                      {t("health.others")}
                    </h4>
                    {res.top_predictions.slice(1).map((p) => (
                      <Bar key={p.label} label={pretty(p.label)} value={p.confidence} tone="navy" />
                    ))}
                  </div>
                )}

                {res.guidance && (
                  <div className="space-y-3 border-t pt-3">
                    <div>
                      <h4 className="text-xs font-semibold uppercase tracking-wide text-muted-foreground">{t("health.next")}</h4>
                      <List items={res.guidance.next_steps} tone="ok" />
                    </div>
                    <div>
                      <h4 className="text-xs font-semibold uppercase tracking-wide text-muted-foreground">{t("health.prev")}</h4>
                      <List items={res.guidance.prevention} />
                    </div>
                  </div>
                )}

                <SpeakButton text={speech} />

                <Collapsible title={t("health.classes")}>
                  <p className="leading-relaxed text-muted-foreground">
                    {res.supported_classes.map(pretty).join(" · ")}
                  </p>
                </Collapsible>

                <p className="text-xs text-muted-foreground">{res.disclaimer}</p>
              </CardContent>
            </Card>
          </div>
        )}
      </div>
    </div>
  );
}

function SymptomTab() {
  const { t } = useLang();
  const { toast } = useToast();
  const [picked, setPicked] = useState([]);
  const [crop, setCrop] = useState("");
  const [desc, setDesc] = useState("");
  const [res, setRes] = useState(null);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const lastRun = useRef(null);
  useRelang(lastRun, setRes);

  const toggle = (s) => setPicked((p) => (p.includes(s) ? p.filter((x) => x !== s) : [...p, s]));
  const reset = useCallback(() => {
    setPicked([]);
    setCrop("");
    setDesc("");
    setRes(null);
    setError("");
    lastRun.current = null;
  }, []);
  useVoiceEvents({
    path: "/crop-health",
    formState: { crop, symptoms: picked, description: desc },
    results: { crop_health: res },
    onFill: (f) => {
      const applied = [];
      if (f?.crop) {
        setCrop(String(f.crop));
        applied.push("crop");
      }
      return applied;
    },
    onReset: reset,
    onSubmit: () => document.querySelector('form button[type="submit"]')?.click(),
  });

  async function submit(e) {
    e.preventDefault();
    if (!picked.length && !desc.trim()) {
      setError(t("health.errPick"));
      return;
    }
    setBusy(true);
    setError("");
    setRes(null);
    const payload = { crop: crop.trim() || undefined, symptoms: picked, description: desc.trim() || undefined };
    lastRun.current = (re) => api.healthSymptoms({ ...payload, relocalize: !!re });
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

  const speech =
    res && res.possible_conditions.length
      ? t("health.speakSym", { list: res.possible_conditions.slice(0, 2).map((c) => c.condition).join(", ") })
      : "";
  useSpeechText(speech);

  return (
    <div className="grid gap-6 lg:grid-cols-[1.05fr_1fr] lg:items-start">
      <Card>
        <CardHeader>
          <CardTitle>{t("health.describe")}</CardTitle>
        </CardHeader>
        <CardContent>
          <form className="space-y-5" onSubmit={submit}>
            <Field label={t("health.cropOpt")}>
              <Input
                value={crop}
                placeholder="e.g. Cotton, Rice, Groundnut"
                onChange={(e) => setCrop(e.target.value)}
              />
            </Field>

            <div className="space-y-2">
              <div className="text-xs font-semibold uppercase tracking-wide text-muted-foreground">
                {t("health.visible")}
              </div>
              <div className="flex flex-wrap gap-2">
                {SYMPTOMS.map(([val, key]) => {
                  const active = picked.includes(val);
                  return (
                    <button
                      type="button"
                      key={val}
                      onClick={() => toggle(val)}
                      className={`rounded-full border px-3 py-1.5 text-xs font-semibold transition ${
                        active
                          ? "border-primary bg-primary text-primary-foreground shadow-sm"
                          : "border-border bg-secondary/50 text-foreground hover:border-primary/40"
                      }`}
                    >
                      {t(key)}
                    </button>
                  );
                })}
              </div>
            </div>

            <Field label={t("health.words")}>
              <Textarea rows={4} value={desc} onChange={(e) => setDesc(e.target.value)} placeholder={t("health.ph")} />
            </Field>

            <div className="flex flex-wrap items-center gap-2.5">
              <Button type="submit" size="lg" disabled={busy}>
                <Sparkles className="h-4 w-4" />
                {busy ? t("common.analysing") : t("health.btnSym")}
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
            <Spinner />
            <CardSkeleton lines={4} />
          </div>
        )}
        <Alert title={t("common.problem")}>{error}</Alert>
        {!res && !busy && !error && (
          <EmptyState
            icon={<ClipboardList className="h-6 w-6" />}
            title={t("health.tabSym")}
            description={t("common.resultsHere")}
          />
        )}
        {res && (
          <div className="space-y-4">
            <Alert kind="info">{res.disclaimer}</Alert>
            <Alert kind="warn">{res.message}</Alert>
            <SpeakButton text={speech} />

            {res.possible_conditions.map((c) => (
              <Card key={c.id}>
                <CardContent className="space-y-3 p-5">
                  <div className="flex items-start justify-between gap-2">
                    <h3 className="text-lg font-bold text-foreground">{c.condition}</h3>
                    <Badge tone="amber">{t("health.possible")}</Badge>
                  </div>
                  <div>
                    <h4 className="mb-1.5 text-xs font-semibold uppercase tracking-wide text-muted-foreground">
                      {t("health.support")}
                    </h4>
                    <div className="flex flex-wrap gap-1.5">
                      {c.supporting_symptoms.map((s) => (
                        <Badge key={s} tone="green">{s}</Badge>
                      ))}
                    </div>
                  </div>
                  <div>
                    <h4 className="text-xs font-semibold uppercase tracking-wide text-muted-foreground">{t("health.next")}</h4>
                    <List items={c.recommended_next_steps} tone="ok" />
                  </div>
                  <div>
                    <h4 className="text-xs font-semibold uppercase tracking-wide text-muted-foreground">{t("health.prev")}</h4>
                    <List items={c.preventive_measures} />
                  </div>
                </CardContent>
              </Card>
            ))}

            <p className="text-xs text-muted-foreground">
              {t("health.method")}: {res.method}
            </p>
          </div>
        )}
      </div>
    </div>
  );
}

export default function CropHealth() {
  const { t } = useLang();
  const [tab, setTab] = useState("image");

  return (
    <PageTransition>
      <PageHeader
        icon={<Stethoscope className="h-5 w-5" />}
        title={t("health.title")}
        subtitle={t("health.sub")}
        badge="Vision CNN + Rule KB"
      />

      <div className="mx-auto max-w-[1320px] px-4 py-6 sm:px-6 sm:py-8">
        <Tabs.Root value={tab} onValueChange={setTab} className="space-y-6">
          <Tabs.List className="inline-flex flex-wrap gap-2 rounded-2xl border bg-secondary/50 p-1.5">
            <Tabs.Trigger
              value="image"
              className="inline-flex items-center gap-2 rounded-xl px-4 py-2 text-sm font-semibold text-muted-foreground transition data-[state=active]:bg-primary data-[state=active]:text-primary-foreground data-[state=active]:shadow-sm"
            >
              <Camera className="h-4 w-4" />
              {t("health.tabImage").replace("📷 ", "")}
            </Tabs.Trigger>
            <Tabs.Trigger
              value="symptoms"
              className="inline-flex items-center gap-2 rounded-xl px-4 py-2 text-sm font-semibold text-muted-foreground transition data-[state=active]:bg-primary data-[state=active]:text-primary-foreground data-[state=active]:shadow-sm"
            >
              <ClipboardList className="h-4 w-4" />
              {t("health.tabSym").replace("📝 ", "")}
            </Tabs.Trigger>
          </Tabs.List>

          <Tabs.Content value="image">
            <ImageTab />
          </Tabs.Content>
          <Tabs.Content value="symptoms">
            <SymptomTab />
          </Tabs.Content>
        </Tabs.Root>
      </div>
    </PageTransition>
  );
}
