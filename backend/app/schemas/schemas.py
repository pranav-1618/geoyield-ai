from typing import Any, Optional
from pydantic import BaseModel, Field


class Location(BaseModel):
    lang: str = Field("en", max_length=5, description="en | hi | te")
    relocalize: bool = Field(False, description="re-run only to translate an existing result; not saved again")
    state: Optional[str] = Field(None, max_length=80)
    district: Optional[str] = Field(None, max_length=80)
    subdistrict: Optional[str] = Field(None, max_length=80)
    village: Optional[str] = Field(None, max_length=80)
    latitude: Optional[float] = Field(None, ge=-90, le=90)
    longitude: Optional[float] = Field(None, ge=-180, le=180)


class SoilAnalyzeIn(Location):
    soil_type: Optional[str] = Field(None, max_length=60)
    has_soil_health_card: Optional[bool] = None
    N: Optional[float] = Field(None, ge=0, le=1000)
    P: Optional[float] = Field(None, ge=0, le=500)
    K: Optional[float] = Field(None, ge=0, le=1200)
    nutrient_scale: Optional[str] = Field("shc_kg_ha", max_length=25)
    ph: Optional[float] = Field(None, ge=3.0, le=10.5)
    ec: Optional[float] = Field(None, ge=0.0, le=20.0)
    organic_carbon: Optional[float] = Field(None, ge=0.0, le=5.0)
    soil_moisture: Optional[float] = Field(None, ge=0.0, le=100.0)
    micronutrients: Optional[str] = Field(None, max_length=200)
    n_level: Optional[str] = Field(None, max_length=20)
    p_level: Optional[str] = Field(None, max_length=20)
    k_level: Optional[str] = Field(None, max_length=20)
    water: Optional[str] = Field(None, max_length=20)


class CropRecommendationIn(Location):
    soil_type: Optional[str] = Field(None, max_length=60)
    has_soil_health_card: Optional[bool] = None
    season: Optional[str] = Field(None, max_length=30)
    sowing_date: Optional[str] = Field(None, max_length=25)
    N: Optional[float] = Field(None, ge=0, le=1000, description="Nitrogen (kg/ha SHC or index)")
    P: Optional[float] = Field(None, ge=0, le=500, description="Phosphorus (kg/ha SHC or index)")
    K: Optional[float] = Field(None, ge=0, le=1200, description="Potassium (kg/ha SHC or index)")
    nutrient_scale: Optional[str] = Field(None, max_length=25, description="shc_kg_ha | model_index")
    ph: Optional[float] = Field(None, ge=3.0, le=10.5)
    ec: Optional[float] = Field(None, ge=0.0, le=20.0, description="Electrical conductivity dS/m")
    organic_carbon: Optional[float] = Field(None, ge=0.0, le=5.0, description="Organic carbon %")
    soil_moisture: Optional[float] = Field(None, ge=0.0, le=100.0)
    micronutrients: Optional[str] = Field(None, max_length=200)
    n_level: Optional[str] = Field(None, max_length=20)
    p_level: Optional[str] = Field(None, max_length=20)
    k_level: Optional[str] = Field(None, max_length=20)
    water: Optional[str] = Field(None, max_length=20, description="low | medium | high")
    irrigation: Optional[str] = Field(None, max_length=30, description="rainfed | irrigated | partially_irrigated")
    water_source: Optional[str] = Field(None, max_length=40)
    last_crop: Optional[str] = Field(None, max_length=60)
    last_harvest_date: Optional[str] = Field(None, max_length=25)
    farm_size: Optional[float] = Field(None, gt=0, le=250000)
    farm_size_unit: Optional[str] = Field("acre", max_length=15)
    temperature: Optional[float] = Field(None, ge=-10, le=55, description="deg C (auto-fetched from Climate Engine if omitted)")
    humidity: Optional[float] = Field(None, ge=0, le=100, description="% (auto-fetched from Climate Engine if omitted)")
    rainfall: Optional[float] = Field(None, ge=0, le=3000, description="mm")
    seasonal_rainfall_mm: Optional[float] = Field(None, ge=0, le=5000, description="seasonal normal rainfall mm")
    use_climate_api: bool = Field(True, description="Automatically enrich missing climate values using NASA POWER / Open-Meteo")
    top_k: int = Field(5, ge=1, le=5)


class YieldIn(Location):
    crop: str = Field(..., min_length=2, max_length=60)
    season: str = Field(..., min_length=2, max_length=30)
    area_acres: float = Field(..., gt=0, le=250000, description="Farm area in acres")
    area_unit: Optional[str] = Field("acre", max_length=15)
    variety: Optional[str] = Field(None, max_length=80)
    sowing_date: Optional[str] = Field(None, max_length=25)
    irrigation: Optional[str] = Field(None, max_length=30)
    soil_type: Optional[str] = Field(None, max_length=60)
    rainfall: Optional[float] = Field(None, ge=0, le=5000)
    N: Optional[float] = Field(None, ge=0, le=1000)
    P: Optional[float] = Field(None, ge=0, le=500)
    K: Optional[float] = Field(None, ge=0, le=1200)
    ph: Optional[float] = Field(None, ge=3.0, le=10.5)
    n_level: Optional[str] = Field(None, max_length=20)
    p_level: Optional[str] = Field(None, max_length=20)
    k_level: Optional[str] = Field(None, max_length=20)
    temperature: Optional[float] = Field(None, ge=-10, le=55)
    humidity: Optional[float] = Field(None, ge=0, le=100)


