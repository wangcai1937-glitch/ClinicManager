"""
数据库引擎和会话管理

数据库文件存储在项目 data/ 目录下
备份存储在 data/backups/ 目录下

使用 scoped_session 保证线程安全（PySide6 UI 在多线程下安全访问）
"""

from pathlib import Path
import logging

from sqlalchemy import create_engine, text, inspect
from sqlalchemy.orm import sessionmaker, scoped_session

logger = logging.getLogger(__name__)

# ── 项目根目录 ──
PROJECT_DIR = Path(__file__).resolve().parent.parent.parent
DATA_DIR = PROJECT_DIR / "data"
BACKUP_DIR = DATA_DIR / "backups"
DB_PATH = DATA_DIR / "clinic.db"

DATABASE_URL = f"sqlite:///{DB_PATH}"

# ── SQLite 特殊配置 ──
engine = create_engine(
    DATABASE_URL,
    connect_args={"check_same_thread": False},
    echo=False,
    json_serializer=None,
)

SessionFactory = sessionmaker(bind=engine)
Session = scoped_session(SessionFactory)


def ensure_data_dir():
    """确保 data 和 backups 目录存在"""
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    BACKUP_DIR.mkdir(parents=True, exist_ok=True)


def init_db():
    """初始化数据库 — 创建所有表（幂等，可重复调用）"""
    from .models import Base

    ensure_data_dir()

    # 先启用 PRAGMA，再创建表，确保 WAL 和 foreign keys 从一开始就生效
    with engine.connect() as conn:
        conn.execute(text("PRAGMA journal_mode=WAL"))
        conn.execute(text("PRAGMA foreign_keys=ON"))
        conn.commit()

    Base.metadata.create_all(engine)

    # 运行版本化迁移
    _run_migrations()


# ═══════════════════════════════════════════════════════
# 版本化迁移系统
# ═══════════════════════════════════════════════════════
#
# 每次新增迁移步骤：
#   1. 在 MIGRATIONS 列表末尾追加 (N, 描述, upgrade_func)
#   2. bump DOWNGRADE_SAFE_UNTIL 谨慎（downgrade 不强制实现）
#
# 迁移函数必须幂等（重复执行不破坏数据）。
# 使用 schema_version 表追踪已执行版本。

SCHEMA_TABLE = "schema_version"

MIGRATIONS: list[tuple[int, str, callable]] = []


def _register(v: int, desc: str):
    """装饰器：注册一个迁移步骤"""
    def wrapper(fn):
        MIGRATIONS.append((v, desc, fn))
        return fn
    return wrapper


# ── 版本表管理 ──────────────────────────────────

def _ensure_version_table():
    """确保 schema_version 表存在"""
    with engine.connect() as conn:
        conn.execute(text(
            f"CREATE TABLE IF NOT EXISTS {SCHEMA_TABLE} ("
            "version INTEGER PRIMARY KEY,"
            "applied_at TEXT NOT NULL DEFAULT (datetime('now'))"
            ")"
        ))
        conn.commit()


def _get_version() -> int:
    """查询当前 schema 版本（0 = 未迁移）"""
    with engine.connect() as conn:
        row = conn.execute(
            text(f"SELECT COALESCE(MAX(version), 0) FROM {SCHEMA_TABLE}")
        ).scalar()
        return row or 0


def _set_version(version: int):
    """记录已执行的版本"""
    from datetime import datetime
    with engine.connect() as conn:
        conn.execute(
            text(f"INSERT INTO {SCHEMA_TABLE}(version, applied_at) VALUES (:v, :t)"),
            {"v": version, "t": datetime.now().isoformat()},
        )
        conn.commit()


# ── 迁移步骤 ────────────────────────────────────

