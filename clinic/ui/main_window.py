"""
主窗口 — 应用的主界面，包含选项卡式导航和工具栏
"""

from pathlib import Path

from PySide6.QtWidgets import (
    QMainWindow, QTabWidget, QToolBar, QStatusBar, QMessageBox,
    QWidget, QVBoxLayout, QTableWidget, QTableWidgetItem, QPushButton,
    QLabel, QHBoxLayout,
)
from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QAction

from ..database.engine import DB_PATH, DATA_DIR, BACKUP_DIR
from ..backup.backup_manager import BackupManager
from ..config import ClinicConfig
from ..services.consultation_service import ConsultationService
from ..services.medicine_service import MedicineService
from .consultation import ConsultationWidget
from .medicine_widget import MedicineWidget
from .style_manager import UiStyleManager, TABLE_BACKUP


class MainWindow(QMainWindow):
    """应用主窗口"""

    VERSION = "1.0.0"  # 默认值，实际值由 main.py 从 version.txt 传入

    def __init__(self, version: str = None):
        super().__init__()
        self.config = ClinicConfig()
        self.setWindowTitle(self.config.app_title)
        self.setMinimumSize(1200, 800)

        if version:
            self.VERSION = version

        # ── 创建 Service 实例（可被 UI 组件共享） ──
        self.consultation_service = ConsultationService()
        self.medicine_service = MedicineService()
        self.backup_mgr = BackupManager()

        self._setup_ui()
        self._create_toolbar()
        self._setup_statusbar()

        # 启动后自动备份（延迟执行，等界面先显示）
        QTimer.singleShot(1000, self._auto_backup)

    def _setup_ui(self):
        """创建中央选项卡页面"""
        self.tabs = QTabWidget()

        self.consultation_widget = ConsultationWidget(service=self.consultation_service)
        self.medicine_widget = MedicineWidget(service=self.medicine_service)
        self.data_widget = DataManagementWidget(self.backup_mgr)

        self.tabs.addTab(self.consultation_widget, "📋 接诊日志")
        self.tabs.addTab(self.medicine_widget, "💊 药品目录")
        self.tabs.addTab(self.data_widget, "⚙ 数据管理")

        self.setCentralWidget(self.tabs)

    def _create_toolbar(self):
        """创建工具栏"""
        toolbar = QToolBar("工具栏")
        toolbar.setMovable(False)
        self.addToolBar(toolbar)

        # 备份
        backup_action = QAction("💾 备份", self)
        backup_action.setToolTip("立即备份当前数据库")
        backup_action.triggered.connect(self._manual_backup)
        toolbar.addAction(backup_action)

        # 恢复
        restore_action = QAction("↩ 恢复", self)
        restore_action.setToolTip("从备份恢复数据库")
        restore_action.triggered.connect(self._show_restore_dialog)
        toolbar.addAction(restore_action)

        toolbar.addSeparator()

        # 完整性检查
        check_action = QAction("🔍 检查完整性", self)
        check_action.triggered.connect(self._integrity_check)
        toolbar.addAction(check_action)

    def _setup_statusbar(self):
        """创建状态栏"""
        self.status_bar = QStatusBar()
        self.setStatusBar(self.status_bar)
        self.status_bar.showMessage(
            f"版本 {self.VERSION} | 数据库: {DB_PATH.name}"
        )

    # ── 备份操作 ──────────────────────────────────

    def _auto_backup(self):
        """启动时自动备份"""
        try:
            path = self.backup_mgr.create_backup("auto")
            self.backup_mgr.cleanup_old_backups()
            self.status_bar.showMessage(
                f"✓ 已自动备份 | {Path(path).name}", 5000
            )
        except Exception as e:
            self.status_bar.showMessage(
                f"⚠ 自动备份失败: {e}", 5000
            )

    def _manual_backup(self):
        """手动备份"""
        try:
            path = self.backup_mgr.create_backup("manual")
            size = Path(path).stat().st_size // 1024
            QMessageBox.information(
                self, "备份成功",
                f"数据库已备份\n{Path(path).name}\n({size} KB)"
            )
            self.data_widget.refresh()  # 刷新备份列表
        except Exception as e:
            QMessageBox.warning(self, "备份失败", str(e))

    def _show_restore_dialog(self):
        """显示恢复对话框"""
        backups = self.backup_mgr.list_backups()
        if not backups:
            QMessageBox.information(self, "提示", "没有可用的备份")
            return

        # 跳转到数据管理标签页
        self.tabs.setCurrentWidget(self.data_widget)

    def _integrity_check(self):
        """检查数据库完整性"""
        ok, msg = self.backup_mgr.verify_integrity()
        if ok:
            QMessageBox.information(self, "检查结果", msg)
        else:
            QMessageBox.warning(self, "检查结果", msg)


# ═══════════════════════════════════════════════════════
# 数据管理页面
# ═══════════════════════════════════════════════════════

