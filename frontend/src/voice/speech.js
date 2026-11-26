// Text-to-speech helpers: browser voice (Web Speech API) with backend gTTS fallback,
// adjustable speech rate, and clean text formatting so tables/symbols are never read awkwardly.
import { ttsBlob } from "../services/api.js";

export const LOCALE = { en: "en-IN", hi: "hi-IN", te: "te-IN" };

export const ttsSupported = () => typeof window !== "undefined" && "speechSynthesis" in window;

export function sanitizeForSpeech(text = "") {
  return String(text)
    .replace(/[*_`#>|]/g, " ")
    .replace(/₹/g, "rupees ")
    .replace(/°C/g, " degrees Celsius")
    .replace(/\s+/g, " ")
    .trim();
}

function pickVoice(lang) {
  const voices = window.speechSynthesis.getVoices();
  const want = (LOCALE[lang] || "en-IN").toLowerCase();
  const v =
    voices.find((x) => x.lang.toLowerCase().replace("_", "-") === want) ||
    voices.find((x) => x.lang.toLowerCase().startsWith(lang));
  return { voice: v, loaded: voices.length > 0 };
}

/** returns "ok" | "novoice" | "unsupported" */
export function speak(text, lang = "en", onEnd, { rate = 1.0 } = {}) {
  if (!ttsSupported()) return "unsupported";
  const clean = sanitizeForSpeech(text);
  if (!clean) return "ok";
  const synth = window.speechSynthesis;
  synth.cancel();
  const { voice, loaded } = pickVoice(lang);
  if (!voice && loaded && lang !== "en") return "novoice";
  const u = new SpeechSynthesisUtterance(clean);
  if (voice) u.voice = voice;
  u.lang = LOCALE[lang] || "en-IN";
  u.rate = Math.min(1.5, Math.max(0.7, Number(rate) || 1.0));
  u.onend = () => onEnd && onEnd();
  u.onerror = () => onEnd && onEnd();
  synth.speak(u);
  return "ok";
}

let audio = null;
export const stopSpeaking = () => {
  if (ttsSupported()) window.speechSynthesis.cancel();
  if (audio) {
    audio.pause();
    audio = null;
  }
};

/** Browser voice first; falls back to backend gTTS MP3 if PC lacks Telugu/Hindi voice. Returns "ok" | "remote" | "failed" */
export async function speakAny(text, lang = "en", onEnd, { rate = 1.0 } = {}) {
  const clean = sanitizeForSpeech(text);
  if (!clean) {
    onEnd?.();
    return "ok";
  }
  const r = speak(clean, lang, onEnd, { rate });
  if (r === "ok") return "ok";
  try {
    const blob = await ttsBlob(clean.slice(0, 950), lang);
    stopSpeaking();
    audio = new Audio(URL.createObjectURL(blob));
    audio.playbackRate = Math.min(1.5, Math.max(0.7, Number(rate) || 1.0));
    audio.onended = () => onEnd && onEnd();
    audio.onerror = () => onEnd && onEnd();
    await audio.play();
    return "remote";
  } catch {
    onEnd?.();
    return "failed";
  }
}
