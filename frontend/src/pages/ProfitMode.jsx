import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { ResponsiveContainer, BarChart, Bar as ReBar, XAxis, YAxis, Tooltip, CartesianGrid, Legend } from "recharts";
import { Download, IndianRupee, RefreshCw, RotateCcw, Sparkles, X } from "lucide-react";
import { api } from "../services/api.js";
import { STATES } from "../data/locations.js";
import { PageHeader, Field, NumberInput, Alert, Spinner, List, Badge, SpeakButton, EmptyState, Collapsible } from "../components/ui.jsx";
import { Card, CardContent, CardHeader, CardTitle, CardDescription } from "../components/ui/card.jsx";
import { Button } from "../components/ui/button.jsx";
import { Input, Select } from "../components/ui/input.jsx";
import { SearchableSelect } from "../components/ui/searchable-select.jsx";
import { CardSkeleton } from "../components/ui/skeleton.jsx";
import { PageTransition } from "../components/ui/animated.jsx";
import FeedbackBox from "../components/FeedbackBox.jsx";
import { useLang } from "../i18n/LanguageContext.jsx";
import { useSpeechText, useVoiceEvents } from "../voice/VoiceContext.jsx";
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
const COST_FIELDS = [
  ["seeds", "Seeds"],
  ["fertilizers", "Fertilizers"],
  ["pesticides", "Pesticides"],
  ["labour", "Labour"],
  ["irrigation", "Irrigation"],
  ["machinery", "Machinery / Prep"],
  ["harvesting", "Harvesting"],
  ["transportation", "Transport to Mandi"],
  ["other", "Other Costs"],
];

const INIT = { state: "", district: "", season: "", area: "1", area_unit: "acre" };
const RS = "\u20B9";
const money = (n) => (n === null || n === undefined ? "-" : RS + Number(n).toLocaleString("en-IN"));
const onlyNumbers = (obj) =>
  Object.fromEntries(
    Object.entries(obj)
      .filter(([, val]) => val !== "" && val !== null && val !== undefined && !Number.isNaN(Number(val)))
      .map(([k, val]) => [k, Number(val)])
  );

