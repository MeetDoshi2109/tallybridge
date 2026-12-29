"""
TallyBridge Cloud API — optional service.
Handles licence activation, device registration, encrypted backup and sync.
This service is NOT a runtime dependency for core accounting operations.
"""
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from app.api import licence, devices, backup, updates

app = FastAPI(
    title="TallyBridge Cloud API",
    version="1.0.0",
    description="Optional cloud services for TallyBridge desktop.",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],   # Restricted by API key auth, not origin
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(licence.router, prefix="/api/v1")
app.include_router(devices.router, prefix="/api/v1")
app.include_router(backup.router,  prefix="/api/v1")
app.include_router(updates.router, prefix="/api/v1")


@app.get("/health")
def health():
    return {"status": "ok", "service": "tallybridge-cloud"}
