from contextlib import asynccontextmanager
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from .config import settings
from .database import Base, SessionLocal, engine
from .routers import (
    analytics,
    approvals,
    audit,
    departments,
    overview,
    policies,
    requests,
    settings as settings_router,
    vendors,
    workflows,
)
from .seed import seed_database


@asynccontextmanager
async def lifespan(app: FastAPI):
    Base.metadata.create_all(bind=engine)
    db = SessionLocal()
    try:
        seed_database(db, process_inbox=True)
    finally:
        db.close()
    yield


app = FastAPI(
    title="WORKLINE API",
    description="WORKLINE — The Business Workflow Management System for Meridian Components Pvt Ltd.",
    version="1.0.0",
    lifespan=lifespan,
)

origins = [o.strip() for o in settings.cors_origins.split(",") if o.strip()]
app.add_middleware(
    CORSMiddleware,
    allow_origins=origins if origins else ["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(overview.router)
app.include_router(requests.router)
app.include_router(workflows.router)
app.include_router(approvals.router)
app.include_router(departments.router)
app.include_router(vendors.router)
app.include_router(analytics.router)
app.include_router(audit.router)
app.include_router(policies.router)
app.include_router(settings_router.router)


@app.get("/api/health")
def health():
    return {
        "status": "ok",
        "product": settings.app_name,
        "tagline": settings.app_tagline,
    }
