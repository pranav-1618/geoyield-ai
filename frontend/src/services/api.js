export const BASE = import.meta.env.VITE_API_URL || "http://localhost:8000";
let LANG = "en";
const NO_BACKEND = {
  en: "Cannot reach the GeoYield backend. Start it with .\\run-backend.ps1 and check it is running at ",
  hi: "GeoYield बैकएंड से संपर्क नहीं हो पा रहा। इसे .\\run-backend.ps1 से शुरू करें और जाँचें कि यह यहाँ चल रहा है: ",
  te: "GeoYield బ్యాకెండ్‌ను చేరుకోలేకపోతున్నాం. దీన్ని .\\run-backend.ps1 తో ప్రారంభించి ఇక్కడ నడుస్తుందో చూడండి: ",
};
export const setApiLang = (l) => {
  LANG = l;
};

async function request(path, options = {}) {
  let res;
  try {
    res = await fetch(`${BASE}${path}`, options);
  } catch {
    throw new Error((NO_BACKEND[LANG] || NO_BACKEND.en) + BASE);
  }
  let data = null;
  try {
    data = await res.json();
  } catch {
    /* empty body */
  }
  if (!res.ok) {
    const d = data?.detail;
    let msg = "Request failed (" + res.status + ")";
    if (typeof d === "string") msg = d;
    else if (Array.isArray(d)) msg = d.map((e) => `${(e.loc || []).slice(1).join(".")}: ${e.msg}`).join("; ");
    const err = new Error(msg);
    err.status = res.status;
    throw err;
  }
  return data;
}

const json = (body) => ({
  method: "POST",
  headers: { "Content-Type": "application/json" },
  body: JSON.stringify({ ...body, lang: LANG }),
});

export const api = {
  status: () => request("/api/status"),

  // Pan-India Geography
  geoStates: () => request("/api/geo/states"),
  geoDistricts: (state, q = "") =>
    request(`/api/geo/districts?state=${encodeURIComponent(state)}${q ? `&q=${encodeURIComponent(q)}` : ""}`),
  geoSubdistricts: (state, district, q = "") =>
    request(
      `/api/geo/subdistricts?state=${encodeURIComponent(state)}&district=${encodeURIComponent(district)}${
        q ? `&q=${encodeURIComponent(q)}` : ""
      }`
    ),
  geoResolve: (state, district) =>
    request(`/api/geo/resolve?state=${encodeURIComponent(state)}${district ? `&district=${encodeURIComponent(district)}` : ""}`),

  // Climate Intelligence Engine (coordinate-verified)
  climateSummary: ({ state, district, season, latitude, longitude }) => {
    const qs = new URLSearchParams({ state });
    if (district) qs.set("district", district);
    if (season) qs.set("season", season);
    if (latitude !== "" && latitude !== null && latitude !== undefined) qs.set("latitude", String(latitude));
    if (longitude !== "" && longitude !== null && longitude !== undefined) qs.set("longitude", String(longitude));
    return request(`/api/climate/summary?${qs.toString()}`);
  },

  // Data Coverage Dashboard
  coverageSummary: () => request("/api/coverage/summary"),
  coverageByState: (state) => request(`/api/coverage/state/${encodeURIComponent(state)}`),
  coverageByDistrict: (state, district) =>
    request(`/api/coverage/district?state=${encodeURIComponent(state)}${district ? `&district=${encodeURIComponent(district)}` : ""}`),

  // Soil Health, Crop Recommendation, Yield, Health
  soilAnalyze: (b) => request("/api/soil/analyze", json(b)),
  recommendCrop: (b) => request("/api/crop/recommend", json(b)),
  yieldOptions: () => request("/api/yield/options"),
  predictYield: (b) => request("/api/yield/predict", json(b)),
  healthSymptoms: (b) => request("/api/health/symptoms", json(b)),
  healthImage: (file, crop, relocalize = false) => {
    const fd = new FormData();
    fd.append("file", file);
    const q = `?lang=${LANG}` + (crop ? `&crop=${encodeURIComponent(crop)}` : "") + (relocalize ? "&relocalize=true" : "");
    return request(`/api/health/image${q}`, { method: "POST", body: fd });
  },

  // Fertilizers
  fertilizers: () => request(`/api/fertilizers?lang=${LANG}`),
  problems: () => request(`/api/problems?lang=${LANG}`),
  areaCrops: (state, district, season) =>
    request(
      `/api/area/crops?state=${encodeURIComponent(state)}` +
        (district ? `&district=${encodeURIComponent(district)}` : "") +
        (season ? `&season=${encodeURIComponent(season)}` : "")
    ),
  evaluateFertilizer: (b) => request("/api/fertilizer/evaluate", json(b)),
  recommendFertilizer: (b) => request("/api/fertilizer/recommend", json(b)),
  parseFertilizerReport: (file) => {
    const fd = new FormData();
    fd.append("file", file);
    return request("/api/fertilizer/parse-report", { method: "POST", body: fd });
  },

  // Profit & Schemes
  profitOptions: (state, district, season) =>
    request(
      `/api/profit/options?state=${encodeURIComponent(state)}` +
        (district ? `&district=${encodeURIComponent(district)}` : "") +
        (season ? `&season=${encodeURIComponent(season)}` : "")
    ),
  profitCompare: (b) => request("/api/profit/compare", json(b)),
  schemes: (state, crop, season, opts = {}) => {
    const qs = new URLSearchParams({ lang: LANG });
    if (state) qs.set("state", state);
    if (opts.district) qs.set("district", opts.district);
    if (crop) qs.set("crop", crop);
    if (season) qs.set("season", season);
    if (opts.landholding_category) qs.set("landholding_category", opts.landholding_category);
    if (opts.irrigation_category) qs.set("irrigation_category", opts.irrigation_category);
    return request(`/api/schemes?${qs.toString()}`);
  },

  // Feedback & History
  sendFeedback: (b) => request("/api/feedback", json(b)),
  feedbackSummary: () => request("/api/feedback/summary"),
  history: (module, limit = 50) => request(`/api/history?limit=${limit}${module ? `&module=${module}` : ""}`),

  // Universal Multilingual Voice / Conversational Assistant
  assistantCapabilities: () => request("/api/assistant/capabilities"),
  assistantConverse: (b) => request("/api/assistant/converse", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(b) }),
  assistantTranscribe: (blob, lang = "en") => {
    const fd = new FormData();
    fd.append("file", blob, "speech.webm");
    fd.append("lang", lang);
    return request("/api/assistant/transcribe", { method: "POST", body: fd });
  },
  assistantClearSession: (sessionId) => request(`/api/assistant/session/${encodeURIComponent(sessionId)}`, { method: "DELETE" }),
};

/** Convert form strings into a clean payload: numbers parsed, empty values dropped. */
export function cleanPayload(values, numericKeys) {
  const out = {};
  for (const [k, v] of Object.entries(values)) {
    if (v === "" || v === null || v === undefined) continue;
    out[k] = numericKeys.includes(k) ? Number(v) : typeof v === "string" ? v.trim() : v;
  }
  return out;
}

/** Fallback voice from the backend (gTTS). Returns an audio Blob. */
export async function ttsBlob(text, lang) {
  let res;
  try {
    res = await fetch(`${BASE}/api/tts`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ text, lang }),
    });
  } catch {
    throw new Error(NO_BACKEND[LANG] || NO_BACKEND.en);
  }
  if (!res.ok) {
    let d = "";
    try {
      d = (await res.json()).detail;
    } catch {
      /* ignore */
    }
    throw new Error(d || "TTS failed");
  }
  return res.blob();
}
