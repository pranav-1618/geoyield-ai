import { Link } from "react-router-dom";
import {
  ArrowRight,
  CheckCircle2,
  Cpu,
  FlaskConical,
  IndianRupee,
  Landmark,
  Layers,
  MapPin,
  SlidersHorizontal,
  Sparkles,
  Sprout,
  Stethoscope,
  TrendingUp,
  UserCheck,
} from "lucide-react";
import { useLang } from "../i18n/LanguageContext.jsx";
import { AnimatedCounter, PageTransition, StaggerGrid, StaggerItem } from "../components/ui/animated.jsx";
import { Button } from "../components/ui/button.jsx";
import { Card, CardContent } from "../components/ui/card.jsx";
import { Badge } from "../components/ui/badge.jsx";

const FEATURES = [
  { icon: Sprout, title: "nav.crop", desc: "landing.f1", to: "/crop-recommendation", tone: "text-emerald-600 bg-emerald-500/10 dark:text-emerald-400" },
  { icon: TrendingUp, title: "nav.yield", desc: "landing.f2", to: "/yield-prediction", tone: "text-sky-600 bg-sky-500/10 dark:text-sky-400" },
  { icon: Stethoscope, title: "nav.health", desc: "landing.f3", to: "/crop-health", tone: "text-amber-600 bg-amber-500/10 dark:text-amber-400" },
  { icon: FlaskConical, title: "nav.fertilizer", desc: "landing.f4", to: "/fertilizer", tone: "text-violet-600 bg-violet-500/10 dark:text-violet-400" },
];

const EXTRA_MODULES = [
  { icon: IndianRupee, title: "nav.profit", desc: "dash.m5", to: "/profit" },
  { icon: Landmark, title: "nav.schemes", desc: "dash.m6", to: "/schemes" },
];

const STEP_ICONS = [UserCheck, SlidersHorizontal, Cpu, Sparkles, Sprout];
const BENEFITS = ["b1", "b2", "b3", "b4", "b5"];

