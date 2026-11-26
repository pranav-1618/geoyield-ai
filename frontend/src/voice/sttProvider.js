/**
 * Configurable Speech-to-Text (STT) Provider Abstraction.
 *
 * Supports:
 * 1. `WebSpeechSTTProvider`: Browser Web Speech API with live interim results,
 *    confidence tracking, silence timeout, permission checks, and structured errors.
 * 2. `BackendAudioSTTProvider`: MediaRecorder capture uploaded to `/api/assistant/transcribe`
 *    when an external server-side STT provider (e.g. Whisper API) is configured.
 */
import { api } from "../services/api.js";
import { LOCALE } from "./speech.js";

export function isWebSpeechSupported() {
  return typeof window !== "undefined" && Boolean(window.SpeechRecognition || window.webkitSpeechRecognition);
}

export function isMediaRecorderSupported() {
  return typeof window !== "undefined" && Boolean(navigator?.mediaDevices?.getUserMedia && window.MediaRecorder);
}

export function createWebSpeechProvider({
  lang = "en",
  silenceTimeoutMs = 12000,
  onStart,
  onInterim,
  onFinal,
  onError,
  onEnd,
}) {
  const SR = typeof window !== "undefined" ? window.SpeechRecognition || window.webkitSpeechRecognition : null;
  if (!SR) {
    return {
      provider: "web_speech",
      supported: false,
      start: () => onError?.({ code: "unsupported", message: "Browser Web Speech API is not supported here. Use text input below or configure backend Whisper STT." }),
      stop: () => {},
      abort: () => {},
    };
  }

  let recognition = null;
  let timer = null;
  let settled = false;

  const clearTimer = () => {
    if (timer) {
      clearTimeout(timer);
      timer = null;
    }
  };

  return {
    provider: "web_speech",
    supported: true,
    start() {
      settled = false;
      const r = new SR();
      r.lang = LOCALE[lang] || "en-IN";
      r.interimResults = true;
      r.maxAlternatives = 3;
      r.continuous = false;

      r.onstart = () => {
        clearTimer();
        timer = setTimeout(() => {
          if (!settled) {
            try {
              r.stop();
            } catch {
              /* ignore */
            }
            onError?.({ code: "timeout", message: "No speech detected before timeout. Tap the microphone and speak again." });
          }
        }, silenceTimeoutMs);
        onStart?.();
      };

      r.onresult = (e) => {
        clearTimer();
        let interim = "";
        let finalText = "";
        let confidence = null;
        for (let i = e.resultIndex; i < e.results.length; i += 1) {
          const res = e.results[i];
          const tr = res[0]?.transcript || "";
          if (res.isFinal) {
            finalText += tr;
            if (typeof res[0]?.confidence === "number") confidence = res[0].confidence;
          } else {
            interim += tr;
          }
        }
        if (interim) onInterim?.(interim.trim());
        if (finalText.trim()) {
          settled = true;
          onFinal?.({ text: finalText.trim(), confidence, provider: "web_speech" });
        }
      };

      r.onerror = (e) => {
        clearTimer();
        if (settled) return;
        const errCode = e?.error || "unknown";
        const map = {
          "not-allowed": { code: "permission-denied", message: "Microphone permission was denied. Allow microphone access in your browser address bar or type below." },
          "service-not-allowed": { code: "permission-denied", message: "Microphone speech service is blocked in this browser context. Use text input below." },
          "audio-capture": { code: "no-microphone", message: "No working microphone was detected. Check your device audio settings or type below." },
          "no-speech": { code: "no-speech", message: "Did not catch any speech (too quiet or background noise). Try speaking closer to the mic or type below." },
          network: { code: "network", message: "Speech recognition network connection failed. Check internet or type your request below." },
          aborted: { code: "aborted", message: "Listening cancelled." },
        };
        onError?.(map[errCode] || { code: errCode, message: `Speech recognition error (${errCode}). You can type below instead.` });
      };

      r.onend = () => {
        clearTimer();
        onEnd?.();
      };

      recognition = r;
      try {
        r.start();
      } catch (err) {
        clearTimer();
        onError?.({ code: "start-failed", message: err?.message || "Could not start speech recognition." });
      }
    },
    stop() {
      clearTimer();
      try {
        recognition?.stop();
      } catch {
        /* ignore */
      }
    },
    abort() {
      clearTimer();
      settled = true;
      try {
        recognition?.abort();
      } catch {
        /* ignore */
      }
    },
  };
}

export function createBackendAudioProvider({ lang = "en", onStart, onTranscribed, onFinal, onError, onEnd }) {
  let recorder = null;
  let stream = null;
  let chunks = [];

  return {
    provider: "backend_whisper",
    supported: isMediaRecorderSupported(),
    async start() {
      if (!isMediaRecorderSupported()) {
        onError?.({ code: "unsupported", message: "Audio recording is not supported in this browser." });
        return;
      }
      try {
        stream = await navigator.mediaDevices.getUserMedia({ audio: true });
        chunks = [];
        recorder = new MediaRecorder(stream);
        recorder.ondataavailable = (ev) => {
          if (ev.data?.size) chunks.push(ev.data);
        };
        recorder.onstop = async () => {
          stream?.getTracks().forEach((tr) => tr.stop());
          const blob = new Blob(chunks, { type: recorder.mimeType || "audio/webm" });
          onTranscribed?.();
          try {
            const out = await api.assistantTranscribe(blob, lang);
            if (out?.text) onFinal?.({ text: out.text, confidence: null, provider: out.provider || "backend_whisper" });
            else onError?.({ code: "empty", message: "Transcription returned empty audio. Please try again." });
          } catch (err) {
            onError?.({ code: "backend-stt-error", message: err?.message || "External STT failed." });
          } finally {
            onEnd?.();
          }
        };
        recorder.start();
        onStart?.();
      } catch (err) {
        const denied = err?.name === "NotAllowedError" || err?.name === "PermissionDeniedError";
        onError?.({
          code: denied ? "permission-denied" : "audio-capture",
          message: denied
            ? "Microphone permission denied. Allow mic access in browser settings or type below."
            : err?.message || "Could not access microphone.",
        });
      }
    },
    stop() {
      try {
        if (recorder && recorder.state !== "inactive") recorder.stop();
      } catch {
        /* ignore */
      }
    },
    abort() {
      try {
        stream?.getTracks().forEach((tr) => tr.stop());
      } catch {
        /* ignore */
      }
      onEnd?.();
    },
  };
}
