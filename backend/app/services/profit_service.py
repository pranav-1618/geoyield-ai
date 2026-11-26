"""Farm Profitability, Break-Even & Scenario Analysis Engine (Section 8).

Features:
- Connects real yield predictions (and P10/P90 quantile bounds) with typed, live Agmarknet,
  or imported mandi prices across any Pan-India state & district.
- Itemized cost breakdown (seeds, fertilizers, pesticides, labour, irrigation, machinery,
  harvesting, transportation, other) OR flat per-acre/per-hectare cost.
- Separately attaches official CACP MSP benchmarks with explicit non-guarantee warnings.
- Computes Best / Base / Worst scenario projections, break-even price (Rs/quintal),
  break-even yield (qtl/acre), ROI%, profit per acre, and profit per hectare.
"""
from __future__ import annotations

from app.i18n import M, _ as tr3, norm, t
from app.services import coverage_service, geo_service, prices, registry, yield_service

ACRE_PER_HA = 2.47105
LONG_CROPS = {"Sugarcane", "Banana", "Turmeric", "Ginger", "Tapioca", "Papaya", "Mango", "Grapes"}
DATA_LAST_YEAR = 2020

COST_CATEGORIES = [
    "seeds",
    "fertilizers",
    "pesticides",
    "labour",
    "irrigation",
    "machinery",
    "harvesting",
    "transportation",
    "other",
]

M["profit_estimate"] = tr3(
    "This is an estimate of INCOME (yield x price). Your costs are not included, so it is not profit. Type your cost per {unit} to see net profit.",
    "यह आय का अनुमान है (उपज x भाव)। आपकी लागत शामिल नहीं है, इसलिए यह मुनाफ़ा नहीं है। शुद्ध मुनाफ़ा देखने के लिए प्रति {unit} अपनी लागत लिखें।",
    "ఇది ఆదాయ అంచనా (దిగుబడి x ధర). మీ ఖర్చులు కలపలేదు, కాబట్టి ఇది లాభం కాదు. నికర లాభం చూడటానికి {unit}కు మీ ఖర్చు నమోదు చేయండి.",
)
M["profit_net"] = tr3(
    "Net profit = expected income minus itemized cultivation costs. Market prices fluctuate daily; verify mandi rates before selling.",
    "शुद्ध मुनाफ़ा = अपेक्षित आय - कुल खेती लागत। मंडी भाव रोज़ बदलते हैं; बेचने से पहले स्थानीय मंडी में जाँच करें।",
    "నికర లాభం = అంచనా ఆదాయం - సాగు ఖర్చులు. మార్కెట్ ధరలు రోజురోజుకు మారతాయి; విక్రయించే ముందు స్థానిక మండిలో నిర్ధారించుకోండి.",
)
M["profit_costmix"] = tr3(
    "Costs were entered for only some crops, so the list is ranked by gross income rather than net profit.",
    "लागत केवल कुछ फसलों के लिए लिखी गई है, इसलिए सूची आय के अनुसार है, शुद्ध मुनाफ़े के अनुसार नहीं।",
    "కొన్ని పంటలకు మాత్రమే ఖర్చు నమోదు చేశారు, కాబట్టి జాబితా ఆదాయం ప్రకారం ఉంది, నికర లాభం ప్రకారం కాదు.",
)
M["profit_long"] = tr3(
    "{crop} takes much longer than one season, so it cannot be compared directly with seasonal crops.",
    "{crop} एक सीज़न से बहुत लंबी अवधि की फसल है, इसलिए इसकी सीधी तुलना मौसमी फसलों से नहीं हो सकती।",
    "{crop} ఒక సీజన్ కంటే చాలా ఎక్కువ కాలం పంట, కాబట్టి సీజన్ పంటలతో నేరుగా పోల్చలేము.",
)
M["profit_noprice"] = tr3(
    "No mandi price available for {crop}. Enter expected mandi price (Rs/quintal) to compute revenue scenarios.",
    "{crop} का मंडी भाव उपलब्ध नहीं है। गणना के लिए अपेक्षित मंडी भाव (₹/क्विंटल) दर्ज करें।",
    "{crop} మండి ధర అందుబాటులో లేదు. లెక్కించడానికి ఆశించిన మండి ధర (₹/క్వింటాల్) నమోదు చేయండి.",
)
M["profit_cotton"] = tr3(
    "Cotton (lint) is excluded from automated yield weight comparison because government statistics record it in bales (170 kg) rather than loose quintals.",
    "कपास को स्वचालित तुलना में शामिल नहीं किया गया है क्योंकि सरकारी आंकड़े इसे गांठों (bales) में दर्ज करते हैं।",
    "ప్రభుత్వ రికార్డుల్లో పత్తిని బేళ్లలో నమోదు చేయడం వల్ల స్వయంచాలక తులనలో కలపలేదు.",
)
M["profit_olddata"] = tr3(
    "Yield predictions use official DES district historical series plus calibrated P10/P90 bounds; local hybrids and weather shocks cause real variation.",
    "उपज अनुमान आधिकारिक DES जिला आंकड़ों पर आधारित हैं; स्थानीय किस्म और मौसम के अनुसार वास्तविक उपज बदल सकती है।",
    "దిగుబడి అంచనాలు అధికారిక DES జిల్లా రికార్డులపై ఆధారపడి ఉంటాయి; వాతావరణం, రకాల ఆధారంగా మారవచ్చు.",
)
M["unit_acre"] = tr3("acre", "एकड़", "ఎకరా")
M["unit_hectare"] = tr3("hectare", "हेक्टेयर", "हेक्टेयर" if False else "హెక్టారు")
M["sum_profit"] = tr3(
    "Profit comparison: best income {crop}",
    "मुनाफ़ा तुलना: सबसे अधिक आय {crop}",
    "లాభం పోలిక: ఎక్కువ ఆదాయం {crop}",
)