export default function Landing() {
  const { t } = useLang();

  return (
    <PageTransition>
      {/* Hero Banner */}
      <section className="relative overflow-hidden border-b bg-gradient-to-br from-emerald-950 via-emerald-900 to-slate-950 text-white">
        <div
          className="pointer-events-none absolute inset-0 opacity-25"
          style={{
            backgroundImage:
              "radial-gradient(900px 420px at 85% 0%, rgba(74, 222, 128, 0.35), transparent 60%), radial-gradient(600px 400px at 10% 100%, rgba(14, 165, 233, 0.25), transparent 55%)",
          }}
        />
        <div className="relative mx-auto grid max-w-[1320px] gap-10 px-4 py-14 sm:px-6 lg:grid-cols-[1.25fr_1fr] lg:items-center lg:py-20">
          <div className="space-y-5">
            <span className="inline-flex items-center gap-2 rounded-full border border-emerald-400/30 bg-emerald-400/10 px-3.5 py-1 text-xs font-semibold text-emerald-200 backdrop-blur-sm">
              <Layers className="h-3.5 w-3.5" />
              {t("landing.pill")}
            </span>

            <h1 className="text-4xl font-extrabold tracking-tight text-white sm:text-5xl lg:text-6xl">
              GeoYield <span className="text-emerald-400">AI</span>
            </h1>

            <p className="text-lg font-semibold text-emerald-200 sm:text-xl">
              {t("app.tagline")}
            </p>

            <p className="max-w-xl text-sm leading-relaxed text-emerald-100/85 sm:text-base">
              {t("landing.lead")}
            </p>

            <div className="flex flex-wrap items-center gap-3 pt-2">
              <Button asChild size="lg" className="bg-emerald-500 text-slate-950 hover:bg-emerald-400">
                <Link to="/dashboard">
                  {t("landing.getStarted")}
                  <ArrowRight className="h-4 w-4" />
                </Link>
              </Button>
              <Button
                asChild
                size="lg"
                variant="outline"
                className="border-white/25 bg-white/10 text-white hover:bg-white/20 hover:text-white"
              >
                <Link to="/yield-prediction">{t("nav.yield")}</Link>
              </Button>
              <Button
                asChild
                size="lg"
                variant="ghost"
                className="text-emerald-100 hover:bg-white/10 hover:text-white"
              >
                <Link to="/about">{t("landing.aboutBtn")}</Link>
              </Button>
            </div>
          </div>

          {/* Interactive SaaS Telemetry Preview Card */}
          <div className="rounded-3xl border border-white/15 bg-white/[0.07] p-6 shadow-2xl backdrop-blur-md">
            <div className="mb-4 flex items-center justify-between border-b border-white/15 pb-3">
              <div className="flex items-center gap-2 text-xs font-semibold uppercase tracking-wider text-emerald-200">
                <MapPin className="h-4 w-4 text-emerald-400" />
                Live Agritech Decision Pipeline
              </div>
              <span className="rounded-full bg-emerald-500/20 px-2.5 py-0.5 text-[11px] font-semibold text-emerald-300">
                v2.0 Ready
              </span>
            </div>

            <div className="space-y-3 text-sm">
              <div className="flex items-center justify-between rounded-xl border border-white/10 bg-black/20 px-4 py-3">
                <span className="text-emerald-100/80">{t("landing.cardSoil")}</span>
                <span className="font-mono font-semibold text-white">N 90 · P 42 · K 43 · pH 6.5</span>
              </div>
              <div className="flex items-center justify-between rounded-xl border border-white/10 bg-black/20 px-4 py-3">
                <span className="text-emerald-100/80">{t("landing.cardWeather")}</span>
                <span className="font-mono font-semibold text-sky-200">21°C · 82% RH · 203 mm</span>
              </div>
              <div className="py-1 text-center text-xs font-semibold tracking-wide text-emerald-300">
                {t("landing.cardAI")}
              </div>
              <div className="rounded-xl bg-gradient-to-r from-emerald-500 to-green-600 p-4 text-center shadow-lg">
                <div className="text-xs font-semibold uppercase tracking-wider text-emerald-950/80">
                  Decision Output
                </div>
                <div className="mt-1 text-sm font-bold text-slate-950">
                  {t("landing.cardOut")}
                </div>
              </div>
            </div>
          </div>
        </div>
      </section>

      {/* Platform Metrics Strip */}
      <section className="border-b bg-card/70">
        <div className="mx-auto grid max-w-[1320px] grid-cols-2 gap-4 px-4 py-6 sm:px-6 lg:grid-cols-4">
          <div className="space-y-0.5">
            <div className="text-2xl font-extrabold text-primary sm:text-3xl">
              <AnimatedCounter value={22} suffix="+" />
            </div>
            <div className="text-xs font-medium text-muted-foreground">Supported Crop Profiles</div>
          </div>
          <div className="space-y-0.5">
            <div className="text-2xl font-extrabold text-primary sm:text-3xl">
              <AnimatedCounter value={36} />
            </div>
            <div className="text-xs font-medium text-muted-foreground">Indian States &amp; UTs Mapped</div>
          </div>
          <div className="space-y-0.5">
            <div className="text-2xl font-extrabold text-primary sm:text-3xl">
              <AnimatedCounter value={4} />
            </div>
            <div className="text-xs font-medium text-muted-foreground">ML &amp; Diagnostic Engines</div>
          </div>
          <div className="space-y-0.5">
            <div className="text-2xl font-extrabold text-primary sm:text-3xl">
              <AnimatedCounter value={3} />
            </div>
            <div className="text-xs font-medium text-muted-foreground">Languages (EN · हिन्दी · తెలుగు)</div>
          </div>
        </div>
      </section>

      <div className="mx-auto max-w-[1320px] space-y-14 px-4 py-12 sm:px-6">
        {/* Core Capabilities */}
        <section className="space-y-6">
          <div className="flex flex-col justify-between gap-2 sm:flex-row sm:items-end">
            <div>
              <Badge tone="green" className="mb-2">Core Platform</Badge>
              <h2 className="text-2xl font-bold tracking-tight sm:text-3xl">{t("landing.features")}</h2>
            </div>
            <Link to="/dashboard" className="inline-flex items-center gap-1 text-sm font-semibold text-primary hover:underline">
              {t("landing.openDash")} <ArrowRight className="h-4 w-4" />
            </Link>
          </div>

          <StaggerGrid className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
            {FEATURES.map(({ icon: Icon, title, desc, to, tone }) => (
              <StaggerItem key={to}>
                <Link to={to} className="block h-full">
                  <Card className="h-full transition-all hover:border-primary/40 hover:shadow-card">
                    <CardContent className="flex h-full flex-col justify-between p-5">
                      <div>
                        <div className={`mb-4 inline-flex h-11 w-11 items-center justify-center rounded-xl ${tone}`}>
                          <Icon className="h-5 w-5" />
                        </div>
                        <h3 className="text-base font-bold text-foreground">{t(title)}</h3>
                        <p className="mt-1.5 text-sm leading-relaxed text-muted-foreground">{t(desc)}</p>
                      </div>
                      <div className="mt-4 inline-flex items-center gap-1 text-xs font-semibold text-primary">
                        {t("common.open")}
                      </div>
                    </CardContent>
                  </Card>
                </Link>
              </StaggerItem>
            ))}
          </StaggerGrid>

          {/* Profit & Schemes Strip */}
          <div className="grid gap-4 sm:grid-cols-2">
            {EXTRA_MODULES.map(({ icon: Icon, title, desc, to }) => (
              <Link key={to} to={to} className="block">
                <Card className="transition-all hover:border-primary/40 hover:shadow-card">
                  <CardContent className="flex items-center gap-4 p-5">
                    <div className="flex h-11 w-11 shrink-0 items-center justify-center rounded-xl bg-accent text-primary">
                      <Icon className="h-5 w-5" />
                    </div>
                    <div className="min-w-0 flex-1">
                      <h3 className="text-base font-bold text-foreground">{t(title)}</h3>
                      <p className="text-sm text-muted-foreground">{t(desc)}</p>
                    </div>
                    <ArrowRight className="h-4 w-4 shrink-0 text-primary" />
                  </CardContent>
                </Card>
              </Link>
            ))}
          </div>
        </section>

        {/* How It Works */}
        <section className="rounded-3xl border bg-card p-6 shadow-soft sm:p-8">
          <h2 className="mb-6 text-center text-2xl font-bold tracking-tight sm:text-3xl">{t("landing.how")}</h2>
          <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-5">
            {["1", "2", "3", "4", "5"].map((n, idx) => {
              const Icon = STEP_ICONS[idx];
              return (
                <div key={n} className="flex flex-col rounded-2xl border bg-background/70 p-4">
                  <div className="mb-3 flex items-center justify-between">
                    <span className="flex h-8 w-8 items-center justify-center rounded-full bg-primary text-xs font-bold text-primary-foreground">
                      {n}
                    </span>
                    <Icon className="h-4 w-4 text-muted-foreground" />
                  </div>
                  <h4 className="text-sm font-bold text-foreground">{t(`landing.s${n}`)}</h4>
                  <p className="mt-1 text-xs leading-relaxed text-muted-foreground">{t(`landing.s${n}d`)}</p>
                </div>
              );
            })}
          </div>
        </section>

        {/* Benefits + Callout */}
        <section className="grid gap-6 lg:grid-cols-2 lg:items-center">
          <div className="space-y-4">
            <h2 className="text-2xl font-bold tracking-tight sm:text-3xl">{t("landing.benefits")}</h2>
            <ul className="divide-y rounded-2xl border bg-card px-5">
              {BENEFITS.map((b) => (
                <li key={b} className="flex items-center gap-3 py-3.5 text-sm font-medium text-foreground">
                  <CheckCircle2 className="h-4 w-4 shrink-0 text-primary" />
                  <span>{t(`landing.${b}`)}</span>
                </li>
              ))}
            </ul>
          </div>

          <Card className="border-primary/25 bg-gradient-to-br from-emerald-500/10 via-card to-sky-500/10">
            <CardContent className="space-y-4 p-7 sm:p-8">
              <Badge tone="green">Field &amp; Extension Ready</Badge>
              <h3 className="text-2xl font-bold text-foreground">{t("landing.calloutT")}</h3>
              <p className="text-sm leading-relaxed text-muted-foreground">{t("landing.calloutD")}</p>
              <Button asChild size="lg">
                <Link to="/dashboard">
                  {t("landing.openDash")}
                  <ArrowRight className="h-4 w-4" />
                </Link>
              </Button>
            </CardContent>
          </Card>
        </section>
      </div>
    </PageTransition>
  );
}
