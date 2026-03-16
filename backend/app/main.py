"""
FastAPI application entry. Load config at startup; CORS enabled for frontend.
"""
import os

import certifi

# 使用 certifi 的 CA 包，避免 macOS 上 SSL CERTIFICATE_VERIFY_FAILED
os.environ.setdefault("SSL_CERT_FILE", certifi.where())
os.environ.setdefault("REQUESTS_CA_BUNDLE", certifi.where())

from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.routes import router as api_router

@asynccontextmanager
async def lifespan(app: FastAPI):
    # 配置在首次调用 API 时懒加载，此处不强制加载以便 /health 可独立使用
    yield


app = FastAPI(
    title="语音助手 API",
    description="ASR → 意图 → 高德 MCP → 回答 → TTS",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(api_router, prefix="/api", tags=["api"])


@app.get("/health")
def health():
    """健康检查，不依赖外部 API."""
    return {"status": "ok"}