def _known_crops() -> set[str]:
    b = registry.yield_model()
    return set((b or {}).get("known_values", {}).get("crop", []))


def addable_crops() -> list[str]:
    known = _known_crops()
    return sorted(c for c in prices.priced_crops() if c in known)


def candidates(state: str, district: str | None, season: str | None, limit: int = 8) -> list[str]:
    """Priced crops backed by real DES district/state records in unified_india_apy."""
    loc = geo_service.resolve_location(state, district, allow_pre_bifurcation=True)
    c_st = loc["state"] if loc.get("matched") and loc.get("state") else state
    c_di = loc["district"] if loc.get("district_matched") and loc.get("district") else district
    hist = coverage_service.district_crop_history(c_st, c_di, season)
    ok = set(addable_crops()) - {"Sugarcane"}
    crops_map = hist.get("crops") or {}
    sorted_crops = sorted(crops_map.items(), key=lambda kv: kv[1].get("total_area_ha", 0), reverse=True)
    out = [k for k, _ in sorted_crops if k in ok]
    return out[:limit]


def _sum_itemized(item_dict: dict | None) -> tuple[float | None, dict]:
    if not isinstance(item_dict, dict) or not item_dict:
        return None, {}
    cleaned = {}
    for k, v in item_dict.items():
        if v not in (None, ""):
            val = float(v)
            if val >= 0:
                cleaned[k] = round(val, 2)
    if not cleaned:
        return None, {}
    return round(sum(cleaned.values()), 2), cleaned


