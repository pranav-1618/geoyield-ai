import { useState } from "react";
import { AlertCircle, AlertTriangle, CheckCircle2, ChevronDown, ChevronUp, Info, Loader2, RefreshCw, Volume2, VolumeX } from "lucide-react";
import { useLang } from "../i18n/LanguageContext.jsx";
import { speakAny, stopSpeaking } from "../voice/speech.js";
import { cn } from "../lib/utils.js";
import { Badge } from "./ui/badge.jsx";
import { Button } from "./ui/button.jsx";
import { Input } from "./ui/input.jsx";
import { InfoTooltip } from "./ui/tooltip.jsx";

export { Badge };

export const cap = (s = "") => s.charAt(0).toUpperCase() + s.slice(1);

export function PageHeader({ icon, title, subtitle, actions, badge }) {
  return (
    <section className="relative overflow-hidden border-b bg-gradient-to-br from-emerald-950 via-emerald-900 to-teal-950 text-white">
      <div
        className="pointer-events-none absolute inset-0 opacity-20"
        style={{
          backgroundImage:
            "radial-gradient(circle at 80% 10%, rgba(74, 222, 128, 0.45), transparent 55%), radial-gradient(circle at 15% 90%, rgba(16, 185, 129, 0.3), transparent 45%)",
        }}
      />
      <div className="relative mx-auto flex max-w-[1320px] flex-col gap-4 px-4 py-6 sm:px-6 sm:py-8 lg:flex-row lg:items-center lg:justify-between">
        <div className="space-y-1.5">
          <div className="flex items-center gap-2.5">
            {icon && (
              <span className="inline-flex h-10 w-10 items-center justify-center rounded-xl bg-white/10 text-xl backdrop-blur-sm ring-1 ring-white/15">
                {icon}
              </span>
            )}
            {badge && (
              <span className="rounded-full bg-emerald-400/15 px-2.5 py-0.5 text-xs font-semibold text-emerald-200 ring-1 ring-emerald-400/30">
                {badge}
              </span>
            )}
          </div>
          <h1 className="text-2xl font-bold tracking-tight text-white sm:text-3xl">{title}</h1>
          {subtitle && <p className="max-w-2xl text-sm text-emerald-100/80 sm:text-base">{subtitle}</p>}
        </div>
        {actions && <div className="flex flex-wrap items-center gap-2.5">{actions}</div>}
      </div>
    </section>
  );
}

export function Field({ label, hint, tooltip, error, required, children, className }) {
  return (
    <label className={cn("flex flex-col gap-1.5", className)}>
      <span className="flex items-center gap-1.5 text-xs font-semibold uppercase tracking-wide text-muted-foreground">
        <span>{label}</span>
        {required && <span className="text-destructive">*</span>}
        {tooltip && <InfoTooltip text={tooltip} />}
      </span>
      {children}
      {error && <span className="text-xs font-medium text-destructive">{error}</span>}
      {!error && hint && <span className="text-xs text-muted-foreground">{hint}</span>}
    </label>
  );
}

export function NumberInput({ value, onChange, min, max, step = "any", required, placeholder, className }) {
  return (
    <Input
      type="number"
      inputMode="decimal"
      value={value}
      min={min}
      max={max}
      step={step}
      required={required}
      placeholder={placeholder}
      className={className}
      onChange={(e) => onChange(e.target.value)}
    />
  );
}

const ALERT_STYLES = {
  error: "border-red-500/30 bg-red-500/10 text-red-900 dark:text-red-200",
  warn: "border-amber-500/35 bg-amber-500/10 text-amber-950 dark:text-amber-200",
  info: "border-sky-500/30 bg-sky-500/10 text-sky-950 dark:text-sky-200",
  success: "border-emerald-500/30 bg-emerald-500/10 text-emerald-950 dark:text-emerald-200",
};

const ALERT_ICONS = {
  error: AlertCircle,
  warn: AlertTriangle,
  info: Info,
  success: CheckCircle2,
};

export function Alert({ kind = "error", title, children, onRetry, className }) {
  const { t } = useLang();
  if (!children) return null;
  const Icon = ALERT_ICONS[kind] || AlertCircle;
  return (
    <div
      className={cn(
        "mb-4 flex items-start gap-3 rounded-xl border p-3.5 text-sm shadow-sm",
        ALERT_STYLES[kind] || ALERT_STYLES.error,
        className
      )}
      role="alert"
    >
      <Icon className="mt-0.5 h-4 w-4 shrink-0" />
      <div className="min-w-0 flex-1 space-y-1">
        {title && <div className="font-semibold">{title}</div>}
        <div className="text-xs sm:text-sm leading-relaxed opacity-95">{children}</div>
        {onRetry && (
          <div className="pt-1.5">
            <Button type="button" size="sm" variant="outline" onClick={onRetry}>
              <RefreshCw className="h-3.5 w-3.5" />
              {t("common.retry")}
            </Button>
          </div>
        )}
      </div>
    </div>
  );
}

