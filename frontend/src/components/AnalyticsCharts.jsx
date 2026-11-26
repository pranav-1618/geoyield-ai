import { useMemo, useState } from "react";
import {
  ResponsiveContainer,
  AreaChart,
  Area,
  BarChart,
  Bar,
  XAxis,
  YAxis,
  CartesianGrid,
  Tooltip,
  Legend,
} from "recharts";
import { BarChart3, TrendingUp } from "lucide-react";
import { YIELD_TREND_SERIES, PREDICTED_VS_ACTUAL_CROPS } from "../data/mockTelemetry.js";
import { useLang } from "../i18n/LanguageContext.jsx";
import { Card, CardContent, CardHeader, CardTitle, CardDescription } from "./ui/card.jsx";
import { Select } from "./ui/input.jsx";
import { Badge } from "./ui/badge.jsx";

function CustomTooltip({ active, payload, label, unit = "t/ha" }) {
  if (!active || !payload?.length) return null;
  return (
    <div className="rounded-xl border bg-card/95 px-3 py-2 text-xs shadow-lg backdrop-blur-md">
      <div className="mb-1 font-semibold text-foreground">{label}</div>
      {payload.map((entry) => (
        <div key={entry.dataKey} className="flex items-center justify-between gap-4 py-0.5">
          <span className="flex items-center gap-1.5 text-muted-foreground">
            <span className="h-2 w-2 rounded-full" style={{ backgroundColor: entry.color }} />
            {entry.name}
          </span>
          <span className="font-bold tabular-nums text-foreground">
            {entry.value} {unit}
          </span>
        </div>
      ))}
    </div>
  );
}

