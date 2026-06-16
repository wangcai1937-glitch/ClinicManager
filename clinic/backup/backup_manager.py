"""
数据库备份和恢复管理

备份策略（三层防护）：
1. 自动备份 — 每次启动 App 时执行，保留最近 7 天
2. 手动备份 — 用户点击工具栏 [备份] 按钮
3. 恢复前快照 — 执行恢复操作前自动备份当前状态

所有备份文件保存在 data/backups/ 目录下
文件名格式: YYYYMMDD_HHMMSS_标签.db

备份一致性：
- 使用 SQLite 在线备份 API（sqlite3.backup），无需关闭应用
- 即使在 WAL 模式下也能获得完整一致性的快照
- 恢复前自动关闭所有连接池，恢复后重新初始化
"""

import shutil
import sqlite3
import re
from pathlib import Path
from datetime import datetime, timedelta

from ..database.engine import DB_PATH, BACKUP_DIR


class BackupManager:
    """管理数据库的备份与恢复"""

    def __init__(self):
        BACKUP_DIR.mkdir(parents=True, exist_ok=True)

    # ── 创建备份 ──────────────────────────────────

    def create_backup(self, label: str = "auto") -> str:
        """创建事务一致的备份，返回备份文件路径

        使用 SQLite 在线备份 API（sqlite3.backup）而非文件复制，
        保证在多线程读写和 WAL 模式下也能获得完整一致的快照。

        Args:
            label: 备份标签，如 'auto', 'manual', 'pre_restore'
        """
        from ..database.engine import engine

        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        filename = f"{timestamp}_{label}.db"
        backup_path = BACKUP_DIR / filename

        # ── 使用 SQLite 在线备份 API ──
        # 通过 engine.connect() 获取连接池管理的连接，退出 with 块自动归还连接池
        dst_conn = sqlite3.connect(str(backup_path))
        try:
            with dst_conn:
                with engine.connect() as conn:
                    src_conn = conn.connection  # 底层 sqlite3.Connection
                    src_conn.backup(dst_conn, pages=-1)
                    # pages=-1 一次性全部备份
        finally:
            dst_conn.close()

        return str(backup_path)

    # ── 列出备份 ──────────────────────────────────

    def list_backups(self) -> list[dict]:
        """列出所有备份，按时间倒序，返回列表"""
        backups = []
        for f in sorted(BACKUP_DIR.glob("*.db"), reverse=True):
            match = re.match(r"(\d{8}_\d{6})_(.+)\.db$", f.name)
            if match:
                dt = datetime.strptime(match.group(1), "%Y%m%d_%H%M%S")
                backups.append({
                    "path": str(f),
                    "filename": f.name,
                    "timestamp": dt,
                    "label": match.group(2),
                    "size_kb": f.stat().st_size // 1024,
                })
        return backups

    def get_latest_backup(self) -> dict | None:
        """获取最新的备份信息"""
        backups = self.list_backups()
        return backups[0] if backups else None

    # ── 恢复 ──────────────────────────────────────

    def restore(self, backup_path: str) -> bool:
        """从备份文件恢复数据库

        恢复流程：
        1. 自动备份当前状态（pre_restore 快照）
        2. 关闭 SQLAlchemy 连接池（engine.dispose）
        3. 复制备份文件覆盖当前数据库
        4. 重新初始化数据库（重建连接、运行迁移）
        5. 恢复完成后需重启应用以确保 UI 层全部刷新

        Args:
            backup_path: 备份文件的完整路径
        """
        from ..database.engine import engine, init_db

        src = Path(backup_path)
        if not src.exists():
            raise FileNotFoundError(f"备份文件不存在: {backup_path}")

        # 1. 恢复前自动备份当前状态
        self.create_backup("pre_restore")

        # 2. 关闭所有数据库连接，确保无人在读写
        engine.dispose()

        # 3. 执行恢复：复制备份覆盖当前数据库
        shutil.copy2(str(src), str(DB_PATH))

        # 4. 重新初始化（重建引擎连接 + 创建表 + 运行迁移）
        init_db()

        return True

    # ── 自动清理 ──────────────────────────────────

    def cleanup_old_backups(self, keep_days: int = 7, keep_manual: int = 10, keep_pre_restore: int = 5):
        """删除超过 keep_days 天的自动备份，并清理多余的手动备份和恢复前快照"""
        cutoff = datetime.now() - timedelta(days=keep_days)

        _TS_PAT = re.compile(r"(\d{8}_\d{6})_(.+)\.db$")

        def _ts_from_name(f) -> datetime | None:
            m = _TS_PAT.match(f.name)
            if not m:
                return None
            return datetime.strptime(m.group(1), "%Y%m%d_%H%M%S")

        # 按标签分组
        auto_files, manual_files, pre_restore_files = [], [], []

        for f in BACKUP_DIR.glob("*.db"):
            match = _TS_PAT.match(f.name)
            if not match:
                continue
            label = match.group(2)
            if label == "auto":
                bk_time = _ts_from_name(f)
                if bk_time is None:
                    bk_time = datetime.fromtimestamp(f.stat().st_mtime)
                if bk_time < cutoff:
                    f.unlink()
                else:
                    auto_files.append((bk_time, f))
            elif label == "manual":
                bk_time = _ts_from_name(f) or datetime.fromtimestamp(f.stat().st_mtime)
                manual_files.append((bk_time, f))
            elif label == "pre_restore":
                bk_time = _ts_from_name(f) or datetime.fromtimestamp(f.stat().st_mtime)
                pre_restore_files.append((bk_time, f))

        # 清理多余的手动备份（保留最近 keep_manual 个）
        manual_files.sort(key=lambda x: x[0], reverse=True)
        for _, f in manual_files[keep_manual:]:
            f.unlink()

        # 清理多余的恢复前快照（保留最近 keep_pre_restore 个）
        pre_restore_files.sort(key=lambda x: x[0], reverse=True)
        for _, f in pre_restore_files[keep_pre_restore:]:
            f.unlink()

    # ── 数据库完整性检查 ──────────────────────────

    def verify_integrity(self) -> tuple[bool, str]:
        """检查数据库文件完整性"""
        from sqlalchemy import text
        from ..database.engine import engine

        try:
            with engine.connect() as conn:
                result = conn.execute(text("PRAGMA integrity_check"))
                row = result.fetchone()
                if row and row[0] == "ok":
                    return True, "数据库完整性正常"
                return False, f"数据库损坏: {row}"
        except Exception as e:
            return False, f"检查失败: {e}"
