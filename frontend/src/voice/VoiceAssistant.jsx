import { useEffect, useRef, useState } from "react";
import { useNavigate } from "react-router-dom";
import { Mic, MicOff, Volume2, X } from "lucide-react";
import { useLang } from "../i18n/LanguageContext.jsx";
import { LOCALE, speakAny, stopSpeaking } from "./speech.js";
import { parseCommand, NAV_KEY, FIELD_LABEL } from "./parser.js";
import { useVoice } from "./VoiceContext.jsx";
import { Button } from "../components/ui/button.jsx";

const SR = typeof window !== "undefined" ? window.SpeechRecognition || window.webkitSpeechRecognition : null;

export default function VoiceAssistant() {
  const { t, lang, setLang } = useLang();
  const { speechText } = useVoice();
  const navigate = useNavigate();
  const [open, setOpen] = useState(false);
  const [listening, setListening] = useState(false);
  const [heard, setHeard] = useState("");
  const [reply, setReply] = useState("");
  const [error, setError] = useState(false);
  const rec = useRef(null);
  const textRef = useRef(speechText);
  useEffect(() => {
    textRef.current = speechText;
  }, [speechText]);

  function say(msg, bad = false) {
    setReply(msg);
    setError(bad);
  }

  async function readResult() {
    if (!textRef.current) return say(t("voice.noresult"), true);
    say(t("voice.readBtn"));
    const r = await speakAny(textRef.current, lang);
    if (r === "failed") say(t("common.voiceFail"), true);
  }

  function handle(text) {
    const cmd = parseCommand(text);
    switch (cmd.intent) {
      case "lang":
        setLang(cmd.lang);
        say(t("voice.lang"));
        break;
      case "read":
        readResult();
        break;
      case "reset":
        window.dispatchEvent(new CustomEvent("geoyield:reset"));
        say(t("voice.cleared"));
        break;
      case "submit": {
        const btn = document.querySelector('form button[type="submit"]:not(:disabled), form button.btn.primary:not(:disabled)');
        if (btn) {
          btn.click();
          say(t("voice.submitted"));
        } else say(t("voice.nofields"), true);
        break;
      }
      case "fill": {
        const detail = { fields: cmd.fields, applied: [] };
        window.dispatchEvent(new CustomEvent("geoyield:fill", { detail }));
        if (detail.applied.length) {
          say(
            t("voice.filled", {
              n: detail.applied.length,
              list: detail.applied.map((k) => `${FIELD_LABEL[k]}=${cmd.fields[k]}`).join(", "),
            })
          );
        } else {
          say(t("voice.nofields"), true);
        }
        break;
      }
      case "navigate":
        navigate(cmd.path);
        say(t("voice.opened", { page: t(NAV_KEY[cmd.path]) }));
        break;
      default:
        say(t("voice.unknown"), true);
    }
  }

  function start() {
    if (!SR) return say(t("voice.nosupport"), true);
    stopSpeaking();
    const r = new SR();
    r.lang = LOCALE[lang];
    r.interimResults = false;
    r.maxAlternatives = 1;
    r.continuous = false;
    r.onstart = () => {
      setListening(true);
      setHeard("");
      say("");
    };
    r.onresult = (e) => {
      const text = e.results[0][0].transcript;
      setHeard(text);
      handle(text);
    };
    r.onerror = (e) =>
      say(e.error === "not-allowed" || e.error === "service-not-allowed" ? t("voice.denied") : t("voice.nospeech"), true);
    r.onend = () => setListening(false);
    rec.current = r;
    try {
      r.start();
    } catch {
      /* already running */
    }
  }

  function stop() {
    try {
      rec.current?.stop();
    } catch {
      /* ignore */
    }
    setListening(false);
  }

  return (
    <>
      <button
        type="button"
        onClick={() => setOpen(!open)}
        aria-label={t("voice.title")}
        className={`fixed bottom-5 right-5 z-[75] flex h-14 w-14 items-center justify-center rounded-full p-3.5 text-white shadow-lg transition-transform hover:scale-105 ${
          listening ? "animate-pulse bg-destructive" : "bg-primary hover:bg-primary/90"
        }`}
      >
        {listening ? <MicOff className="h-6 w-6" /> : <Mic className="h-6 w-6" />}
      </button>

      {open && (
        <div
          className="fixed bottom-20 right-5 z-[75] max-h-[75vh] w-[min(360px,calc(100vw-2.5rem))] overflow-y-auto rounded-2xl border bg-card p-5 shadow-2xl"
          role="dialog"
          aria-label={t("voice.title")}
        >
          <div className="mb-3 flex items-center justify-between">
            <h3 className="flex items-center gap-2 text-base font-bold text-foreground">
              <Mic className="h-4 w-4 text-primary" />
              {t("voice.title")}
            </h3>
            <button
              type="button"
              onClick={() => {
                stop();
                setOpen(false);
              }}
              className="rounded-lg p-1 text-muted-foreground hover:bg-accent"
              aria-label="Close voice assistant"
            >
              <X className="h-4 w-4" />
            </button>
          </div>

          <div className="space-y-3">
            <Button
              type="button"
              variant={listening ? "destructive" : "default"}
              className="w-full"
              onClick={listening ? stop : start}
            >
              {listening ? <MicOff className="h-4 w-4" /> : <Mic className="h-4 w-4" />}
              {listening ? t("voice.listening") : t("voice.tap")}
            </Button>

            {heard && (
              <p className="rounded-lg bg-secondary/60 px-3 py-2 text-xs">
                <b>{t("voice.heard")}</b> {heard}
              </p>
            )}
            {reply && (
              <p className={`text-xs font-medium ${error ? "text-destructive" : "text-primary"}`}>
                {reply}
              </p>
            )}

            <Button type="button" variant="outline" size="sm" className="w-full" onClick={readResult}>
              <Volume2 className="h-4 w-4" />
              {t("voice.readBtn")}
            </Button>

            <div className="pt-1">
              <h4 className="text-xs font-semibold uppercase tracking-wide text-muted-foreground">
                {t("voice.help")}
              </h4>
              <ul className="mt-1.5 space-y-1 text-xs text-muted-foreground">
                {["c1", "c2", "c3", "c4", "c5"].map((k) => (
                  <li key={k}>• {t("voice." + k)}</li>
                ))}
              </ul>
              <p className="mt-2.5 text-[11px] leading-relaxed text-muted-foreground/80">
                {t("voice.note")}
              </p>
            </div>
          </div>
        </div>
      )}
    </>
  );
}
