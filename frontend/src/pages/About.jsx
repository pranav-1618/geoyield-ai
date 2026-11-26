import { BookOpen, CheckCircle2, Cpu, FlaskConical, Info, Sprout, Stethoscope, TrendingUp, Users } from "lucide-react";
import { PageHeader, Badge } from "../components/ui.jsx";
import { Card, CardContent, CardHeader, CardTitle } from "../components/ui/card.jsx";
import { PageTransition, StaggerGrid, StaggerItem } from "../components/ui/animated.jsx";
import { useLang } from "../i18n/LanguageContext.jsx";

const MODULES = [
  { icon: Sprout, title: "nav.crop", desc: "landing.f1" },
  { icon: TrendingUp, title: "nav.yield", desc: "landing.f2" },
  { icon: Stethoscope, title: "nav.health", desc: "landing.f3" },
  { icon: FlaskConical, title: "nav.fertilizer", desc: "landing.f4" },
];

const TEAM = [
  ["K Shiva Mallesh", "about.leader"],
  ["Ponnoju Srija", "about.member"],
  ["M Pranav", "about.member"],
  ["R Rishitha Rao", "about.member"],
];

const TECH = [
  ["Frontend", "React.js · Tailwind CSS · Recharts · Leaflet · Framer Motion"],
  ["Backend", "Python FastAPI"],
  ["Machine Learning", "Scikit-learn"],
  ["Deep Learning", "TensorFlow / Keras"],
  ["Database", "SQLite"],
  ["Dev tools", "VS Code, Git, GitHub"],
];

const REFS = [
  "Professor Jayashankar Telangana Agricultural University (PJTSAU)",
  "ICAR – Indian Institute of Rice Research",
  "Soil Health Card Scheme, Government of India",
  "Food and Agriculture Organization (FAO)",
  "Scikit-learn and TensorFlow documentation",
];

export default function About() {
  const { t } = useLang();

  return (
    <PageTransition>
      <PageHeader
        icon={<Info className="h-5 w-5" />}
        title={t("about.title")}
        subtitle={t("app.tagline")}
        badge="AAROHAN 2.0"
      />

      <div className="mx-auto max-w-[1320px] space-y-6 px-4 py-6 sm:px-6 sm:py-8">
        <Card>
          <CardHeader>
            <CardTitle>{t("about.intro")}</CardTitle>
          </CardHeader>
          <CardContent>
            <p className="text-sm leading-relaxed text-muted-foreground sm:text-base">{t("about.introText")}</p>
          </CardContent>
        </Card>

        <div className="grid gap-6 lg:grid-cols-2">
          <Card>
            <CardHeader>
              <CardTitle>{t("about.problem")}</CardTitle>
            </CardHeader>
            <CardContent className="space-y-2 text-sm">
              <p className="font-semibold text-foreground">{t("about.problemT")}</p>
              <p className="leading-relaxed text-muted-foreground">{t("about.problemD")}</p>
            </CardContent>
          </Card>

          <Card>
            <CardHeader>
              <CardTitle>{t("about.obj")}</CardTitle>
            </CardHeader>
            <CardContent>
              <ul className="space-y-2.5 text-sm">
                {["o1", "o2", "o3", "o4"].map((k) => (
                  <li key={k} className="flex items-start gap-2.5 text-foreground/90">
                    <CheckCircle2 className="mt-0.5 h-4 w-4 shrink-0 text-primary" />
                    <span>{t("about." + k)}</span>
                  </li>
                ))}
              </ul>
            </CardContent>
          </Card>
        </div>

        <section className="space-y-4 pt-2">
          <h2 className="text-xl font-bold tracking-tight text-foreground">{t("about.modules")}</h2>
          <StaggerGrid className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
            {MODULES.map(({ icon: Icon, title, desc }) => (
              <StaggerItem key={title}>
                <Card className="h-full">
                  <CardContent className="space-y-2.5 p-5">
                    <div className="flex h-10 w-10 items-center justify-center rounded-xl bg-accent text-primary">
                      <Icon className="h-5 w-5" />
                    </div>
                    <h3 className="text-base font-bold text-foreground">{t(title)}</h3>
                    <p className="text-xs leading-relaxed text-muted-foreground">{t(desc)}</p>
                  </CardContent>
                </Card>
              </StaggerItem>
            ))}
          </StaggerGrid>
        </section>

        <div className="grid gap-6 lg:grid-cols-2">
          <Card>
            <CardHeader>
              <CardTitle className="flex items-center gap-2">
                <Cpu className="h-4 w-4 text-primary" />
                {t("about.tech")}
              </CardTitle>
            </CardHeader>
            <CardContent className="divide-y">
              {TECH.map(([k, val]) => (
                <div key={k} className="flex items-center justify-between gap-4 py-2.5 text-sm first:pt-0 last:pb-0">
                  <span className="text-muted-foreground">{k}</span>
                  <b className="text-right font-semibold text-foreground">{val}</b>
                </div>
              ))}
            </CardContent>
          </Card>

          <Card>
            <CardHeader>
              <CardTitle className="flex items-center gap-2">
                <Users className="h-4 w-4 text-primary" />
                {t("about.team")}
              </CardTitle>
            </CardHeader>
            <CardContent className="space-y-3">
              <p className="text-xs text-muted-foreground">{t("about.teamSub")}</p>
              <div className="divide-y">
                {TEAM.map(([n, r]) => (
                  <div key={n} className="flex items-center justify-between py-2.5 text-sm first:pt-0 last:pb-0">
                    <b className="font-semibold text-foreground">{n}</b>
                    <Badge tone={r === "about.leader" ? "green" : "gray"}>{t(r)}</Badge>
                  </div>
                ))}
              </div>
            </CardContent>
          </Card>
        </div>

        <Card>
          <CardHeader>
            <CardTitle className="flex items-center gap-2">
              <BookOpen className="h-4 w-4 text-primary" />
              {t("about.refs")}
            </CardTitle>
          </CardHeader>
          <CardContent>
            <ul className="space-y-2 text-sm text-muted-foreground">
              {REFS.map((r) => (
                <li key={r} className="flex items-center gap-2">
                  <span className="h-1.5 w-1.5 rounded-full bg-primary" />
                  <span>{r}</span>
                </li>
              ))}
            </ul>
          </CardContent>
        </Card>
      </div>
    </PageTransition>
  );
}
