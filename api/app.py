"""
FastAPI application factory.
Mounts API routes + serves the PWA frontend.
"""
from __future__ import annotations

import os
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import HTMLResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates

from api.routes import health, projections, odds, jobs

FRONTEND_DIR = Path(__file__).parent.parent / "frontend"
TEMPLATES_DIR = FRONTEND_DIR / "templates"
STATIC_DIR = FRONTEND_DIR / "static"


def create_app() -> FastAPI:
    app = FastAPI(
        title="Sports Aggregator",
        description="Fantasy projections & betting odds aggregator",
        version="1.0.0",
        docs_url="/api/docs",
        redoc_url="/api/redoc",
    )

    # CORS — allow all origins so the PWA can be accessed from any device
    app.add_middleware(
        CORSMiddleware,
        allow_origins=["*"],
        allow_methods=["*"],
        allow_headers=["*"],
    )

    # Mount static files (PWA assets)
    if STATIC_DIR.exists():
        app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")

    # Jinja2 templates for the PWA shell
    templates = Jinja2Templates(directory=str(TEMPLATES_DIR))

    # ---- API routes ----
    app.include_router(health.router, prefix="/api", tags=["Health"])
    app.include_router(projections.router, prefix="/api", tags=["Projections"])
    app.include_router(odds.router, prefix="/api", tags=["Odds"])
    app.include_router(jobs.router, prefix="/api", tags=["Jobs"])

    # ---- PWA frontend ----
    @app.get("/", response_class=HTMLResponse)
    async def serve_pwa(request: Request):
        return templates.TemplateResponse("index.html", {"request": request})

    # Catch-all: SPA navigation support
    @app.get("/{full_path:path}", response_class=HTMLResponse, include_in_schema=False)
    async def spa_catch_all(request: Request, full_path: str):
        # Don't intercept /api/* or /static/*
        if full_path.startswith("api/") or full_path.startswith("static/"):
            from fastapi import HTTPException
            raise HTTPException(status_code=404)
        return templates.TemplateResponse("index.html", {"request": request})

    return app
