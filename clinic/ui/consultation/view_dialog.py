"""
查看接诊日志详情（只读 + 收费 + 打印）
"""

from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout,
    QTableWidget, QTableWidgetItem,
    QPushButton, QLabel, QMessageBox,
    QDialog, QGroupBox, QFormLayout,
    QScrollArea, QFrame,
)
from PySide6.QtCore import Qt
from PySide6.QtGui import QColor

from ..column_constants import (COL_VIEW_RX_NAME, COL_VIEW_RX_SPEC,
    COL_VIEW_RX_DOSAGE, COL_VIEW_RX_FREQ, COL_VIEW_RX_DURATION,
    COL_VIEW_RX_QTY, COL_VIEW_RX_PRICE)
from ...services.consultation_service import ConsultationService
from ..style_manager import UiStyleManager, TABLE_VIEW_RX


class ConsultationViewDialog(QDialog):
    """查看接诊日志详情（只读）"""

    def __init__(self, log_id: int, parent=None, service: ConsultationService = None):
        super().__init__(parent)
        self.log_id = log_id
        self.service = service or ConsultationService()
        self.style_mgr = UiStyleManager()
        self.setWindowTitle("接诊日志详情")
        self.setMinimumSize(900, 540)

        self._setup_ui()
        self._load_data()

    def _setup_ui(self):
        # ── 先创建可滚动容器（后续所有控件都放入 c_layout）──
        content = QWidget()
        c_layout = QVBoxLayout(content)
        c_layout.setContentsMargins(4, 4, 4, 4)
        c_layout.setSpacing(8)

        # ══════════════════════════════════════════════
        # 患者信息 — 空容器，_load_data 动态填充（跳过空值）
        # ══════════════════════════════════════════════
        p_group = QGroupBox("患者信息")
        self.p_form = QFormLayout(p_group)
        self.p_form.setVerticalSpacing(8)
        c_layout.addWidget(p_group)

        # ══════════════════════════════════════════════
        # 就诊信息 — 空容器，_load_data 动态填充（跳过空值）
        # ══════════════════════════════════════════════
        v_group = QGroupBox("就诊信息")
        self.v_form = QFormLayout(v_group)
        self.v_form.setVerticalSpacing(8)
        c_layout.addWidget(v_group)

        # ══════════════════════════════════════════════
        # 处方（QTableWidget 自带滚动）
        # ══════════════════════════════════════════════
        rx_group = QGroupBox("处方明细")
        rx_layout = QVBoxLayout(rx_group)
        self.rx_table = QTableWidget()
        self.rx_table.setColumnCount(7)
        self.rx_table.setHorizontalHeaderLabels([
            "药品名称", "规格", "用量", "频次", "疗程", "数量", "单价(元)"
        ])
        self.rx_table.setEditTriggers(QTableWidget.NoEditTriggers)
        self.rx_table.setSelectionBehavior(QTableWidget.SelectRows)
        self.style_mgr.setup_table(self.rx_table, TABLE_VIEW_RX)
        rx_layout.addWidget(self.rx_table)
        c_layout.addWidget(rx_group)

        # 收费
        fee_group = QGroupBox("收费")
        fee_layout = QHBoxLayout(fee_group)
        self.lbl_fee = QLabel("")
        self.lbl_fee.setStyleSheet("font-size: 14px;")
        fee_layout.addWidget(QLabel("门诊费:"))
        fee_layout.addWidget(self.lbl_fee)
        fee_layout.addStretch()
        self.lbl_med_total = QLabel("")
        self.lbl_med_total.setStyleSheet("font-weight: bold; font-size: 14px;")
        fee_layout.addWidget(QLabel("药品合计:"))
        fee_layout.addWidget(self.lbl_med_total)
        fee_layout.addSpacing(20)
        self.lbl_total = QLabel("")
        self.lbl_total.setStyleSheet("font-weight: bold; font-size: 18px; color: #c0392b;")
        fee_layout.addWidget(QLabel("总金额:"))
        fee_layout.addWidget(self.lbl_total)
        c_layout.addWidget(fee_group)

        # 按钮
        btn_layout = QHBoxLayout()
        btn_layout.addStretch()
        print_btn = QPushButton("🖨 打印处方")
        print_btn.clicked.connect(self._print)
        btn_layout.addWidget(print_btn)
        close_btn = QPushButton("关闭")
        close_btn.clicked.connect(self.accept)
        btn_layout.addWidget(close_btn)
        c_layout.addLayout(btn_layout)

        # 整体放入滚动区域
        scroll = QScrollArea()
        scroll.setWidget(content)
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.NoFrame)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(8, 8, 8, 8)
        layout.addWidget(scroll)

    @staticmethod
    def _clear_form(form: QFormLayout):
        """清空 QFormLayout 所有行"""
        while form.rowCount() > 0:
            form.removeRow(0)

    def _load_data(self):
        log = self.service.get_by_id(self.log_id)
        if not log:
            QMessageBox.warning(self, "错误", "记录不存在")
            self.reject()
            return

        # ── 患者信息（只显示非空字段）──
        self._clear_form(self.p_form)
        for label, val, wrap in [
            ("姓名", log.patient_name, False),
            ("性别", log.patient_gender, False),
            ("年龄", log.patient_age, False),
            ("出生日期", log.patient_birth, False),
            ("电话", log.patient_phone, False),
            ("身份证", log.patient_id_number, False),
            ("地址", log.patient_address, False),
            ("过敏", log.patient_allergy, False),
        ]:
            if val and str(val).strip():
                lbl = QLabel(str(val))
                if wrap:
                    lbl.setWordWrap(True)
                self.p_form.addRow(label + ":", lbl)

        # ── 就诊信息（只显示非空字段）──
        self._clear_form(self.v_form)
        for label, val, wrap in [
            ("日期", log.visit_date, False),
            ("初/复诊", log.visit_type, False),
            ("医生", log.doctor_name, False),
            ("主诉", log.chief_complaint, True),
            ("诊断", log.diagnosis, True),
            ("检查检验", log.exam_items, True),
            ("处置", log.treatment_items, True),
            ("备注", log.doctor_notes, True),
        ]:
            if val and str(val).strip():
                lbl = QLabel(str(val))
                if wrap:
                    lbl.setWordWrap(True)
                self.v_form.addRow(label + ":", lbl)

        # ── 处方（按用药方案组分批显示） ──
        med_total = 0.0
        items_to_display = []

        if hasattr(log, 'prescription_groups') and log.prescription_groups:
            for pg in log.prescription_groups:
                usage_parts = []
                if pg.usage_method:
                    usage_parts.append(pg.usage_method)
                if pg.frequency:
                    usage_parts.append(pg.frequency)
                if pg.duration:
                    usage_parts.append(pg.duration)
                group_label = "、".join(usage_parts) if usage_parts else f"组{pg.group_index + 1}"

                # 添加组标题行（占位行）
                items_to_display.append(("__group__", group_label))
                for item in pg.items:
                    items_to_display.append(("__item__", item))
        else:
            # 旧数据兼容：无分组
            for item in log.prescription_items:
                items_to_display.append(("__item__", item))

        self.rx_table.setRowCount(len(items_to_display))
        row_idx = 0
        for item_type, data in items_to_display:
            if item_type == "__group__":
                # 组标题行：合并所有列显示用法信息
                label_text = f"📋 {data}"
                item = QTableWidgetItem(label_text)
                item.setFlags(item.flags() & ~Qt.ItemIsSelectable)
                font = item.font()
                font.setBold(True)
                item.setFont(font)
                bg_color = QColor(240, 244, 248)
                item.setBackground(bg_color)
                self.rx_table.setItem(row_idx, 0, item)
                # 占位其他列
                for c in range(1, 7):
                    self.rx_table.setItem(row_idx, c, QTableWidgetItem(""))
                row_idx += 1
            else:
                item = data
                self.rx_table.setItem(row_idx, COL_VIEW_RX_NAME, QTableWidgetItem(item.medicine_name))
                self.rx_table.setItem(row_idx, COL_VIEW_RX_SPEC, QTableWidgetItem(item.specification or ""))
                self.rx_table.setItem(row_idx, COL_VIEW_RX_DOSAGE, QTableWidgetItem(item.dosage or ""))
                self.rx_table.setItem(row_idx, COL_VIEW_RX_FREQ, QTableWidgetItem(item.frequency or ""))
                self.rx_table.setItem(row_idx, COL_VIEW_RX_DURATION, QTableWidgetItem(item.duration or ""))
                self.rx_table.setItem(row_idx, COL_VIEW_RX_QTY, QTableWidgetItem(str(item.quantity or "")))
                price_str = f"{item.unit_price:.2f}" if item.unit_price else "0.00"
                self.rx_table.setItem(row_idx, COL_VIEW_RX_PRICE, QTableWidgetItem(price_str))
                med_total += float(item.unit_price or 0) * (item.quantity or 0)
                row_idx += 1
        self.rx_table.resizeColumnsToContents()

        # ── 收费 ──
        fee = float(log.consultation_fee or 0)
        total = float(log.total_amount or 0) or (fee + med_total)
        self.lbl_fee.setText(f"{fee:.2f} 元")
        self.lbl_med_total.setText(f"{med_total:.2f} 元")
        self.lbl_total.setText(f"{total:.2f} 元")

        self.setWindowTitle(f"接诊日志 - {log.patient_name} ({log.visit_date})")

    def _print(self):
        log = self.service.get_by_id(self.log_id)
        if log:
            from ...printing.preview_dialog import PrescriptionPreviewDialog

            dialog = PrescriptionPreviewDialog(log, self)
            dialog.exec()
