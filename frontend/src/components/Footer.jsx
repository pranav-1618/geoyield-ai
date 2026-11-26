import { useLang } from "../i18n/LanguageContext.jsx";

export default function Footer() {
  const { t } = useLang();
  return (
    <footer className="mt-auto border-t bg-card/60 py-6 text-center text-sm">
      <div className="mx-auto max-w-[1320px] space-y-1 px-4 sm:px-6">
        <div className="font-semibold text-foreground">
          GeoYield <span className="text-primary">AI</span> — {t("app.tagline")}
        </div>
        <div className="text-xs text-muted-foreground">{t("footer.team")}</div>
        <div className="text-xs text-muted-foreground/80">{t("footer.note")}</div>
      </div>
    </footer>
  );
}
