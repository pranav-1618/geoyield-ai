import { useEffect, useMemo, useState } from "react";
import { MapContainer, TileLayer, CircleMarker, Popup, useMap } from "react-leaflet";
import { useNavigate } from "react-router-dom";
import { Layers, MapPin, Droplets, CloudRain, TrendingUp, ArrowRight, Compass } from "lucide-react";
import { REGION_TELEMETRY } from "../data/mockTelemetry.js";
import { useLang } from "../i18n/LanguageContext.jsx";
import { useTheme } from "../context/ThemeContext.jsx";
import { Card, CardContent, CardHeader, CardTitle, CardDescription } from "./ui/card.jsx";
import { Badge } from "./ui/badge.jsx";
import { Button } from "./ui/button.jsx";
import { Select } from "./ui/input.jsx";

function yieldColor(y) {
  if (y >= 4.5) return "#15803d"; // deep green high yield
  if (y >= 3.2) return "#22c55e"; // vibrant green
  if (y >= 2.2) return "#eab308"; // amber medium yield
  return "#ea580c"; // terracotta lower yield
}

function FlyToRegion({ target }) {
  const map = useMap();
  useEffect(() => {
    if (!target) return;
    map.flyTo([target.lat, target.lng], target.zoom ?? 7, {
      animate: true,
      duration: 1.1,
    });
  }, [map, target]);
  return null;
}

