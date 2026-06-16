"""
接诊日志管理页面 — 列表页 + 搜索 + 导入导出
"""

from datetime import datetime

from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout,
    QTableWidget, QTableWidgetItem,
    QPushButton, QLineEdit, QLabel, QMessageBox, QDateEdit,
    QDialog, QFileDialog, QProgressDialog, QApplication,
)
from PySide6.QtCore import Qt, QDate

from ...services.consultation_service import ConsultationService
from ...io_module.importer import ImportEngine
from ...config import ClinicConfig
from ..style_manager import UiStyleManager, TableZoomFilter, TABLE_CONSULTATION
from ..column_constants import (
    COL_CONSULT_ID, COL_CONSULT_DATE, COL_CONSULT_NAME, COL_CONSULT_GENDER,
    COL_CONSULT_AGE, COL_CONSULT_ID_NUMBER, COL_CONSULT_PHONE, COL_CONSULT_ADDRESS,
    COL_CONSULT_DOCTOR, COL_CONSULT_VISIT_TYPE, COL_CONSULT_DIAGNOSIS,
    COL_CONSULT_WESTERN_MED, COL_CONSULT_CHINESE_MED, COL_CONSULT_EXAM,
    COL_CONSULT_TREATMENT, COL_CONSULT_EXTRA_FEE, COL_CONSULT_FEE,
    COL_CONSULT_TOTAL, COL_CONSULT_MED_COUNT,
)

from .edit_dialog import ConsultationEditDialog
from .view_dialog import ConsultationViewDialog
from .guard_dialog import confirm_guard
from ...services.consultation_guard import (
    GuardAction, need_confirm, message_for, snapshot_from_log, is_historical,
    is_guard_enabled,
)


