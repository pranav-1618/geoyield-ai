// All 28 States and 8 Union Territories of India (official LGD names).
// District and sub-district hierarchies are fetched live from /api/geo/states, /api/geo/districts,
// and /api/geo/subdistricts backed by official LGD & State Gazette datasets (779 districts).
export const STATES = [
  "Andhra Pradesh",
  "Arunachal Pradesh",
  "Assam",
  "Bihar",
  "Chhattisgarh",
  "Goa",
  "Gujarat",
  "Haryana",
  "Himachal Pradesh",
  "Jharkhand",
  "Karnataka",
  "Kerala",
  "Madhya Pradesh",
  "Maharashtra",
  "Manipur",
  "Meghalaya",
  "Mizoram",
  "Nagaland",
  "Odisha",
  "Punjab",
  "Rajasthan",
  "Sikkim",
  "Tamil Nadu",
  "Telangana",
  "Tripura",
  "Uttar Pradesh",
  "Uttarakhand",
  "West Bengal",
  "Andaman and Nicobar Islands",
  "Chandigarh",
  "Dadra and Nagar Haveli and Daman and Diu",
  "Delhi",
  "Jammu and Kashmir",
  "Ladakh",
  "Lakshadweep",
  "Puducherry",
];

export const UNION_TERRITORIES = new Set([
  "Andaman and Nicobar Islands",
  "Chandigarh",
  "Dadra and Nagar Haveli and Daman and Diu",
  "Delhi",
  "Jammu and Kashmir",
  "Ladakh",
  "Lakshadweep",
  "Puducherry",
]);

export const SOIL_TYPES = [
  ["Red soil", "soil.red"],
  ["Black soil (Regur)", "soil.black"],
  ["Alluvial soil", "soil.alluvial"],
  ["Sandy soil", "soil.sandy"],
  ["Loamy soil", "soil.loamy"],
  ["Clay soil", "soil.clay"],
  ["Laterite soil", "soil.laterite"],
];

export const SEASONS = [
  ["Kharif", "season.kharif"],
  ["Rabi", "season.rabi"],
  ["Summer", "season.summer"],
  ["Whole Year", "season.whole"],
];
