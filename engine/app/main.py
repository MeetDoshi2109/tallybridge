"""
TallyBridge Engine — FastAPI web backend & optional SPA host.
"""
import argparse
from pathlib import Path
import traceback
import uuid
import uvicorn
from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from app.config import settings
from app.core.logging import configure_logging
from app.core.events import lifespan
from app.core.exceptions import TallyBridgeError, tallybridge_exception_handler
from app.core.error_log import record_error
from app.api.routes import companies, files, transactions, ledgers, vouchers, tally, reconciliation, logs
from app.api.routes.health import router as health_router

configure_logging()

app = FastAPI(
    title="TallyBridge API",
    version="1.0.0",
    description="Web accounting engine for TallyBridge.",
    lifespan=lifespan,
    docs_url="/docs",
    redoc_url=None,
)

origins = [o.strip() for o in settings.cors_origins.split(",") if o.strip()]
app.add_middleware(
    CORSMiddleware,
    allow_origins=origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Compress large JSON responses (transaction/voucher/ledger lists) — cuts their
# size by roughly 80% on the wire, which is a meaningful win on slower machines.
app.add_middleware(GZipMiddleware, minimum_size=1024)

# Record unhandled errors (with reason) so they surface on the Logs page
app.add_exception_handler(TallyBridgeError, tallybridge_exception_handler)


@app.exception_handler(Exception)
async def unhandled_exception_handler(request: Request, exc: Exception):
    await record_error(
        source=f"{request.method} {request.url.path}",
        message=str(exc) or "Internal server error",
        detail=traceback.format_exc(),
        level="ERROR",
    )
    return JSONResponse(
        status_code=500,
        content={
            "success": False,
            "data": None,
            "error": {
                "code": "INTERNAL_ERROR",
                "message": (
                    "Something went wrong while processing your request. The details have been "
                    "recorded on the Logs page — please try again, and share that log entry if it keeps happening."
                ),
            },
            "request_id": str(uuid.uuid4()),
        },
    )


# API routers
app.include_router(health_router,         prefix="/api/v1")
app.include_router(companies.router,      prefix="/api/v1")
app.include_router(files.router,          prefix="/api/v1")
app.include_router(transactions.router,   prefix="/api/v1")
app.include_router(ledgers.router,        prefix="/api/v1")
app.include_router(vouchers.router,       prefix="/api/v1")
app.include_router(tally.router,          prefix="/api/v1")
app.include_router(reconciliation.router, prefix="/api/v1")
app.include_router(logs.router,           prefix="/api/v1")

# Serve built web frontend if present (single-server production mode)
WEB_DIST = Path(__file__).resolve().parents[2] / "apps" / "web" / "dist"
if WEB_DIST.exists():
    assets_dir = WEB_DIST / "assets"
    if assets_dir.exists():
        app.mount("/assets", StaticFiles(directory=str(assets_dir)), name="assets")

    @app.get("/{full_path:path}")
    async def serve_spa(full_path: str):
        if full_path.startswith("api/"):
            return {"success": False, "data": None, "error": {"code": "NOT_FOUND", "message": "API endpoint not found."}}
        candidate = WEB_DIST / full_path
        if full_path and candidate.is_file():
            return FileResponse(str(candidate))
        # Always let the browser revalidate the HTML shell so a fresh build
        # (with new hashed asset names) is picked up instead of a cached one.
        return FileResponse(
            str(WEB_DIST / "index.html"),
            headers={"Cache-Control": "no-cache, no-store, must-revalidate"},
        )


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--port", type=int, default=settings.engine_port)
    args = parser.parse_args()

    uvicorn.run(
        "app.main:app",
        host=settings.engine_host,
        port=args.port,
        reload=settings.debug,
        log_level="info",
    )
