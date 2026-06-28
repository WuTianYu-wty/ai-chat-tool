"""数据库工具函数。

提供连接检查和表创建功能。
"""

from sqlalchemy import Engine, create_engine, text

from app.models import Base


def check_database_connection(database_url: str) -> None:
    """通过执行 SELECT 1 检查数据库连接。"""
    engine = create_engine(database_url)
    try:
        with engine.connect() as conn:
            conn.execute(text("SELECT 1"))
    finally:
        engine.dispose()


def create_all_tables(engine: Engine) -> None:
    """根据 ORM 模型创建所有表。

    传入 Engine 而非 URL，方便调用方控制引擎生命周期，
    尤其是在测试中用 SQLite :memory: 时。
    """
    Base.metadata.create_all(engine)
