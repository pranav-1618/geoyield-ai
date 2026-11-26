import { api } from "./api.js";

const clamp = (v, lo, hi) => Math.min(hi, Math.max(lo, v));

/**
 * Fetch 3-tier Climate Intelligence from the backend for verified farm/district/state coordinates:
 * 1) Live Weather + 24h / 30d rain (Open-Meteo current)
 * 2) 16-day Operational Forecast & dry/heat/extreme-weather risks (Open-Meteo forecast)
 * 3) Historical Seasonal & Monthly Climatology (NASA POWER AG)
 */
export async function fetchClimateIntelligence({ state, district, season, latitude, longitude }) {
  if (!state) {
    throw new Error("Select a State / Union Territory first before fetching weather.");
  }
  return api.climateSummary({ state, district, season, latitude, longitude });
}

/**
 * Pre-fill form weather inputs from coordinate-verified Climate Intelligence, while keeping
 * historical seasonal normal rainfall strictly distinct from recent 30-day observed rain.
 */
export async function fetchWeather(district, state, season, latitude, longitude) {
  const climate = await fetchClimateIntelligence({ state, district, season, latitude, longitude });
  const live = climate.live || {};
  const hist = climate.historical || {};
  const selHist = hist.selected_season_climate || {};
  const recCl = climate.recommended_crop_climate || {};
  const loc = climate.location || {};

  const temp = (live.status === "available" ? live.temperature_c : null) ?? recCl.temperature_c ?? selHist.avg_temp_c ?? null;
  const hum = (live.status === "available" ? live.humidity_pct : null) ?? recCl.humidity_pct ?? selHist.avg_humidity_pct ?? null;
  const seasonalRain = recCl.seasonal_rainfall_mm ?? selHist.seasonal_rainfall_mm ?? null;
  const recentRain30d = live.status === "available" ? live.rainfall_30d_mm : null;

  if (temp === null && hum === null) {
    throw new Error(live.reason || hist.reason || "Weather services temporarily unavailable. Enter values manually.");
  }

  return {
    temperature: temp !== null ? clamp(Math.round(temp * 10) / 10, -10, 55) : "",
    humidity: hum !== null ? clamp(Math.round(hum), 0, 100) : "",
    // Prefer monthly/seasonal benchmark rainfall for model scale while separating full seasonal normal
    rainfall: recentRain30d !== null && recentRain30d !== undefined ? Math.round(recentRain30d * 10) / 10 : recCl.monthly_avg_rainfall_mm ?? "",
    seasonal_rainfall_mm: seasonalRain,
    rainfall_last_30d_mm: recentRain30d,
    place: loc.place_label || [loc.district, loc.state].filter(Boolean).join(", ") || [district, state].filter(Boolean).join(", "),
    climate,
  };
}