const BAR_COLORS = {
  green: "bg-gradient-to-r from-emerald-500 to-green-600",
  navy: "bg-gradient-to-r from-sky-600 to-indigo-600",
  amber: "bg-gradient-to-r from-amber-400 to-amber-600",
};

export function Bar({ label, value, max = 1, text, tone = "green" }) {
  const pct = Math.max(0, Math.min(100, (value / max) * 100));
  return (
    <div className="my-2.5 space-y-1">
      <div className="flex items-center justify-between text-xs sm:text-sm">
        <span className="font-medium text-foreground">{label}</span>
        <span className="font-semibold tabular-nums text-foreground">{text ?? `${pct.toFixed(1)}%`}</span>
      </div>
      <div className="h-2.5 w-full overflow-hidden rounded-full bg-secondary">
        <div
          className={cn("h-full rounded-full transition-all duration-500 ease-out", BAR_COLORS[tone] || BAR_COLORS.green)}
          style={{ width: `${pct}%` }}
        />
      </div>
    </div>
  );
}

export function Spinner({ text }) {
  const { t } = useLang();
  return (
    <div className="flex items-center gap-2.5 rounded-xl border bg-card px-4 py-3 text-sm text-muted-foreground shadow-soft">
      <Loader2 className="h-4 w-4 animate-spin text-primary" />
      <span>{text || t("common.analysing")}</span>
    </div>
  );
}

export function List({ items, tone }) {
  if (!items?.length) return null;
  const Icon = tone === "warn" ? AlertTriangle : tone === "ok" ? CheckCircle2 : null;
  const iconCls = tone === "warn" ? "text-amber-500" : "text-emerald-500";
  return (
    <ul className="my-2 space-y-1.5">
      {items.map((x, i) => (
        <li key={i} className="flex items-start gap-2 text-sm text-foreground/90">
          {Icon ? (
            <Icon className={cn("mt-0.5 h-4 w-4 shrink-0", iconCls)} />
          ) : (
            <span className="mt-2 h-1.5 w-1.5 shrink-0 rounded-full bg-primary/60" />
          )}
          <span className="leading-relaxed">{x}</span>
        </li>
      ))}
    </ul>
  );
}

export function Collapsible({ title, children }) {
  const { t } = useLang();
  const [open, setOpen] = useState(false);
  return (
    <div className="mt-2">
      <button
        type="button"
        className="inline-flex items-center gap-1.5 text-xs font-semibold text-primary hover:underline"
        onClick={() => setOpen(!open)}
      >
        {open ? <ChevronUp className="h-3.5 w-3.5" /> : <ChevronDown className="h-3.5 w-3.5" />}
        {open ? t("hist.hide") : t("hist.showWord")} {title}
      </button>
      {open && (
        <div className="mt-2 rounded-xl border bg-secondary/40 p-3 text-xs">
          {children}
        </div>
      )}
    </div>
  );
}

/** Reads a sentence aloud in the current language. */
export function SpeakButton({ text }) {
  const { t, lang } = useLang();
  const [on, setOn] = useState(false);
  const [msg, setMsg] = useState("");
  if (!text) return null;

  async function toggle() {
    if (on) {
      stopSpeaking();
      setOn(false);
      return;
    }
    setMsg("");
    setOn(true);
    const r = await speakAny(text, lang, () => setOn(false));
    if (r === "failed") {
      setOn(false);
      setMsg(t("common.voiceFail"));
    }
  }

  return (
    <div className="inline-flex flex-col items-start gap-1">
      <Button type="button" variant="outline" size="sm" onClick={toggle}>
        {on ? <VolumeX className="h-4 w-4" /> : <Volume2 className="h-4 w-4" />}
        {on ? t("common.stopListen") : t("common.listen")}
      </Button>
      {msg && <p className="text-xs text-muted-foreground">{msg}</p>}
    </div>
  );
}

export function EmptyState({ icon, title, description, action }) {
  return (
    <div className="flex flex-col items-center justify-center rounded-2xl border border-dashed bg-card/60 px-6 py-12 text-center">
      {icon && (
        <div className="mb-3 flex h-12 w-12 items-center justify-center rounded-2xl bg-accent text-primary">
          {icon}
        </div>
      )}
      {title && <h4 className="text-base font-semibold text-foreground">{title}</h4>}
      {description && <p className="mt-1 max-w-md text-sm text-muted-foreground">{description}</p>}
      {action && <div className="mt-4">{action}</div>}
    </div>
  );
}