export default function ProfitMode() {
  const { t } = useLang();
  const { toast } = useToast();
  const [v, setV] = useState(INIT);
  const [opts, setOpts] = useState({ crops: [], seasons: [], states: [], districts: {} });
  const [geoDistricts, setGeoDistricts] = useState([]);
  const [crops, setCrops] = useState([]);
  const [allCrops, setAllCrops] = useState([]);
  const [live, setLive] = useState(false);
  const [prices, setPrices] = useState({});
  const [costs, setCosts] = useState({});
  const [itemizedCost, setItemizedCost] = useState({});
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
    if (!v.state) {
      setGeoDistricts([]);
      return;
    }
    api
      .geoDistricts(v.state)
      .then((d) => setGeoDistricts(d?.districts?.map((x) => x.name) || []))
      .catch(() => setGeoDistricts(opts.districts[v.state] || []));
  }, [v.state, opts.districts]);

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
  const stateList = useMemo(() => (opts.states?.length ? opts.states : STATES), [opts.states]);
  const districts = useMemo(() => {
    const combined = new Set([...(geoDistricts || []), ...(opts.districts[v.state] || [])]);
    return Array.from(combined).sort();
  }, [geoDistricts, opts.districts, v.state]);

  const unitLabel = t(v.area_unit === "acre" ? "profit.acre" : "profit.hectare").toLowerCase();
  const itemizedTotal = useMemo(
    () => Object.values(onlyNumbers(itemizedCost)).reduce((a, b) => a + b, 0),
    [itemizedCost]
  );

  const reset = useCallback(() => {
    setV(INIT);
    setRes(null);
    setError("");
    setPrices({});
    setCosts({});
    setItemizedCost({});
    setCrops([]);
    hid.current = null;
    lastRun.current = null;
  }, []);
  useRelang(lastRun, setRes);

  const onFill = useCallback((f) => {
    const allowed = ["state", "district", "season", "area", "area_unit"];
    const applied = [];
    setV((p) => {
      const n = { ...p };
      for (const [k, val] of Object.entries(f || {})) {
        if (allowed.includes(k) && val !== undefined && val !== null) {
          n[k] = String(val);
          applied.push(k);
        }
      }
      return n;
    });
    return applied;
  }, []);

  const onApplyResult = useCallback((mod, data) => {
    if (mod !== "profit" || !data) return false;
    setRes(data);
    setError("");
    return true;
  }, []);

  useVoiceEvents({
    path: "/profit",
    formState: v,
    results: { profit: res },
    onFill,
    onReset: reset,
    onApplyResult,
    onSubmit: () => run(),
  });

  function example() {
    const state = stateList.includes("Telangana") ? "Telangana" : stateList[0] || "";
    setV({ ...INIT, state, district: (opts.districts[state] || [])[0] || "Nalgonda", season: "Kharif", area: "2" });
  }

  async function run() {
    setBusy(true);
    setError("");
    hid.current = null;
    const defItems = onlyNumbers(itemizedCost);
    const payload = {
      state: v.state,
      district: v.district || undefined,
      season: v.season,
      area: Number(v.area),
      area_unit: v.area_unit,
      crops,
      prices: onlyNumbers(prices),
      costs: onlyNumbers(costs),
      default_cost_items: Object.keys(defItems).length ? defItems : undefined,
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
    const cols = ["Rank", "Crop", "Yield (t/ha)", "Production (q)", "Price (Rs/q)", "CACP MSP (Rs/q)", "Total Cost (Rs)", "Break-Even (Rs/q)", "Income (Rs)", "Net Profit (Rs)"];
    const lines = res.rows.map((r) =>
      [
        r.rank || "-",
        r.crop,
        r.yield_t_per_ha ?? "-",
        r.production_quintals ?? "-",
        prices[r.crop] ?? r.price ?? "",
        r.msp_reference?.msp_rs_quintal ?? "",
        r.cost ?? "",
        r.break_even_price_rs_quintal ?? "",
        r.income ?? "",
        r.net ?? "",
      ].join(",")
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
        badge="Economics, Break-Even & CACP MSP"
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
                  <SearchableSelect
                    options={stateList}
                    value={v.state}
                    onChange={(st) => setV((p) => ({ ...p, state: st, district: "" }))}
                    placeholder={t("common.selectState")}
                    searchPlaceholder="Search state / UT..."
                  />
                </Field>
                <Field label={t("common.district")}>
                  <SearchableSelect
                    options={districts}
                    value={v.district}
                    disabled={!v.state}
                    onChange={set("district")}
                    placeholder={v.state ? t("common.selectDistrict") : t("common.selectStateFirst")}
                    searchPlaceholder="Search district..."
                    allowClear
                  />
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

              <Collapsible title={`Itemized Cost Calculator per ${unitLabel} (Total: ${money(itemizedTotal)})`}>
                <div className="grid gap-3 sm:grid-cols-3 pt-2">
                  {COST_FIELDS.map(([key, label]) => (
                    <Field key={key} label={`${label} (${RS}/${unitLabel})`}>
                      <NumberInput
                        min={0}
                        value={itemizedCost[key] ?? ""}
                        onChange={(val) => setItemizedCost((p) => ({ ...p, [key]: val }))}
                        placeholder="0"
                      />
                    </Field>
                  ))}
                </div>
              </Collapsible>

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

        {/* Results */}
        <div className="space-y-4">
          {busy && (
            <div className="space-y-3">
              <Spinner text={t("profit.working")} />
              <CardSkeleton lines={5} />
            </div>
          )}
          <Alert title={t("profit.couldNot")}>{error}</Alert>
          {!res && !busy && !error && <EmptyState icon={<IndianRupee className="h-6 w-6" />} title={t("profit.title")} description={t("common.resultsHere")} />}

          {res && (
            <div className="space-y-4">
              {top && (
                <Card className="border-primary/35 bg-gradient-to-br from-emerald-500/10 via-card to-card">
                  <CardContent className="space-y-3 p-6">
                    <div className="text-xs font-semibold uppercase tracking-wider text-muted-foreground">
                      {res.ranked_by === "net" ? t("profit.bestNet") : t("profit.best")}
                    </div>
                    <div className="text-3xl font-extrabold text-primary sm:text-4xl">{top.crop}</div>
                    <div className="flex flex-wrap items-center gap-3">
                      <span className="text-xl font-bold tabular-nums text-foreground">
                        {money(res.ranked_by === "net" ? top.net : top.income)}
                      </span>
                      {top.profit_per_acre !== undefined && (
                        <Badge tone="green">{money(top.profit_per_acre)}/acre · {money(top.profit_per_hectare)}/ha</Badge>
                      )}
                      {top.break_even_price_rs_quintal !== undefined && (
                        <Badge tone="blue">Break-Even: {money(top.break_even_price_rs_quintal)}/qtl</Badge>
                      )}
                      {top.roi_pct !== undefined && top.roi_pct !== null && (
                        <Badge tone="gray">ROI: {top.roi_pct}%</Badge>
                      )}
                      {res.ranked_by !== "net" && <Badge tone="amber">{t("profit.estimateBadge")}</Badge>}
                    </div>

                    {top.scenarios && (
                      <div className="grid gap-2.5 sm:grid-cols-3 pt-2 text-xs">
                        {["worst", "base", "best"].map((sc) => (
                          <div key={sc} className="rounded-xl border bg-background/80 p-2.5">
                            <div className="font-semibold uppercase text-[10px] text-muted-foreground">{sc} Case</div>
                            <div className="mt-0.5 text-sm font-bold tabular-nums">
                              {money(top.scenarios[sc].net_profit ?? top.scenarios[sc].income)}
                            </div>
                            <div className="text-[11px] text-muted-foreground">
                              {top.scenarios[sc].yield_qtl} qtl @ {money(top.scenarios[sc].price_rs_qtl)}/q
                            </div>
                          </div>
                        ))}
                      </div>
                    )}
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
                    <CardDescription>Adjust mandi prices or unit costs below; CACP MSP is shown separately for reference only.</CardDescription>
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
                          <th className="px-3 py-2.5">Mandi Price & MSP</th>
                          <th className="px-3 py-2.5">{t("profit.cost", { unit: unitLabel })}</th>
                          <th className="px-3 py-2.5">Break-Even</th>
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
                              <div className="text-[11px] text-muted-foreground">{r.production_quintals ?? "-"} qtl total</div>
                              {r.error && <div className="text-xs text-destructive">{r.error}</div>}
                            </td>
                            <td className="px-3 py-2.5 tabular-nums">{r.yield_t_per_ha ?? "-"}</td>
                            <td className="px-3 py-2.5">
                              <Input
                                type="number"
                                min="0"
                                step="any"
                                className="h-8 w-24 text-xs"
                                placeholder={t("profit.needPrice")}
                                value={prices[r.crop] ?? r.price ?? ""}
                                onChange={(e) => setPrices((p) => ({ ...p, [r.crop]: e.target.value }))}
                              />
                              {r.msp_reference && (
                                <div className="mt-1 text-[10px] text-sky-700 dark:text-sky-300">
                                  MSP ({r.msp_reference.marketing_season}): {money(r.msp_reference.msp_rs_quintal)}/q
                                </div>
                              )}
                            </td>
                            <td className="px-3 py-2.5">
                              <Input
                                type="number"
                                min="0"
                                step="any"
                                className="h-8 w-24 text-xs"
                                placeholder={r.cost_per_unit ?? ""}
                                value={costs[r.crop] ?? ""}
                                onChange={(e) => setCosts((p) => ({ ...p, [r.crop]: e.target.value }))}
                              />
                            </td>
                            <td className="px-3 py-2.5 tabular-nums text-xs">
                              {r.break_even_price_rs_quintal ? `${money(r.break_even_price_rs_quintal)}/q` : "-"}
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
                  {res.msp_disclaimer && <Alert kind="info">{res.msp_disclaimer}</Alert>}
                  <List items={res.notes} tone="warn" />
                  <Alert kind="warn" className="mb-0">{res.disclaimer}</Alert>
                </CardContent>
              </Card>

              {hid.current && <FeedbackBox key={hid.current} module="profit_comparison" historyId={hid.current} kind="profit" />}
            </div>
          )}
        </div>
      </div>
    </PageTransition>
  );
}
