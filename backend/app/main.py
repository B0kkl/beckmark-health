from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.v1.router import api_router
from app.core.config import settings

app = FastAPI(
    title=settings.app_name,
    version="0.3.0",
    description="Connected visit, role-based clinical, prescription, partial pharmacy dispensing, inventory and health passport API.",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(api_router, prefix=settings.api_v1_prefix)


@app.get("/")
def root() -> dict:
    return {
        "service": settings.app_name,
        "version": "0.3.0",
        "docs": "/docs",
        "health": f"{settings.api_v1_prefix}/live",
    }
