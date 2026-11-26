import { useEffect, useMemo, useState } from "react";
import { ResponsiveContainer, BarChart, Bar as ReBar, XAxis, YAxis, Tooltip, CartesianGrid } from "recharts";
import { CheckCircle2, Database, ExternalLink, Map, Search, XCircle } from "lucide-react";
import { api } from "../services/api.js";
import { PageHeader, Field, Alert, Spinner, EmptyState, Badge } from "../components/ui.jsx";
import { Card, CardContent, CardHeader, CardTitle, CardDescription } from "../components/ui/card.jsx";
import { Input } from "../components/ui/input.jsx";
import { SearchableSelect } from "../components/ui/searchable-select.jsx";
import { PageTransition } from "../components/ui/animated.jsx";

const TIER_TONE = {
  "Strong data coverage": "green",
  "Moderate data coverage": "blue",
  "Limited data coverage": "amber",
  "Insufficient data": "red",
};

export default function DataCoverage() {
  const [summaryData, setSummaryData] = useState(null);
  const [selectedState, setSelectedState] = useState("");
  const [stateDetail, setStateDetail] = useState(null);
  const [query, setQuery] = useState("");
  const [tierFilter, setTierFilter] = useState("all");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  useEffect(() => {
    setLoading(true);
    api
      .coverageSummary()
      .then((res) => {
        setSummaryData(res);
      })
      .catch((e) => setError(e.message))
      .finally(() => setLoading(false));
  }, []);

  useEffect(() => {
    if (!selectedState) {
      setStateDetail(null);
      return;
    }
    api
      .coverageByState(selectedState)
      .then(setStateDetail)
      .catch(() => setStateDetail(null));
  }, [selectedState]);

  const statesList = summaryData?.states || [];
  const stateOptions = useMemo(
    () =>
      statesList.map((s) => ({
        value: s.state,
        label: s.state,
        badge: s.type === "UT" ? "UT" : "State",
        sublabel: `${s.districts_covered}/${s.total_districts} districts · ${s.crop_records.toLocaleString()} rows`,
      })),
    [statesList]
  );

  const tierChartData = useMemo(() => {
    const tb = summaryData?.summary?.tier_breakdown || {};
    return Object.entries(tb).map(([tier, count]) => ({ tier: tier.replace(" data coverage", "").replace(" data", ""), count }));
  }, [summaryData]);

  const districtRows = useMemo(() => {
    const raw = stateDetail?.districts || [];
    const q = query.trim().toLowerCase();
    return raw.filter((d) => {
      if (tierFilter !== "all" && d.reliability_tier !== tierFilter) return false;
      if (q && !d.district?.toLowerCase().includes(q)) return false;
      return true;
    });
  }, [stateDetail, query, tierFilter]);

  const filteredStateRows = useMemo(() => {
    const q = query.trim().toLowerCase();
    if (!q) return statesList;
    return statesList.filter((s) => s.state.toLowerCase().includes(q));
  }, [statesList, query]);

  const s = summaryData?.summary || {};

  return (
    <PageTransition>
      <PageHeader
        icon={<Database className="h-5 w-5" />}
        title="Pan-India Agricultural Data Coverage Dashboard"
        subtitle="Transparent regional evidence audit across all 28 States, 8 Union Territories, and 779 LGD & Gazette districts."
        badge={summaryData?.generated_at ? `Updated ${summaryData.generated_at.slice(0, 10)}` : "Dataset Provenance"}
      />

      <div className="mx-auto max-w-[1320px] space-y-6 px-4 py-6 sm:px-6 sm:py-8">
        <Alert>{error}</Alert>
        {loading && <Spinner text="Loading Pan-India coverage statistics..." />}

        {summaryData && (
          <>
            {/* KPI Summary Row */}
            <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-5">
              <Card>
                <CardContent className="p-4">
                  <div className="text-xs font-semibold uppercase text-muted-foreground">States & UTs Supported</div>
                  <div className="mt-1 text-2xl font-bold">{s.total_states_and_uts || 36}</div>
                  <div className="text-xs text-muted-foreground">{s.states_with_crop_records || 0} with historical DES records</div>
                </CardContent>
              </Card>
              <Card>
                <CardContent className="p-4">
                  <div className="text-xs font-semibold uppercase text-muted-foreground">Official Districts</div>
                  <div className="mt-1 text-2xl font-bold">{s.total_districts || 779}</div>
                  <div className="text-xs text-muted-foreground">{s.districts_with_crop_records || 0} with APY crop data</div>
                </CardContent>
              </Card>
              <Card>
                <CardContent className="p-4">
                  <div className="text-xs font-semibold uppercase text-muted-foreground">Unified DES Observations</div>
                  <div className="mt-1 text-2xl font-bold">{(s.total_unified_records || 0).toLocaleString()}</div>
                  <div className="text-xs text-muted-foreground">Years {s.min_year}–{s.max_year} ({s.unique_crops} crops)</div>
                </CardContent>
              </Card>
              <Card>
                <CardContent className="p-4">
                  <div className="text-xs font-semibold uppercase text-muted-foreground">Strong Coverage Districts</div>
                  <div className="mt-1 text-2xl font-bold text-emerald-600">{s.tier_breakdown?.["Strong data coverage"] || 0}</div>
                  <div className="text-xs text-muted-foreground">
                    Moderate: {s.tier_breakdown?.["Moderate data coverage"] || 0} · Limited:{" "}
                    {s.tier_breakdown?.["Limited data coverage"] || 0}
                  </div>
                </CardContent>
              </Card>
              <Card>
                <CardContent className="p-4">
                  <div className="text-xs font-semibold uppercase text-muted-foreground">Soil SHC Imports</div>
                  <div className="mt-1 text-2xl font-bold">{s.districts_with_soil_data || 0}</div>
                  <div className="text-xs text-muted-foreground">Farm SHC inputs / unknown mode always supported</div>
                </CardContent>
              </Card>
            </div>

            {/* Interactive Explorer & Tier Distribution */}
            <div className="grid gap-6 lg:grid-cols-[1.2fr_0.8fr]">
              <Card>
                <CardHeader>
                  <CardTitle className="flex items-center gap-2 text-base">
                    <Map className="h-4 w-4 text-primary" />
                    Inspect State & District Evidence Quality
                  </CardTitle>
                  <CardDescription>
                    Select any Indian State/UT to inspect district-level record counts, years, Soil SHC, Climate API, and Yield availability.
                  </CardDescription>
                </CardHeader>
                <CardContent className="grid gap-4 sm:grid-cols-2">
                  <Field label="Filter by State / UT">
                    <SearchableSelect
                      options={stateOptions}
                      value={selectedState}
                      onChange={setSelectedState}
                      placeholder="All India (State summary)"
                      searchPlaceholder="Search any State or UT..."
                      allowClear
                    />
                  </Field>
                  <Field label="Search State / District">
                    <div className="relative">
                      <Search className="pointer-events-none absolute left-3 top-3 h-4 w-4 text-muted-foreground" />
                      <Input
                        className="pl-9"
                        value={query}
                        onChange={(e) => setQuery(e.target.value)}
                        placeholder={selectedState ? "Filter districts..." : "Filter states..."}
                      />
                    </div>
                  </Field>
                  {selectedState && (
                    <div className="sm:col-span-2 flex flex-wrap gap-2">
                      {["all", "Strong data coverage", "Moderate data coverage", "Limited data coverage", "Insufficient data"].map((tKey) => (
                        <button
                          key={tKey}
                          type="button"
                          onClick={() => setTierFilter(tKey)}
                          className={`rounded-lg border px-2.5 py-1 text-xs font-medium transition ${
                            tierFilter === tKey ? "bg-primary text-primary-foreground border-primary" : "bg-background hover:bg-muted"
                          }`}
                        >
                          {tKey === "all" ? "All Tiers" : tKey}
                        </button>
                      ))}
                    </div>
                  )}
                </CardContent>
              </Card>

              <Card>
                <CardHeader className="pb-2">
                  <CardTitle className="text-base">District Reliability Tier Breakdown (779 Districts)</CardTitle>
                </CardHeader>
                <CardContent className="h-[190px] w-full">
                  <ResponsiveContainer width="100%" height="100%">
                    <BarChart data={tierChartData} margin={{ top: 8, right: 12, left: -12, bottom: 0 }}>
                      <CartesianGrid strokeDasharray="3 3" stroke="hsl(var(--border))" />
                      <XAxis dataKey="tier" tick={{ fontSize: 11, fill: "hsl(var(--muted-foreground))" }} />
                      <YAxis tick={{ fontSize: 11, fill: "hsl(var(--muted-foreground))" }} />
                      <Tooltip
                        contentStyle={{
                          borderRadius: "10px",
                          fontSize: "12px",
                          backgroundColor: "hsl(var(--card))",
                          borderColor: "hsl(var(--border))",
                        }}
                      />
                      <ReBar dataKey="count" fill="#059669" radius={[6, 6, 0, 0]} />
                    </BarChart>
                  </ResponsiveContainer>
                </CardContent>
              </Card>
            </div>

            {/* District or State Table */}
            <Card>
              <CardHeader className="pb-3">
                <CardTitle className="text-base">
                  {selectedState ? `${selectedState} — District Coverage (${districtRows.length} districts shown)` : "State & UT Agricultural Coverage Summary (36 Regions)"}
                </CardTitle>
              </CardHeader>
              <CardContent className="overflow-x-auto">
                {selectedState ? (
                  districtRows.length === 0 ? (
                    <EmptyState icon={<Database className="h-5 w-5" />} title="No matching districts" description="Clear filters to inspect all districts." />
                  ) : (
                    <table className="w-full text-xs sm:text-sm">
                      <thead>
                        <tr className="border-b text-left text-muted-foreground">
                          <th className="py-2 pr-3">District</th>
                          <th className="py-2 px-2">DES Records</th>
                          <th className="py-2 px-2">Crops</th>
                          <th className="py-2 px-2">Years</th>
                          <th className="py-2 px-2">Soil SHC</th>
                          <th className="py-2 px-2">Weather</th>
                          <th className="py-2 px-2">Yield</th>
                          <th className="py-2 px-2">Validated Crops</th>
                          <th className="py-2 pl-2">Reliability Tier</th>
                        </tr>
                      </thead>
                      <tbody>
                        {districtRows.map((d) => (
                          <tr key={d.district} className="border-b last:border-0 hover:bg-muted/20">
                            <td className="py-2.5 pr-3 font-medium">
                              {d.district}
                              {d.is_new_gazette && (
                                <span className="ml-1.5 rounded bg-amber-500/15 px-1.5 py-0.5 text-[10px] text-amber-700 dark:text-amber-300">
                                  New Gazette
                                </span>
                              )}
                            </td>
                            <td className="py-2.5 px-2 tabular-nums">{d.crop_records.toLocaleString()}</td>
                            <td className="py-2.5 px-2 tabular-nums">{d.unique_crops}</td>
                            <td className="py-2.5 px-2 tabular-nums">
                              {d.years_covered > 0 ? `${d.min_year}–${d.max_year} (${d.years_covered}y)` : "-"}
                            </td>
                            <td className="py-2.5 px-2">
                              {d.soil_available ? <CheckCircle2 className="h-4 w-4 text-emerald-600" /> : <XCircle className="h-4 w-4 text-muted-foreground/50" />}
                            </td>
                            <td className="py-2.5 px-2">
                              {d.weather_available ? <CheckCircle2 className="h-4 w-4 text-emerald-600" /> : <XCircle className="h-4 w-4 text-muted-foreground/50" />}
                            </td>
                            <td className="py-2.5 px-2">
                              {d.yield_available ? <CheckCircle2 className="h-4 w-4 text-emerald-600" /> : <XCircle className="h-4 w-4 text-muted-foreground/50" />}
                            </td>
                            <td className="py-2.5 px-2 tabular-nums">{d.validated_rec_crops}</td>
                            <td className="py-2.5 pl-2">
                              <Badge tone={TIER_TONE[d.reliability_tier] || "gray"}>{d.reliability_tier}</Badge>
                            </td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  )
                ) : (
                  <table className="w-full text-xs sm:text-sm">
                    <thead>
                      <tr className="border-b text-left text-muted-foreground">
                        <th className="py-2 pr-3">State / UT</th>
                        <th className="py-2 px-2">Type</th>
                        <th className="py-2 px-2">Covered / Total Districts</th>
                        <th className="py-2 px-2">DES Crop Records</th>
                        <th className="py-2 px-2">Unique Crops</th>
                        <th className="py-2 px-2">Years Covered</th>
                        <th className="py-2 px-2">Strong Tiers</th>
                        <th className="py-2 pl-2">Inspect</th>
                      </tr>
                    </thead>
                    <tbody>
                      {filteredStateRows.map((st) => (
                        <tr key={st.state} className="border-b last:border-0 hover:bg-muted/20">
                          <td className="py-2.5 pr-3 font-semibold">{st.state}</td>
                          <td className="py-2.5 px-2">
                            <Badge tone={st.type === "UT" ? "blue" : "gray"}>{st.type}</Badge>
                          </td>
                          <td className="py-2.5 px-2 tabular-nums">
                            {st.districts_covered} / {st.total_districts}
                          </td>
                          <td className="py-2.5 px-2 tabular-nums">{st.crop_records.toLocaleString()}</td>
                          <td className="py-2.5 px-2 tabular-nums">{st.unique_crops}</td>
                          <td className="py-2.5 px-2 tabular-nums">
                            {st.years_covered > 0 ? `${st.min_year}–${st.max_year}` : "No DES file"}
                          </td>
                          <td className="py-2.5 px-2 tabular-nums text-emerald-600 font-medium">{st.strong_districts}</td>
                          <td className="py-2.5 pl-2">
                            <button
                              type="button"
                              onClick={() => setSelectedState(st.state)}
                              className="text-xs font-semibold text-primary hover:underline"
                            >
                              View Districts →
                            </button>
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                )}
              </CardContent>
            </Card>

            {/* Official Data Sources Provenance Registry */}
            {summaryData.sources?.length > 0 && (
              <Card>
                <CardHeader>
                  <CardTitle className="text-base">Verified Official Sources & Data Freshness</CardTitle>
                </CardHeader>
                <CardContent className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
                  {summaryData.sources.map((src) => (
                    <div key={src.id} className="rounded-xl border bg-background p-3.5 text-xs space-y-1.5">
                      <div className="flex items-start justify-between gap-2">
                        <span className="font-semibold text-foreground">{src.name}</span>
                        <Badge tone="blue">{src.integration_status || "integrated"}</Badge>
                      </div>
                      <div className="text-muted-foreground font-medium">{src.provider}</div>
                      <div className="text-muted-foreground">
                        Resolution: {src.geo_resolution || "-"} · {src.dataset_years || "-"}
                      </div>
                      <div className="text-muted-foreground">Units: {src.units || "-"}</div>
                      {src.limitations && <div className="text-amber-700 dark:text-amber-300">{src.limitations}</div>}
                      <div className="flex items-center justify-between pt-1 text-[11px] text-muted-foreground">
                        <span>Retrieved: {src.retrieval_date || "Live"}</span>
                        {src.source_url && (
                          <a href={src.source_url} target="_blank" rel="noreferrer" className="inline-flex items-center gap-1 text-primary hover:underline">
                            Source <ExternalLink className="h-3 w-3" />
                          </a>
                        )}
                      </div>
                    </div>
                  ))}
                </CardContent>
              </Card>
            )}
          </>
        )}
      </div>
    </PageTransition>
  );
}
