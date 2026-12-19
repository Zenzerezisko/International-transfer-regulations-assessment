"""FastAPI application entry point."""

import os

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.assessments import router as assessments_router

app = FastAPI(
    title="Cross-Border Data Transfer Assessment",
    description=(
        "Regulatory decision-support assessment for EU/EEA vendor processing. "
        "Results are not legal advice or an automated compliance certification."
    ),
    version="0.2.0",
)
cors_origins = [
    origin.strip()
    for origin in os.getenv(
        "CORS_ORIGINS", "http://localhost:5173,http://127.0.0.1:5173"
    ).split(",")
    if origin.strip()
]
app.add_middleware(
    CORSMiddleware,
    allow_origins=cors_origins,
    allow_credentials=False,
    allow_methods=["GET", "POST", "OPTIONS"],
    allow_headers=["Content-Type", "Authorization"],
)
app.include_router(assessments_router, prefix="/api")
# Retain the earlier versioned path while clients move to /api/assessments.
app.include_router(assessments_router, prefix="/api/v1", include_in_schema=False)
