import os
from contextlib import asynccontextmanager
from hmac import compare_digest

from fastapi import Depends, FastAPI, HTTPException
from fastapi.security import APIKeyHeader
from fastapi.responses import JSONResponse
from sqlalchemy import create_engine, text

from backend.routes.api import router
from backend.services.analysis import Conflict

key_header = APIKeyHeader(name="X-Operator-Key", auto_error=False)


def make_app():
    @asynccontextmanager
    async def lifespan(app):
        secret = os.environ.get("GRID_OPERATOR_KEY", "")
        if len(secret) < 32 or not secret.isascii():
            raise RuntimeError("Set GRID_OPERATOR_KEY to a random ASCII key of at least 32 characters")
        app.state.key = secret.encode()
        app.state.engine = create_engine(os.getenv("DATABASE_URL", "sqlite:///gridguardian.db"))
        try:
            yield
        finally:
            app.state.engine.dispose()

    app = FastAPI(title="GridGuardian replay API", version="0.1.0", lifespan=lifespan)

    def operator(key: str | None = Depends(key_header)):
        if not key or not compare_digest(key.encode(), app.state.key):
            raise HTTPException(401, "Operator key required")

    app.include_router(router, dependencies=[Depends(operator)])

    @app.exception_handler(Conflict)
    async def conflict(request, exc):
        return JSONResponse({"detail": str(exc)}, status_code=409)

    @app.exception_handler(KeyError)
    async def missing(request, exc):
        return JSONResponse({"detail": "Unknown analysis"}, status_code=404)

    @app.get("/health/live")
    def live():
        return {"status": "live"}

    @app.get("/health/ready")
    def ready():
        from sqlalchemy.exc import SQLAlchemyError
        try:
            with app.state.engine.connect() as db:
                db.execute(text("SELECT run_id FROM decisions WHERE 1=0"))
        except SQLAlchemyError:
            raise HTTPException(503, "Database unavailable or migration required")
        return {"status": "ready"}

    return app


app = make_app()