@_register(1, "补齐 medicines / consultation_logs / prescription_items 扩展字段")
def _migrate_v1(conn):
    """将当前模型的所有扩展字段用 ALTER TABLE 补入已有数据库"""
    inspector = inspect(engine)

    # ── medicines 表 ──
    _add_cols(conn, "medicines", inspector, [
        ("manufacturer", "VARCHAR(200) DEFAULT ''"),
        ("price", "REAL DEFAULT 0.0"),
        ("usage_count", "INTEGER DEFAULT 0"),
        ("dosage_form", "VARCHAR(100) DEFAULT ''"),
        ("sub_category", "VARCHAR(100) DEFAULT ''"),
        ("purchase_price", "REAL DEFAULT 0.0"),
        ("approval_number", "VARCHAR(100) DEFAULT ''"),
        ("barcode", "VARCHAR(100) DEFAULT ''"),
        ("insurance_code", "VARCHAR(200) DEFAULT ''"),
        ("generic_name", "VARCHAR(200) DEFAULT ''"),
        ("unit_retail", "VARCHAR(50) DEFAULT ''"),
        ("price_retail", "REAL DEFAULT 0.0"),
        ("insurance_category", "VARCHAR(100) DEFAULT ''"),
        ("price_limit", "REAL DEFAULT 0.0"),
        ("prescription_name", "VARCHAR(200) DEFAULT ''"),
    ])

    # ── consultation_logs 表 ──
    _add_cols(conn, "consultation_logs", inspector, [
        ("patient_age", "VARCHAR(50) DEFAULT ''"),
        ("patient_id_number", "VARCHAR(50) DEFAULT ''"),
        ("visit_type", "VARCHAR(20) DEFAULT ''"),
        ("doctor_name", "VARCHAR(100) DEFAULT ''"),
        ("western_medicine_raw", "TEXT DEFAULT ''"),
        ("chinese_medicine_raw", "TEXT DEFAULT ''"),
        ("exam_items", "TEXT DEFAULT ''"),
        ("treatment_items", "TEXT DEFAULT ''"),
        ("extra_fee", "REAL DEFAULT 0.0"),
        ("consultation_fee", "REAL DEFAULT 0.0"),
        ("total_amount", "REAL DEFAULT 0.0"),
    ])

    # ── prescription_items 表 ──
    _add_cols(conn, "prescription_items", inspector, [
        ("unit_price", "REAL DEFAULT 0.0"),
    ])

    # ── visit_date 字符串 → 日期规范化 ──
    try:
        rows = conn.execute(
            text("SELECT DISTINCT visit_date FROM consultation_logs WHERE visit_date IS NOT NULL")
        ).all()
        from datetime import datetime as dt
        formats = ("%Y-%m-%d", "%Y/%m/%d", "%Y.%m.%d", "%Y%m%d", "%Y年%m月%d日")
        for row in rows:
            raw = str(row[0]).strip()
            for fmt in formats:
                try:
                    normalized = dt.strptime(raw, fmt).strftime("%Y-%m-%d")
                    if normalized != raw:
                        conn.execute(
                            text("UPDATE consultation_logs SET visit_date = :norm WHERE visit_date = :raw"),
                            {"norm": normalized, "raw": raw},
                        )
                    break
                except ValueError:
                    continue
    except Exception as e:
        logger.warning("visit_date 格式化失败: %s", e)


@_register(2, "金额字段 Float → Numeric(10,2)（ORM 映射变更，无需改 SQLite 存储）")
def _migrate_v2(conn):
    """金额字段 Decimal 化 — 纯 ORM 映射变更

    SQLite 对 Numeric 和 Float 的实际存储相同（REAL 亲和类型），
    变更仅在 SQLAlchemy 层面：读取时返回 Decimal 替代 float。
    无需 ALTER TABLE。
    """


@_register(3, "删除冗余索引 idx_logs_visit_patient（模型 __table_args__ 已建 idx_visit_patient）")
def _migrate_v3(conn):
    """清理迁移 v1 遗留下来的重复索引"""
    try:
        conn.execute(text("DROP INDEX IF EXISTS idx_logs_visit_patient"))
    except Exception as e:
        logger.warning("删除冗余索引失败: %s", e)


@_register(4, "添加 consultation_logs.display_id 格式化编号字段")
def _migrate_v4(conn):
    """添加 display_id 列并填充已有记录

    已有记录的 display_id = YYYYMMDD + 原ID补零到4位
    （例如 id=42, visit_date=2025-09-01 → 202509010042）
    """
    inspector = inspect(engine)
    existing_cols = {c["name"] for c in inspector.get_columns("consultation_logs")}
    if "display_id" not in existing_cols:
        conn.execute(text("ALTER TABLE consultation_logs ADD COLUMN display_id VARCHAR(20) DEFAULT ''"))

    # 为已有记录填充 display_id（仅当 display_id 为空时）
    rows = conn.execute(
        text("SELECT id, visit_date FROM consultation_logs WHERE display_id IS NULL OR display_id = ''")
    ).all()
    for r in rows:
        from datetime import datetime as _dt
        if r.visit_date:
            try:
                d = r.visit_date
                if hasattr(d, 'strftime'):
                    ds = d.strftime("%Y%m%d")
                else:
                    ds = str(d)[:10].replace("-", "")
            except Exception:
                ds = "20000101"
        else:
            ds = "20000101"
        disp = f"{ds}{r.id:04d}"
        conn.execute(
            text("UPDATE consultation_logs SET display_id = :d WHERE id = :i"),
            {"d": disp, "i": r.id},
        )
    logger.info("已为 %d 条已有记录填充 display_id", len(rows))


