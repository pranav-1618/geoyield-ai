"""Grounded General Agricultural Knowledge Q&A in English, Telugu, and Hindi.

Uses GeoYield AI's verified ICAR/FAO/SHC knowledge bases and strictly distinguishes
general agronomy principles from farm-specific recommendations. Never fabricates data.
"""
from __future__ import annotations

from app.services import agronomic_rules

KB_TOPICS = [
    {
        "id": "black_soil",
        "keywords": ["black soil", "regur", "cotton soil", "నల్లరేగడి", "నల్ల నేల", "కాలి మట్టి", "काली मिट्टी", "रेगुर", "nallaregadi"],
        "answers": {
            "en": (
                "Black soil (Regur / Vertisol) is rich in clay, calcium, magnesium, and potassium, and holds moisture well for a long time, "
                "though it swells when wet and cracks when dry. In India it suits cotton, soybean, sorghum (jowar), chickpea, pigeonpea (tur), and irrigated paddy — "
                "provided drainage is managed during heavy rain. Note: this is general agronomy; share your district, season, and water availability for a farm-specific check."
            ),
            "te": (
                "నల్లరేగడి నేల (Regur) తేమను ఎక్కువసేపు నిలుపుకుంటుంది మరియు పొటాష్, కాల్షియం సమృద్ధిగా ఉంటాయి. "
                "ఇది పత్తి, సోయాబీన్, జొన్న, శనగ, కంది మరియు నీటి వసతి ఉన్న వరి పంటలకు అనుకూలం — అయితే అధిక వర్షాల్లో నీటి పారుదల సరిగా ఉండాలి. "
                "మీ జిల్లా, సీజన్ మరియు నీటి వసతి చెబితే మీ పొలానికి తగిన సిఫార్సు ఇస్తాను."
            ),
            "hi": (
                "काली मिट्टी (रेगुर) नमी को लंबे समय तक रोकती है और इसमें पोटाश व कैल्शियम अच्छी मात्रा में होते हैं। "
                "यह कपास, सोयाबीन, ज्वार, चना, अरहर और सिंचित धान के लिए उपयुक्त होती है, बशर्ते भारी बारिश में जल-निकासी की व्यवस्था हो। "
                "अपने खेत के लिए सटीक सलाह हेतु अपना ज़िला, मौसम और सिंचाई की जानकारी बताएँ।"
            ),
        },
    },
    {
        "id": "rabi_vs_kharif",
        "keywords": ["rabi", "kharif", "difference between rabi", "kharif and rabi", "ఖరీఫ్", "రబీ", "खरीफ", "रबी"],
        "answers": {
            "en": (
                "Kharif is the monsoon cropping season (sown June–July, harvested September–October), suited to warm, high-moisture crops like rice, maize, cotton, pigeonpea, and soybean. "
                "Rabi is the post-monsoon winter season (sown October–December, harvested March–April), suited to cooler, lower-rainfall or irrigated crops like wheat, chickpea, mustard, lentil, and rabi sorghum."
            ),
            "te": (
                "ఖరీఫ్ వర్షాకాల పంట సీజన్ (జూన్–జూలై విత్తనం, సెప్టెంబర్–అక్టోబర్ కోత) — వరి, మొక్కజొన్న, పత్తి, కంది, సోయాబీన్‌కు అనుకూలం. "
                "రబీ శీతాకాల పంట సీజన్ (అక్టోబర్–డిసెంబర్ విత్తనం, మార్చి–ఏప్రిల్ కోత) — గోధుమ, శనగ, ఆవాలు, రబీ జొన్నలకు అనుకూలం."
            ),
            "hi": (
                "खरीफ मानसून की फसल का मौसम है (बुवाई जून–जुलाई, कटाई सितंबर–अक्टूबर), जिसमें धान, मक्का, कपास, अरहर और सोयाबीन उगाए जाते हैं। "
                "रबी सर्दियों का मौसम है (बुवाई अक्टूबर–दिसंबर, कटाई मार्च–अप्रैल), जिसमें गेहूँ, चना, सरसों और मसूर उगाई जाती हैं।"
            ),
        },
    },
    {
        "id": "nitrogen_importance",
        "keywords": ["why is nitrogen", "nitrogen important", "importance of nitrogen", "నైట్రోజన్", "నత్రజని", "నాట్రజన్", "नाइट्रोजन", "नत्रजन"],
        "answers": {
            "en": (
                "Nitrogen (N) is essential for chlorophyll formation, leaf growth, and protein synthesis. "
                "Per India's Soil Health Card standard, available N below 280 kg/ha is Low, 280–560 kg/ha is Medium, and above 560 kg/ha is High. "
                "Low N causes yellowing of older leaves and stunted growth, while excess N promotes weak vegetative growth and pest susceptibility."
            ),
            "te": (
                "నైట్రోజన్ (నత్రజని) ఆకుపచ్చదనం (క్లోరోఫిల్), ఆకు పెరుగుదల మరియు ప్రోటీన్ తయారీకి అత్యవసరం. "
                "సాయిల్ హెల్త్ కార్డ్ ప్రకారం 280 kg/ha కంటే తక్కువ ఉంటే తక్కువ (Low), 280–560 మధ్యస్థం (Medium). "
                "నైట్రోజన్ లోపిస్తే పాత ఆకులు పసుపు రంగులోకి మారి పెరుగుదల ఆగిపోతుంది."
            ),
            "hi": (
                "नाइट्रोजन (N) क्लोरोफिल बनाने, पत्तियों की बढ़वार और प्रोटीन संश्लेषण के लिए ज़रूरी है। "
                "मृदा स्वास्थ्य कार्ड (SHC) मानक के अनुसार 280 kg/ha से कम नाइट्रोजन कम (Low) और 280–560 kg/ha मध्यम मानी जाती है। "
                "इसकी कमी से पुरानी पत्तियाँ पीली पड़ती हैं और पौधे की बढ़वार रुक जाती है।"
            ),
        },
    },
    {
        "id": "soil_ph",
        "keywords": ["soil ph", "what does soil ph", "ph mean", "పిహెచ్", "పీహెచ్", "पीएच"],
        "answers": {
            "en": (
                "Soil pH measures soil acidity or alkalinity on a 0–14 scale. Neutral soil (pH 6.5–7.5) makes most nutrients like N, P, K, and micronutrients maximally available. "
                "Acidic soils (pH < 5.5) may need agricultural lime, while alkaline/sodic soils (pH > 8.5) often benefit from gypsum and organic matter."
            ),
            "te": (
                "నేల pH నేల యొక్క ఆమ్లత్వం లేదా క్షారత్వాన్ని సూచిస్తుంది. pH 6.5–7.5 మధ్య ఉన్నప్పుడు పోషకాలు పంటలకు బాగా అందుతాయి. "
                "pH 5.5 కంటే తక్కువ (ఆమ్ల నేల) అయితే సున్నం, pH 8.5 కంటే ఎక్కువ (క్షార నేల) అయితే జిప్సం మరియు సేంద్రియ ఎరువులు వాడాలని సిఫార్సు చేస్తారు."
            ),
            "hi": (
                "मिट्टी का pH उसकी अम्लीयता या क्षारीयता को दर्शाता है। pH 6.5 से 7.5 के बीच अधिकांश पोषक तत्व फसलों को आसानी से उपलब्ध होते हैं। "
                "बहुत अम्लीय मिट्टी (pH < 5.5) में चूना और अधिक क्षारीय मिट्टी (pH > 8.5) में जिप्सम व गोबर की खाद उपयोगी मानी जाती है।"
            ),
        },
    },
    {
        "id": "crop_rotation",
        "keywords": ["crop rotation", "పంట మార్పిడి", "फसल चक्र"],
        "answers": {
            "en": (
                "Crop rotation means growing different crop families sequentially on the same land (for example, cereal → pulse/legume → oilseed). "
                "Rotating cereals like rice or maize with legumes (chickpea, green gram, black gram, pigeonpea) fixes atmospheric nitrogen, breaks pest and disease cycles, and protects soil structure."
            ),
            "te": (
                "పంట మార్పిడి అంటే ఒకే పొలంలో వరుసగా వేర్వేరు రకాల పంటలు వేయడం (ఉదాహరణకు: వరి లేదా మొక్కజొన్న తర్వాత శనగ, పెసర లేదా మినుము వంటి పప్పుధాన్యాలు). "
                "దీని వల్ల నేలలో నైట్రోజన్ పెరుగుతుంది మరియు తెగుళ్ల చక్రం విరిగిపోతుంది."
            ),
            "hi": (
                "फसल चक्र का अर्थ एक ही खेत में क्रम से अलग-अलग फसलें उगाना है (जैसे धान या मक्का के बाद चना, मूंग या उड़द जैसी दलहनी फसलें)। "
                "इससे मिट्टी में प्राकृतिक नाइट्रोजन बढ़ती है और कीट-रोग का प्रकोप कम होता है।"
            ),
        },
    },
    {
        "id": "rice_water",
        "keywords": ["rice require more water", "rice water", "paddy water", "వరికి ఎక్కువ నీరు", "धान को ज्यादा पानी"],
        "answers": {
            "en": (
                "Rice (paddy) has a Very High seasonal water requirement (around 1,100–2,000 mm) because traditional flooded cultivation loses substantial water to seepage, percolation, and evaporation while keeping roots submerged for weed suppression and nutrient uptake. "
                "In low-water districts, low-demand crops like bajra, jowar, chickpea, or pulses are agronomically safer."
            ),
            "te": (
                "వరి పంటకు సాధారణంగా 1,100–2,000 మి.మీ వరకు ఎక్కువ నీరు అవసరం, ఎందుకంటే పొలంలో నీరు నిల్వ ఉంచడం వల్ల ఇంకిపోవడం మరియు ఆవిరైపోవడం ద్వారా నీరు ఎక్కువ ఖర్చవుతుంది. "
                "నీటి వసతి తక్కువగా ఉంటే సజ్జ, జొన్న, శనగ లేదా పెసర వంటి తక్కువ నీటి పంటలు సురక్షితం."
            ),
            "hi": (
                "धान (चावल) को पूरे मौसम में लगभग 1,100–2,000 मिमी पानी की आवश्यकता होती है क्योंकि खेत में पानी भरे रहने से रिसाव और वाष्पीकरण अधिक होता है। "
                "कम पानी वाले क्षेत्रों में बाजरा, ज्वार, चना या दलहनी फसलें अधिक सुरक्षित विकल्प हैं।"
            ),
        },
    },
    {
        "id": "rainfall_yield",
        "keywords": ["rainfall affect", "rain affect yield", "how does rainfall", "వర్షం దిగుబడి", "बारिश उपज"],
        "answers": {
            "en": (
                "Both rainfall quantity and distribution across sowing, flowering, and grain-filling stages affect yield. "
                "Deficit rain without irrigation causes moisture stress, whereas excess rainfall causes waterlogging, nutrient leaching, and fungal disease. "
                "That is why GeoYield separates recent 30-day rainfall from historical seasonal rainfall normals and 16-day forecasts."
            ),
            "te": (
                "వర్షపాతం పరిమాణంతో పాటు విత్తే, పూత మరియు గింజ పట్టే దశల్లో వర్షం ఎలా పడుతుందనేది దిగుబడిని నిర్ణయిస్తుంది. "
                "నీటి తక్కువైతే ఎండు తెగులు/ఒత్తిడి, అధికమైతే నీరు నిలిచి వేరు కుళ్ళు మరియు శిలీంధ్ర రోగాలు వస్తాయి."
            ),
            "hi": (
                "बुवाई, फूल आने और दाना भरने की अवस्था में बारिश की मात्रा और समय दोनों उपज को प्रभावित करते हैं। "
                "बिना सिंचाई कम बारिश से सूखे का तनाव होता है, जबकि अधिक बारिश से जलभराव और फफूंद रोग बढ़ते हैं।"
            ),
        },
    },
    {
        "id": "prob_vs_agronomy",
        "keywords": ["probability and agronomic", "model probability", "agronomic suitability", "difference between model", "మోడల్ ప్రాబబిలిటీ", "मॉडल संभावना"],
        "answers": {
            "en": (
                "ML model probability shows how closely your numeric NPK, pH, temperature, humidity, and rainfall match the Scikit-learn benchmark training distribution. "
                "Agronomic suitability is an independent 0–100% check using ICAR/SAU crop tolerances (pH, salinity EC, soil texture, temperature, seasonal rainfall, irrigation, and sowing window) — "
                "so a crop can have a high ML score yet fail a hard seasonal or water constraint."
            ),
            "te": (
                "ML మోడల్ ప్రాబబిలిటీ మీ NPK, pH, ఉష్ణోగ్రత విలువలు శిక్షణ డేటాతో ఎంతవరకు సరిపోతాయో చూపిస్తుంది. "
                "అగ్రోనమిక్ సూటబిలిటీ (0–100%) మాత్రం ICAR నిబంధనల ప్రకారం నేల, సీజన్, నీరు మరియు ఉష్ణోగ్రతలకు పంట నిజంగా అనుకూలమో కాదో వేరుగా తనిఖీ చేస్తుంది."
            ),
            "hi": (
                "ML मॉडल प्रोबेबिलिटी बताती है कि आपके NPK, pH और मौसम के आंकड़े प्रशिक्षण डेटा से कितने मिलते हैं। "
                "जबकि एग्रोनॉमिक सूटेबिलिटी (0–100%) ICAR नियमों के आधार पर मिट्टी, मौसम, सिंचाई और बुवाई के समय की अलग वैज्ञानिक जाँच है।"
            ),
        },
    },
    {
        "id": "dont_know_soil_help",
        "keywords": ["do not know my soil", "don't know my soil", "no soil test", "without soil values", "soil values", "నేల విలువలు తెలియవు", "मिट्टी की जांच नहीं"],
        "answers": {
            "en": (
                "Yes, I can still help! Share your State, District, Soil Type (such as Black, Red, or Alluvial soil), Season, and Water Availability. "
                "GeoYield will check any imported district Soil Health Card summary and clearly label estimated proxy fields with lower provisional confidence — without ever fabricating lab test numbers. For exact fertilizer doses, get a free Soil Health Card from your local KVK."
            ),
            "te": (
                "అవును, తప్పకుండా సహాయం చేయగలను! మీ రాష్ట్రం, జిల్లా, నేల రకం (నల్లరేగడి/ఎర్ర నేల మొదలైనవి), సీజన్ మరియు నీటి వసతి చెబితే చాలు. "
                "GeoYield నకిలీ ల్యాబ్ నంబర్లు తయారు చేయకుండా అందుబాటులో ఉన్న జిల్లా డేటాతో తాత్కాలిక (Provisional) సిఫార్సు ఇస్తుంది. ఖచ్చితమైన ఎరువుల మోతాదు కోసం మీ KVK లో ఉచిత సాయిల్ హెల్త్ కార్డ్ పరీక్ష చేయించుకోండి."
            ),
            "hi": (
                "जी हाँ, मैं फिर भी मदद कर सकता हूँ! बस अपना राज्य, ज़िला, मिट्टी का प्रकार (जैसे काली या लाल मिट्टी), मौसम और सिंचाई की स्थिति बताएं। "
                "GeoYield बिना कोई नकली लैब नंबर बनाए उपलब्ध डेटा के आधार पर अनंतिम (Provisional) सलाह देगा। सटीक खाद मात्रा के लिए अपने नज़दीकी KVK से मुफ्त मृदा स्वास्थ्य कार्ड बनवाएँ।"
            ),
        },
    },
    {
        "id": "dap_vs_ssp",
        "keywords": ["dap vs ssp", "dap or ssp", "ssp vs dap", "single super phosphate", "డిఎపి", "ఎస్ఎస్పి", "डी.ए.पी", "एसएसपी"],
        "answers": {
            "en": (
                "DAP (18-46-0) is a high-analysis fertilizer supplying 46% P₂O₅ and 18% starter Nitrogen (so Urea must be reduced when using DAP). "
                "SSP (0-16-0) supplies 16% P₂O₅ plus 11% Sulphur and 18% Calcium, with 0% Nitrogen. SSP is strongly preferred for oilseeds (groundnut, soybean, mustard), pulses, and Sulphur-deficient soils."
            ),
            "te": (
                "DAP (18-46-0) లో 46% భాస్వరం (P₂O₅) మరియు 18% నత్రజని ఉంటాయి (అందువల్ల DAP వేసినప్పుడు యూరియా తగ్గించాలి). "
                "SSP (0-16-0) లో 16% P₂O₅ తో పాటు 11% సల్ఫర్ మరియు 18% కాల్షియం ఉంటాయి — వేరుశెనగ, సోయాబీన్, పప్పుధాన్యాలు మరియు సల్ఫర్ లోపం ఉన్న నేలలకు SSP చాలా మంచిది."
            ),
            "hi": (
                "DAP (18-46-0) में 46% फॉस्फोरस (P₂O₅) और 18% नाइट्रोजन होती है (इसलिए DAP डालने पर यूरिया कम करनी पड़ती है)। "
                "SSP (0-16-0) में 16% P₂O₅ के साथ 11% सल्फर और 18% कैल्शियम होता है — तिलहन (मूंगफली, सोयाबीन, सरसों), दलहन और सल्फर की कमी वाली मिट्टी के लिए SSP बेहतर है।"
            ),
        },
    },
    {
        "id": "p_vs_p2o5",
        "keywords": ["p2o5", "elemental p", "difference between p and p2o5", "k2o", "elemental k"],
        "answers": {
            "en": (
                "Soil Health Card (SHC) reports measure elemental available Phosphorus (P) and Potassium (K) in kg/ha, whereas fertilizer bags and ICAR RDF tables express them as oxides: P₂O₅ (= P × 2.291) and K₂O (= K × 1.205). "
                "GeoYield handles this conversion automatically so you don't over- or under-apply fertilizer."
            ),
            "te": (
                "సాయిల్ హెల్త్ కార్డ్‌లో ఉండే P, K విలువలు మూలక రూపంలో (kg/ha) ఉంటాయి, కానీ ఎరువుల బస్తాలు మరియు ICAR సిఫార్సులు P₂O₅ (P × 2.291) మరియు K₂O (K × 1.205) రూపంలో ఉంటాయి. GeoYield దీనిని సరిగ్గా లెక్కిస్తుంది."
            ),
            "hi": (
                "मृदा स्वास्थ्य कार्ड (SHC) में P और K मौलिक रूप (kg/ha) में होते हैं, जबकि खाद के बैग और ICAR अनुशंसाएँ P₂O₅ (P × 2.291) और K₂O (K × 1.205) में होती हैं। GeoYield इसका सही रूपांतरण करता है।"
            ),
        },
    },
    {
        "id": "fertilizer_cost_saving",
        "keywords": ["reduce fertilizer cost", "save fertilizer", "over-application", "excess urea", "inm", "ఎరువుల ఖర్చు", "खाद का खर्च"],
        "answers": {
            "en": (
                "To reduce fertilizer expenditure without hurting yield: (1) Test soil via Soil Health Card so high-nutrient fields cut dose by 25%; "
                "(2) Deduct DAP's 18% N before buying Urea; (3) Credit 1st-season nutrients from FYM/vermicompost/green manure (INM); "
                "(4) Split Urea into 3–4 doses on moist soil to prevent leaching & volatilization; and (5) Compare DAP vs SSP vs Complex bag prices."
            ),
            "te": (
                "ఎరువుల ఖర్చు తగ్గించడానికి: (1) సాయిల్ హెల్త్ కార్డ్ పరీక్ష చేయించండి; (2) DAP లోని 18% నత్రజనిని తీసివేసి యూరియా వేయండి; "
                "(3) పశువుల ఎరువు/వర్మీకంపోస్ట్ (INM) పోషకాలను పరిగణించండి; (4) యూరియాను 3–4 దఫాలుగా తడి నేలపై వేయండి."
            ),
            "hi": (
                "खाद का खर्च कम करने के लिए: (1) मृदा स्वास्थ्य कार्ड से मिट्टी की जाँच कराएँ; (2) DAP की 18% नाइट्रोजन घटाकर यूरिया लें; "
                "(3) गोबर खाद/वर्मीकम्पोस्ट (INM) का लाभ जोड़ें; और (4) यूरिया को 3–4 किस्तों में नमी वाली मिट्टी में डालें।"
            ),
        },
    },
]


