"""
Main FastAPI Application for Personal IPO Allotment Tracker.
Strictly local-first, binds to 127.0.0.1:8000.
"""
from pathlib import Path
from contextlib import asynccontextmanager
from fastapi import FastAPI, Request
from fastapi.responses import HTMLResponse, FileResponse
from fastapi.staticfiles import StaticFiles
from fastapi.middleware.cors import CORSMiddleware
from starlette.middleware.base import BaseHTTPMiddleware
from app.config import settings
from app.database import engine, Base, SessionLocal, apply_schema_migrations
from app.services.encryption_service import encryption_service
from app.services.ipo_service import IpoService
from app.workers.job_worker import JobWorker
from app.api import (
    auth_router,
    pan_router,
    ipo_router,
    check_router,
    history_router,
    settings_router
)

@asynccontextmanager
async def lifespan(app: FastAPI):
    # 1. Initialize encryption master key (DPAPI)
    encryption_service.initialize_keys(allow_create=True)
    
    # 2. Initialize database schema & safe migrations
    Base.metadata.create_all(bind=engine)
    apply_schema_migrations(engine)
    
    # 3. Seed initial registrars and recover interrupted batches
    db = SessionLocal()
    try:
        IpoService.initialize_registrars(db)
        JobWorker.recover_interrupted_batches()
    finally:
        db.close()
        
    yield
    # Shutdown logic
    pass

app = FastAPI(
    title=settings.app_name,
    version=settings.version,
    description="Local-first Personal IPO Allotment Tracker with Playwright automation and AES-256-GCM encryption.",
    lifespan=lifespan
)

# Strict CORS: Loopback only
app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://127.0.0.1:8090",
        "http://localhost:8090",
        "http://127.0.0.1:8080",
        "http://localhost:8080",
        "http://127.0.0.1:8000",
        "http://localhost:8000",
        "http://127.0.0.1",
        "http://localhost"
    ],
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
    allow_headers=["*"]
)

# Local Security Headers Middleware
class SecurityHeadersMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next):
        response = await call_next(request)
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
        response.headers["Cache-Control"] = "no-store, max-age=0"
        return response

app.add_middleware(SecurityHeadersMiddleware)

# Mount Routers
app.include_router(auth_router)
app.include_router(pan_router)
app.include_router(ipo_router)
app.include_router(check_router)
app.include_router(history_router)
app.include_router(settings_router)

# Mount Static Files
static_dir = Path(__file__).resolve().parent / "static"
app.mount("/static", StaticFiles(directory=str(static_dir)), name="static")

# Dashboard Entry Point
templates_dir = Path(__file__).resolve().parent / "templates"

@app.get("/", response_class=HTMLResponse)
async def serve_dashboard():
    index_file = templates_dir / "index.html"
    return FileResponse(index_file)
