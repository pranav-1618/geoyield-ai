"""Geography & Data Coverage API endpoints for Pan-India States, Districts, Sub-districts, and Administrative Imports."""
from typing import Optional
from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel, Field

from app.services import geo_service

router = APIRouter(prefix="/api/geo", tags=["Geography"])


class DistrictImportIn(BaseModel):
    state: str = Field(..., min_length=2, max_length=80)
    district: str = Field(..., min_length=2, max_length=80)
    lat: Optional[float] = Field(None, ge=5.5, le=38.0)
    lng: Optional[float] = Field(None, ge=67.5, le=98.0)
    lgd_code: Optional[str] = Field(None, max_length=20)
    aliases: list[str] = Field(default_factory=list, max_length=20)
    parent_district: Optional[str] = Field(None, max_length=80)


@router.get("/states")
def get_states():
    states = geo_service.list_states()
    return {
        "country": "India",
        "total_states": sum(1 for s in states if s["type"] == "State"),
        "total_uts": sum(1 for s in states if s["type"] == "UT"),
        "states": states,
    }


@router.get("/districts")
def get_districts(
    state: str = Query(..., min_length=2, max_length=80),
    q: Optional[str] = Query(None, max_length=60),
):
    res = geo_service.list_districts(state, q)
    if not res["valid_state"]:
        raise HTTPException(404, f"State or Union Territory '{state}' not found.")
    return res


@router.get("/subdistricts")
def get_subdistricts(
    state: str = Query(..., min_length=2, max_length=80),
    district: str = Query(..., min_length=2, max_length=80),
    q: Optional[str] = Query(None, max_length=60),
):
    return geo_service.list_subdistricts(state, district, q)


@router.get("/resolve")
def resolve_location(
    state: str = Query(..., min_length=2, max_length=80),
    district: Optional[str] = Query(None, max_length=80),
):
    res = geo_service.resolve_location(state, district)
    if not res["matched"]:
        raise HTTPException(404, f"Could not resolve state '{state}'.")
    return res


@router.post("/districts/import")
def import_district(body: DistrictImportIn):
    try:
        return geo_service.add_or_update_district(
            state=body.state,
            district=body.district,
            lat=body.lat,
            lng=body.lng,
            lgd_code=body.lgd_code,
            aliases=body.aliases,
            parent_district=body.parent_district,
        )
    except ValueError as e:
        raise HTTPException(404, str(e))
