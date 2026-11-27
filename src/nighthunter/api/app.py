"""FastAPI application: REST + SSE, and the built web UI when it exists."""

from __future__ import annotations

from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from .. import __version__
from ..core.config import Settings, get_settings
from ..core.db import init_db
from ..core.events import BUS, make_db_sink
from ..core.logging import get_logger
from .routers import hunts, jobs, system

log = get_logger(__name__)

WEB_DIST = Path(__file__).resolve().parents[3] / "web" / "dist"


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or get_settings()

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        settings.ensure_dirs()
        init_db(settings)
        BUS.sink = make_db_sink(settings)
        log.info("NightHunter %s serving on http://%s:%s", __version__, settings.host,
                 settings.port)
        yield

    app = FastAPI(title="NightHunter API", version=__version__, lifespan=lifespan,
                  description="Local-first, agentic job hunting. You sleep. NightHunter hunts.")
    app.add_middleware(
        CORSMiddleware,
        allow_origins=["http://localhost:5173", "http://127.0.0.1:5173",
                       f"http://127.0.0.1:{settings.port}", f"http://localhost:{settings.port}"],
        allow_credentials=True, allow_methods=["*"], allow_headers=["*"])
    app.include_router(system.router)
    app.include_router(hunts.router)
    app.include_router(jobs.router)

    if (WEB_DIST / "assets").is_dir():
        app.mount("/assets", StaticFiles(directory=WEB_DIST / "assets"), name="assets")

    @app.get("/", include_in_schema=False)
    async def index():
        index_html = WEB_DIST / "index.html"
        if index_html.exists():
            return FileResponse(index_html)
        return JSONResponse({"name": "NightHunter", "version": __version__,
                             "message": "API is running. Build the web UI with `nighthunter web` "
                                        "or open /docs.",
                             "docs": "/docs", "health": "/api/v1/health"})

    @app.get("/{path:path}", include_in_schema=False)
    async def spa(path: str):
        if path.startswith("api/"):
            return JSONResponse({"detail": "Not Found"}, status_code=404)
        candidate = WEB_DIST / path
        if candidate.is_file() and WORKSPACE_SAFE(candidate):
            return FileResponse(candidate)
        index_html = WEB_DIST / "index.html"
        if index_html.exists():
            return FileResponse(index_html)
        return JSONResponse({"detail": "Not Found"}, status_code=404)

    return app


def WORKSPACE_SAFE(path: Path) -> bool:  # noqa: N802 - small helper, obvious name
    try:
        path.resolve().relative_to(WEB_DIST.resolve())
        return True
    except ValueError:
        return False


app = create_app()