export function AnalyticsCharts() {
  const { t } = useLang();
  const [trendCrop, setTrendCrop] = useState("All");
  const [yearFrom, setYearFrom] = useState("2020");
  const [seasonFilter, setSeasonFilter] = useState("All");

  const trendData = useMemo(
    () =>
      YIELD_TREND_SERIES.filter(
        (d) => d.crop === trendCrop && Number(d.year) >= Number(yearFrom)
      ),
    [trendCrop, yearFrom]
  );

  const compData = useMemo(
    () =>
      seasonFilter === "All"
        ? PREDICTED_VS_ACTUAL_CROPS
        : PREDICTED_VS_ACTUAL_CROPS.filter((c) => c.season === seasonFilter),
    [seasonFilter]
  );

  return (
    <div className="grid gap-5 lg:grid-cols-2">
      {/* Chart 1: Multi-year Seasonal Yield Trends */}
      <Card>
        <CardHeader className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
          <div>
            <CardTitle className="flex items-center gap-2">
              <TrendingUp className="h-4 w-4 text-primary" />
              {t("dash.trendTitle")}
            </CardTitle>
            <CardDescription className="mt-1 flex items-center gap-2">
              <span>Kharif · Rabi · Summer</span>
              <Badge tone="gray">Benchmark Series</Badge>
            </CardDescription>
          </div>
          <div className="flex items-center gap-2">
            <Select
              value={trendCrop}
              onChange={(e) => setTrendCrop(e.target.value)}
              className="h-8 w-auto text-xs"
              aria-label="Filter trend chart by crop"
            >
              <option value="All">All Crops</option>
              <option value="Rice">Rice</option>
              <option value="Maize">Maize</option>
              <option value="Wheat">Wheat</option>
            </Select>
            <Select
              value={yearFrom}
              onChange={(e) => setYearFrom(e.target.value)}
              className="h-8 w-auto text-xs"
              aria-label="Start year"
            >
              <option value="2020">2020–2025</option>
              <option value="2022">2022–2025</option>
              <option value="2023">2023–2025</option>
            </Select>
          </div>
        </CardHeader>
        <CardContent>
          <div className="h-[290px] w-full">
            <ResponsiveContainer width="100%" height="100%">
              <AreaChart data={trendData} margin={{ top: 10, right: 12, left: -16, bottom: 0 }}>
                <defs>
                  <linearGradient id="gradKharif" x1="0" y1="0" x2="0" y2="1">
                    <stop offset="5%" stopColor="#16a34a" stopOpacity={0.35} />
                    <stop offset="95%" stopColor="#16a34a" stopOpacity={0} />
                  </linearGradient>
                  <linearGradient id="gradRabi" x1="0" y1="0" x2="0" y2="1">
                    <stop offset="5%" stopColor="#0ea5e9" stopOpacity={0.32} />
                    <stop offset="95%" stopColor="#0ea5e9" stopOpacity={0} />
                  </linearGradient>
                </defs>
                <CartesianGrid strokeDasharray="3 3" stroke="hsl(var(--border))" vertical={false} />
                <XAxis dataKey="year" tick={{ fontSize: 12, fill: "hsl(var(--muted-foreground))" }} axisLine={false} tickLine={false} />
                <YAxis tick={{ fontSize: 12, fill: "hsl(var(--muted-foreground))" }} axisLine={false} tickLine={false} />
                <Tooltip content={<CustomTooltip />} />
                <Legend wrapperStyle={{ fontSize: "12px", paddingTop: "8px" }} />
                <Area
                  type="monotone"
                  dataKey="Kharif"
                  stroke="#16a34a"
                  strokeWidth={2.5}
                  fill="url(#gradKharif)"
                />
                <Area
                  type="monotone"
                  dataKey="Rabi"
                  stroke="#0ea5e9"
                  strokeWidth={2.5}
                  fill="url(#gradRabi)"
                />
                <Area
                  type="monotone"
                  dataKey="Summer"
                  stroke="#f59e0b"
                  strokeWidth={2}
                  fillOpacity={0}
                />
              </AreaChart>
            </ResponsiveContainer>
          </div>
        </CardContent>
      </Card>

      {/* Chart 2: Predicted vs Actual Yield by Crop */}
      <Card>
        <CardHeader className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
          <div>
            <CardTitle className="flex items-center gap-2">
              <BarChart3 className="h-4 w-4 text-primary" />
              {t("dash.predVsActTitle")}
            </CardTitle>
            <CardDescription className="mt-1 flex items-center gap-2">
              <span>Model Forecast vs Recorded Harvest (t/ha)</span>
              <Badge tone="gray">Benchmark Series</Badge>
            </CardDescription>
          </div>
          <Select
            value={seasonFilter}
            onChange={(e) => setSeasonFilter(e.target.value)}
            className="h-8 w-auto text-xs"
            aria-label="Filter comparison chart by season"
          >
            <option value="All">All Seasons</option>
            <option value="Kharif">Kharif</option>
            <option value="Rabi">Rabi</option>
          </Select>
        </CardHeader>
        <CardContent>
          <div className="h-[290px] w-full">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={compData} margin={{ top: 10, right: 12, left: -16, bottom: 0 }} barGap={4}>
                <CartesianGrid strokeDasharray="3 3" stroke="hsl(var(--border))" vertical={false} />
                <XAxis dataKey="crop" tick={{ fontSize: 11, fill: "hsl(var(--muted-foreground))" }} axisLine={false} tickLine={false} />
                <YAxis tick={{ fontSize: 12, fill: "hsl(var(--muted-foreground))" }} axisLine={false} tickLine={false} />
                <Tooltip content={<CustomTooltip />} />
                <Legend wrapperStyle={{ fontSize: "12px", paddingTop: "8px" }} />
                <Bar dataKey="predicted" name="Predicted" fill="#16a34a" radius={[6, 6, 0, 0]} maxBarSize={26} />
                <Bar dataKey="actual" name="Actual" fill="#0ea5e9" radius={[6, 6, 0, 0]} maxBarSize={26} />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </CardContent>
      </Card>
    </div>
  );
}
