import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { ResponsiveContainer, BarChart, Bar as ReBar, XAxis, YAxis, Tooltip, CartesianGrid, Legend } from "recharts";
import { Download, IndianRupee, RefreshCw, RotateCcw, Sparkles, X } from "lucide-react";
import { api } from "../services/api.js";
import { PageHeader, Field, NumberInput, Alert, Spinner, List, Badge, SpeakButton, EmptyState } from "../components/ui.jsx";
import { Card, CardContent, CardHeader, CardTitle, CardDescription } from "../components/ui/card.jsx";
import { Button } from "../components/ui/button.jsx";
import { Input, Select } from "../components/ui/input.jsx";
import { CardSkeleton } from "../components/ui/skeleton.jsx";
import { PageTransition } from "../components/ui/animated.jsx";
import FeedbackBox from "../components/FeedbackBox.jsx";
import { useLang } from "../i18n/LanguageContext.jsx";
import { useSpeechText } from "../voice/VoiceContext.jsx";
import { useRelang } from "../i18n/useRelang.js";
import { useToast } from "../components/ToastProvider.jsx";

const SEASON_KEY = {
  Kharif: "season.kharif",
  Rabi: "season.rabi",
  Summer: "season.summer",
  "Whole Year": "season.whole",
  Autumn: "season.autumn",
  Winter: "season.winter",
};
const INIT = { state: "", district: "", season: "", area: "1", area_unit: "acre" };
const pretty = (s = "") => (s ? s.charAt(0) + s.slice(1).toLowerCase() : "");
const RS = "\u20B9";
const money = (n) => (n === null || n === undefined ? "-" : RS + Number(n).toLocaleString("en-IN"));
const onlyNumbers = (obj) =>
  Object.fromEntries(
    Object.entries(obj)
      .filter(([, val]) => val !== "" && !Number.isNaN(Number(val)))
      .map(([k, val]) => [k, Number(val)])
  );

