"""
用药方案组 UI 组件 — 一个组包含用法/频次/疗程 + 组内药品明细

布局：
  ┌──────────┬───────────────────────────────────────────────────────────────┬──────────────────┐
  │   ┌──┐   │ 药品名 | 规格 | 每次 | 量 | 总量 | 单价 | 金额 | 备注 | ✕│ 用法 [________] │
  │   │组│   │ 药A   | 0.25g| 2    | 片  | 18片 | 5.00 | 90.00| 饭后 | ✕│ 频次 [________] │
  │   │1 │   │ 药B   | 5ml  |      |     |      |      |      |      | ✕│ 疗程 [________] │
  │   └──┘   │ ← 每次/量/总量/备注可编辑                                    │ 备注 [________] │
  │  [删除]  │                                                               │                 │
  └──────────┴───────────────────────────────────────────────────────────────┴──────────────────┘
"""

import re
import logging

from PySide6.QtWidgets import (
    QFrame, QVBoxLayout, QHBoxLayout, QTableWidget, QTableWidgetItem,
    QPushButton, QLineEdit, QLabel, QMessageBox, QDialog, QWidget,
    QHeaderView, QComboBox,
)
from PySide6.QtCore import Qt, Signal, QTimer, QStringListModel
from PySide6.QtGui import QFont

from ...services.medicine_service import MedicineService
from ...config import ClinicConfig

logger = logging.getLogger(__name__)

# 组内药品表格列索引（9 列）
COL_GRP_NAME = 0        # 药品名称（只读）
COL_GRP_SPEC = 1        # 规格（只读）
COL_GRP_DOSAGE_NUM = 2  # 每次（可编辑，输入数字）
COL_GRP_DOSAGE_UNIT = 3 # 量（可编辑，输入单位）
COL_GRP_QTY = 4         # 总数量（可编辑，自动计算后可手动修改）
COL_GRP_PRICE = 5       # 单价（只读，取自药品目录）
COL_GRP_AMOUNT = 6      # 金额（只读，自动计算：数量×单价）
COL_GRP_NOTES = 7       # 备注（可编辑）
COL_GRP_ACT = 8         # 操作（删除按钮）

# 常用词提示列表
USAGE_HINTS = [
    "口服", "外用", "静脉滴注", "肌肉注射", "皮下注射",
    "舌下含服", "含服", "雾化吸入", "直肠给药", "阴道给药",
    "滴眼", "滴鼻", "滴耳", "喷喉", "贴敷",
    "灌肠", "口腔含漱", "离子导入",
]
FREQ_HINTS = [
    "每日1次", "每日2次", "每日3次",
    "每4小时1次", "每6小时1次", "每8小时1次", "每12小时1次",
    "必要时", "睡前1次", "晨起1次",
    "每周1次", "隔日1次",
]
DUR_HINTS = [
    "1天", "2天", "3天", "5天", "7天",
    "10天", "14天", "21天", "28天",
]

# ══════════════════════════════════════════════════════
# 表格统一字体——所有位置引用此变量，修改一处即全局生效
# ══════════════════════════════════════════════════════
TABLE_FONT = QFont("Microsoft YaHei", 10)

# 药品常见单位列表（用于从规格解析候选单位）
KNOWN_MED_UNITS = [
    "片", "粒", "支", "袋", "丸", "瓶", "包", "帖",
    "盒", "板", "贴", "枚", "罐", "管",
    "小包", "大包",
    "ml", "mL", "mg", "g", "μg", "ug",
    "单位", "万单位", "国际单位", "IU",
]


def parse_unit_candidates(spec: str) -> list[str]:
    """从规格字符串提取可能的单位，如 '0.1gX1000片/瓶' → ['片', '瓶', 'g']"""
    if not spec:
        return []
    found = []
    # 1. 从已知单位中匹配
    for unit in KNOWN_MED_UNITS:
        if unit in spec:
            found.append(unit)
    # 2. 按分隔符拆分段落后提取数字后的文本（捕获不在已知列表中的单位）
    segments = re.split(r'[×\*/:：,，xX、\s]+', spec)
    for seg in segments:
        seg = seg.strip()
        m = re.search(r'(\d+(?:\.\d+)?)([^\d]+)$', seg)
        if m:
            candidate = m.group(2).strip()
            if candidate and candidate not in found:
                found.append(candidate)
    return found[:10]


