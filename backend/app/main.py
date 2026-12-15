"""FastAPI entrypoint with CORS, lifespan DB/PostgresSaver init, auto-seed & /health."""

from __future__ import annotations

from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.auth import router as auth_router
from app.api.chat import router as chat_router
from app.api.claims import router as claims_router
from app.api.dashboard import router as dashboard_router
from app.api.super_admin import router as super_admin_router
from app.api.super_admin_auth import router as super_admin_auth_router
from app.api.tpa_v1 import router as tpa_v1_router
from app.api.whatsapp import router as whatsapp_router
from app.api.whatsapp_templates import router as whatsapp_templates_router
from app.config import get_settings
from app.db.database import SessionLocal, close_pg_pool, init_db
from app.db.seed import seed_database
from app.graph.workflow import get_carepilot_graph
from app.services.sample_docs_gen import ensure_sample_docs


@asynccontextmanager
async def lifespan(_app: FastAPI):
    init_db()
    db = SessionLocal()
    try:
        seed_database(db)
    finally:
        db.close()
    ensure_sample_docs()
    get_carepilot_graph()
    yield
    close_pg_pool()


settings = get_settings()

app = FastAPI(
    title="Eye7 CarePilot API",
    description="Ophthalmology WhatsApp Triage, Multi-Branch Appointment & IRDAI Insurance Co-Pilot",
    version="1.0.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=[settings.FRONTEND_URL, "http://localhost:3000", "http://127.0.0.1:3000", "*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(auth_router)
app.include_router(super_admin_auth_router)
app.include_router(super_admin_router)
app.include_router(tpa_v1_router)
app.include_router(chat_router)
app.include_router(whatsapp_router)
app.include_router(whatsapp_templates_router)
app.include_router(dashboard_router)
app.include_router(claims_router)


@app.get("/health")
def health_check():
    return {"status": "ok", "service": "eye7-carepilot", "demo_mode": settings.DEMO_MODE}
