import { useState } from "react";
import { ThumbsUp, ThumbsDown, Send } from "lucide-react";
import { api } from "../services/api.js";
import { useLang } from "../i18n/LanguageContext.jsx";
import { Alert, Field } from "./ui.jsx";
import { Card, CardContent, CardHeader, CardTitle, CardDescription } from "./ui/card.jsx";
import { Button } from "./ui/button.jsx";
import { Input } from "./ui/input.jsx";
import { useToast } from "./ToastProvider.jsx";

/** "Was this right?" box. kind: "yield" | "crop" | "profit" decides which real value we ask for. */
export default function FeedbackBox({ module, historyId, kind }) {
  const { t } = useLang();
  const { toast } = useToast();
  const [choice, setChoice] = useState(null);
  const [actual, setActual] = useState("");
  const [comment, setComment] = useState("");
  const [state, setState] = useState("idle"); // idle | sending | done
  const [error, setError] = useState("");
  if (!historyId) return null;

  async function send() {
    setState("sending");
    setError("");
    const body = { module, history_id: historyId, correct: choice };
    if (comment.trim()) body.comment = comment.trim();
    if (actual.trim() !== "") {
      if (kind === "yield") body.actual_yield = Number(actual);
      else if (kind === "profit") body.actual_price = Number(actual);
      else body.actual_crop = actual.trim();
    }
    try {
      await api.sendFeedback(body);
      setState("done");
      toast({ kind: "success", title: t("toast.fbSaved") });
    } catch (e) {
      setError(e.message);
      setState("idle");
    }
  }

  const label =
    kind === "yield" ? t("fb.actualYield") : kind === "profit" ? t("fb.actualPrice") : t("fb.actualCrop");

  return (
    <Card className="border-primary/20 bg-accent/25">
      <CardHeader className="pb-3">
        <CardTitle className="text-sm font-semibold">{t("fb.q")}</CardTitle>
        <CardDescription className="text-xs">{t("fb.sub")}</CardDescription>
      </CardHeader>
      <CardContent className="space-y-3">
        {state === "done" ? (
          <Alert kind="success">{t("fb.thanks")}</Alert>
        ) : (
          <>
            <div className="flex flex-wrap gap-2">
              <Button
                type="button"
                size="sm"
                variant={choice === true ? "default" : "outline"}
                onClick={() => setChoice(true)}
              >
                <ThumbsUp className="h-3.5 w-3.5" />
                {t("fb.yes")}
              </Button>
              <Button
                type="button"
                size="sm"
                variant={choice === false ? "destructive" : "outline"}
                onClick={() => setChoice(false)}
              >
                <ThumbsDown className="h-3.5 w-3.5" />
                {t("fb.no")}
              </Button>
            </div>
            {choice !== null && (
              <div className="space-y-3 rounded-xl border bg-card p-3.5">
                <Field label={label}>
                  <Input
                    type={kind === "crop" ? "text" : "number"}
                    min="0"
                    step="any"
                    value={actual}
                    onChange={(e) => setActual(e.target.value)}
                  />
                </Field>
                <Field label={t("fb.comment")}>
                  <Input
                    type="text"
                    maxLength={500}
                    value={comment}
                    onChange={(e) => setComment(e.target.value)}
                  />
                </Field>
                <Button type="button" size="sm" disabled={state === "sending"} onClick={send}>
                  <Send className="h-3.5 w-3.5" />
                  {t("fb.send")}
                </Button>
              </div>
            )}
            <Alert title={t("fb.err")}>{error}</Alert>
          </>
        )}
      </CardContent>
    </Card>
  );
}