# 会话级用量记忆：{medicine_id: [最近使用的用量列表]}
_DOSAGE_HISTORY: dict[int, list[str]] = {}


class PrescriptionGroupWidget(QFrame):
    """一个用药方案组 — 左侧组名/删除 + 中间表格 + 右侧用法参数"""

    data_changed = Signal()
    remove_requested = Signal(object)  # 传入 self

    def __init__(self, parent=None, group_index: int = 0):
        super().__init__(parent)
        self.group_index = group_index
        self.setFrameStyle(QFrame.Box | QFrame.Plain)
        self.setStyleSheet(
            "PrescriptionGroupWidget { border: 1px solid #c0c0c0; "
            "border-radius: 6px; background: #fafafa; padding: 4px; }"
        )

        self._med_service = MedicineService()

        # 去抖定时器
        self._debounce_timer = QTimer(self)
        self._debounce_timer.setSingleShot(True)
        self._debounce_timer.timeout.connect(self._do_recalc)

        # 被用户手动修改过总量的行（自动计算跳过这些行）
        self._manually_set_qty = set()
        self._is_recalc_in_progress = False

        self._setup_ui()

    def _setup_ui(self):
        layout = QHBoxLayout(self)
        layout.setSpacing(6)
        layout.setContentsMargins(6, 6, 6, 6)

        # ══════════════════════════════════════════════
        # 左侧：组名 + 删除按钮
        # ══════════════════════════════════════════════
        left = QVBoxLayout()
        left.setSpacing(6)
        left.setAlignment(Qt.AlignHCenter)

        self.group_label = QLabel(f"组{self.group_index + 1}")
        self.group_label.setAlignment(Qt.AlignCenter)
        self.group_label.setStyleSheet(
            "font-weight: bold; font-size: 14px; color: #2c3e50; padding: 4px 0;"
        )
        left.addWidget(self.group_label)
        left.addStretch()

        self.del_group_btn = QPushButton("删除")
        self.del_group_btn.setFixedWidth(50)
        self.del_group_btn.setStyleSheet(
            "QPushButton { color: white; background-color: #e74c3c; "
            "border-radius: 4px; padding: 8px 4px; font-weight: bold; "
            "font-size: 12px; border: none; }"
            "QPushButton:hover { background-color: #c0392b; }"
        )
        self.del_group_btn.clicked.connect(self._confirm_remove_group)
        left.addWidget(self.del_group_btn)

        layout.addLayout(left)

        # ══════════════════════════════════════════════
        # 中间：药品明细表（8 列）
        # ══════════════════════════════════════════════
        self.item_table = QTableWidget()
        self.item_table.setColumnCount(9)
        self.item_table.setHorizontalHeaderLabels([
            "药品名称", "规格", "每次", "量", "总量", "单价", "金额", "备注", ""
        ])
        self.item_table.setSelectionBehavior(QTableWidget.SelectRows)
        self.item_table.setEditTriggers(
            QTableWidget.SelectedClicked | QTableWidget.DoubleClicked
            | QTableWidget.EditKeyPressed
        )
        self.item_table.setAlternatingRowColors(True)
        self.item_table.verticalHeader().setDefaultSectionSize(32)
        self.item_table.setMinimumHeight(80)

        self.item_table.setFont(TABLE_FONT)
        self.item_table.setStyleSheet("""
            QTableWidget::item { padding: 0px 2px; }
            QTableWidget QLineEdit { padding: 0px 2px; margin: 0px; border: none; }
        """)

        header_h = self.item_table.horizontalHeader()
        header_h.setSectionResizeMode(QHeaderView.Interactive)
        header_h.setStretchLastSection(False)
        # 列宽分配：160+90+60+40+70+70+80+100+40 = 710px
        self.item_table.setColumnWidth(COL_GRP_NAME, 160)
        self.item_table.setColumnWidth(COL_GRP_SPEC, 90)
        self.item_table.setColumnWidth(COL_GRP_DOSAGE_NUM, 60)
        self.item_table.setColumnWidth(COL_GRP_DOSAGE_UNIT, 40)
        self.item_table.setColumnWidth(COL_GRP_QTY, 70)
        self.item_table.setColumnWidth(COL_GRP_PRICE, 70)
        self.item_table.setColumnWidth(COL_GRP_AMOUNT, 80)
        self.item_table.setColumnWidth(COL_GRP_NOTES, 100)
        self.item_table.setColumnWidth(COL_GRP_ACT, 40)

        self.item_table.cellChanged.connect(self._on_cell_changed)
        layout.addWidget(self.item_table, 1)

        # ══════════════════════════════════════════════
        # 右侧：用法/频次/疗程/备注 + 添加药品
        # ══════════════════════════════════════════════
        right_widget = QWidget()
        right_widget.setFixedWidth(180)
        right = QVBoxLayout(right_widget)
        right.setSpacing(5)
        right.setContentsMargins(0, 0, 0, 0)

        right_label_style = f"font-size: {TABLE_FONT.pointSize()}pt;"
        def make_inline_row(label_text: str, input_widget) -> QHBoxLayout:
            row = QHBoxLayout()
            row.setSpacing(4)
            lbl = QLabel(label_text)
            lbl.setStyleSheet(right_label_style)
            row.addWidget(lbl)
            row.addWidget(input_widget, 1)
            return row

        # 用法（可编辑 QComboBox，下拉菜单）
        self.usage_input = QComboBox()
        self.usage_input.setEditable(True)
        self.usage_input.setInsertPolicy(QComboBox.NoInsert)
        self.usage_input.setFont(TABLE_FONT)
        self.usage_input.lineEdit().setFont(TABLE_FONT)
        self.usage_input.currentTextChanged.connect(self._on_header_changed)
        for hint in USAGE_HINTS:
            self.usage_input.addItem(hint)
        right.addLayout(make_inline_row("用法:", self.usage_input))

        # 频次（可编辑 QComboBox，下拉菜单）
        self.freq_input = QComboBox()
        self.freq_input.setEditable(True)
        self.freq_input.setInsertPolicy(QComboBox.NoInsert)
        self.freq_input.setFont(TABLE_FONT)
        self.freq_input.lineEdit().setFont(TABLE_FONT)
        self.freq_input.currentTextChanged.connect(self._on_header_changed)
        for hint in FREQ_HINTS:
            self.freq_input.addItem(hint)
        right.addLayout(make_inline_row("频次:", self.freq_input))

        # 疗程（可编辑 QComboBox，下拉菜单）
        self.dur_input = QComboBox()
        self.dur_input.setEditable(True)
        self.dur_input.setInsertPolicy(QComboBox.NoInsert)
        self.dur_input.setFont(TABLE_FONT)
        self.dur_input.lineEdit().setFont(TABLE_FONT)
        self.dur_input.currentTextChanged.connect(self._on_header_changed)
        for hint in DUR_HINTS:
            self.dur_input.addItem(hint)
        right.addLayout(make_inline_row("疗程:", self.dur_input))

        # 组备注
        self.notes_input = QLineEdit()
        self.notes_input.setPlaceholderText("如 饭后服用")
        self.notes_input.setFont(TABLE_FONT)
        right.addLayout(make_inline_row("备注:", self.notes_input))

        right.addStretch()

        add_btn = QPushButton("➕ 添加药品")
        add_btn.setStyleSheet("padding: 6px; font-weight: bold; font-size: 12px;")
        add_btn.clicked.connect(self._add_item_from_catalog)
        right.addWidget(add_btn)

        layout.addWidget(right_widget)

    # ── 表格编辑响应 ────────────────────────────────

    def _on_cell_changed(self, row: int, col: int):
        """响应单元格编辑"""
        if col == COL_GRP_QTY:
            # 总量被手动编辑 → 标记，重算金额
            if not self._is_recalc_in_progress:
                self._manually_set_qty.add(row)
            self._calc_row_amount(row)
            self.data_changed.emit()
        elif col == COL_GRP_PRICE:
            # 单价变化 → 重算金额
            self._calc_row_amount(row)
            self.data_changed.emit()
        elif col == COL_GRP_NOTES:
            self.data_changed.emit()

    def _on_combo_num_changed(self, row: int):
        """「每次」QComboBox 变化 → 重算 + 记录记忆"""
        self._manually_set_qty.discard(row)
        self._calc_row_qty(row)
        self._calc_row_amount(row)
        self.data_changed.emit()
        # 记录用量历史
        combo = self.item_table.cellWidget(row, COL_GRP_DOSAGE_NUM)
        if not isinstance(combo, QComboBox):
            return
        text = combo.currentText().strip()
        if not text:
            return
        name_item = self.item_table.item(row, COL_GRP_NAME)
        med_id = name_item.data(Qt.UserRole) if name_item else None
        if not med_id:
            return
        hist = _DOSAGE_HISTORY.setdefault(med_id, [])
        if text in hist:
            hist.remove(text)
        hist.insert(0, text)
        _DOSAGE_HISTORY[med_id] = hist[:10]

    def _on_combo_unit_changed(self, row: int):
        """「量」QComboBox 变化 → 重算"""
        self._manually_set_qty.discard(row)
        self._calc_row_qty(row)
        self._calc_row_amount(row)
        self.data_changed.emit()

    def _get_dosage(self, row: int) -> str:
        """读取第 row 行的用量文本（数字+单位拼合），优先从 QComboBox"""
        num = self._get_combo_text(row, COL_GRP_DOSAGE_NUM)
        unit = self._get_combo_text(row, COL_GRP_DOSAGE_UNIT)
        if not num:
            return ""
        return f"{num}{unit}" if unit else num

    def _get_combo_text(self, row: int, col: int) -> str:
        """安全读取 QComboBox 的当前文本，fallback 到 QTableWidgetItem"""
        w = self.item_table.cellWidget(row, col)
        if isinstance(w, QComboBox):
            return w.currentText().strip()
        return self._cell_text(row, col)

    # ── 删除组确认 ──────────────────────────────────

    def _confirm_remove_group(self):
        item_count = self.item_table.rowCount()
        usage_parts = []
        for v in (self.usage_input.currentText(), self.freq_input.currentText(), self.dur_input.currentText()):
            if v.strip():
                usage_parts.append(v.strip())
        usage_info = "、".join(usage_parts) if usage_parts else "未设置用法"

        msg = (
            f"确定要删除「组{self.group_index + 1}」吗？\n\n"
            f"该组包含 {item_count} 条药品明细\n"
            f"用法：{usage_info}"
        )
        reply = QMessageBox.question(
            self, "确认删除", msg,
            QMessageBox.Yes | QMessageBox.No, QMessageBox.No,
        )
        if reply == QMessageBox.Yes:
            self.remove_requested.emit(self)

    # ── 组信息设置 ─────────────────────────────────

    def set_group_data(self, usage_method: str = "", frequency: str = "",
                       duration: str = "", notes: str = ""):
        self.usage_input.blockSignals(True)
        self.freq_input.blockSignals(True)
        self.dur_input.blockSignals(True)
        self.notes_input.blockSignals(True)
        self.usage_input.setEditText(usage_method)
        self.freq_input.setEditText(frequency)
        self.dur_input.setEditText(duration)
        self.notes_input.setText(notes)
        self.usage_input.blockSignals(False)
        self.freq_input.blockSignals(False)
        self.dur_input.blockSignals(False)
        self.notes_input.blockSignals(False)

    def update_index(self, new_index: int):
        self.group_index = new_index
        self.group_label.setText(f"组{new_index + 1}")

    # ── 新增药品 ────────────────────────────────────

    def _get_unit_from_medicine(self, med) -> str:
        """从药品对象获取默认单位：拆零单位 → 零售单位"""
        if med.unit_retail and med.unit_retail.strip():
            # 拆零单位可能是 "片/粒/ml"，取第一个
            return med.unit_retail.strip().split("/")[0].strip()
        if med.unit and med.unit.strip():
            # 零售单位，取第一个
            return med.unit.strip().split("/")[0].strip()
        return ""

    def _add_item_from_catalog(self):
        """从药品目录选择并添加药品到本组"""
        from ..medicine_widget import MedicinePickerDialog

        dialog = MedicinePickerDialog(parent=self)
        if dialog.exec() != QDialog.Accepted or not dialog.selected_medicine:
            return

        med = dialog.selected_medicine
        self._add_item_row(med, unit=self._get_unit_from_medicine(med))
        row = self.item_table.rowCount() - 1
        # 聚焦到"每次"下拉框
        combo = self.item_table.cellWidget(row, COL_GRP_DOSAGE_NUM)
        if isinstance(combo, QComboBox):
            combo.setFocus()
            combo.lineEdit().selectAll()

    def _add_item_row(self, med, dosage_num: str = "", unit: str = ""):
        """在表格中插入一行药品"""
        row = self.item_table.rowCount()
        self.item_table.blockSignals(True)
        try:
            self.item_table.insertRow(row)

            # 药品名称（只读）
            name_item = QTableWidgetItem(med.name)
            name_item.setData(Qt.UserRole, med.id)
            name_item.setFlags(name_item.flags() & ~Qt.ItemIsEditable)
            self.item_table.setItem(row, COL_GRP_NAME, name_item)

            # 规格（只读）
            spec_item = QTableWidgetItem(med.specification or "")
            spec_item.setFlags(spec_item.flags() & ~Qt.ItemIsEditable)
            self.item_table.setItem(row, COL_GRP_SPEC, spec_item)

            # 每次（可编辑 QComboBox：历史记忆 + 常用默认值）
            combo_num = QComboBox()
            combo_num.setEditable(True)
            combo_num.setInsertPolicy(QComboBox.NoInsert)
            combo_num.currentTextChanged.connect(lambda text, r=row: self._on_combo_num_changed(r))
            seen = set()
            for hist_val in _DOSAGE_HISTORY.get(med.id, []):
                combo_num.addItem(hist_val)
                seen.add(hist_val)
            for default_val in ["1", "2", "0.5", "1.5", "3"]:
                if default_val not in seen:
                    combo_num.addItem(default_val)
                    seen.add(default_val)
            if dosage_num:
                combo_num.setEditText(dosage_num)
            self.item_table.setCellWidget(row, COL_GRP_DOSAGE_NUM, combo_num)
            combo_num.setFont(TABLE_FONT)
            combo_num.lineEdit().setFont(TABLE_FONT)

            # 量（可编辑 QComboBox：规格解析 + 常见单位回退）
            combo_unit = QComboBox()
            combo_unit.setEditable(True)
            combo_unit.setInsertPolicy(QComboBox.NoInsert)
            combo_unit.currentTextChanged.connect(lambda text, r=row: self._on_combo_unit_changed(r))
            seen_u = set()
            for cand in parse_unit_candidates(med.specification or ""):
                combo_unit.addItem(cand)
                seen_u.add(cand)
            for unit in KNOWN_MED_UNITS:  # 回退常见单位
                if unit not in seen_u:
                    combo_unit.addItem(unit)
                    seen_u.add(unit)
            if unit:
                combo_unit.setEditText(unit)
            self.item_table.setCellWidget(row, COL_GRP_DOSAGE_UNIT, combo_unit)
            combo_unit.setFont(TABLE_FONT)
            combo_unit.lineEdit().setFont(TABLE_FONT)

            # 总数量（可编辑，自动计算后可手动改）
            qty_item = QTableWidgetItem()
            self.item_table.setItem(row, COL_GRP_QTY, qty_item)

            # 单价（只读，取自药品目录）
            price_val = float(med.price or 0)
            price_item = QTableWidgetItem(f"{price_val:.2f}" if price_val else "")
            price_item.setFlags(price_item.flags() & ~Qt.ItemIsEditable)
            price_item.setData(Qt.UserRole, price_val)  # 存原始数值用于计算
            self.item_table.setItem(row, COL_GRP_PRICE, price_item)

            # 金额（只读，自动计算）
            amt_item = QTableWidgetItem()
            amt_item.setFlags(amt_item.flags() & ~Qt.ItemIsEditable)
            self.item_table.setItem(row, COL_GRP_AMOUNT, amt_item)

            # 备注（可编辑）
            notes_item = QTableWidgetItem()
            self.item_table.setItem(row, COL_GRP_NOTES, notes_item)

            # 删除按钮
            del_btn = QPushButton("✕")
            del_btn.setFixedWidth(28)
            del_btn.setStyleSheet(
                "QPushButton { color: white; background-color: #e74c3c; "
                "border-radius: 3px; font-weight: bold; font-size: 11px; "
                "border: none; padding: 0px; }"
                "QPushButton:hover { background-color: #c0392b; }"
            )
            del_btn.clicked.connect(lambda checked, btn=del_btn: self._confirm_remove_item(
                self._row_of_widget(btn)
            ))
            self.item_table.setCellWidget(row, COL_GRP_ACT, del_btn)
        finally:
            self.item_table.blockSignals(False)

        self._calc_row_qty(row)
        self._calc_row_amount(row)
        self.data_changed.emit()

    def _add_item_row_from_db(self, medicine_name: str, medicine_id: int = None,
                               dosage: str = "", specification: str = "",
                               quantity: float = 0.0, unit_price: float = 0.0,
                               notes: str = ""):
        """从数据库加载已有数据时插入一行"""
        self.item_table.blockSignals(True)
        try:
            row = self.item_table.rowCount()
            self.item_table.insertRow(row)

            name_item = QTableWidgetItem(medicine_name)
            if medicine_id:
                name_item.setData(Qt.UserRole, medicine_id)
            name_item.setFlags(name_item.flags() & ~Qt.ItemIsEditable)
            self.item_table.setItem(row, COL_GRP_NAME, name_item)

            spec_item = QTableWidgetItem(specification or "")
            spec_item.setFlags(spec_item.flags() & ~Qt.ItemIsEditable)
            self.item_table.setItem(row, COL_GRP_SPEC, spec_item)

            # 每次（QComboBox） + 量（QComboBox）
            dosage_num = self._extract_number(dosage)
            dosage_num_text = str(int(dosage_num)) if dosage_num == int(dosage_num) else str(dosage_num)
            unit = self._extract_unit(dosage)
            combo_num = QComboBox()
            combo_num.setEditable(True)
            combo_num.setInsertPolicy(QComboBox.NoInsert)
            combo_num.currentTextChanged.connect(lambda text, r=row: self._on_combo_num_changed(r))
            seen = set()
            for hist_val in _DOSAGE_HISTORY.get(medicine_id, []):
                combo_num.addItem(hist_val)
                seen.add(hist_val)
            for default_val in ["1", "2", "0.5", "1.5", "3"]:
                if default_val not in seen:
                    combo_num.addItem(default_val)
                    seen.add(default_val)
            if dosage_num_text:
                combo_num.setEditText(dosage_num_text)
            self.item_table.setCellWidget(row, COL_GRP_DOSAGE_NUM, combo_num)
            combo_num.setFont(TABLE_FONT)
            combo_num.lineEdit().setFont(TABLE_FONT)
            combo_unit = QComboBox()
            combo_unit.setEditable(True)
            combo_unit.setInsertPolicy(QComboBox.NoInsert)
            combo_unit.currentTextChanged.connect(lambda text, r=row: self._on_combo_unit_changed(r))
            seen_u = set()
            for cand in parse_unit_candidates(specification):
                combo_unit.addItem(cand)
                seen_u.add(cand)
            for unit in KNOWN_MED_UNITS:
                if unit not in seen_u:
                    combo_unit.addItem(unit)
                    seen_u.add(unit)
            if unit:
                combo_unit.setEditText(unit)
            self.item_table.setCellWidget(row, COL_GRP_DOSAGE_UNIT, combo_unit)
            combo_unit.setFont(TABLE_FONT)
            combo_unit.lineEdit().setFont(TABLE_FONT)

            qty_text = str(quantity) if quantity else ""
            qty_item = QTableWidgetItem(qty_text)
            self.item_table.setItem(row, COL_GRP_QTY, qty_item)

            price_val = float(unit_price or 0)
            price_item = QTableWidgetItem(f"{price_val:.2f}" if price_val else "")
            price_item.setFlags(price_item.flags() & ~Qt.ItemIsEditable)
            price_item.setData(Qt.UserRole, price_val)
            self.item_table.setItem(row, COL_GRP_PRICE, price_item)

            amt_item = QTableWidgetItem()
            amt_item.setFlags(amt_item.flags() & ~Qt.ItemIsEditable)
            self.item_table.setItem(row, COL_GRP_AMOUNT, amt_item)

            notes_item = QTableWidgetItem(notes)
            self.item_table.setItem(row, COL_GRP_NOTES, notes_item)

            # 删除按钮（动态查行号，避免删除上方行后闭包 stale）
            del_btn = QPushButton("✕")
            del_btn.setFixedWidth(28)
            del_btn.setStyleSheet(
                "QPushButton { color: white; background-color: #e74c3c; "
                "border-radius: 3px; font-weight: bold; font-size: 11px; "
                "border: none; padding: 0px; }"
                "QPushButton:hover { background-color: #c0392b; }"
            )
            del_btn.clicked.connect(lambda checked, btn=del_btn: self._confirm_remove_item(
                self._row_of_widget(btn)
            ))
            self.item_table.setCellWidget(row, COL_GRP_ACT, del_btn)

            # 加载完成后重算金额（不触发 data_changed）
            if quantity and price_val:
                amt_item.setText(f"{quantity * price_val:.2f}")
        finally:
            self.item_table.blockSignals(False)

    def _confirm_remove_item(self, row: int):
        name_item = self.item_table.item(row, COL_GRP_NAME)
        medicine_name = name_item.text() if name_item else "此药品"
        reply = QMessageBox.question(
            self, "确认删除",
            f"确定要从本组移除「{medicine_name}」吗？",
            QMessageBox.Yes | QMessageBox.No, QMessageBox.No,
        )
        if reply == QMessageBox.Yes:
            self._remove_item_row(row)

    def _remove_item_row(self, row: int):
        self.item_table.removeRow(row)
        # 清理手动标记集
        self._manually_set_qty.discard(row)
        # 后续行号前移
        self._manually_set_qty = {r - 1 if r > row else r
                                   for r in self._manually_set_qty if r != row}
        self.data_changed.emit()

    def clear_items(self):
        self.item_table.setRowCount(0)
        self._manually_set_qty.clear()

    # ── 自动计算 ───────────────────────────────────

    def _on_header_changed(self):
        self._debounce_timer.start(300)

    def _do_recalc(self):
        self.recalc_quantities()
        self.data_changed.emit()

    def recalc_quantities(self):
        """重算所有药品的总数量，跳过手动修改的行。

        如果手动标记的行当前为空，则视为未正确计算，强制重算。
        """
        self._is_recalc_in_progress = True
        try:
            for row in range(self.item_table.rowCount()):
                if row in self._manually_set_qty:
                    # 手动标记的行，如果数量为空则清除标记并重算
                    if not self._cell_text(row, COL_GRP_QTY):
                        self._manually_set_qty.discard(row)
                        self._calc_row_qty(row)
                        self._calc_row_amount(row)
                else:
                    self._calc_row_qty(row)
                    self._calc_row_amount(row)
        finally:
            self._is_recalc_in_progress = False

    def _calc_row_qty(self, row: int):
        """计算单行总数量：每次用量 × 每日次数 × 疗程天数（支持浮点）"""
        dosage_text = self._get_dosage(row)
        dosage_num = self._extract_number(dosage_text)
        freq_per_day = self._parse_freq_per_day()
        days = self._parse_duration_days()
        total = dosage_num * freq_per_day * days

        # 单位从"量"列取（用户可编辑）
        unit = self._get_unit_for_row(row)

        qty_item = self.item_table.item(row, COL_GRP_QTY)
        if qty_item:
            self._is_recalc_in_progress = True
            if total > 0:
                # 如果总量是整数则显示为整数，否则保留一位小数
                if total == int(total):
                    qty_item.setText(f"{int(total)}{unit}" if unit else str(int(total)))
                else:
                    qty_item.setText(f"{total:.1f}{unit}" if unit else f"{total:.1f}")
            else:
                qty_item.setText("")
            self._is_recalc_in_progress = False

    def _calc_row_amount(self, row: int):
        """计算金额 = 数量 × 单价"""
        qty_text = self._cell_text(row, COL_GRP_QTY)
        price_item = self.item_table.item(row, COL_GRP_PRICE)
        try:
            qty_val = float(self._extract_number(qty_text)) if qty_text else 0
            price_val = float(price_item.data(Qt.UserRole) or 0) if price_item else 0
        except (ValueError, TypeError):
            qty_val, price_val = 0, 0
        amount = qty_val * price_val

        amt_item = self.item_table.item(row, COL_GRP_AMOUNT)
        if amt_item:
            amt_item.setText(f"{amount:.2f}" if amount > 0 else "")

    @staticmethod
    def _extract_number(text: str) -> float:
        """提取文本中的数字（支持浮点），如 '0.5片' → 0.5"""
        if not text:
            return 0.0
        m = re.search(r"([\d.]+)", text.strip())
        return float(m.group(1)) if m else 0.0

    @staticmethod
    def _extract_unit(text: str) -> str:
        """从 '0.5片' 提取单位 '片' """
        if not text:
            return ""
        m = re.search(r"[\d.]+(\S+)", text.strip())
        return m.group(1) if m else ""

    def _parse_freq_per_day(self) -> float:
        return self._extract_number(self.freq_input.currentText())

    def _parse_duration_days(self) -> float:
        return self._extract_number(self.dur_input.currentText())

    # ── 数据收集 ───────────────────────────────────

    def collect_items(self) -> list[dict]:
        items = []
        for row in range(self.item_table.rowCount()):
            name = self._cell_text(row, COL_GRP_NAME)
            if not name:
                continue
            dosage = self._get_dosage(row)
            specification = self._cell_text(row, COL_GRP_SPEC)
            qty_text = self._cell_text(row, COL_GRP_QTY)
            notes = self._cell_text(row, COL_GRP_NOTES)

            try:
                quantity = float(self._extract_number(qty_text)) if qty_text else 0
            except ValueError:
                quantity = 0

            med_id = None
            name_item = self.item_table.item(row, COL_GRP_NAME)
            if name_item:
                med_id = name_item.data(Qt.UserRole)

            # 从单价单元格取数值
            unit_price = 0.0
            price_item = self.item_table.item(row, COL_GRP_PRICE)
            if price_item:
                up = price_item.data(Qt.UserRole)
                unit_price = float(up) if up else 0.0

            items.append({
                "medicine_id": med_id,
                "medicine_name": name,
                "dosage": dosage,
                "specification": specification,
                "quantity": quantity,
                "unit_price": unit_price,
                "notes": notes,
            })
        return items

    def get_group_data(self) -> dict:
        return {
            "usage_method": self.usage_input.currentText().strip(),
            "frequency": self.freq_input.currentText().strip(),
            "duration": self.dur_input.currentText().strip(),
            "notes": self.notes_input.text().strip(),
            "group_index": self.group_index,
        }

    # ── 工具 ───────────────────────────────────────

    def _row_of_widget(self, widget) -> int:
        """查找 cellWidget 在表格中的实际行号（动态，不受行移位影响）"""
        for row in range(self.item_table.rowCount()):
            for col in range(self.item_table.columnCount()):
                if self.item_table.cellWidget(row, col) is widget:
                    return row
        return -1

    def _get_unit_for_row(self, row: int) -> str:
        """从「量」列读取该行药品的单位"""
        return self._get_combo_text(row, COL_GRP_DOSAGE_UNIT)

    def _cell_text(self, row: int, col: int) -> str:
        item = self.item_table.item(row, col)
        return (item.text() or "").strip() if item else ""
