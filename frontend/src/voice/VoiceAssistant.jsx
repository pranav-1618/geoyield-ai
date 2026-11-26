import { useEffect, useRef, useState } from "react";
import { useLocation, useNavigate } from "react-router-dom";
import {
  AlertCircle,
  CheckCircle2,
  Loader2,
  Mic,
  MicOff,
  RotateCcw,
  Send,
  Sparkles,
  Square,
  Trash2,
  Volume2,
  VolumeX,
  X,
} from "lucide-react";
import { api } from "../services/api.js";
import { useLang } from "../i18n/LanguageContext.jsx";
import { speakAny, stopSpeaking } from "./speech.js";
import {
  createBackendAudioProvider,
  createWebSpeechProvider,
  isWebSpeechSupported,
} from "./sttProvider.js";
import { useVoice } from "./VoiceContext.jsx";
import { Button } from "../components/ui/button.jsx";
import { Input } from "../components/ui/input.jsx";
import { Badge } from "../components/ui/badge.jsx";

const STATE_LABELS = {
  IDLE: { en: "Tap and speak.", te: "మాట్లాడటానికి మైక్ నొక్కండి.", hi: "बोलने के लिए माइक दबाएँ।" },
  LISTENING: { en: "Listening to your request...", te: "మీ మాట వింటున్నాను...", hi: "आपकी बात सुन रहा हूँ..." },
  TRANSCRIBING: { en: "Converting your speech into text...", te: "మాటను టెక్స్ట్‌గా మారుస్తున్నాను...", hi: "आवाज़ को टेक्स्ट में बदल रहा हूँ..." },
  UNDERSTANDING: { en: "Understanding your request...", te: "మీ అభ్యర్థనను అర్థం చేసుకుంటున్నాను...", hi: "आपका अनुरोध समझ रहा हूँ..." },
  EXECUTING: { en: "Updating your farm details...", te: "మీ పొలం వివరాలను అప్‌డేట్ చేస్తున్నాను...", hi: "आपके खेत का विवरण अपडेट कर रहा हूँ..." },
  SPEAKING: { en: "Preparing your response...", te: "సమాధానం వినిపిస్తున్నాను...", hi: "उत्तर तैयार कर रहा हूँ..." },
  SUCCESS: { en: "Your request has been completed.", te: "మీ అభ్యర్థన పూర్తయింది.", hi: "आपका अनुरोध पूरा हो गया है।" },
  ERROR: { en: "Please review the issue below.", te: "దయచేసి క్రింది సమస్యను చూడండి.", hi: "कृपया नीचे दी गई समस्या देखें।" },
};

function makeSessionId() {
  return `gy-${Date.now()}-${Math.random().toString(36).slice(2, 8)}`;
}