class SymptomIn(Location):
    crop: Optional[str] = Field(None, max_length=60)
    symptoms: list[str] = Field(default_factory=list, max_length=20)
    description: Optional[str] = Field(None, max_length=1000)


class FertilizerIn(Location):
    crop: str = Field(..., min_length=2, max_length=60)
    soil_type: Optional[str] = Field(None, max_length=60)
    ph: Optional[float] = Field(None, ge=3.0, le=10.5)
    ec: Optional[float] = Field(None, ge=0.0, le=20.0)
    organic_carbon: Optional[float] = Field(None, ge=0.0, le=5.0)
    N: Optional[float] = Field(None, ge=0, le=1000)
    P: Optional[float] = Field(None, ge=0, le=500)
    K: Optional[float] = Field(None, ge=0, le=1200)
    n_level: Optional[str] = Field(None, max_length=20)
    p_level: Optional[str] = Field(None, max_length=20)
    k_level: Optional[str] = Field(None, max_length=20)
    problem: Optional[str] = Field(None, max_length=40)
    fertilizer: str = Field(..., min_length=2, max_length=60)
    custom_npk: Optional[list[float]] = Field(
        None,
        min_length=3,
        max_length=3,
        description="[N,P,K] % if the fertilizer is not in the database",
    )


class FertilizerRecommendIn(Location):
    crop: str = Field(..., min_length=2, max_length=60)
    variety: Optional[str] = Field(None, max_length=80)
    season: Optional[str] = Field(None, max_length=30)
    cultivation_method: Optional[str] = Field(None, max_length=40, description="transplanted | direct_seeded | standard")
    duration_group: Optional[str] = Field(None, max_length=30)
    sowing_date: Optional[str] = Field(None, max_length=25)
    transplanting_date: Optional[str] = Field(None, max_length=25)
    as_of_date: Optional[str] = Field(None, max_length=25, description="Reference date for DAS/DAT and overdue stage checks")
    growth_stage: Optional[str] = Field(None, max_length=60)
    completed_stages: list[str] = Field(default_factory=list, max_length=12)
    irrigation: Optional[str] = Field("irrigated", max_length=30)
    area: float = Field(1.0, gt=0, le=250000)
    area_unit: str = Field("acre", max_length=15)
    has_soil_health_card: Optional[bool] = None
    soil_type: Optional[str] = Field(None, max_length=60)
    ph: Optional[float] = Field(None, ge=3.0, le=10.5)
    ec: Optional[float] = Field(None, ge=0.0, le=20.0)
    organic_carbon: Optional[float] = Field(None, ge=0.0, le=5.0)
    N: Optional[float] = Field(None, ge=0, le=1000)
    P: Optional[float] = Field(None, ge=0, le=500)
    K: Optional[float] = Field(None, ge=0, le=1200)
    n_unit: Optional[str] = Field("kg_ha", max_length=30)
    p_unit: Optional[str] = Field(None, max_length=30, description="elemental_p_kg_ha | p2o5_kg_ha | unspecified")
    k_unit: Optional[str] = Field(None, max_length=30, description="elemental_k_kg_ha | k2o_kg_ha | unspecified")
    nutrient_form: Optional[str] = Field(None, max_length=30, description="elemental | oxide | mixed")
    n_level: Optional[str] = Field(None, max_length=20)
    p_level: Optional[str] = Field(None, max_length=20)
    k_level: Optional[str] = Field(None, max_length=20)
    secondary_nutrients: dict[str, float] = Field(default_factory=dict)
    micronutrients: dict[str, float] = Field(default_factory=dict)
    soil_test_date: Optional[str] = Field(None, max_length=30)
    soil_test_lab: Optional[str] = Field(None, max_length=100)
    soil_test_method: Optional[str] = Field(None, max_length=100)
    soil_report_source: Optional[str] = Field(None, max_length=120)
    apply_advisory_shc_band: bool = Field(False, description="Opt-in provisional +/-25% SHC band; disabled by default because it is not a universal ICAR/STCR rule")
    custom_target_npk_ha: Optional[dict[str, float]] = Field(None, description="Optional explicit N/P2O5/K2O target (kg/ha) e.g. from local STCR prescription")
    inm_inputs: dict[str, Any] = Field(default_factory=dict)
    fertilizer_prices: dict[str, float] = Field(default_factory=dict)
    bag_sizes_kg: dict[str, float] = Field(default_factory=dict, description="Optional configurable bag sizes per product_id")


class TTSIn(BaseModel):
    text: str = Field(..., min_length=1, max_length=1000)
    lang: str = Field("en", max_length=5)