def answer_general_question(text: str, lang: str) -> str | None:
    """Match verified general agricultural topics or KB crop physiology profiles."""
    s = (text or "").lower()
    for topic in KB_TOPICS:
        if any(kw in s for kw in topic["keywords"]):
            return topic["answers"].get(lang) or topic["answers"]["en"]

    # Check if user asked a general question about a specific crop in the ICAR KB
    for code, info in agronomic_rules.all_crops().items():
        nm = info.get("display_name", code).lower()
        if code in s or nm in s or any(dn.lower() in s for dn in info.get("des_names", [])):
            seasons = ", ".join(info.get("seasons", []))
            ph_lo, ph_hi = info["ph_range"][1], info["ph_range"][2]
            t_lo, t_hi = info["temp_range_c"][1], info["temp_range_c"][2]
            r_lo, r_hi = info["rainfall_seasonal_mm"][1], info["rainfall_seasonal_mm"][2]
            soils = ", ".join(info.get("soil_textures", []))
            ref = info.get("reference", "ICAR/SAU KB")
            if lang == "te":
                return (
                    f"{info['display_name']} సాధారణంగా {seasons} సీజన్లలో పండిస్తారు. "
                    f"దీనికి నేల pH {ph_lo}–{ph_hi}, ఉష్ణోగ్రత {t_lo}–{t_hi}°C, సీజనల్ వర్షపాతం {r_lo}–{r_hi} మి.మీ మరియు {soils} అనుకూలం. "
                    f"నీటి అవసరం: {info['water_need']} (మూలం: {ref})."
                )
            if lang == "hi":
                return (
                    f"{info['display_name']} मुख्य रूप से {seasons} मौसम में उगाई जाती है। "
                    f"इसके लिए अनुकूल pH {ph_lo}–{ph_hi}, तापमान {t_lo}–{t_hi}°C, मौसमी वर्षा {r_lo}–{r_hi} मिमी और {soils} उपयुक्त मानी जाती है। "
                    f"पानी की आवश्यकता: {info['water_need']} (स्रोत: {ref})."
                )
            return (
                f"{info['display_name']} is generally grown in {seasons} ({info.get('duration_days', [0, 0])[0]}–{info.get('duration_days', [0, 0])[1]} days). "
                f"Optimal ICAR conditions: soil pH {ph_lo}–{ph_hi}, temperature {t_lo}–{t_hi}°C, seasonal water {r_lo}–{r_hi} mm ({info['water_need']} water need), "
                f"and {soils} ({info['drainage_requirement']}). Source: {ref}."
            )
    return None
