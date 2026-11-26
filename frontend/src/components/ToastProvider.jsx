import { createContext, useCallback, useContext, useState } from "react";
import { AnimatePresence, motion } from "framer-motion";
import { CheckCircle2, AlertTriangle, Info, XCircle, X } from "lucide-react";

const ToastContext = createContext({
  toast: () => {},
});

const ICONS = {
  success: CheckCircle2,
  error: XCircle,
  warn: AlertTriangle,
  info: Info,
};

const STYLES = {
  success: "border-emerald-500/30 bg-emerald-50/95 text-emerald-950 dark:bg-emerald-950/90 dark:text-emerald-100 dark:border-emerald-500/40",
  error: "border-red-500/30 bg-red-50/95 text-red-950 dark:bg-red-950/90 dark:text-red-100 dark:border-red-500/40",
  warn: "border-amber-500/30 bg-amber-50/95 text-amber-950 dark:bg-amber-950/90 dark:text-amber-100 dark:border-amber-500/40",
  info: "border-sky-500/30 bg-sky-50/95 text-sky-950 dark:bg-sky-950/90 dark:text-sky-100 dark:border-sky-500/40",
};

const ICON_COLORS = {
  success: "text-emerald-600 dark:text-emerald-400",
  error: "text-red-600 dark:text-red-400",
  warn: "text-amber-600 dark:text-amber-400",
  info: "text-sky-600 dark:text-sky-400",
};

export function ToastProvider({ children }) {
  const [items, setItems] = useState([]);

  const dismiss = useCallback((id) => {
    setItems((prev) => prev.filter((t) => t.id !== id));
  }, []);

  const toast = useCallback(({ title, description, kind = "info", duration = 3800 }) => {
    const id = `${Date.now()}-${Math.random().toString(36).slice(2, 7)}`;
    setItems((prev) => [...prev.slice(-3), { id, title, description, kind }]);
    if (duration > 0) {
      setTimeout(() => {
        setItems((prev) => prev.filter((t) => t.id !== id));
      }, duration);
    }
  }, []);

  return (
    <ToastContext.Provider value={{ toast }}>
      {children}
      <div
        className="pointer-events-none fixed bottom-20 right-4 z-[70] flex w-[min(360px,calc(100vw-2rem))] flex-col gap-2 sm:bottom-5 sm:right-20"
        aria-live="polite"
      >
        <AnimatePresence mode="popLayout">
          {items.map((item) => {
            const Icon = ICONS[item.kind] || Info;
            return (
              <motion.div
                key={item.id}
                layout
                initial={{ opacity: 0, y: 16, scale: 0.96 }}
                animate={{ opacity: 1, y: 0, scale: 1 }}
                exit={{ opacity: 0, y: 10, scale: 0.96 }}
                transition={{ duration: 0.18 }}
                className={`pointer-events-auto flex items-start gap-3 rounded-xl border p-3.5 shadow-lg backdrop-blur-md ${STYLES[item.kind] || STYLES.info}`}
              >
                <Icon className={`mt-0.5 h-5 w-5 shrink-0 ${ICON_COLORS[item.kind] || ICON_COLORS.info}`} />
                <div className="min-w-0 flex-1 text-sm">
                  {item.title && <div className="font-semibold leading-snug">{item.title}</div>}
                  {item.description && <div className="mt-0.5 text-xs opacity-85">{item.description}</div>}
                </div>
                <button
                  type="button"
                  onClick={() => dismiss(item.id)}
                  className="rounded-md p-1 opacity-60 transition hover:bg-black/5 hover:opacity-100 dark:hover:bg-white/10"
                  aria-label="Close notification"
                >
                  <X className="h-3.5 w-3.5" />
                </button>
              </motion.div>
            );
          })}
        </AnimatePresence>
      </div>
    </ToastContext.Provider>
  );
}

export const useToast = () => useContext(ToastContext);