def compare(inp: dict) -> dict:
    lang = norm(inp.get("lang"))
    unit = "hectare" if inp.get("area_unit") == "hectare" else "acre"
    area = float(inp["area"])
    area_ha = area if unit == "hectare" else area / ACRE_PER_HA
    area_acres = area * ACRE_PER_HA if unit == "hectare" else area

    loc = geo_service.resolve_location(inp.get("state"), inp.get("district"), allow_pre_bifurcation=True)
    state = loc["state"] if loc.get("matched") and loc.get("state") else inp["state"]
    district = loc["district"] if loc.get("district_matched") and loc.get("district") else inp.get("district")
    season = inp["season"]

    typed = {k: float(v) for k, v in (inp.get("prices") or {}).items() if v not in (None, "") and float(v) > 0}
    crops = inp.get("crops")
    if not crops:
        crops = list(dict.fromkeys(candidates(state, district, season) + [c for c in typed if c in _known_crops()]))

    flat_costs = {k: float(v) for k, v in (inp.get("costs") or {}).items() if v not in (None, "") and float(v) >= 0}
    itemized_map = inp.get("cost_items") or {}
    default_cost_sum, default_cost_items = _sum_itemized(inp.get("default_cost_items"))

    if not crops:
        return {"model_status": "trained", "rows": [], "notes": [], "error": "no_crops"}

    rows, notes = [], []
    for crop in crops:
        r = yield_service.predict({
            "state": state,
            "district": district,
            "season": season,
            "crop": crop,
            "area_acres": area_acres,
            "lang": lang,
        })
        if r.get("model_status") == "unavailable":
            return r
        row = {"crop": crop, "long_duration": crop in LONG_CROPS}
        if "error" in r:
            row["error"] = r["error"]
            rows.append(row)
            continue

        y_acre = r["predicted_yield"]
        y_ha = r["predicted_yield_t_ha"]
        lo_ha = r.get("lower_bound_t_ha", y_ha * 0.8)
        hi_ha = r.get("upper_bound_t_ha", y_ha * 1.2)
        prod_tonnes = r["expected_total_production"]
        prod_qtl = round(prod_tonnes * 10.0, 1)
        lo_qtl = round(lo_ha * area_ha * 10.0, 1)
        hi_qtl = round(hi_ha * area_ha * 10.0, 1)

        msp_ref = prices.msp_for_crop(crop)
        row.update(
            yield_t_per_ha=round(y_ha, 3),
            yield_t_per_acre=round(y_acre, 3),
            yield_bounds_t_ha=[round(lo_ha, 3), round(hi_ha, 3)],
            production_tonnes=prod_tonnes,
            production_quintals=prod_qtl,
            msp_reference=msp_ref,
            warnings=r.get("warnings", []),
        )

        price, src, src_detail, live = None, None, None, None
        if crop in typed:
            price, src, src_detail = typed[crop], "typed", "Farmer entered"
        else:
            live = prices.latest_price(crop, state, district)
            if live:
                price, src, src_detail = live["price"], "live", live.get("source", "Agmarknet")
        row.update(price=price, price_source=src, price_source_detail=src_detail, live=live)

        # Cost resolution: per-crop itemized -> per-crop flat -> shared itemized default
        crop_item_sum, crop_items_clean = _sum_itemized(itemized_map.get(crop))
        unit_cost = None
        cost_breakdown = None
        if crop_item_sum is not None:
            unit_cost = crop_item_sum
            cost_breakdown = crop_items_clean
        elif crop in flat_costs:
            unit_cost = flat_costs[crop]
        elif default_cost_sum is not None:
            unit_cost = default_cost_sum
            cost_breakdown = default_cost_items

        total_cost = round(unit_cost * area) if unit_cost is not None else None
        if total_cost is not None:
            row["cost"] = total_cost
            row["cost_per_unit"] = round(unit_cost, 2)
            row["cost_per_acre"] = round(total_cost / area_acres, 2)
            row["cost_per_hectare"] = round(total_cost / area_ha, 2)
            row["cost_breakdown_per_unit"] = cost_breakdown

        if price:
            row["income"] = round(prod_qtl * price)
            row["income_per_unit"] = round(row["income"] / area)
            row["income_per_acre"] = round(row["income"] / area_acres)
            row["income_per_hectare"] = round(row["income"] / area_ha)

        if total_cost is not None and prod_qtl > 0:
            be_price = round(total_cost / prod_qtl, 1)
            row["break_even_price_rs_quintal"] = be_price
            if price:
                net_val = row["income"] - total_cost
                row["net"] = net_val
                row["profit_per_acre"] = round(net_val / area_acres)
                row["profit_per_hectare"] = round(net_val / area_ha)
                row["roi_pct"] = round((net_val / total_cost) * 100, 1) if total_cost > 0 else None
                row["break_even_yield_qtl_total"] = round(total_cost / price, 1)

        if price:
            c = total_cost or 0
            # Scenario modeling: Worst = P10 yield x 0.85 price; Base = predicted x price; Best = P90 yield x 1.15 price
            w_inc = round(lo_qtl * (price * 0.85))
            b_inc = row["income"]
            hi_inc = round(hi_qtl * (price * 1.15))
            row["scenarios"] = {
                "worst": {
                    "yield_qtl": lo_qtl,
                    "price_rs_qtl": round(price * 0.85, 1),
                    "income": w_inc,
                    "net_profit": (w_inc - c) if total_cost is not None else None,
                    "assumption": "P10 conservative yield & 15% market price dip",
                },
                "base": {
                    "yield_qtl": prod_qtl,
                    "price_rs_qtl": price,
                    "income": b_inc,
                    "net_profit": (b_inc - c) if total_cost is not None else None,
                    "assumption": "Expected DES yield model & current/entered mandi price",
                },
                "best": {
                    "yield_qtl": hi_qtl,
                    "price_rs_qtl": round(price * 1.15, 1),
                    "income": hi_inc,
                    "net_profit": (hi_inc - c) if total_cost is not None else None,
                    "assumption": "P90 upper yield & 15% favourable mandi realization",
                },
            }
        rows.append(row)

    priced = [r for r in rows if r.get("income") is not None]
    all_cost = bool(priced) and all("net" in r for r in priced)
    key = "net" if all_cost else "income"
    priced.sort(key=lambda r: r[key], reverse=True)
    unpriced = [r for r in rows if r.get("income") is None]
    ordered = priced + unpriced
    for i, r in enumerate(priced):
        r["rank"] = i + 1

    if all_cost:
        notes.append(t("profit_net", lang))
    else:
        notes.append(t("profit_estimate", lang, unit=t("unit_" + unit, lang)))
        if any("net" in r for r in priced):
            notes.append(t("profit_costmix", lang))
    for r in ordered:
        if r.get("long_duration"):
            notes.append(t("profit_long", lang, crop=r["crop"]))
        if r.get("income") is None and "error" not in r:
            notes.append(t("profit_noprice", lang, crop=r["crop"]))
    notes.append(t("profit_cotton", lang))
    notes.append(t("profit_olddata", lang, year=DATA_LAST_YEAR))

    return {
        "model_status": "trained",
        "rows": ordered,
        "ranked_by": key if priced else None,
        "best": priced[0]["crop"] if priced else None,
        "area": area,
        "area_unit": unit,
        "area_acres": round(area_acres, 3),
        "area_ha": round(area_ha, 3),
        "cost_categories": COST_CATEGORIES,
        "live_prices_enabled": prices.has_key(),
        "notes": list(dict.fromkeys(notes)),
        "msp_disclaimer": "Official CACP MSP benchmarks are listed for policy awareness ONLY; actual farm realization depends on procurement access and FAQ grading.",
        "disclaimer": t("yield_disclaimer", lang),
    }
