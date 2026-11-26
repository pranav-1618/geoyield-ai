import { createContext, useCallback, useContext, useEffect, useRef, useState } from "react";

const Ctx = createContext({
  speechText: "",
  setSpeechText: () => {},
  formSnapshot: {},
  resultSnapshot: {},
  registerPageSnapshot: () => {},
  queuePageActions: () => {},
});

export function VoiceProvider({ children }) {
  const [speechText, setSpeechText] = useState("");
  const [formSnapshot, setFormSnapshot] = useState({});
  const [resultSnapshot, setResultSnapshot] = useState({});
  const pendingRef = useRef([]);

  const registerPageSnapshot = useCallback((path, { formState, results } = {}) => {
    setFormSnapshot(formState ? { _path: path, ...formState } : {});
    if (results !== undefined) {
      setResultSnapshot((prev) => ({ ...prev, ...results }));
    }
  }, []);

  const queuePageActions = useCallback((targetPath, actions = []) => {
    const remaining = [];
    for (const act of actions) {
      if (act.type === "fill_form") {
        const detail = { fields: act.fields || {}, applied: [], path: act.path || targetPath };
        window.dispatchEvent(new CustomEvent("geoyield:fill", { detail }));
        if (!detail.applied.length) remaining.push(act);
      } else if (act.type === "apply_result") {
        const detail = { module: act.module, data: act.data, handled: false };
        window.dispatchEvent(new CustomEvent("geoyield:apply_result", { detail }));
        if (!detail.handled) remaining.push(act);
      } else if (act.type === "submit_form") {
        const detail = { handled: false };
        window.dispatchEvent(new CustomEvent("geoyield:submit", { detail }));
        if (!detail.handled) remaining.push(act);
      }
    }
    if (remaining.length) {
      pendingRef.current = [...pendingRef.current, ...remaining];
    }
  }, []);

  const flushPending = useCallback(() => {
    if (!pendingRef.current.length) return;
    const next = [];
    for (const act of pendingRef.current) {
      if (act.type === "fill_form") {
        const detail = { fields: act.fields || {}, applied: [], path: act.path };
        window.dispatchEvent(new CustomEvent("geoyield:fill", { detail }));
        if (!detail.applied.length) next.push(act);
      } else if (act.type === "apply_result") {
        const detail = { module: act.module, data: act.data, handled: false };
        window.dispatchEvent(new CustomEvent("geoyield:apply_result", { detail }));
        if (!detail.handled) next.push(act);
      } else if (act.type === "submit_form") {
        const detail = { handled: false };
        window.dispatchEvent(new CustomEvent("geoyield:submit", { detail }));
        if (!detail.handled) next.push(act);
      }
    }
    pendingRef.current = next;
  }, []);

  return (
    <Ctx.Provider
      value={{
        speechText,
        setSpeechText,
        formSnapshot,
        resultSnapshot,
        registerPageSnapshot,
        queuePageActions,
        flushPending,
      }}
    >
      {children}
    </Ctx.Provider>
  );
}

/** A page calls this with the sentence that should be read aloud for its current result ("" when none). */
export function useSpeechText(text) {
  const { setSpeechText } = useContext(Ctx);
  useEffect(() => {
    setSpeechText(text || "");
    return () => setSpeechText("");
  }, [text, setSpeechText]);
}

export const useVoice = () => useContext(Ctx);

/**
 * Connects a page's React form state, reset, submit, and result state to the Universal Voice Assistant.
 * Automatically flushes queued cross-route actions as soon as the page mounts.
 */
export function useVoiceEvents({ onFill, onReset, onSubmit, onApplyResult, path, formState, results } = {}) {
  const { registerPageSnapshot, flushPending } = useContext(Ctx);
  const refs = useRef({ onFill, onReset, onSubmit, onApplyResult });
  refs.current = { onFill, onReset, onSubmit, onApplyResult };

  useEffect(() => {
    if (path) {
      registerPageSnapshot(path, { formState, results });
    }
  }, [path, formState, results, registerPageSnapshot]);

  useEffect(() => {
    const fill = (e) => {
      const applied = refs.current.onFill ? refs.current.onFill(e.detail.fields || {}) : [];
      if (Array.isArray(applied)) e.detail.applied.push(...applied);
    };
    const reset = () => refs.current.onReset && refs.current.onReset();
    const sub = (e) => {
      if (refs.current.onSubmit) {
        refs.current.onSubmit();
        if (e.detail) e.detail.handled = true;
      }
    };
    const applyRes = (e) => {
      if (refs.current.onApplyResult && refs.current.onApplyResult(e.detail.module, e.detail.data)) {
        e.detail.handled = true;
      }
    };

    window.addEventListener("geoyield:fill", fill);
    window.addEventListener("geoyield:reset", reset);
    window.addEventListener("geoyield:submit", sub);
    window.addEventListener("geoyield:apply_result", applyRes);

    const tId = setTimeout(() => flushPending(), 40);
    return () => {
      clearTimeout(tId);
      window.removeEventListener("geoyield:fill", fill);
      window.removeEventListener("geoyield:reset", reset);
      window.removeEventListener("geoyield:submit", sub);
      window.removeEventListener("geoyield:apply_result", applyRes);
    };
  }, [flushPending]);
}
