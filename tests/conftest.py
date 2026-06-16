"""
pytest 共享 fixtures
"""

from pathlib import Path
import pytest

from sqlalchemy import create_engine, event
from sqlalchemy.orm import sessionmaker

from clinic.database.models import Base
from clinic.services.consultation_service import ConsultationService
from clinic.services.medicine_service import MedicineService


# ═══════════════════════════════════════════════════════
# 内存数据库 — 每个测试函数独立
# ═══════════════════════════════════════════════════════

@pytest.fixture
def db_session():
    """为每个测试函数创建隔离的内存 SQLite 数据库，返回 session"""
    engine = create_engine("sqlite:///:memory:", echo=False)

    @event.listens_for(engine, "connect")
    def set_sqlite_pragma(dbapi_connection, connection_record):
        cursor = dbapi_connection.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.close()

    Base.metadata.create_all(engine)
    Session = sessionmaker(bind=engine)
    session = Session()

    yield session

    session.close()
    Base.metadata.drop_all(engine)


@pytest.fixture
def consultation_service(db_session):
    """返回注入内存数据库的 ConsultationService 实例"""
    return ConsultationService(session_factory=lambda: db_session)


@pytest.fixture
def medicine_service(db_session):
    """返回注入内存数据库的 MedicineService 实例"""
    return MedicineService(session_factory=lambda: db_session)


# ═══════════════════════════════════════════════════════
# QApplication — 用于 QTableWidget 等 UI 组件测试
# ═══════════════════════════════════════════════════════

@pytest.fixture(scope="session")
def qapp():
    """全局 QApplication 实例（单例，整个测试会话共享）"""
    from PySide6.QtWidgets import QApplication
    import os

    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    app = QApplication.instance()
    if app is None:
        app = QApplication([])
    yield app


@pytest.fixture
def rx_table(qapp):
    """创建一个空的 9 列处方表格供测试"""
    from PySide6.QtWidgets import QTableWidget

    table = QTableWidget()
    table.setColumnCount(9)
    return table
