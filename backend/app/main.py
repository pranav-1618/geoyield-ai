from contextlib import asynccontextmanager
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from app.config import ALLOWED_ORIGINS
from app.database import db
from app.routes.api import router
from app.routes.assistant import router as assistant_router
from app.routes.climate import router as climate_router
from app.routes.coverage import router as coverage_router
from app.routes.extras import router as extras_router
from app.routes.geo import router as geo_router
from app.routes.upgrade import router as upgrade_router
from app.services import bot_service, coverage_service, feedback_service, geo_service


@asynccontextmanager
async def lifespan(_: FastAPI):
    db.init_db()
    feedback_service.ensure_tables()  # profit history + feedback tables
    bot_service.ensure_tables()       # bot language memory
    geo_service.sync_to_db()
    coverage_service.sync_to_db()
    yield


app = FastAPI(
    title="GeoYield AI API",
    description="Pan-India Agricultural Intelligence & Decision-Support Platform - Team Vibe_coders",
    version="2.0.0",
    lifespan=lifespan,
)
app.add_middleware(CORSMiddleware, allow_origins=ALLOWED_ORIGINS, allow_methods=["*"], allow_headers=["*"])
app.include_router(geo_router)
app.include_router(climate_router)
app.include_router(coverage_router)
app.include_router(router)
app.include_router(assistant_router)
app.include_router(extras_router)
app.include_router(upgrade_router)


@app.get("/")
def root():
    return {"app": "GeoYield AI", "docs": "/docs", "status": "/api/status"}
