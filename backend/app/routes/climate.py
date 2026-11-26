"""Smart Climate Intelligence API routes (Historical NASA POWER, Live Observations, 16-Day Forecast)."""
from typing import Optional
from fastapi import APIRouter, HTTPException, Query
from app.services import climate_service

router = APIRouter(prefix="/api/climate", tags=["Climate"])


@router.get("/summary")
def climate_summary(
    state: str = Query(..., min_length=2, max_length=80),
    district: Optional[str] = Query(None, max_length=80),
    season: Optional[str] = Query(None, max_length=30),
    latitude: Optional[float] = Query(None, ge=-90, le=90),
    longitude: Optional[float] = Query(None, ge=-180, le=180),
):
    res = climate_service.get_climate_intelligence(state, district, season, latitude, longitude)
    if res.get("status") == "error":
        raise HTTPException(422, res["error"])
    return res