class ConsultationWidget(QWidget):
    """接诊日志管理页面"""

    def __init__(self, service: ConsultationService = None, parent=None):
        super().__init__(parent)
        self.service = service or ConsultationService()
        self.import_engine = ImportEngine()
        self.style_mgr = UiStyleManager()
        self._setup_ui()
        self._load_data()
        self._update_stats()

    def _setup_ui(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(8, 8, 8, 8)

        # ── 搜索栏 ──
        search_layout = QHBoxLayout()

        self.search_input = QLineEdit()
        self.search_input.setPlaceholderText("搜索患者姓名 / 电话 / 诊断...")
        self.search_input.returnPressed.connect(self._search)

        self.date_from = QDateEdit()
        self.date_from.setCalendarPopup(True)
        self.date_from.setDate(QDate.currentDate().addDays(-7))
        self.date_from.setDisplayFormat("yyyy-MM-dd")

        self.date_to = QDateEdit()
        self.date_to.setCalendarPopup(True)
        self.date_to.setDate(QDate.currentDate())
        self.date_to.setDisplayFormat("yyyy-MM-dd")

        search_btn = QPushButton("🔍 查询")
        search_btn.clicked.connect(self._search)
        reset_btn = QPushButton("🔄 重置")
        reset_btn.clicked.connect(self._reset_search)

        search_layout.addWidget(QLabel("关键词:"))
        search_layout.addWidget(self.search_input, 1)
        search_layout.addWidget(QLabel("日期:"))
        search_layout.addWidget(self.date_from)
        search_layout.addWidget(QLabel("至"))
        search_layout.addWidget(self.date_to)
        search_layout.addWidget(search_btn)
        search_layout.addWidget(reset_btn)
        layout.addLayout(search_layout)

        # ── 操作按钮栏 ──
        btn_layout = QHBoxLayout()

        self.new_btn = QPushButton("➕ 新建接诊")
        self.new_btn.clicked.connect(self._new_consultation)
        btn_layout.addWidget(self.new_btn)

        self.view_btn = QPushButton("👁 查看")
        self.view_btn.clicked.connect(self._view_consultation)
        btn_layout.addWidget(self.view_btn)

        self.edit_btn = QPushButton("✏ 编辑")
        self.edit_btn.clicked.connect(self._edit_consultation)
        btn_layout.addWidget(self.edit_btn)

        self.delete_btn = QPushButton("🗑 删除")
        self.delete_btn.clicked.connect(self._delete_consultation)
        btn_layout.addWidget(self.delete_btn)

        btn_layout.addStretch()

        self.import_btn = QPushButton("📥 导入 (CSV/Excel)")
        self.import_btn.clicked.connect(self._import_data)
        btn_layout.addWidget(self.import_btn)

        self.export_btn = QPushButton("📤 导出 CSV")
        self.export_btn.clicked.connect(self._export_csv)
        btn_layout.addWidget(self.export_btn)

        layout.addLayout(btn_layout)

        # ── 数据表格 ──
        self.table = QTableWidget()
        self.table.setColumnCount(19)
        self.table.setHorizontalHeaderLabels([
            "编号",
            "就诊日期", "患者姓名", "性别", "年龄", "身份证",
            "电话", "地址",
            "就诊医生", "初/复诊",
            "诊断",
            "西/成药", "中药",
            "检查检验", "处置项目",
            "附加费", "门诊费", "总金额",
            "药品数",
        ])
        self.table.setSelectionBehavior(QTableWidget.SelectRows)
        self.table.setSelectionMode(QTableWidget.SingleSelection)
        self.table.setEditTriggers(QTableWidget.NoEditTriggers)
        self.table.setAlternatingRowColors(True)
        # 编号列（COL_CONSULT_ID = 0）可见，显示格式化的 display_id
        self.table.doubleClicked.connect(self._view_consultation)

        # 使用 UiStyleManager 统一配置行高和列宽
        col_widths = {0: 130, 1: 110, 2: 100, 3: 50, 4: 60, 5: 120, 6: 110, 7: 140,
                      8: 80, 9: 60, 10: 120, 11: 150, 12: 120,
                      13: 100, 14: 100, 15: 60, 16: 60, 17: 60, 18: 50}
        self.style_mgr.setup_table(self.table, TABLE_CONSULTATION, col_widths, reorderable=True)

        # Ctrl+滚轮缩放
        self._consult_zoom = TableZoomFilter(self.table)
        self.table.viewport().installEventFilter(self._consult_zoom)

        layout.addWidget(self.table)

        # ── 状态栏 + 显示全部按钮（同一行） ──
        status_row = QHBoxLayout()
        status_row.setContentsMargins(0, 0, 0, 0)
        self.status_label = QLabel("")
        status_row.addWidget(self.status_label)
        status_row.addStretch()
        self._show_all_btn = QPushButton()
        self._show_all_btn.setVisible(False)
        self._show_all_btn.clicked.connect(self._show_all_records)
        status_row.addWidget(self._show_all_btn)
        layout.addLayout(status_row)

    def _load_data(self):
        """按默认日期范围（最近一周）加载，全量按钮按需触发"""
        date_from = self.date_from.date().toString("yyyy-MM-dd")
        date_to = self.date_to.date().toString("yyyy-MM-dd")
        self._visible_records = self.service.search(date_from=date_from, date_to=date_to)
        self._populate_table(self._visible_records)
        self._check_show_all_btn()

    def _check_show_all_btn(self):
        """判断是否需要显示「显示全部」按钮"""
        total = self.service.count()
        if total > len(self._visible_records):
            self._show_all_btn.setText(f"📋 显示全部 {total} 条")
            self._show_all_btn.setVisible(True)
        else:
            self._show_all_btn.setVisible(False)

    def _update_stats(self):
        today = self.service.get_today_count()
        total = self.service.count()
        self.status_label.setText(f"共 {total} 条记录 | 今日接诊: {today} 次")

    def _populate_table(self, records: list):
        self.table.setUpdatesEnabled(False)
        self.table.setRowCount(len(records))
        for i, log in enumerate(records):
            item_id = QTableWidgetItem(log.display_id or f"{log.id:08d}")
            item_id.setData(Qt.UserRole, log.id)  # 隐藏真实 ID，供 _get_selected_id 使用
            self.table.setItem(i, COL_CONSULT_ID, item_id)
            self.table.setItem(i, COL_CONSULT_DATE, QTableWidgetItem(str(log.visit_date)))
            self.table.setItem(i, COL_CONSULT_NAME, QTableWidgetItem(log.patient_name))
            self.table.setItem(i, COL_CONSULT_GENDER, QTableWidgetItem(log.patient_gender or ""))
            self.table.setItem(i, COL_CONSULT_AGE, QTableWidgetItem(log.patient_age or ""))
            self.table.setItem(i, COL_CONSULT_ID_NUMBER, QTableWidgetItem(log.patient_id_number or ""))
            self.table.setItem(i, COL_CONSULT_PHONE, QTableWidgetItem(log.patient_phone or ""))
            self.table.setItem(i, COL_CONSULT_ADDRESS, QTableWidgetItem(log.patient_address or ""))
            self.table.setItem(i, COL_CONSULT_DOCTOR, QTableWidgetItem(log.doctor_name or ""))
            self.table.setItem(i, COL_CONSULT_VISIT_TYPE, QTableWidgetItem(log.visit_type or ""))
            self.table.setItem(i, COL_CONSULT_DIAGNOSIS, QTableWidgetItem(log.diagnosis or ""))
            self.table.setItem(i, COL_CONSULT_WESTERN_MED, QTableWidgetItem(log.western_medicine_raw or ""))
            self.table.setItem(i, COL_CONSULT_CHINESE_MED, QTableWidgetItem(log.chinese_medicine_raw or ""))
            self.table.setItem(i, COL_CONSULT_EXAM, QTableWidgetItem(log.exam_items or ""))
            self.table.setItem(i, COL_CONSULT_TREATMENT, QTableWidgetItem(log.treatment_items or ""))
            self.table.setItem(i, COL_CONSULT_EXTRA_FEE, QTableWidgetItem(
                f"{log.extra_fee:.1f}" if log.extra_fee else ""
            ))
            self.table.setItem(i, COL_CONSULT_FEE, QTableWidgetItem(
                f"{log.consultation_fee:.1f}" if log.consultation_fee else ""
            ))
            self.table.setItem(i, COL_CONSULT_TOTAL, QTableWidgetItem(
                f"{log.total_amount:.1f}" if log.total_amount else ""
            ))
            self.table.setItem(i, COL_CONSULT_MED_COUNT, QTableWidgetItem(
                str(len(log.prescription_items))
            ))
        self.table.setUpdatesEnabled(True)

    def _show_all_records(self):
        """加载全部记录（全量查询）"""
        self._visible_records = self.service.search()
        self._populate_table(self._visible_records)
        self._show_all_btn.setVisible(False)
        self.status_label.setText(f"显示全部: {len(self._visible_records)} 条")

    def _get_selected_id(self) -> int | None:
        row = self.table.currentRow()
        if row < 0:
            QMessageBox.information(self, "提示", "请先选择一条记录")
            return None
        item = self.table.item(row, 0)
        # 优先从 UserRole 读取真实 id（display_id 列做了特殊存储）
        real_id = item.data(Qt.UserRole)
        if real_id is not None:
            return int(real_id)
        return int(item.text())

    def _search(self):
        """查询：关键词搜索，支持日期范围过滤"""
        keyword = self.search_input.text().strip()
        date_from = self.date_from.date().toString("yyyy-MM-dd")
        date_to = self.date_to.date().toString("yyyy-MM-dd")
        records = self.service.search(keyword=keyword, date_from=date_from, date_to=date_to)
        self._populate_table(records)
        self.status_label.setText(f"搜索结果: {len(records)} 条")

    def _reset_search(self):
        """重置：回到默认显示最近一周"""
        self.search_input.clear()
        self.date_from.setDate(QDate.currentDate().addDays(-7))
        self.date_to.setDate(QDate.currentDate())
        keyword = self.search_input.text().strip()
        date_from = self.date_from.date().toString("yyyy-MM-dd")
        date_to = self.date_to.date().toString("yyyy-MM-dd")
        records = self.service.search(keyword=keyword, date_from=date_from, date_to=date_to)
        self._populate_table(records)
        self.status_label.setText(f"最近一周: {len(records)} 条")

    def _new_consultation(self):
        dialog = ConsultationEditDialog(self)
        if dialog.exec() == QDialog.Accepted:
            self._load_data()
            self._update_stats()

    def _edit_consultation(self):
        log_id = self._get_selected_id()
        if log_id is None:
            return

        # 历史病历编辑入口守卫
        from ...services.consultation_service import ConsultationService
        log = self.service.get_by_id(log_id)
        if log:
            snap = snapshot_from_log(log)
            if need_confirm(GuardAction.OPEN_EDIT, snap, enabled=is_guard_enabled()):
                title, body = message_for(GuardAction.OPEN_EDIT, snap)
                if not confirm_guard(self, title, body):
                    return

        dialog = ConsultationEditDialog(self, log_id)
        if dialog.exec() == QDialog.Accepted:
            self._load_data()

    def _view_consultation(self):
        log_id = self._get_selected_id()
        if log_id is None:
            return
        dialog = ConsultationViewDialog(log_id, self)
        dialog.exec()

    def _delete_consultation(self):
        log_id = self._get_selected_id()
        if log_id is None:
            return

        # 历史病历删除守卫（加强确认，替换原删除确认）
        from ...services.consultation_service import ConsultationService
        log = self.service.get_by_id(log_id)
        if log and is_historical(log.visit_date):
            snap = snapshot_from_log(log)
            title, body = message_for(GuardAction.DELETE, snap)
            if not confirm_guard(self, title, body, yes_text="删除", no_text="取消"):
                return
        else:
            reply = QMessageBox.question(
                self, "确认删除",
                "确定要删除这条接诊日志吗？\n（处方明细将一并删除）",
                QMessageBox.Yes | QMessageBox.No, QMessageBox.No,
            )
            if reply != QMessageBox.Yes:
                return

        self.service.delete(log_id)
        self._load_data()
        self._update_stats()

    def _import_data(self):
        filepath, _ = QFileDialog.getOpenFileName(
            self, "选择导入文件", "",
            "支持格式 (*.csv *.xlsx);;CSV 文件 (*.csv);;Excel 文件 (*.xlsx);;所有文件 (*.*)"
        )
        if not filepath:
            return

        try:
            preview = self.import_engine.preview(filepath)
            reply = QMessageBox.question(
                self, "确认导入",
                f"将导入 {preview['total']} 条接诊日志\n\n"
                f"前 3 条预览:\n"
                + "\n".join(
                    f"  {r.get('patient_name', '?')} | {r.get('diagnosis', '?')}"
                    for r in preview['sample'][:3]
                ),
                QMessageBox.Yes | QMessageBox.No,
            )
            if reply != QMessageBox.Yes:
                return

            # 带进度条导入
            total = preview["total"]
            progress = QProgressDialog("正在导入...", "取消", 0, total, self)
            progress.setWindowTitle("导入进度")
            progress.setWindowModality(Qt.WindowModal)

            def on_progress(current, _total):
                progress.setValue(current)
                QApplication.processEvents()
                if progress.wasCanceled():
                    return False
                return True

            result = self.import_engine.import_consultations(
                filepath, on_progress=on_progress,
            )
            progress.close()

            msg = f"成功导入 {result.success} 条"
            if result.skipped:
                msg += f"\n跳过 {result.skipped} 条（重复数据）"
            if result.errors:
                msg += f"\n失败 {len(result.errors)} 条:\n" + "\n".join(result.errors[:5])
            QMessageBox.information(self, "导入完成", msg)
            self._load_data()
            self._update_stats()
        except Exception as e:
            QMessageBox.warning(self, "导入失败", str(e))

    def _export_csv(self):
        keyword = self.search_input.text().strip()
        date_from = self.date_from.date().toString("yyyy-MM-dd")
        date_to = self.date_to.date().toString("yyyy-MM-dd")
        records = self.service.search(keyword=keyword, date_from=date_from, date_to=date_to)
        if not records:
            QMessageBox.information(self, "提示", "当前筛选条件下没有数据可导出")
            return

        filepath, _ = QFileDialog.getSaveFileName(
            self, "导出 CSV",
            f"接诊日志_{datetime.now().strftime('%Y%m%d')}.csv",
            "CSV 文件 (*.csv)",
        )
        if filepath:
            try:
                self.import_engine.export_consultations(records, filepath)
                QMessageBox.information(self, "导出成功", f"已导出 {len(records)} 条记录")
            except Exception as e:
                QMessageBox.warning(self, "导出失败", str(e))