export default function VoiceAssistant() {
  const { t, lang, setLang } = useLang();
  const { speechText, formSnapshot, resultSnapshot, queuePageActions } = useVoice();
  const navigate = useNavigate();
  const location = useLocation();

  const [open, setOpen] = useState(false);
  const [status, setStatus] = useState("IDLE");
  const [interimText, setInterimText] = useState("");
  const [recognizedText, setRecognizedText] = useState("");
  const [confidence, setConfidence] = useState(null);
  const [textInput, setTextInput] = useState("");
  const [messages, setMessages] = useState([]);
  const [errorMsg, setErrorMsg] = useState("");
  const [micDenied, setMicDenied] = useState(false);
  const [speechRate, setSpeechRate] = useState(1.0);
  const [speaking, setSpeaking] = useState(false);
  const [autoSpeak, setAutoSpeak] = useState(true);
  const [pendingConfirm, setPendingConfirm] = useState(null);
  const [lastMeta, setLastMeta] = useState(null);
  const [caps, setCaps] = useState(null);
  const [sttMode, setSttMode] = useState("web_speech"); // "web_speech" | "backend_whisper"

  const sessionIdRef = useRef(makeSessionId());
  const sttRef = useRef(null);
  const scrollRef = useRef(null);
  const lastReplyRef = useRef({ summary: "", detail: "", lang: "en" });

  useEffect(() => {
    if (open && !caps) {
      api.assistantCapabilities().then(setCaps).catch(() => {});
    }
  }, [open, caps]);

  useEffect(() => {
    scrollRef.current?.scrollTo({ top: scrollRef.current.scrollHeight, behavior: "smooth" });
  }, [messages, open, status]);

  const statusText = STATE_LABELS[status]?.[lang] || STATE_LABELS[status]?.en || "";

  async function speakTextNow(txt, targetLang = lang) {
    if (!txt) return;
    setSpeaking(true);
    setStatus("SPEAKING");
    const r = await speakAny(
      txt,
      targetLang,
      () => {
        setSpeaking(false);
        setStatus((prev) => (prev === "SPEAKING" ? "SUCCESS" : prev));
      },
      { rate: speechRate }
    );
    if (r === "failed") {
      setSpeaking(false);
      setErrorMsg("Speech playback is unavailable on this browser/offline connection, but the full answer is displayed above.");
      setStatus("ERROR");
    }
  }

  async function executeActions(actions = [], targetLang = lang) {
    if (!actions.length) return;
    setStatus("EXECUTING");
    let destPath = location.pathname;
    const pageActs = [];

    for (const act of actions) {
      if (act.type === "set_language" && act.lang) {
        setLang(act.lang);
      } else if (act.type === "navigate" && act.path) {
        destPath = act.path;
        navigate(act.path);
      } else if (act.type === "navigate_back") {
        navigate(-1);
      } else if (act.type === "reset_form") {
        window.dispatchEvent(new CustomEvent("geoyield:reset"));
      } else if (act.type === "stop_speaking") {
        stopSpeaking();
        setSpeaking(false);
      } else if (act.type === "clear_conversation") {
        setMessages([]);
        setRecognizedText("");
      } else if (["fill_form", "apply_result", "submit_form"].includes(act.type)) {
        pageActs.push(act);
      }
    }

    if (pageActs.length) {
      queuePageActions(destPath, pageActs);
    }

    const readAct = actions.find((a) => a.type === "speak_summary" || a.type === "repeat_answer");
    if (readAct) {
      const toSpeak = speechText || lastReplyRef.current.summary;
      if (toSpeak) await speakTextNow(toSpeak, targetLang);
    }
  }

  async function sendUtterance(rawText) {
    const text = (rawText || "").trim();
    if (!text) return;
    setErrorMsg("");
    setStatus("UNDERSTANDING");
    setMessages((prev) => [...prev, { role: "user", text, lang }]);

    try {
      const res = await api.assistantConverse({
        session_id: sessionIdRef.current,
        transcript: text,
        ui_lang: lang,
        current_route: location.pathname,
        current_form_state: formSnapshot || {},
        current_results: resultSnapshot || {},
      });

      const activeLang = res.detected_language || lang;
      setLastMeta({
        intent: res.intent,
        secondary: res.secondary_intents,
        entities: res.extracted_entities,
        followup: res.followup_question,
      });
      setPendingConfirm(res.requires_confirmation ? res.confirmation_prompt : null);
      lastReplyRef.current = {
        summary: res.speech_summary || res.reply_text,
        detail: res.detailed_explanation || res.reply_text,
        lang: activeLang,
      };

      setMessages((prev) => [
        ...prev,
        {
          role: "assistant",
          text: res.reply_text,
          detail: res.detailed_explanation,
          lang: activeLang,
          intent: res.intent,
          entities: res.extracted_entities,
          actions: res.actions,
        },
      ]);

      await executeActions(res.actions || [], activeLang);

      const hasStop = (res.actions || []).some((a) => a.type === "stop_speaking");
      const hasRead = (res.actions || []).some((a) => a.type === "speak_summary" || a.type === "repeat_answer");
      if (autoSpeak && !hasStop && !hasRead && res.speech_summary) {
        await speakTextNow(res.speech_summary, activeLang);
      } else if (!hasRead) {
        setStatus("SUCCESS");
      }
    } catch (err) {
      const msg = err?.message || "Assistant could not reach backend service.";
      setErrorMsg(msg);
      setStatus("ERROR");
      setMessages((prev) => [...prev, { role: "assistant", text: msg, error: true, lang }]);
    }
  }

  function startListening() {
    stopSpeaking();
    setSpeaking(false);
    setErrorMsg("");
    setMicDenied(false);
    setInterimText("");
    setConfidence(null);

    if (sttMode === "backend_whisper") {
      const prov = createBackendAudioProvider({
        lang,
        onStart: () => setStatus("LISTENING"),
        onTranscribed: () => setStatus("TRANSCRIBING"),
        onFinal: ({ text }) => {
          setRecognizedText(text);
          sendUtterance(text);
        },
        onError: (e) => {
          if (e.code === "permission-denied") setMicDenied(true);
          setErrorMsg(e.message);
          setStatus("ERROR");
        },
        onEnd: () => {
          setStatus((s) => (s === "LISTENING" ? "IDLE" : s));
        },
      });
      sttRef.current = prov;
      prov.start();
      return;
    }

    if (!isWebSpeechSupported()) {
      setErrorMsg("Browser speech recognition is unsupported here. Type your question or farm details below.");
      setStatus("ERROR");
      return;
    }

    const prov = createWebSpeechProvider({
      lang,
      onStart: () => setStatus("LISTENING"),
      onInterim: (txt) => {
        setInterimText(txt);
        setStatus("TRANSCRIBING");
      },
      onFinal: ({ text, confidence: conf }) => {
        setInterimText("");
        setRecognizedText(text);
        setConfidence(conf);
        sendUtterance(text);
      },
      onError: (e) => {
        if (e.code === "aborted") {
          setStatus("IDLE");
          return;
        }
        if (e.code === "permission-denied") setMicDenied(true);
        setErrorMsg(e.message);
        setStatus("ERROR");
      },
      onEnd: () => {
        setStatus((s) => (s === "LISTENING" || s === "TRANSCRIBING" ? "IDLE" : s));
      },
    });
    sttRef.current = prov;
    prov.start();
  }

  function stopListening() {
    sttRef.current?.stop?.();
    setStatus("IDLE");
  }

  async function clearConversation() {
    stopSpeaking();
    setSpeaking(false);
    setMessages([]);
    setRecognizedText("");
    setInterimText("");
    setErrorMsg("");
    setPendingConfirm(null);
    setLastMeta(null);
    setStatus("IDLE");
    const oldId = sessionIdRef.current;
    sessionIdRef.current = makeSessionId();
    try {
      await api.assistantClearSession(oldId);
    } catch {
      /* ignore */
    }
  }

  function submitTyped(e) {
    e.preventDefault();
    if (!textInput.trim()) return;
    const msg = textInput.trim();
    setTextInput("");
    setRecognizedText(msg);
    sendUtterance(msg);
  }

  const isListening = status === "LISTENING" || status === "TRANSCRIBING";
  const isBusy = status === "UNDERSTANDING" || status === "EXECUTING";

  return (
    <>
      <button
        type="button"
        onClick={() => setOpen((o) => !o)}
        aria-label={t("voice.title")}
        className={`fixed bottom-5 right-5 z-[75] flex h-14 w-14 items-center justify-center rounded-full p-3.5 text-white shadow-xl transition-transform hover:scale-105 ${
          isListening ? "animate-pulse bg-destructive" : "bg-primary hover:bg-primary/90"
        }`}
      >
        {isListening ? <MicOff className="h-6 w-6" /> : <Mic className="h-6 w-6" />}
      </button>

      {open && (
        <div
          className="fixed bottom-20 right-4 sm:right-5 z-[75] flex max-h-[82vh] w-[min(430px,calc(100vw-2rem))] flex-col overflow-hidden rounded-2xl border bg-card shadow-2xl"
          role="dialog"
          aria-label="GeoYield Universal Conversational AI Assistant"
        >
          {/* Header */}
          <div className="flex items-center justify-between border-b bg-gradient-to-r from-emerald-950 via-emerald-900 to-teal-900 px-4 py-3 text-white">
            <div className="flex items-center gap-2">
              <Sparkles className="h-4 w-4 text-emerald-300" />
              <div>
                <h3 className="text-sm font-bold leading-tight">GeoYield AI Voice Assistant</h3>
                <p className="text-[11px] text-emerald-200/80">
                  {caps?.llm_configured ? `LLM (${caps.llm_provider}) + Agronomic NLU` : "Multilingual NLU · EN / తెలుగు / हिन्दी"}
                </p>
              </div>
            </div>
            <div className="flex items-center gap-1">
              <button
                type="button"
                onClick={clearConversation}
                title="Clear conversation"
                className="rounded-lg p-1.5 text-emerald-200 hover:bg-white/10"
              >
                <Trash2 className="h-4 w-4" />
              </button>
              <button
                type="button"
                onClick={() => {
                  sttRef.current?.abort?.();
                  stopSpeaking();
                  setOpen(false);
                }}
                aria-label="Close voice assistant"
                className="rounded-lg p-1.5 text-emerald-200 hover:bg-white/10"
              >
                <X className="h-4 w-4" />
              </button>
            </div>
          </div>

          {/* Language, STT Provider & Playback Controls */}
          <div className="flex flex-wrap items-center justify-between gap-2 border-b bg-muted/30 px-3 py-2 text-[11px]">
            <div className="flex items-center gap-1">
              {[
                ["en", "EN"],
                ["te", "తెలుగు"],
                ["hi", "हिन्दी"],
              ].map(([code, lbl]) => (
                <button
                  key={code}
                  type="button"
                  onClick={() => setLang(code)}
                  className={`rounded-md px-2 py-0.5 font-semibold transition ${
                    lang === code ? "bg-primary text-primary-foreground" : "bg-background text-muted-foreground hover:text-foreground"
                  }`}
                >
                  {lbl}
                </button>
              ))}
            </div>
            <div className="flex items-center gap-1.5">
              {caps?.external_stt_configured && (
                <select
                  value={sttMode}
                  onChange={(e) => setSttMode(e.target.value)}
                  className="rounded border bg-background px-1.5 py-0.5 text-[11px]"
                  aria-label="Speech provider"
                >
                  <option value="web_speech">Browser Mic</option>
                  <option value="backend_whisper">Whisper STT</option>
                </select>
              )}
              <select
                value={speechRate}
                onChange={(e) => setSpeechRate(Number(e.target.value))}
                className="rounded border bg-background px-1.5 py-0.5 text-[11px]"
                aria-label="Speech speed"
              >
                <option value={0.85}>0.85x</option>
                <option value={1}>1.0x</option>
                <option value={1.2}>1.2x</option>
              </select>
              <button
                type="button"
                onClick={() => setAutoSpeak((v) => !v)}
                className={`rounded border px-1.5 py-0.5 font-medium ${autoSpeak ? "bg-emerald-500/15 text-emerald-700 dark:text-emerald-300" : "text-muted-foreground"}`}
                title="Toggle auto-speak replies"
              >
                {autoSpeak ? "Auto-TTS On" : "Auto-TTS Off"}
              </button>
            </div>
          </div>

          {/* Live Status Banner */}
          <div className="flex items-center justify-between border-b px-3.5 py-1.5 text-xs bg-background">
            <span className="flex items-center gap-1.5 font-medium text-foreground">
              {isBusy && <Loader2 className="h-3.5 w-3.5 animate-spin text-primary" />}
              {status === "SUCCESS" && <CheckCircle2 className="h-3.5 w-3.5 text-emerald-600" />}
              {status === "ERROR" && <AlertCircle className="h-3.5 w-3.5 text-destructive" />}
              {statusText}
            </span>
            {confidence !== null && (
              <span className="text-[10px] text-muted-foreground tabular-nums">STT {(confidence * 100).toFixed(0)}%</span>
            )}
          </div>

          {/* Conversation History */}
          <div ref={scrollRef} className="flex-1 space-y-2.5 overflow-y-auto p-3.5 text-xs min-h-[190px] max-h-[300px]">
            {messages.length === 0 && (
              <div className="rounded-xl border border-dashed bg-muted/20 p-3 text-muted-foreground space-y-1.5">
                <p className="font-semibold text-foreground">Speak naturally or type in English, Telugu, or Hindi.</p>
                <p>
                  Describe your district, soil type, acres, water availability, or ask farming questions — I fill forms, run real GeoYield analyses, explain results, and remember context across turns.
                </p>
              </div>
            )}

            {messages.map((m, idx) => (
              <div key={idx} className={`flex flex-col ${m.role === "user" ? "items-end" : "items-start"}`}>
                <div
                  className={`max-w-[90%] rounded-xl px-3 py-2 leading-relaxed ${
                    m.role === "user"
                      ? "bg-primary text-primary-foreground"
                      : m.error
                        ? "border border-red-500/30 bg-red-500/10 text-red-800 dark:text-red-200"
                        : "border bg-secondary/50 text-foreground"
                  }`}
                >
                  {m.text}
                </div>
                {m.role === "assistant" && m.entities && Object.keys(m.entities).length > 0 && (
                  <div className="mt-1 flex flex-wrap gap-1">
                    {Object.entries(m.entities)
                      .filter(([k]) => k !== "crops")
                      .slice(0, 6)
                      .map(([k, val]) => (
                        <Badge key={k} tone="gray" className="text-[10px]">
                          {k}: {String(val)}
                        </Badge>
                      ))}
                  </div>
                )}
              </div>
            ))}

            {(interimText || recognizedText) && (
              <div className="rounded-lg border bg-muted/30 px-2.5 py-1.5 text-[11px] text-muted-foreground">
                <b>{interimText ? "Live transcript:" : "Recognized:"}</b> {interimText || recognizedText}
              </div>
            )}

            {pendingConfirm && (
              <div className="rounded-xl border border-amber-500/40 bg-amber-500/10 p-2.5 space-y-2">
                <p className="font-semibold text-amber-900 dark:text-amber-200">{pendingConfirm}</p>
                <div className="flex gap-2">
                  <Button type="button" size="sm" variant="destructive" onClick={() => sendUtterance("Yes, confirm")}>
                    Confirm
                  </Button>
                  <Button type="button" size="sm" variant="outline" onClick={() => sendUtterance("No, cancel")}>
                    Cancel
                  </Button>
                </div>
              </div>
            )}

            {errorMsg && (
              <div className="rounded-xl border border-red-500/30 bg-red-500/10 p-2.5 text-[11px] text-red-700 dark:text-red-300 space-y-1">
                <div>{errorMsg}</div>
                {micDenied && (
                  <div className="text-muted-foreground">
                    Tip: Click the camera/mic icon in your browser address bar, select <b>Allow</b> for microphone, and retry — or type below.
                  </div>
                )}
              </div>
            )}
          </div>

          {/* Action / Audio Controls */}
          <div className="border-t bg-muted/20 p-3 space-y-2.5">
            <div className="flex items-center gap-2">
              <Button
                type="button"
                size="lg"
                variant={isListening ? "destructive" : "default"}
                className="flex-1 font-semibold"
                disabled={isBusy}
                onClick={isListening ? stopListening : startListening}
              >
                {isListening ? <MicOff className="h-4 w-4" /> : <Mic className="h-4 w-4" />}
                {isListening ? "Stop Listening" : sttMode === "backend_whisper" ? "Record & Transcribe" : "Tap & Speak"}
              </Button>
              {speaking ? (
                <Button type="button" size="icon" variant="outline" onClick={() => { stopSpeaking(); setSpeaking(false); setStatus("IDLE"); }} title="Stop speaking">
                  <VolumeX className="h-4 w-4 text-destructive" />
                </Button>
              ) : (
                <Button
                  type="button"
                  size="icon"
                  variant="outline"
                  onClick={() => speakTextNow(speechText || lastReplyRef.current.summary, lastReplyRef.current.lang)}
                  disabled={!speechText && !lastReplyRef.current.summary}
                  title="Read / Repeat response"
                >
                  <Volume2 className="h-4 w-4" />
                </Button>
              )}
              {lastReplyRef.current.detail && lastReplyRef.current.detail !== lastReplyRef.current.summary && (
                <Button
                  type="button"
                  size="sm"
                  variant="outline"
                  onClick={() => speakTextNow(lastReplyRef.current.detail, lastReplyRef.current.lang)}
                  title="Detailed audio explanation"
                >
                  Details
                </Button>
              )}
              {lastMeta && errorMsg && (
                <Button type="button" size="icon" variant="outline" onClick={() => sendUtterance(recognizedText)} title="Retry last request">
                  <RotateCcw className="h-4 w-4" />
                </Button>
              )}
            </div>

            {/* Text Fallback Always Available */}
            <form onSubmit={submitTyped} className="flex gap-2">
              <Input
                value={textInput}
                onChange={(e) => setTextInput(e.target.value)}
                placeholder="Type in English, Telugu, or Hindi..."
                className="flex-1 h-9 text-xs"
                disabled={isBusy}
              />
              <Button type="submit" size="sm" variant="secondary" disabled={isBusy || !textInput.trim()} aria-label="Send message">
                <Send className="h-3.5 w-3.5" />
              </Button>
            </form>
          </div>
        </div>
      )}
    </>
  );
}
