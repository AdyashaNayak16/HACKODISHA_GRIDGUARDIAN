import os
from contextlib import asynccontextmanager
from fastapi.exceptions import RequestValidationError
from pathlib import Path

from fastapi import FastAPI, HTTPException
from backend.routes import auth, buildings
from backend.request_limits import JsonBodyLimit
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse, Response
from fastapi.staticfiles import StaticFiles
from backend.database_config import database_url
from sqlalchemy import create_engine, text
from sqlalchemy.exc import SQLAlchemyError

from backend.routes.api import router
from backend.integrations.workflow import WorkflowError
from backend.services.analysis import Conflict, ModelBusy, UnknownRun

PUBLIC_APP_URL = os.environ.get(
    "PUBLIC_APP_URL", "https://hackodisha-gridguardian.onrender.com"
).rstrip("/")



def make_app():
    @asynccontextmanager
    async def lifespan(app):
        secret = os.environ.get("GRID_OPERATOR_KEY", "")
        if secret and (len(secret) < 32 or not secret.isascii()):
            raise RuntimeError("Set GRID_OPERATOR_KEY to a random ASCII key of at least 32 characters")
        app.state.key = secret.encode()
        app.state.engine = create_engine(database_url(), pool_pre_ping=True, hide_parameters=True)
        try:
            yield
        finally:
            app.state.engine.dispose()

    app = FastAPI(title="GridGuardian API", version="1.0.0", lifespan=lifespan,
                  description="Sign in on /account or POST /api/v1/auth/login. The browser sends "
                              "the session cookie automatically. X-Operator-Key is for shared demos only.")

    app.add_middleware(
        CORSMiddleware,
        allow_origins=["http://127.0.0.1:5500", "http://localhost:5500"],
        allow_methods=["GET", "POST", "PUT"],
        allow_headers=["Content-Type", "X-Operator-Key", "Idempotency-Key"],
    )
    app.add_middleware(JsonBodyLimit)
    root = Path(__file__).resolve().parents[1]
    for directory in ("css", "js"):
        app.mount(f"/{directory}", StaticFiles(directory=root / directory), name=directory)

    @app.get("/", include_in_schema=False)
    def dashboard():
        return FileResponse(root / "index.html")

    @app.get("/account", include_in_schema=False)
    def account():
        return FileResponse(root / "account.html")

    @app.get("/og-image.png", include_in_schema=False)
    def social_image():
        return FileResponse(root / "docs" / "gridguardian-dashboard.png", media_type="image/png")

    @app.get("/robots.txt", include_in_schema=False)
    def robots():
        content = (
            "User-agent: *\n"
            "Allow: /\n"
            "Disallow: /account\n"
            "Disallow: /api/\n"
            "Disallow: /docs\n"
            "Disallow: /redoc\n"
            "Disallow: /openapi.json\n"
            f"Sitemap: {PUBLIC_APP_URL}/sitemap.xml\n"
        )
        return Response(content, media_type="text/plain")

    @app.get("/sitemap.xml", include_in_schema=False)
    def sitemap():
        content = (
            '<?xml version="1.0" encoding="UTF-8"?>'
            '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">'
            f"<url><loc>{PUBLIC_APP_URL}/</loc></url>"
            "</urlset>"
        )
        return Response(content, media_type="application/xml")

    app.include_router(auth.router, tags=["Accounts"])
    app.include_router(buildings.router, tags=["Buildings"])
    app.include_router(router, tags=["Datasets and analyses"])

    @app.middleware("http")
    async def account_requests(request, call_next):
        response = None
        if request.url.path.startswith("/api/") and request.method not in ("GET", "HEAD", "OPTIONS"):
            origin = request.headers.get("origin")
            demo = (request.url.path.startswith("/api/v1/analyses") and
                    request.headers.get("X-Operator-Key") and auth.COOKIE not in request.cookies)
            if not demo and origin and origin != str(request.base_url).rstrip("/"):
                response = JSONResponse({"detail": "Open your account on the backend origin"}, status_code=403)
            elif request.url.path.startswith("/api/v1/auth") and request.method == "POST":
                if request.headers.get("content-type", "").split(";")[0].strip().lower() != "application/json":
                    response = JSONResponse({"detail": "Expected JSON"}, status_code=415)
        if response is None:
            response = await call_next(request)
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["Strict-Transport-Security"] = "max-age=63072000; includeSubDomains"
        response.headers["Referrer-Policy"] = "no-referrer"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["Content-Security-Policy"] = "frame-ancestors 'none'; object-src 'none'; base-uri 'self'"
        response.headers["Permissions-Policy"] = "camera=(), microphone=(), geolocation=()"
        if request.url.path.startswith("/api/"):
            response.headers["Cache-Control"] = "no-store"
        return response

    @app.exception_handler(RequestValidationError)
    async def validation(request, exc):
        return JSONResponse({"detail": [{"loc": e["loc"], "msg": e["msg"]} for e in exc.errors()]}, status_code=422)

    @app.exception_handler(WorkflowError)
    async def workflow_error(request, exc):
        return JSONResponse({"detail": "Agent workflow unavailable. Retry this request."}, status_code=503)

    @app.exception_handler(ModelBusy)
    async def model_busy(request, exc):
        return JSONResponse({"detail": str(exc)}, status_code=503, headers={"Retry-After": "5"})

    @app.exception_handler(Conflict)
    async def conflict(request, exc):
        return JSONResponse({"detail": str(exc)}, status_code=409)

    @app.exception_handler(SQLAlchemyError)
    async def database_error(request, exc):
        return JSONResponse({"detail": "Database unavailable. Retry shortly."}, status_code=503,
                            headers={"Retry-After": "5"})

    @app.exception_handler(UnknownRun)
    async def missing(request, exc):
        return JSONResponse({"detail": "Unknown analysis"}, status_code=404)

    @app.get("/health/live")
    def live():
        return {"status": "live"}

    @app.get("/health/ready")
    def ready():
        try:
            with app.state.engine.connect() as db:
                db.execute(text("SELECT d.run_id, r.report, u.id, s.expires, b.id, p.kw, a.owner "
                                "FROM decisions d, analysis_runs r, gg_users u, gg_sessions s, "
                                "gg_buildings b, gg_readings p, gg_account_runs a WHERE 1=0"))
        except SQLAlchemyError:
            raise HTTPException(503, "Database unavailable or migration required")
        return {"status": "ready"}

    return app


app = make_app()