export default function ProfitMode() {
  const { t } = useLang();
  const { toast } = useToast();
  const [v, setV] = useState(INIT);
  const [opts, setOpts] = useState({ crops: [], seasons: [], states: [], districts: {} });
  const [crops, setCrops] = useState([]);
  const [allCrops, setAllCrops] = useState([]);
  const [live, setLive] = useState(false);
  const [prices, setPrices] = useState({});
  const [costs, setCosts] = useState({});
  const [res, setRes] = useState(null);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const lastRun = useRef(null);
  const hid = useRef(null);
  if (res?.history_id) hid.current = res.history_id;

  useEffect(() => {
    api.yieldOptions().then(setOpts).catch((e) => setError(e.message));
  }, []);

  useEffect(() => {
    if (!v.state || !v.season) {
      setCrops([]);
      return;
    }
    api
      .profitOptions(v.state, v.district, v.season)
      .then((r) => {
        setCrops(r.candidates);
        setAllCrops(r.all_crops);
        setLive(r.live_prices_enabled);
      })
      .catch((e) => setError(e.message));
  }, [v.state, v.district, v.season]);

  const set = (k) => (val) => setV((p) => ({ ...p, [k]: val }));
  const districts = opts.districts[v.state] || [];
  const unitLabel = t(v.area_unit === "acre" ? "profit.acre" : "profit.hectare").toLowerCase();

  const reset = useCallback(() => {
    setV(INIT);
    setRes(null);
    setError("");
    setPrices({});
    setCosts({});
    setCrops([]);
    hid.current = null;
    lastRun.current = null;
  }, []);
  useRelang(lastRun, setRes);

  function example() {
    const state = opts.states.includes("Telangana") ? "Telangana" : opts.states[0] || "";
    setV({ ...INIT, state, district: (opts.districts[state] || [])[0] || "", season: "Kharif", area: "2" });
  }

  async function run() {
    setBusy(true);
    setError("");
    hid.current = null;
    const payload = {
      state: v.state,
      district: v.district || undefined,
      season: v.season,
      area: Number(v.area),
      area_unit: v.area_unit,
      crops,
      prices: onlyNumbers(prices),
      costs: onlyNumbers(costs),
    };
    lastRun.current = (re) => api.profitCompare({ ...payload, relocalize: !!re });
    try {
      const result = await lastRun.current(false);
      setRes(result);
      toast({ kind: "success", title: t("toast.predSuccess") });
    } catch (err) {
      setError(err.message);
      setRes(null);
    } finally {
      setBusy(false);
    }
  }
  const submit = (e) => {
    e.preventDefault();
    run();
  };

  const chartData = useMemo(() => {
    if (!res?.rows?.length) return [];
    return res.rows
      .filter((r) => r.income !== undefined && r.income !== null)
      .map((r) => ({
        crop: r.crop,
        income: r.income || 0,
        net: r.net ?? 0,
      }));
  }, [res]);

  function exportProfitCsv() {
    if (!res?.rows?.length) return;
    const cols = ["Rank", "Crop", "Yield (t/ha)", "Production (q)", "Price (Rs/q)", "Cost (Rs)", "Income (Rs)", "Net Profit (Rs)"];
    const lines = res.rows.map((r) =>
      [r.rank || "-", r.crop, r.yield_t_per_ha ?? "-", r.production_quintals ?? "-", prices[r.crop] ?? r.price ?? "", r.cost ?? "", r.income ?? "", r.net ?? ""].join(",")
    );
    const blob = new Blob([[cols.join(","), ...lines].join("\r\n")], { type: "text/csv;charset=utf-8;" });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = `geoyield-profit-${v.state || "comparison"}.csv`;
    a.click();
    URL.revokeObjectURL(url);
    toast({ kind: "success", title: t("toast.csvExported", { n: res.rows.length }) });
  }

  const top = res?.rows?.find((r) => r.rank === 1);
  const speech = top ? t("profit.speak", { crop: top.crop, inc: top.income }) : "";
  useSpeechText(speech);

  return (
    <PageTransition>
      <PageHeader
        icon={<IndianRupee className="h-5 w-5" />}
        title={t("profit.title")}
        subtitle={t("profit.sub")}
        badge="Economic Simulator"
      />

      <div className="mx-auto grid max-w-[1320px] gap-6 px-4 py-6 sm:px-6 sm:py-8 lg:grid-cols-[0.95fr_1.15fr] lg:items-start">
        <Card>
          <CardHeader>
            <CardTitle>{t("profit.farm")}</CardTitle>
          </CardHeader>
          <CardContent>
            <form className="space-y-5" onSubmit={submit}>
              <div className="grid gap-4 sm:grid-cols-2">
                <Field label={t("common.state")} required>
                  <Select
                    required
                    value={v.state}
                    onChange={(e) => setV((p) => ({ ...p, state: e.target.value, district: "" }))}
                  >
                    <option value="">{t("common.selectState")}</option>
                    {opts.states.map((s) => (
                      <option key={s} value={s}>
                        {s}
                      </option>
                    ))}
                  </Select>
                </Field>
                <Field label={t("common.district")}>
                  <Select value={v.district} onChange={(e) => set("district")(e.target.value)} disabled={!v.state}>
                    <option value="">{v.state ? t("common.selectDistrict") : t("common.selectStateFirst")}</option>
                    {districts.map((d) => (
                      <option key={d} value={d}>
                        {pretty(d)}
                      </option>
                    ))}
                  </Select>
                </Field>
                <Field label={t("common.season")} required>
                  <Select required value={v.season} onChange={(e) => set("season")(e.target.value)}>
                    <option value="">{t("common.select")}</option>
                    {opts.seasons.map((s) => (
                      <option key={s} value={s}>
                        {SEASON_KEY[s] ? t(SEASON_KEY[s]) : s}
                      </option>
                    ))}
                  </Select>
                </Field>
                <Field label={t("profit.area")} required>
                  <div className="flex gap-2">
                    <NumberInput required min={0.01} value={v.area} onChange={set("area")} />
                    <Select value={v.area_unit} onChange={(e) => set("area_unit")(e.target.value)} className="w-32 shrink-0">
                      <option value="acre">{t("profit.acre")}</option>
                      <option value="hectare">{t("profit.hectare")}</option>
                    </Select>
                  </div>
                </Field>
              </div>

              <div className="space-y-3 border-t pt-4">
                <h4 className="text-sm font-semibold text-foreground">{t("profit.crops")}</h4>
                <p className="text-xs text-muted-foreground">{t("profit.cropsHint")}</p>
                {crops.length === 0 && <p className="text-xs text-muted-foreground">{t("profit.noCrops")}</p>}

                <div className="flex flex-wrap gap-2">
                  {crops.map((c) => (
                    <span
                      key={c}
                      className="inline-flex items-center gap-1.5 rounded-full border border-emerald-500/25 bg-emerald-500/15 px-3 py-1 text-xs font-semibold text-emerald-700 dark:text-emerald-300"
                    >
                      {c}
                      <button
                        type="button"
                        aria-label={`Remove ${c}`}
                        onClick={() => setCrops((p) => p.filter((x) => x !== c))}
                        className="rounded-full p-0.5 hover:bg-black/10 dark:hover:bg-white/10"
                      >
                        <X className="h-3 w-3" />
                      </button>
                    </span>
                  ))}
                </div>

                <Field label={t("profit.addCrop")}>
                  <Select
                    value=""
                    onChange={(e) =>
                      e.target.value && setCrops((p) => (p.includes(e.target.value) ? p : [...p, e.target.value]))
                    }
                  >
                    <option value="">{t("common.select")}</option>
                    {allCrops
                      .filter((c) => !crops.includes(c))
                      .map((c) => (
                        <option key={c} value={c}>
                          {c}
                        </option>
                      ))}
                  </Select>
                </Field>
              </div>

              <Alert kind="info">{live ? t("profit.liveOn") : t("profit.liveOff")}</Alert>

              <div className="flex flex-wrap items-center gap-2.5">
                <Button type="submit" size="lg" disabled={busy || crops.length === 0}>
                  <Sparkles className="h-4 w-4" />
                  {busy ? t("profit.working") : t("profit.btn")}
                </Button>
                <Button type="button" variant="outline" onClick={example}>
                  {t("common.example")}
                </Button>
                <Button type="button" variant="ghost" onClick={reset}>
                  <RotateCcw className="h-4 w-4" />
                  {t("common.reset")}
                </Button>
              </div>
            </form>
          </CardContent>
        </Card>

        <div className="space-y-4">
          {busy && (
            <div className="space-y-3">
              <Spinner text={t("profit.working")} />
              <CardSkeleton lines={5} />
            </div>
          )}
          <Alert title={t("profit.couldNot")}>{error}</Alert>
          {!res && !busy && !error && (
            <EmptyState
              icon={<IndianRupee className="h-6 w-6" />}
              title={t("profit.title")}
              description={t("common.resultsHere")}
            />
          )}
          {res && (
            <div className="space-y-4">
              {top && (
                <Card className="border-primary/35 bg-gradient-to-br from-emerald-500/10 via-card to-card">
                  <CardContent className="space-y-3 p-6">
                    <div className="text-xs font-semibold uppercase tracking-wider text-muted-foreground">
                      {res.ranked_by === "net" ? t("profit.bestNet") : t("profit.best")}
                    </div>
                    <div className="text-3xl font-extrabold text-primary sm:text-4xl">{top.crop}</div>
                    <div className="flex flex-wrap items-center gap-2">
                      <span className="text-xl font-bold tabular-nums text-foreground">
                        {money(res.ranked_by === "net" ? top.net : top.income)}
                      </span>
                      {res.ranked_by !== "net" && <Badge tone="amber">{t("profit.estimateBadge")}</Badge>}
                    </div>
                    <SpeakButton text={speech} />
                  </CardContent>
                </Card>
              )}

              {chartData.length > 0 && (
                <Card>
                  <CardHeader>
                    <CardTitle className="text-base">Crop Income vs. Net Profit ({RS})</CardTitle>
                  </CardHeader>
                  <CardContent>
                    <div className="h-[240px] w-full">
                      <ResponsiveContainer width="100%" height="100%">
                        <BarChart data={chartData} margin={{ top: 8, right: 12, left: 0, bottom: 0 }}>
                          <CartesianGrid strokeDasharray="3 3" stroke="hsl(var(--border))" vertical={false} />
                          <XAxis dataKey="crop" tick={{ fontSize: 11, fill: "hsl(var(--muted-foreground))" }} axisLine={false} tickLine={false} />
                          <YAxis tick={{ fontSize: 11, fill: "hsl(var(--muted-foreground))" }} axisLine={false} tickLine={false} />
                          <Tooltip
                            formatter={(val) => [money(val), undefined]}
                            contentStyle={{ borderRadius: "10px", fontSize: "12px", backgroundColor: "hsl(var(--card))", borderColor: "hsl(var(--border))" }}
                          />
                          <Legend wrapperStyle={{ fontSize: "12px" }} />
                          <ReBar dataKey="income" name="Gross Income" fill="#16a34a" radius={[6, 6, 0, 0]} maxBarSize={30} />
                          <ReBar dataKey="net" name="Net Profit" fill="#0ea5e9" radius={[6, 6, 0, 0]} maxBarSize={30} />
                        </BarChart>
                      </ResponsiveContainer>
                    </div>
                  </CardContent>
                </Card>
              )}

              <Card>
                <CardHeader className="flex flex-row items-center justify-between gap-2">
                  <div>
                    <CardTitle className="text-base">{t("profit.crops")}</CardTitle>
                    <CardDescription>Adjust mandi prices or input costs below and recalculate</CardDescription>
                  </div>
                  <Button type="button" variant="outline" size="sm" onClick={exportProfitCsv}>
                    <Download className="h-3.5 w-3.5" />
                    {t("common.exportCsv")}
                  </Button>
                </CardHeader>
                <CardContent className="space-y-4">
                  <div className="overflow-x-auto rounded-xl border">
                    <table className="w-full border-collapse text-left text-xs sm:text-sm">
                      <thead>
                        <tr className="border-b bg-secondary/45 text-[11px] uppercase tracking-wider text-muted-foreground">
                          <th className="px-3 py-2.5">#</th>
                          <th className="px-3 py-2.5">{t("profit.crop")}</th>
                          <th className="px-3 py-2.5">{t("profit.yield")}</th>
                          <th className="px-3 py-2.5">{t("profit.prod")}</th>
                          <th className="px-3 py-2.5">{t("profit.price")}</th>
                          <th className="px-3 py-2.5">{t("profit.cost", { unit: unitLabel })}</th>
                          <th className="px-3 py-2.5">{t("profit.income")}</th>
                          <th className="px-3 py-2.5">{t("profit.net")}</th>
                        </tr>
                      </thead>
                      <tbody className="divide-y">
                        {res.rows.map((r) => (
                          <tr key={r.crop} className={r.rank === 1 ? "bg-emerald-500/10" : "hover:bg-accent/30"}>
                            <td className="px-3 py-2.5 font-semibold">{r.rank || "-"}</td>
                            <td className="px-3 py-2.5">
                              <b>{r.crop}</b>
                              {r.error && <div className="text-xs text-destructive">{r.error}</div>}
                            </td>
                            <td className="px-3 py-2.5 tabular-nums">{r.yield_t_per_ha ?? "-"}</td>
                            <td className="px-3 py-2.5 tabular-nums">{r.production_quintals ?? "-"}</td>
                            <td className="px-3 py-2.5">
                              <Input
                                type="number"
                                min="0"
                                step="any"
                                className="h-8 w-24 text-xs"
                                placeholder={t("profit.needPrice")}
                                value={prices[r.crop] ?? (r.price ?? "")}
                                onChange={(e) => setPrices((p) => ({ ...p, [r.crop]: e.target.value }))}
                              />
                              <div className="mt-1 text-[10px] text-muted-foreground">
                                {r.price_source === "typed" && t("profit.srcTyped")}
                                {r.price_source === "live" && r.live && t("profit.srcLive", { date: r.live.date })}
                              </div>
                            </td>
                            <td className="px-3 py-2.5">
                              <Input
                                type="number"
                                min="0"
                                step="any"
                                className="h-8 w-24 text-xs"
                                value={costs[r.crop] ?? ""}
                                onChange={(e) => setCosts((p) => ({ ...p, [r.crop]: e.target.value }))}
                              />
                            </td>
                            <td className="px-3 py-2.5 font-semibold tabular-nums">{money(r.income)}</td>
                            <td className="px-3 py-2.5 font-semibold tabular-nums">{money(r.net)}</td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>

                  <Button type="button" variant="outline" disabled={busy} onClick={run}>
                    <RefreshCw className="h-4 w-4" />
                    {t("profit.recalc")}
                  </Button>
                </CardContent>
              </Card>

              <Card>
                <CardContent className="space-y-3 p-5">
                  <h4 className="text-sm font-semibold text-foreground">{t("profit.notesTitle")}</h4>
                  <List items={res.notes} tone="warn" />
                  <Alert kind="warn" className="mb-0">{res.disclaimer}</Alert>
                </CardContent>
              </Card>

              {hid.current && (
                <FeedbackBox key={hid.current} module="profit_comparison" historyId={hid.current} kind="profit" />
              )}
            </div>
          )}
        </div>
      </div>
    </PageTransition>
  );
}
