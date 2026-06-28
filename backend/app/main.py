from typing import Callable

from fastapi import FastAPI
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.config import Settings
from app.db import check_database_connection
from app.schemas import RuntimeModelConfig


def _default_database_check(settings: Settings) -> None:
    """默认的数据库连接检查。"""
    check_database_connection(settings.database_url)


def create_app(
    settings: Settings | None = None,
    database_check: Callable[[], None] | None = None,
    session_factory=None,
) -> FastAPI:
    if settings is None:
        settings = Settings()

    app = FastAPI()
    if session_factory is None and settings.database_url:
        engine = create_engine(settings.database_url)
        session_factory = sessionmaker(bind=engine, expire_on_commit=False)

    app.state.settings = settings
    app.state.database_check = database_check
    app.state.runtime_model_config = RuntimeModelConfig()
    app.state.session_factory = session_factory

    from app.routes.conversations import router as conversations_router
    from app.routes.models import router as models_router
    from app.routes.runtime_config import router as runtime_config_router

    app.include_router(models_router)
    app.include_router(runtime_config_router)
    app.include_router(conversations_router)

    @app.get("/api/health")
    def health():
        if not settings.database_url:
            return {
                "status": "ok",
                "database": {
                    "status": "not_configured",
                    "message": "DATABASE_URL 未配置",
                },
            }

        check_fn = database_check or (lambda: _default_database_check(settings))
        try:
            check_fn()
        except Exception:
            return {
                "status": "degraded",
                "database": {
                    "status": "error",
                    "message": "数据库连接失败",
                },
            }

        return {
            "status": "ok",
            "database": {
                "status": "ok",
                "message": "数据库连接正常",
            },
        }

    return app
