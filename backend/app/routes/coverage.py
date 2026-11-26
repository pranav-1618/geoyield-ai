"""District-wise Agricultural Data Coverage & Dataset Provenance API routes."""
from typing import Optional
from fastapi import APIRouter, HTTPException, Query
from app.services import coverage_service

router = APIRouter(prefix="/api/coverage", tags=["Data Coverage"])


@router.get("/summary")
def coverage_summary():
    return coverage_service.summary()


@router.get("/state/{state}")
def coverage_by_state(state: str):
    res = coverage_service.state_coverage(state)
    if not res:
        raise HTTPException(404, f"State or Union Territory '{state}' not found.")
    return res


@router.get("/district")
def coverage_by_district(
    state: str = Query(..., min_length=2, max_length=80),
    district: Optional[str] = Query(None, max_length=80),
):
    return coverage_service.district_coverage(state, district)
