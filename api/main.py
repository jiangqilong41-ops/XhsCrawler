# -*- coding: utf-8 -*-
# Copyright (c) 2025 relakkes@gmail.com
#
# This file is part of MediaCrawler project.
# Repository: https://github.com/NanmiCoder/MediaCrawler/blob/main/api/main.py
# GitHub: https://github.com/NanmiCoder
# Licensed under NON-COMMERCIAL LEARNING LICENSE 1.1
#
# 声明：本代码仅供学习和研究目的使用。使用者应遵守以下原则：
# 1. 不得用于任何商业用途。
# 2. 使用时应遵守目标平台的使用条款和robots.txt规则。
# 3. 不得进行大规模爬取或对平台造成运营干扰。
# 4. 应合理控制请求频率，避免给目标平台带来不必要的负担。
# 5. 不得用于任何非法或不当的用途。
#
# 详细许可条款请参阅项目根目录下的LICENSE文件。
# 使用本代码即表示您同意遵守上述原则和LICENSE中的所有条款。

"""
MediaCrawler WebUI API Server
Start command: uvicorn api.main:app --port 8080 --reload
Or: python -m api.main
"""
import asyncio
import base64
import hashlib
import os
from pathlib import Path
import re
import subprocess
from contextlib import asynccontextmanager

import uvicorn
from dotenv import load_dotenv
from fastapi import Depends, FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import HTMLResponse
from fastapi.staticfiles import StaticFiles

load_dotenv()

import config

from .auth import init_auth_database, user_required
from .services import crawler_manager
from .routers import (
    crawler_router,
    header_router,
    login_router,
    notify_router,
    prompt_optimizer_router,
    user_management_router,
    websocket_router,
    xhs_router,
)

DEFAULT_WEBUI_HOST = "127.0.0.1"
DEFAULT_WEBUI_PORT = 8080
WEBUI_PAGE_PATHS = {
    "/",
    "/index.html",
    "/MediaCrawle",
    "/MediaCrawle.html",
    "/login",
    "/login.html",
    "/user-management",
    "/user-management.html",
}
LOCAL_WEBUI_RESOURCE_TAG_RE = re.compile(
    r"<(?P<tag>script|link)\b(?P<attrs>[^>]+\b(?:src|href)=\"(?P<url>/(?!/)[^\"]+)\"[^>]*)>",
    re.IGNORECASE,
)


def _build_webui_csp() -> str:
    directives = {
        "default-src": ["'self'"],
        "script-src": [
            "'self'",
            "'unsafe-inline'",
            "'unsafe-eval'",
            "https://cdn.tailwindcss.com",
            "https://cdn.jsdelivr.net",
        ],
        "style-src": [
            "'self'",
            "'unsafe-inline'",
            "https://fonts.googleapis.com",
            "https://cdnjs.cloudflare.com",
        ],
        "font-src": [
            "'self'",
            "data:",
            "https://fonts.gstatic.com",
            "https://cdnjs.cloudflare.com",
        ],
        "img-src": ["'self'", "data:", "blob:", "https:"],
        "connect-src": [
            "'self'",
            "ws:",
            "wss:",
            "http://localhost:5173",
            "http://127.0.0.1:5173",
            "http://localhost:3000",
            "http://127.0.0.1:3000",
        ],
        "worker-src": ["'self'", "blob:"],
        "manifest-src": ["'self'"],
        "frame-src": ["'none'"],
        "frame-ancestors": ["'none'"],
        "base-uri": ["'self'"],
        "form-action": ["'self'"],
        "object-src": ["'none'"],
    }
    return "; ".join(
        f"{name} {' '.join(values)}"
        for name, values in directives.items()
    )


@asynccontextmanager
async def lifespan(_: FastAPI):
    init_auth_database()
    await crawler_manager.start_backfill_if_idle()
    try:
        yield
    finally:
        await crawler_manager.stop_backfill()


app = FastAPI(
    title="企业数据平台 WebUI API",
    description="企业数据平台 WebUI 与 API 服务",
    version="1.0.0",
    lifespan=lifespan,
)

WEBUI_CSP = _build_webui_csp()

# Get webui static files directory
PROJECT_ROOT = Path(__file__).resolve().parent.parent
WEBUI_DIR = os.path.join(os.path.dirname(__file__), "webui")

