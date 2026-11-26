import { useEffect, useMemo, useState } from "react";
import { Compass, Database, MapPin } from "lucide-react";
import { STATES, UNION_TERRITORIES } from "../data/locations.js";
import { api } from "../services/api.js";
import { useLang } from "../i18n/LanguageContext.jsx";
import { Field } from "./ui.jsx";
import { Input } from "./ui/input.jsx";
import { Button } from "./ui/button.jsx";
import { Badge } from "./ui/badge.jsx";
import { SearchableSelect } from "./ui/searchable-select.jsx";

const TIER_TONE = {
  "Strong data coverage": "success",
  "Moderate data coverage": "info",
  "Limited data coverage": "warn",
  "Insufficient data": "danger",
};

/**
 * Pan-India Geographical Hierarchy selector:
 * Country (India) -> All 28 States & 8 UTs -> Official Districts (auto-cleared on state change)
 * -> Optional Sub-district / Mandal / Tehsil -> Optional Village & Farm GPS Coordinates.
 */
export default function LocationFields({
  value,
  onChange,
  showSubdistrict = false,
  showCoords = false,
  showCoverage = false,
  showVillage = true,
  stateRequired = false,
  districtRequired = false,
}) {
  const { t } = useLang();
  const [stateRows, setStateRows] = useState([]);
  const [districtRows, setDistrictRows] = useState([]);
  const [subdistrictRows, setSubdistrictRows] = useState([]);
  const [subNote, setSubNote] = useState("");
  const [distLoading, setDistLoading] = useState(false);
  const [coverage, setCoverage] = useState(null);
  const [gpsMsg, setGpsMsg] = useState("");

  // Load Pan-India States & UTs once
  useEffect(() => {
    let alive = true;
    api
      .geoStates()
      .then((res) => {
        if (alive && Array.isArray(res?.states)) {
          setStateRows(res.states);
        }
      })
      .catch(() => {});
    return () => {
      alive = false;
    };
  }, []);

  // Automatically load official districts belonging ONLY to selected state
  useEffect(() => {
    if (!value.state) {
      setDistrictRows([]);
      setSubdistrictRows([]);
      setCoverage(null);
      return;
    }
    let alive = true;
    setDistLoading(true);
    api
      .geoDistricts(value.state)
      .then((res) => {
        if (alive) setDistrictRows(res?.districts || []);
      })
      .catch(() => {
        if (alive) setDistrictRows([]);
      })
      .finally(() => {
        if (alive) setDistLoading(false);
      });
    return () => {
      alive = false;
    };
  }, [value.state]);

  // Load subdistricts/mandals when state + district are selected
  useEffect(() => {
    if (!showSubdistrict || !value.state || !value.district) {
      setSubdistrictRows([]);
      setSubNote("");
      return;
    }
    let alive = true;
    api
      .geoSubdistricts(value.state, value.district)
      .then((res) => {
        if (!alive) return;
        setSubdistrictRows(res?.subdistricts || []);
        setSubNote(res?.coverage_note || "");
      })
      .catch(() => {
        if (alive) setSubdistrictRows([]);
      });
    return () => {
      alive = false;
    };
  }, [showSubdistrict, value.state, value.district]);

  // Fetch district data coverage indicator
  useEffect(() => {
    if (!showCoverage || !value.state) {
      setCoverage(null);
      return;
    }
    let alive = true;
    api
      .coverageByDistrict(value.state, value.district || undefined)
      .then((res) => {
        if (alive) setCoverage(res);
      })
      .catch(() => {
        if (alive) setCoverage(null);
      });
    return () => {
      alive = false;
    };
  }, [showCoverage, value.state, value.district]);

  const stateOptions = useMemo(() => {
    if (stateRows.length > 0) {
      return stateRows.map((s) => ({
        value: s.name,
        label: s.name,
        badge: s.type === "UT" ? "UT" : "State",
        sublabel: `${s.district_count} districts`,
      }));
    }
    return STATES.map((s) => ({
      value: s,
      label: s,
      badge: UNION_TERRITORIES.has(s) ? "UT" : "State",
    }));
  }, [stateRows]);

  const districtOptions = useMemo(
    () =>
      districtRows.map((d) => ({
        value: d.name,
        label: d.name,
        badge: d.is_new_gazette ? "New" : d.subdistrict_count ? `${d.subdistrict_count} sub` : "",
        sublabel: d.aliases?.length ? `Also: ${d.aliases.slice(0, 2).join(", ")}` : "",
      })),
    [districtRows]
  );

  const subdistrictOptions = useMemo(
    () =>
      subdistrictRows.map((sd) => ({
        value: sd.name,
        label: sd.name,
      })),
    [subdistrictRows]
  );

  function handleStateChange(newState) {
    onChange({
      ...value,
      state: newState,
      district: "",
      subdistrict: "",
      latitude: "",
      longitude: "",
    });
    setGpsMsg("");
  }

  function handleDistrictChange(newDistrict) {
    const dObj = districtRows.find((d) => d.name === newDistrict);
    onChange({
      ...value,
      district: newDistrict,
      subdistrict: "",
      ...(showCoords && dObj?.lat && dObj?.lng && !value.latitude && !value.longitude
        ? {}
        : {}),
    });
  }

  function captureGps() {
    if (!navigator.geolocation) {
      setGpsMsg("Browser geolocation is not supported.");
      return;
    }
    setGpsMsg("Locating...");
    navigator.geolocation.getCurrentPosition(
      (pos) => {
        onChange({
          ...value,
          latitude: String(Math.round(pos.coords.latitude * 10000) / 10000),
          longitude: String(Math.round(pos.coords.longitude * 10000) / 10000),
        });
        setGpsMsg("GPS coordinates captured.");
      },
      () => {
        setGpsMsg("Location permission denied; using district centroid.");
      },
      { timeout: 8000 }
    );
  }

  return (
    <>
      <Field label={t("common.state")} required={stateRequired}>
        <SearchableSelect
          options={stateOptions}
          value={value.state || ""}
          onChange={handleStateChange}
          placeholder={t("common.selectState")}
          searchPlaceholder="Search 28 States & 8 UTs..."
          allowClear
        />
      </Field>

      <Field
        label={t("common.district")}
        required={districtRequired}
        hint={
          distLoading
            ? "Loading official districts..."
            : value.state && districtOptions.length > 0
            ? `${districtOptions.length} official districts in ${value.state}`
            : !value.state
            ? t("common.selectStateFirst")
            : undefined
        }
      >
        {districtOptions.length > 0 || !value.state ? (
          <SearchableSelect
            options={districtOptions}
            value={value.district || ""}
            disabled={!value.state || distLoading}
            onChange={handleDistrictChange}
            placeholder={value.state ? t("common.selectDistrict") : t("common.selectStateFirst")}
            searchPlaceholder="Search district or alias..."
            allowClear
          />
        ) : (
          <Input
            value={value.district || ""}
            disabled={!value.state}
            placeholder={t("common.typeDistrict")}
            onChange={(e) => onChange({ ...value, district: e.target.value, subdistrict: "" })}
          />
        )}
      </Field>

      {showSubdistrict && (
        <Field
          label="Sub-district / Mandal / Tehsil"
          hint={subNote || (value.district ? "Optional" : "Select district first")}
        >
          {subdistrictOptions.length > 0 ? (
            <SearchableSelect
              options={subdistrictOptions}
              value={value.subdistrict || ""}
              disabled={!value.district}
              onChange={(sd) => onChange({ ...value, subdistrict: sd })}
              placeholder="Optional sub-district / mandal..."
              searchPlaceholder="Search mandal / tehsil..."
              allowClear
            />
          ) : (
            <Input
              value={value.subdistrict || ""}
              disabled={!value.district}
              placeholder={t("common.optional")}
              onChange={(e) => onChange({ ...value, subdistrict: e.target.value })}
            />
          )}
        </Field>
      )}

      {showVillage && (
        <Field label={t("common.village")}>
          <Input
            value={value.village || ""}
            placeholder={t("common.optional")}
            onChange={(e) => onChange({ ...value, village: e.target.value })}
          />
        </Field>
      )}

      {showCoords && (
        <div className="sm:col-span-2 lg:col-span-3 rounded-xl border bg-muted/20 p-3">
          <div className="mb-2 flex flex-wrap items-center justify-between gap-2">
            <span className="inline-flex items-center gap-1.5 text-xs font-semibold uppercase tracking-wide text-muted-foreground">
              <Compass className="h-3.5 w-3.5 text-primary" />
              Farm GPS Coordinates (Optional — overrides district centroid for climate API)
            </span>
            <Button type="button" size="sm" variant="outline" onClick={captureGps}>
              <MapPin className="h-3.5 w-3.5" />
              Use Current GPS
            </Button>
          </div>
          <div className="grid gap-3 sm:grid-cols-2">
            <Field label="Latitude (6°N – 37.5°N)">
              <Input
                type="number"
                step="0.0001"
                min="5.5"
                max="38"
                value={value.latitude ?? ""}
                placeholder="e.g. 17.3850"
                onChange={(e) => onChange({ ...value, latitude: e.target.value })}
              />
            </Field>
            <Field label="Longitude (68°E – 97.5°E)">
              <Input
                type="number"
                step="0.0001"
                min="67.5"
                max="98"
                value={value.longitude ?? ""}
                placeholder="e.g. 78.4867"
                onChange={(e) => onChange({ ...value, longitude: e.target.value })}
              />
            </Field>
          </div>
          {gpsMsg && <div className="mt-1.5 text-xs text-muted-foreground">{gpsMsg}</div>}
        </div>
      )}

      {showCoverage && coverage && (
        <div className="sm:col-span-2 lg:col-span-3 flex flex-wrap items-center justify-between gap-2 rounded-xl border bg-background px-3.5 py-2.5 text-xs">
          <div className="flex items-center gap-2">
            <Database className="h-3.5 w-3.5 text-primary" />
            <span className="font-semibold text-foreground">
              Regional Data Coverage ({coverage.district || coverage.state}):
            </span>
            <Badge tone={TIER_TONE[coverage.reliability_tier] || "neutral"}>
              {coverage.reliability_tier}
            </Badge>
          </div>
          <div className="flex flex-wrap items-center gap-3 text-muted-foreground">
            <span>{coverage.crop_records ?? 0} DES crop records</span>
            <span>{coverage.unique_crops ?? 0} crops</span>
            <span>{coverage.years_covered ?? 0} yrs</span>
            <span>Soil SHC: {coverage.soil_available ? "District summary available" : "Not imported (enter farm SHC or unknown)"}</span>
          </div>
        </div>
      )}
    </>
  );
}