@_register(5, "新增 prescription_groups 表 + PrescriptionItem.group_id 字段")
def _migrate_v5(conn):
    """创建用药方案组表，为已有记录创建默认组

    对于已有处方明细但没有组的接诊日志，自动创建一个默认组
    （group_index=0, usage_method=''），并将所有明细归入该组。
    """
    # 1. 创建 prescription_groups 表
    conn.execute(text("""
        CREATE TABLE IF NOT EXISTS prescription_groups (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            consultation_id INTEGER NOT NULL REFERENCES consultation_logs(id) ON DELETE CASCADE,
            group_index INTEGER DEFAULT 0,
            usage_method VARCHAR(200) DEFAULT '',
            frequency VARCHAR(100) DEFAULT '',
            duration VARCHAR(100) DEFAULT ''
        )
    """))
    conn.execute(text(
        "CREATE INDEX IF NOT EXISTS idx_pg_consult ON prescription_groups(consultation_id)"
    ))

    # 2. 添加 group_id 列
    inspector = inspect(engine)
    item_cols = {c["name"] for c in inspector.get_columns("prescription_items")}
    if "group_id" not in item_cols:
        conn.execute(text(
            "ALTER TABLE prescription_items ADD COLUMN "
            "group_id INTEGER REFERENCES prescription_groups(id) ON DELETE CASCADE"
        ))

    # 3. 为已有接诊日志创建默认组
    rows = conn.execute(text(
        "SELECT DISTINCT consultation_id FROM prescription_items "
        "ORDER BY consultation_id"
    )).all()

    created = 0
    for (cid,) in rows:
        # 检查是否已有组
        existing_group = conn.execute(
            text("SELECT id FROM prescription_groups WHERE consultation_id = :cid LIMIT 1"),
            {"cid": cid},
        ).fetchone()
        if existing_group:
            continue

        # 创建默认组（从第一条明细取 frequency/duration）
        first_item = conn.execute(
            text("SELECT frequency, duration FROM prescription_items WHERE consultation_id = :cid LIMIT 1"),
            {"cid": cid},
        ).fetchone()
        freq = first_item[0] if first_item and first_item[0] else ""
        dur = first_item[1] if first_item and first_item[1] else ""

        conn.execute(
            text("INSERT INTO prescription_groups (consultation_id, group_index, frequency, duration) "
                 "VALUES (:cid, 0, :freq, :dur)"),
            {"cid": cid, "freq": freq, "dur": dur},
        )
        gid = conn.execute(text("SELECT last_insert_rowid()")).scalar()

        # 将该接诊的所有明细归入该组
        conn.execute(
            text("UPDATE prescription_items SET group_id = :gid WHERE consultation_id = :cid"),
            {"gid": gid, "cid": cid},
        )
        created += 1

    logger.info("已为 %d 条已有接诊日志创建默认用药方案组", created)


@_register(6, "PrescriptionGroup 增加 notes 字段")
def _migrate_v6(conn):
    """为 prescription_groups 添加 notes 备注字段"""
    inspector = inspect(engine)
    cols = {c["name"] for c in inspector.get_columns("prescription_groups")}
    if "notes" not in cols:
        conn.execute(text(
            "ALTER TABLE prescription_groups ADD COLUMN "
            "notes VARCHAR(500) DEFAULT ''"
        ))
    logger.info("已为 prescription_groups 添加 notes 字段")


@_register(7, "prescription_items.quantity Integer → Float（支持小数数量）")
def _migrate_v7(conn):
    """修改 quantity 字段类型为 Float — ORM 映射变更

    SQLite 对 Integer 和 Float 的存储本质上都是 REAL 亲和类型，
    变更仅在 SQLAlchemy 层面，无需 ALTER TABLE。
    已有整数值可无缝读取为浮点数。
    """
    logger.info("prescription_items.quantity 类型映射已更新为 Float（无需改 SQLite 存储）")


def _run_migrations():
    """按版本顺序执行未应用的迁移"""
    _ensure_version_table()
    current = _get_version()

    for version, desc, upgrade in sorted(MIGRATIONS, key=lambda x: x[0]):
        if current >= version:
            continue
        logger.info("运行迁移 v%d: %s", version, desc)
        with engine.connect() as conn:
            conn.execute(text("PRAGMA foreign_keys=OFF"))
            try:
                upgrade(conn)
                conn.execute(text("PRAGMA foreign_keys=ON"))
                conn.commit()
                _set_version(version)
                logger.info("迁移 v%d 完成", version)
            except Exception:
                conn.rollback()
                logger.exception("迁移 v%d 失败", version)
                raise


def _add_cols(conn, table: str, inspector, cols: list[tuple[str, str]]):
    """批量添加字段（如果不存在），幂等"""
    existing = {c["name"] for c in inspector.get_columns(table)}
    for name, dtype in cols:
        if name not in existing:
            conn.execute(text(f"ALTER TABLE {table} ADD COLUMN {name} {dtype}"))


def get_session():
    """获取当前线程的数据库会话"""
    return Session()


def close_session():
    """关闭当前线程的数据库会话"""
    Session.remove()