# CORS configuration - allow frontend dev server access
app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:5173",  # Vite dev server
        "http://localhost:3000",  # Backup port
        "http://127.0.0.1:5173",
        "http://127.0.0.1:3000",
    ],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Register routers
app.include_router(login_router, prefix="/api")
app.include_router(header_router, prefix="/api")
app.include_router(notify_router, prefix="/api")
app.include_router(prompt_optimizer_router, prefix="/api")
app.include_router(user_management_router, prefix="/api")
app.include_router(
    crawler_router,
    prefix="/api",
    dependencies=[Depends(user_required())],
)
app.include_router(
    xhs_router,
    prefix="/api",
    dependencies=[Depends(user_required())],
)
app.include_router(websocket_router, prefix="/api")


@app.middleware("http")
async def add_security_headers(request: Request, call_next):
    response = await call_next(request)
    response.headers.setdefault("X-Content-Type-Options", "nosniff")
    response.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
    response.headers.setdefault("X-Frame-Options", "DENY")
    if request.url.path in WEBUI_PAGE_PATHS:
        response.headers.setdefault("Content-Security-Policy", WEBUI_CSP)
    return response


def _serve_webui_page(page_name: str):
    page_path = os.path.join(WEBUI_DIR, page_name)
    if os.path.exists(page_path):
        with open(page_path, "r", encoding="utf-8") as file:
            return HTMLResponse(_inject_local_resource_sri(file.read()))
    return {"message": f"{page_name} not found"}


def _resolve_local_webui_asset_path(resource_url: str) -> str | None:
    resource_path = resource_url.split("?", 1)[0].split("#", 1)[0]
    if resource_path.startswith("/assets/"):
        relative_path = resource_path.removeprefix("/assets/")
        return os.path.join(WEBUI_DIR, "assets", relative_path)
    if resource_path.startswith("/html/"):
        relative_path = resource_path.removeprefix("/html/")
        return os.path.join(WEBUI_DIR, relative_path)
    if resource_path.startswith("/static/"):
        relative_path = resource_path.removeprefix("/static/")
        return os.path.join(WEBUI_DIR, relative_path)
    if resource_path.startswith("/logos/"):
        relative_path = resource_path.removeprefix("/logos/")
        return os.path.join(WEBUI_DIR, "logos", relative_path)
    return None


def _build_sri_hash(file_path: str) -> str | None:
    if not os.path.isfile(file_path):
        return None

    with open(file_path, "rb") as file:
        digest = hashlib.sha384(file.read()).digest()
    return f"sha384-{base64.b64encode(digest).decode('ascii')}"


def _inject_local_resource_sri(html_content: str) -> str:
    def _replace(match: re.Match[str]) -> str:
        full_tag = match.group(0)
        if "integrity=" in full_tag.lower():
            return full_tag

        asset_path = _resolve_local_webui_asset_path(match.group("url"))
        if not asset_path:
            return full_tag

        sri_hash = _build_sri_hash(asset_path)
        if not sri_hash:
            return full_tag

        return full_tag[:-1] + f' integrity="{sri_hash}" crossorigin="anonymous">'

    return LOCAL_WEBUI_RESOURCE_TAG_RE.sub(_replace, html_content)


@app.get("/")
@app.get("/index.html")
async def serve_frontend():
    """Return frontend page"""
    response = _serve_webui_page("index.html")
    if isinstance(response, dict):
        return {
            "message": "企业数据平台 WebUI API",
            "version": "1.0.0",
            "docs": "/docs",
            "note": "未找到 WebUI 构建产物，请先完成前端构建：cd webui && npm run build",
        }
    return response


@app.get("/MediaCrawle")
@app.get("/MediaCrawle.html")
async def serve_media_crawle_page():
    return _serve_webui_page("MediaCrawle.html")


@app.get("/login")
@app.get("/login.html")
async def serve_login_page():
    return _serve_webui_page("login.html")


@app.get("/user-management")
@app.get("/user-management.html")
async def serve_user_management_page():
    return _serve_webui_page("user-management.html")


@app.get("/api/health")
async def health_check():
    return {"status": "ok"}