export default function YieldMap() {
  const { t } = useLang();
  const { theme } = useTheme();
  const navigate = useNavigate();

  const [layer, setLayer] = useState("street"); // street | satellite
  const [cropFilter, setCropFilter] = useState("All");
  const [selectedId, setSelectedId] = useState(REGION_TELEMETRY[0].id);
  const [flyTarget, setFlyTarget] = useState(null);

  const crops = useMemo(
    () => ["All", ...Array.from(new Set(REGION_TELEMETRY.map((r) => r.primaryCrop)))],
    []
  );

  const regions = useMemo(() => {
    if (cropFilter === "All") return REGION_TELEMETRY;
    return REGION_TELEMETRY.filter((r) => r.primaryCrop === cropFilter);
  }, [cropFilter]);

  const selected = useMemo(
    () => regions.find((r) => r.id === selectedId) || regions[0] || REGION_TELEMETRY[0],
    [regions, selectedId]
  );

  function selectRegion(region, zoom = 7) {
    setSelectedId(region.id);
    setFlyTarget({ lat: region.lat, lng: region.lng, zoom });
  }

  function resetOverview() {
    setFlyTarget({ lat: 20.2, lng: 78.9, zoom: 5 });
  }

  const streetUrl =
    theme === "dark" && layer === "street"
      ? "https://{s}.basemaps.cartocdn.com/dark_all/{z}/{x}/{y}{r}.png"
      : "https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png";

  const tileUrl =
    layer === "satellite"
      ? "https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}"
      : streetUrl;

  const tileAttr =
    layer === "satellite"
      ? "Tiles &copy; Esri"
      : "&copy; OpenStreetMap contributors";

  return (
    <Card className="overflow-hidden">
      <CardHeader className="flex flex-col gap-3 border-b bg-card sm:flex-row sm:items-center sm:justify-between">
        <div>
          <div className="flex flex-wrap items-center gap-2">
            <CardTitle className="flex items-center gap-2 text-lg">
              <MapPin className="h-5 w-5 text-primary" />
              {t("dash.mapTitle")}
            </CardTitle>
            <Badge tone="blue">{t("dash.demoBadge")}</Badge>
          </div>
          <CardDescription className="mt-1">{t("dash.mapSub")}</CardDescription>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <Select
            value={cropFilter}
            onChange={(e) => {
              const nextCrop = e.target.value;
              setCropFilter(nextCrop);
              const first =
                nextCrop === "All"
                  ? REGION_TELEMETRY[0]
                  : REGION_TELEMETRY.find((r) => r.primaryCrop === nextCrop);
              if (first) selectRegion(first, 6);
            }}
            className="h-9 w-auto min-w-[130px] text-xs"
            aria-label="Filter map by crop"
          >
            {crops.map((c) => (
              <option key={c} value={c}>
                {c === "All" ? `${t("common.crop")}: ${t("common.all")}` : c}
              </option>
            ))}
          </Select>

          <Select
            value={selected?.id || ""}
            onChange={(e) => {
              const found = regions.find((r) => r.id === e.target.value);
              if (found) selectRegion(found, 8);
            }}
            className="h-9 w-auto min-w-[165px] text-xs"
            aria-label="Jump to district"
          >
            {regions.map((r) => (
              <option key={r.id} value={r.id}>
                {r.district}, {r.state}
              </option>
            ))}
          </Select>

          <div className="inline-flex rounded-xl border bg-secondary/60 p-0.5">
            <button
              type="button"
              onClick={() => setLayer("street")}
              className={`inline-flex items-center gap-1 rounded-lg px-2.5 py-1 text-xs font-semibold transition ${
                layer === "street"
                  ? "bg-card text-foreground shadow-sm"
                  : "text-muted-foreground hover:text-foreground"
              }`}
            >
              <Layers className="h-3.5 w-3.5" />
              {t("dash.layerStreet")}
            </button>
            <button
              type="button"
              onClick={() => setLayer("satellite")}
              className={`inline-flex items-center gap-1 rounded-lg px-2.5 py-1 text-xs font-semibold transition ${
                layer === "satellite"
                  ? "bg-card text-foreground shadow-sm"
                  : "text-muted-foreground hover:text-foreground"
              }`}
            >
              {t("dash.layerSat")}
            </button>
          </div>

          <Button type="button" variant="outline" size="sm" onClick={resetOverview} title="Reset map zoom">
            <Compass className="h-3.5 w-3.5" />
          </Button>
        </div>
      </CardHeader>

      <CardContent className="p-0">
        <div className="grid lg:grid-cols-[1.65fr_1fr]">
          {/* Interactive Map Canvas */}
          <div className="relative h-[380px] sm:h-[430px] w-full border-b lg:border-b-0 lg:border-r">
            <MapContainer
              center={[18.1, 79.2]}
              zoom={5}
              scrollWheelZoom={false}
              className="h-full w-full rounded-none"
            >
              <TileLayer key={layer + theme} attribution={tileAttr} url={tileUrl} />
              <FlyToRegion target={flyTarget} />

              {regions.map((reg) => {
                const isSelected = selected?.id === reg.id;
                const color = yieldColor(reg.predictedYieldHa);
                const radius = Math.max(9, Math.min(20, reg.predictedYieldHa * 3.1));
                return (
                  <CircleMarker
                    key={reg.id}
                    center={[reg.lat, reg.lng]}
                    radius={isSelected ? radius + 4 : radius}
                    pathOptions={{
                      color: isSelected ? "#ffffff" : color,
                      weight: isSelected ? 3 : 2,
                      fillColor: color,
                      fillOpacity: isSelected ? 0.92 : 0.72,
                    }}
                    eventHandlers={{
                      click: () => selectRegion(reg, 8),
                    }}
                  >
                    <Popup>
                      <div className="min-w-[180px] space-y-1.5 text-xs">
                        <div className="font-bold text-sm">
                          {reg.district}, {reg.state}
                        </div>
                        <div className="flex justify-between gap-4">
                          <span className="opacity-75">Primary Crop:</span>
                          <b>{reg.primaryCrop} ({reg.season})</b>
                        </div>
                        <div className="flex justify-between gap-4">
                          <span className="opacity-75">Predicted Yield:</span>
                          <b className="text-emerald-600 dark:text-emerald-400">
                            {reg.predictedYieldHa.toFixed(2)} t/ha
                          </b>
                        </div>
                        <div className="flex justify-between gap-4">
                          <span className="opacity-75">NDVI Index:</span>
                          <b>{reg.ndvi}</b>
                        </div>
                      </div>
                    </Popup>
                  </CircleMarker>
                );
              })}
            </MapContainer>

            {/* Yield Legend Overlay */}
            <div className="pointer-events-none absolute bottom-3 left-3 z-[400] flex flex-wrap items-center gap-2.5 rounded-xl border bg-card/90 px-3 py-1.5 text-[11px] font-medium shadow-md backdrop-blur-md">
              <span className="inline-flex items-center gap-1">
                <span className="h-2.5 w-2.5 rounded-full bg-[#15803d]" /> &ge;4.5 t/ha
              </span>
              <span className="inline-flex items-center gap-1">
                <span className="h-2.5 w-2.5 rounded-full bg-[#22c55e]" /> 3.2–4.5
              </span>
              <span className="inline-flex items-center gap-1">
                <span className="h-2.5 w-2.5 rounded-full bg-[#eab308]" /> 2.2–3.2
              </span>
              <span className="inline-flex items-center gap-1">
                <span className="h-2.5 w-2.5 rounded-full bg-[#ea580c]" /> &lt;2.2
              </span>
            </div>
          </div>

          {/* Selected Region Telemetry Insights Side Panel */}
          {selected && (
            <div className="flex flex-col justify-between p-5 sm:p-6 bg-card">
              <div className="space-y-4">
                <div className="flex items-start justify-between gap-2">
                  <div>
                    <div className="text-xs font-semibold uppercase tracking-wider text-primary">
                      {selected.state} · {selected.season}
                    </div>
                    <h4 className="text-xl font-bold text-foreground">{selected.district}</h4>
                    <p className="text-xs text-muted-foreground">{selected.soilType}</p>
                  </div>
                  <Badge tone="green">{selected.confidence}% Conf.</Badge>
                </div>

                {/* Highlight KPI pair */}
                <div className="grid grid-cols-2 gap-3">
                  <div className="rounded-xl border bg-secondary/45 p-3">
                    <div className="flex items-center gap-1.5 text-xs text-muted-foreground">
                      <TrendingUp className="h-3.5 w-3.5 text-primary" />
                      Predicted Yield
                    </div>
                    <div className="mt-1 text-xl font-bold tabular-nums text-foreground">
                      {selected.predictedYieldHa.toFixed(2)}{" "}
                      <span className="text-xs font-normal text-muted-foreground">t/ha</span>
                    </div>
                    <div className="text-[11px] text-muted-foreground">
                      Actual: {selected.actualYieldHa.toFixed(2)} t/ha
                    </div>
                  </div>
                  <div className="rounded-xl border bg-secondary/45 p-3">
                    <div className="flex items-center gap-1.5 text-xs text-muted-foreground">
                      <CloudRain className="h-3.5 w-3.5 text-sky-500" />
                      30d / Seasonal Rain
                    </div>
                    <div className="mt-1 text-xl font-bold tabular-nums text-foreground">
                      {selected.rainfallMm}{" "}
                      <span className="text-xs font-normal text-muted-foreground">mm</span>
                    </div>
                    <div className="text-[11px] text-muted-foreground flex items-center gap-1">
                      <Droplets className="h-3 w-3 text-sky-500" />
                      Soil moisture {selected.moisturePct}%
                    </div>
                  </div>
                </div>

                {/* Soil & Vegetation Matrix */}
                <div className="space-y-2 rounded-xl border p-3.5">
                  <div className="flex items-center justify-between text-xs font-semibold text-muted-foreground">
                    <span>Soil Nutrient Profile (NPK &amp; pH)</span>
                    <span>NDVI: {selected.ndvi}</span>
                  </div>
                  <div className="grid grid-cols-4 gap-2 text-center">
                    <div className="rounded-lg bg-secondary/60 py-1.5">
                      <div className="text-[10px] text-muted-foreground">N</div>
                      <div className="text-sm font-bold tabular-nums">{selected.npk.n}</div>
                    </div>
                    <div className="rounded-lg bg-secondary/60 py-1.5">
                      <div className="text-[10px] text-muted-foreground">P</div>
                      <div className="text-sm font-bold tabular-nums">{selected.npk.p}</div>
                    </div>
                    <div className="rounded-lg bg-secondary/60 py-1.5">
                      <div className="text-[10px] text-muted-foreground">K</div>
                      <div className="text-sm font-bold tabular-nums">{selected.npk.k}</div>
                    </div>
                    <div className="rounded-lg bg-secondary/60 py-1.5">
                      <div className="text-[10px] text-muted-foreground">pH</div>
                      <div className="text-sm font-bold tabular-nums">{selected.npk.ph}</div>
                    </div>
                  </div>
                </div>
              </div>

              <div className="mt-5 flex flex-wrap gap-2">
                <Button
                  type="button"
                  className="w-full"
                  onClick={() =>
                    navigate("/yield-prediction", {
                      state: {
                        prefill: {
                          state: selected.state,
                          district: selected.district,
                          crop: selected.primaryCrop,
                          season: selected.season,
                          soil_type: selected.soilType,
                        },
                      },
                    })
                  }
                >
                  {t("dash.predictRegion")}
                  <ArrowRight className="h-4 w-4" />
                </Button>
              </div>
            </div>
          )}
        </div>
      </CardContent>
    </Card>
  );
}
