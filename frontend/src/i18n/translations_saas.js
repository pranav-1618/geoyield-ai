// SaaS UI keys merged into main translations so EN / HI / TE switching covers shell, charts, map & tables.
import { translations } from "./translations.js";

const SAAS_T = {
  "nav.landing": ["Overview", "परिचय", "అవలోకనం"],
  "nav.groupCore": ["Command & Maps", "कमांड और मानचित्र", "కమాండ్ & మ్యాప్స్"],
  "nav.groupTools": ["AI Decision Engines", "AI निर्णय उपकरण", "AI నిర్ణయ సాధనాలు"],
  "nav.groupEcon": ["Economics & Policy", "अर्थशास्त्र और योजनाएँ", "ఆర్థిక & పథకాలు"],
  "nav.groupSystem": ["Workspace", "कार्यक्षेत्र", "వర్క్‌స్పేస్"],
  "nav.schemes": ["Govt. Schemes", "सरकारी योजनाएँ", "ప్రభుత్వ పథకాలు"],
  "nav.coverage": ["Data Coverage", "डेटा कवरेज", "డేటా కవరేజ్"],
  "nav.searchPlaceholder": ["Search modules, crops, regions…", "मॉड्यूल, फसल, क्षेत्र खोजें…", "మాడ్యూల్స్, పంటలు, ప్రాంతాలు వెతకండి…"],
  "nav.themeLight": ["Light mode", "लाइट मोड", "లైట్ మోడ్"],
  "nav.themeDark": ["Dark mode", "डार्क मोड", "డార్క్ మోడ్"],
  "nav.workspaceRole": ["Precision Agronomy", "सटीक कृषि विज्ञान", "ప్రెసిషన్ అగ్రోనమీ"],
  "nav.exportFeedback": ["Export Feedback CSV", "फ़ीडबैक CSV डाउनलोड", "ఫీడ్‌బ్యాక్ CSV ఎగుమతి"],
  "nav.backendOnline": ["ML Engine Connected", "ML इंजन जुड़ा है", "ML ఇంజిన్ కనెక్ట్ అయింది"],
  "nav.backendOffline": ["Offline / Demo Telemetry", "ऑफ़लाइन / डेमो डेटा", "ఆఫ్‌లైన్ / డెమో డేటా"],

  "common.retry": ["Retry connection", "पुनः प्रयास करें", "మళ్లీ ప్రయత్నించండి"],
  "common.exportCsv": ["Export CSV", "CSV डाउनलोड करें", "CSV ఎగుమతి"],
  "common.search": ["Search…", "खोजें…", "వెతకండి…"],
  "common.all": ["All", "सभी", "అన్నీ"],
  "common.rowsPerPage": ["Rows", "पंक्तियाँ", "వరుసలు"],
  "common.prev": ["Previous", "पिछला", "మునుపటి"],
  "common.next": ["Next", "अगला", "తదుపరి"],
  "common.showing": ["Showing {from}-{to} of {total}", "{total} में से {from}-{to}", "{total} లో {from}-{to}"],
  "common.noRows": ["No matching records found.", "कोई मेल खाने वाला रिकॉर्ड नहीं मिला।", "సరిపోయే రికార్డులు కనుగొనబడలేదు."],
  "common.clearFilters": ["Clear filters", "फ़िल्टर साफ़ करें", "ఫిల్టర్లను క్లియర్ చేయండి"],

  "dash.kpiTotal": ["Field Analyses Logged", "दर्ज कृषि विश्लेषण", "నమోదైన విశ్లేషణలు"],
  "dash.kpiModels": ["Active AI Models", "सक्रिय AI मॉडल", "క్రియాశీల AI మోడల్స్"],
  "dash.kpiAvgYield": ["Regional Avg Yield", "क्षेत्रीय औसत उपज", "ప్రాంతీయ సగటు దిగుబడి"],
  "dash.kpiConfidence": ["Verified Feedback Rate", "किसान सटीकता दर", "రైతు ధృవీకరణ రేటు"],
  "dash.mapTitle": ["Geospatial Yield Intelligence", "भू-स्थानिक उपज मानचित्र", "భూ-స్థానిక దిగుబడి మ్యాప్"],
  "dash.mapSub": ["Click a district marker or select a region to inspect yield forecasts, soil NPK, and satellite telemetry.", "उपज अनुमान, मिट्टी NPK और टेलीमेट्री देखने के लिए किसी ज़िले पर क्लिक करें।", "దిగుబడి అంచనాలు, నేల NPK చూడటానికి జిల్లా మార్కర్‌పై క్లిక్ చేయండి."],
  "dash.layerStreet": ["Street", "सड़क", "వీధి"],
  "dash.layerSat": ["Satellite", "उपग्रह", "ఉపగ్రహం"],
  "dash.predictRegion": ["Predict Yield for Region", "इस क्षेत्र की उपज अनुमानित करें", "ఈ ప్రాంతానికి దిగుబడి అంచనా"],
  "dash.demoBadge": ["Benchmark GIS Telemetry · Connect GIS API for live polygons", "बेंचमार्क GIS डेटा · लाइव डेटा के लिए API जोड़ें", "బెంచ్‌మార్క్ GIS డేటా"],
  "dash.chartsTitle": ["Yield Analytics & Crop Benchmarks", "उपज विश्लेषण और फसल तुलना", "దిగుబడి విశ్లేషణలు & పంట తులన"],
  "dash.trendTitle": ["Seasonal Yield Trends (t/ha)", "मौसमी उपज रुझान (टन/हे.)", "సీజనల్ దిగుబడి ధోరణులు (ట/హె.)"],
  "dash.predVsActTitle": ["Predicted vs. Actual Yield by Crop", "फसल के अनुसार अनुमानित बनाम वास्तविक उपज", "పంట వారీగా అంచనా vs వాస్తవ దిగుబడి"],
  "dash.tableTitle": ["Regional Crop Performance Explorer", "क्षेत्रीय फसल प्रदर्शन तालिका", "ప్రాంతీయ పంట పనితీరు పట్టిక"],

  "toast.wxLoaded": ["Live weather loaded for {place}", "{place} का लाइव मौसम लोड हुआ", "{place} లైవ్ వాతావరణం లోడ్ అయింది"],
  "toast.csvExported": ["CSV exported ({n} rows)", "CSV डाउनलोड हुआ ({n} पंक्तियाँ)", "CSV ఎగుమతి చేయబడింది ({n} వరుసలు)"],
  "toast.predSuccess": ["Analysis completed successfully", "विश्लेषण सफलतापूर्वक पूरा हुआ", "విశ్లేషణ విజయవంతంగా పూర్తయింది"],
  "toast.fbSaved": ["Thank you! Field feedback saved.", "धन्यवाद! प्रतिक्रिया सहेजी गई।", "ధన్యవాదాలు! అభిప్రాయం సేవ్ చేయబడింది."],

  "hist.tableView": ["Table view", "तालिका दृश्य", "పట్టిక వీక్షణ"],
  "hist.cardView": ["Card timeline", "कार्ड समयरेखा", "కార్డ్ టైమ్‌లైన్"],
  "hist.colTime": ["Timestamp", "समय", "సమయం"],
  "hist.colModule": ["Module", "मॉड्यूल", "మాడ్యూల్"],
  "hist.colSummary": ["Summary", "सारांश", "సారాంశం"],
  "hist.colStatus": ["Model Status", "मॉडल स्थिति", "మోడల్ స్థితి"],
  "hist.colInspect": ["Details", "विवरण", "వివరాలు"],
};

for (const [k, v] of Object.entries(SAAS_T)) {
  if (v.length !== 3) throw new Error("Translation entry needs 3 languages: " + k);
  translations.en[k] = v[0];
  translations.hi[k] = v[1];
  translations.te[k] = v[2];
}