class DataManagementWidget(QWidget):
    """数据管理标签页 — 备份列表、数据库信息"""

    def __init__(self, backup_mgr: BackupManager, parent=None):
        super().__init__(parent)
        self.backup_mgr = backup_mgr
        self.style_mgr = UiStyleManager()
        self._setup_ui()
        self.refresh()

    def _setup_ui(self):
        layout = QVBoxLayout(self)

        # ── 数据库信息 ──
        info_label = QLabel(
            f"📁 数据库路径: {DB_PATH}\n"
            f"📂 数据目录: {DATA_DIR}\n"
            f"🗄 备份目录: {BACKUP_DIR}"
        )
        info_label.setStyleSheet("background: #f5f5f5; padding: 8px; border-radius: 4px;")
        layout.addWidget(info_label)

        # ── 操作按钮 ──
        btn_layout = QHBoxLayout()

        backup_btn = QPushButton("💾 立即备份")
        backup_btn.clicked.connect(self._do_backup)
        btn_layout.addWidget(backup_btn)

        refresh_btn = QPushButton("🔄 刷新")
        refresh_btn.clicked.connect(self.refresh)
        btn_layout.addWidget(refresh_btn)

        btn_layout.addSpacing(30)

        clear_btn = QPushButton("🗑 清空所有数据")
        clear_btn.setStyleSheet("color: #c0392b; font-weight: bold;")
        clear_btn.clicked.connect(self._clear_all_data)
        btn_layout.addWidget(clear_btn)

        btn_layout.addStretch()
        layout.addLayout(btn_layout)

        # ── 备份列表 ──
        list_label = QLabel("备份列表:")
        layout.addWidget(list_label)

        self.backup_table = QTableWidget()
        self.backup_table.setColumnCount(4)
        self.backup_table.setHorizontalHeaderLabels([
            "备份时间", "标签", "大小", "操作"
        ])
        self.backup_table.setSelectionBehavior(QTableWidget.SelectRows)
        self.backup_table.setEditTriggers(QTableWidget.NoEditTriggers)
        self.style_mgr.setup_table(self.backup_table, TABLE_BACKUP)
        layout.addWidget(self.backup_table, 1)

        # ── 提示 ──
        tip_label = QLabel(
            "💡 提示: 恢复操作会覆盖当前数据库，"
            "恢复前会自动备份当前状态。建议在操作前手动备份一次。"
        )
        tip_label.setStyleSheet("color: #666; font-size: 11px; padding: 4px;")
        layout.addWidget(tip_label)

    def refresh(self):
        """刷新备份列表"""
        backups = self.backup_mgr.list_backups()
        self.backup_table.setRowCount(len(backups))

        for i, b in enumerate(backups):
            time_str = b["timestamp"].strftime("%Y-%m-%d %H:%M:%S")
            self.backup_table.setItem(i, 0, QTableWidgetItem(time_str))
            self.backup_table.setItem(i, 1, QTableWidgetItem(b["label"]))
            self.backup_table.setItem(i, 2, QTableWidgetItem(f"{b['size_kb']} KB"))

            # 恢复按钮
            restore_btn = QPushButton("↩ 恢复到此版本")
            restore_btn.clicked.connect(
                lambda checked, bp=b["path"]: self._do_restore(bp)
            )
            self.backup_table.setCellWidget(i, 3, restore_btn)

        # 设置最后一列（操作按钮列）有足够宽度
        self.backup_table.setColumnWidth(3, 160)

    def _do_backup(self):
        """手动创建备份"""
        try:
            path = self.backup_mgr.create_backup("manual")
            QMessageBox.information(self, "备份成功", f"已备份到:\n{path}")
            self.refresh()
        except Exception as e:
            QMessageBox.warning(self, "备份失败", str(e))

    def _clear_all_data(self):
        """清空所有数据"""
        reply = QMessageBox.warning(
            self, "确认清空",
            "⚠ 将删除所有接诊日志、处方明细和药品目录！\n"
            "此操作不可撤销！\n\n"
            "建议先点击「💾 立即备份」再操作。",
            QMessageBox.Yes | QMessageBox.No,
            QMessageBox.No,
        )
        if reply != QMessageBox.Yes:
            return

        reply2 = QMessageBox.question(
            self, "再次确认",
            "请再次确认：要清空全部数据吗？\n"
            "（数据库将重置为初始状态）",
            QMessageBox.Yes | QMessageBox.No,
            QMessageBox.No,
        )
        if reply2 != QMessageBox.Yes:
            return

        try:
            from sqlalchemy import delete
            from ..database import get_session, close_session
            from ..database.models import PrescriptionItem, ConsultationLog, Medicine

            # 按 FK 顺序删除：明细 → 日志 → 药品（SET NULL 安全）
            session = get_session()
            session.execute(delete(PrescriptionItem))
            session.execute(delete(ConsultationLog))
            session.execute(delete(Medicine))
            session.commit()
            close_session()
            QMessageBox.information(self, "已清空", "所有数据已清空。\n点击「确定」后建议重启应用。")
            self.refresh()
        except Exception as e:
            QMessageBox.warning(self, "清空失败", str(e))

    def _do_restore(self, backup_path: str):
        """从选中的备份恢复"""
        backup_name = Path(backup_path).name
        reply = QMessageBox.warning(
            self, "确认恢复",
            f"将从以下备份恢复数据库:\n{backup_name}\n\n"
            "⚠ 当前数据将被覆盖!\n"
            "恢复前将自动备份当前状态。",
            QMessageBox.Yes | QMessageBox.No,
            QMessageBox.No,
        )
        if reply != QMessageBox.Yes:
            return

        # 确认二次
        reply2 = QMessageBox.question(
            self, "再次确认",
            "恢复后应用需要重启才能生效。\n确定继续吗？",
            QMessageBox.Yes | QMessageBox.No,
            QMessageBox.No,
        )
        if reply2 != QMessageBox.Yes:
            return

        try:
            self.backup_mgr.restore(backup_path)
            QMessageBox.information(
                self, "恢复成功",
                "数据库已恢复。\n请重新启动应用以使更改生效。"
            )
            self.refresh()
        except Exception as e:
            QMessageBox.warning(self, "恢复失败", str(e))