@app.get("/api/env/check", dependencies=[Depends(user_required())])
async def check_environment():
    """Check if MediaCrawler environment is configured correctly"""
    try:
        # Run uv run main.py --help command to check environment
        process = await asyncio.create_subprocess_exec(
            "uv", "run", "main.py", "--help",
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            cwd=str(PROJECT_ROOT)
        )
        stdout, stderr = await asyncio.wait_for(
            process.communicate(),
            timeout=30.0  # 30 seconds timeout
        )

        if process.returncode == 0:
            return {
                "success": True,
                "message": "MediaCrawler environment configured correctly",
                "output": stdout.decode("utf-8", errors="ignore")[:500]  # Truncate to first 500 characters
            }
        else:
            error_msg = stderr.decode("utf-8", errors="ignore") or stdout.decode("utf-8", errors="ignore")
            return {
                "success": False,
                "message": "Environment check failed",
                "error": error_msg[:500]
            }
    except asyncio.TimeoutError:
        return {
            "success": False,
            "message": "Environment check timeout",
            "error": "Command execution exceeded 30 seconds"
        }
    except FileNotFoundError:
        return {
            "success": False,
            "message": "uv command not found",
            "error": "Please ensure uv is installed and configured in system PATH"
        }
    except Exception as e:
        return {
            "success": False,
            "message": "Environment check error",
            "error": str(e)
        }


@app.get("/api/config/platforms", dependencies=[Depends(user_required())])
async def get_platforms():
    """Get list of supported platforms"""
    return {
        "platforms": [
            {"value": "xhs", "label": "小红书", "icon": "book-open"},
            {"value": "dy", "label": "抖音", "icon": "music"},
            {"value": "ks", "label": "快手", "icon": "video"},
            {"value": "bili", "label": "哔哩哔哩", "icon": "tv"},
            {"value": "wb", "label": "微博", "icon": "message-circle"},
            {"value": "tieba", "label": "百度贴吧", "icon": "messages-square"},
            {"value": "zhihu", "label": "知乎", "icon": "help-circle"},
        ]
    }


@app.get("/api/config/options", dependencies=[Depends(user_required())])
async def get_config_options():
    """Get all configuration options"""
    return {
        "login_types": [
            {"value": "qrcode", "label": "二维码登录"},
            {"value": "phone", "label": "手机号登录"},
            {"value": "cookie", "label": "Cookie 登录"},
        ],
        "crawler_types": [
            {"value": "search", "label": "搜索模式"},
            {"value": "detail", "label": "详情模式"},
            {"value": "creator", "label": "创作者模式"},
        ],
        "save_options": [
            {"value": "jsonl", "label": "JSONL 文件"},
            {"value": "json", "label": "JSON 文件"},
            {"value": "csv", "label": "CSV 文件"},
            {"value": "excel", "label": "Excel 文件"},
            {"value": "sqlite", "label": "SQLite 数据库"},
            {"value": "db", "label": "MySQL 数据库"},
            {"value": "mongodb", "label": "MongoDB 数据库"},
            {"value": "postgres", "label": "PostgreSQL 数据库"},
        ],
        "humanized_strategies": [
            {"value": "balanced", "label": "均衡"},
            {"value": "fast", "label": "快速"},
            {"value": "cautious", "label": "谨慎"},
        ],
        "runtime_defaults": {
            "enable_humanized_behavior": config.ENABLE_HUMANIZED_BEHAVIOR,
            "humanized_strategy": config.HUMANIZED_STRATEGY,
        },
    }


# Mount static resources - must be placed after all routes
if os.path.exists(WEBUI_DIR):
    assets_dir = os.path.join(WEBUI_DIR, "assets")
    if os.path.exists(assets_dir):
        app.mount("/assets", StaticFiles(directory=assets_dir), name="assets")
    app.mount("/html", StaticFiles(directory=WEBUI_DIR), name="webui-html")
    # Mount logos directory
    logos_dir = os.path.join(WEBUI_DIR, "logos")
    if os.path.exists(logos_dir):
        app.mount("/logos", StaticFiles(directory=logos_dir), name="logos")
    # Mount other static files (e.g., vite.svg)
    app.mount("/static", StaticFiles(directory=WEBUI_DIR), name="webui-static")


if __name__ == "__main__":
    uvicorn.run(app, host=DEFAULT_WEBUI_HOST, port=DEFAULT_WEBUI_PORT)
