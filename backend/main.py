import secrets
from urllib.parse import urlsplit

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from backend.api.extended_routes import create_extended_router
from backend.api.routes import create_router
from backend.config import PROJECT_ROOT, RootConfig


def create_app(config: RootConfig, token: str | None = None) -> FastAPI:
    token = token or secrets.token_urlsafe(32)
    app = FastAPI(title="MacButler", docs_url=None, redoc_url=None, openapi_url=None)
    app.state.config = config
    app.add_middleware(CORSMiddleware, allow_origins=[], allow_methods=["GET", "POST"],
                       allow_headers=["Content-Type", "X-MacButler-Token"])

    @app.middleware("http")
    async def local_access(request: Request, call_next):
        hostname = request.url.hostname
        hosts = {"localhost", "127.0.0.1", "::1"}
        if config.is_sandbox:
            hosts.add("testserver")
        if hostname not in hosts:
            return JSONResponse({"detail": "只允许本机访问"}, status_code=400)
        origin = request.headers.get("origin")
        if origin:
            parsed = urlsplit(origin)
            if parsed.scheme not in {"http", "https"} or parsed.netloc != request.url.netloc or parsed.scheme != request.url.scheme:
                return JSONResponse({"detail": "拒绝跨来源请求"}, status_code=403)
        if request.headers.get("sec-fetch-site") == "cross-site":
            return JSONResponse({"detail": "拒绝跨站请求"}, status_code=403)
        if request.method not in {"GET", "HEAD", "OPTIONS"}:
            supplied = request.headers.get("X-MacButler-Token", "")
            if not secrets.compare_digest(supplied, token):
                return JSONResponse({"detail": "会话已过期，请刷新应用"}, status_code=403)
        response = await call_next(request)
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["Referrer-Policy"] = "no-referrer"
        response.headers["Cache-Control"] = "no-store"
        response.headers["Content-Security-Policy"] = "default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; connect-src 'self'; object-src 'none'; base-uri 'none'; frame-ancestors 'none'"
        return response

    @app.exception_handler(PermissionError)
    async def permission_denied(request, error):
        return JSONResponse({"detail": "访问受限，请检查完全磁盘访问权限或稍后重试。"}, status_code=403)

    app.include_router(create_router(config, token))
    app.include_router(create_extended_router(config))
    dist = PROJECT_ROOT / "frontend/dist"
    if (dist / "assets").is_dir():
        app.mount("/assets", StaticFiles(directory=dist / "assets"), name="assets")

    @app.get("/")
    def index():
        if not (dist / "index.html").is_file():
            return JSONResponse({"detail": "请先在 frontend 目录执行 npm run build"}, status_code=503)
        return FileResponse(dist / "index.html")

    return app
