from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import RedirectResponse, FileResponse
from fastapi.staticfiles import StaticFiles
import os

from app.api.routes import router
from app.core.config import settings

app = FastAPI(
    title=settings.PLATFORM_NAME,
    version="0.1.0",
    description="AI推理服务管理平台 - OpenAI兼容API网关",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Static files (HTML pages + CSS + JS) - serve index.html for SPA routing
static_dir = os.path.join(os.path.dirname(__file__), "static")
app.mount("/static", StaticFiles(directory=static_dir), name="static")

# SPA fallback: serve index.html for non-API routes
@app.get("/")
async def root():
    return RedirectResponse(url="/login.html")

@app.get("/login.html")
async def login():
    path = os.path.join(static_dir, "..", "templates", "login.html")
    return FileResponse(path)

@app.get("/dashboard.html")
async def dashboard():
    path = os.path.join(static_dir, "..", "templates", "dashboard.html")
    return FileResponse(path)

@app.get("/apikeys.html")
async def apikeys():
    path = os.path.join(static_dir, "..", "templates", "apikeys.html")
    return FileResponse(path)

@app.get("/recharge.html")
async def recharge():
    path = os.path.join(static_dir, "..", "templates", "recharge.html")
    return FileResponse(path)

@app.get("/logs.html")
async def logs():
    path = os.path.join(static_dir, "..", "templates", "logs.html")
    return FileResponse(path)

@app.get("/test.html")
async def test():
    path = os.path.join(static_dir, "..", "templates", "test.html")
    return FileResponse(path)

# API routes (must be after static routes to avoid conflict)
app.include_router(router, prefix="/api/v1")


@app.get("/health")
async def health():
    return {"status": "ok", "platform": settings.PLATFORM_NAME}
