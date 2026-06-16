"""
UI 样式统一管理器 — 字体、行高、列宽的集中管理和持久化

所有 UI 组件应通过此类获取样式参数，而非直接硬编码。
持久化存储在 data/settings.json 的 "ui" 字段中。
"""

from PySide6.QtWidgets import QApplication, QHeaderView, QTableWidget
from PySide6.QtGui import QFont, QPainter, QPen, QColor
from PySide6.QtCore import Qt, QTimer, QObject, QEvent, QPoint

from ..config import ClinicConfig


# ── 表名常量（用于列宽持久化的 key） ──
TABLE_CONSULTATION = "consultation"
TABLE_MEDICINE = "medicine"
TABLE_BACKUP = "backup"
TABLE_RX_EDIT = "rx_edit"
TABLE_MED_PICKER = "med_picker"
TABLE_VIEW_RX = "view_rx"


class TableZoomFilter(QObject):
    """QTableWidget Ctrl+滚轮缩放过滤器"""
    def __init__(self, table: QTableWidget, parent=None):
        super().__init__(parent)
        self.table = table
        self._min = 8
        self._max = 28

    def eventFilter(self, obj, event):
        if event.type() == QEvent.Wheel and (event.modifiers() & Qt.ControlModifier):
            delta = event.angleDelta().y()
            if delta == 0:
                return False
            f = self.table.font()
            step = 2 if abs(delta) > 120 else 1
            size = f.pointSize() + (step if delta > 0 else -step)
            size = max(self._min, min(self._max, size))
            if size != f.pointSize():
                f.setPointSize(size)
                self.table.setFont(f)
                self.table.horizontalHeader().setFont(f)
                self.table.verticalHeader().setDefaultSectionSize(size * 2 + 4)
            event.accept()
            return True
        return super().eventFilter(obj, event)


class ReorderableHeader(QHeaderView):
    """表格列头 — 支持拖拽调整列顺序，带蓝色插入位置指示线

    用法（通过 UiStyleManager.setup_table reorderable=True 启用）:
        style_mgr.setup_table(table, TABLE_NAME, col_widths, reorderable=True)

    功能:
        - 按住列名拖拽到新位置
        - 蓝色竖线 + 三角形箭头指示插入位置
        - 松开后列顺序生效并自动保存到 settings.json
        - 下次打开应用时自动恢复上次的列顺序
    """

    def __init__(self, table_name: str, parent=None):
        super().__init__(Qt.Horizontal, parent)
        self._table_name = table_name
        self._dragging = False
        self._indicator_x = -1
        self._pressed_logical = -1

        # 启用拖拽功能
        self.setSectionsMovable(True)
        self.setMouseTracking(True)

        # 移动完成后保存顺序
        self.sectionMoved.connect(self._on_section_moved)

        # 下次事件循环恢复已保存的列顺序（等所有初始化完成后再执行）
        QTimer.singleShot(0, self._restore_order)

    # ── 信号处理 ───────────────────────────────────

    def _on_section_moved(self, logical, old_vis, new_vis):
        """列被移动 → 保存新顺序"""
        self._dragging = False
        self._indicator_x = -1
        self._save_order()

    # ── 持久化 ─────────────────────────────────────

    def _get_ui_settings(self):
        """获取 ui 设置块"""
        config = ClinicConfig()
        ui = config.get("ui", {})
        if not isinstance(ui, dict):
            ui = {}
        return config, ui

    def _save_order(self):
        """保存当前列顺序到 settings.json"""
        if self.count() == 0:
            return
        order = [self.logicalIndex(i) for i in range(self.count())]
        config, ui = self._get_ui_settings()
        if "column_order" not in ui:
            ui["column_order"] = {}
        ui["column_order"][self._table_name] = order
        config.set("ui", ui)

    def _restore_order(self):
        """从 settings.json 恢复上次保存的列顺序"""
        if self.count() == 0:
            return
        config, ui = self._get_ui_settings()
        saved = ui.get("column_order", {}).get(self._table_name, [])
        if len(saved) != self.count():
            return  # 列数变了，忽略旧的顺序

        self.blockSignals(True)
        try:
            # 从左到右逐个调整到目标位置
            for target_vis in range(len(saved)):
                logical = saved[target_vis]
                if logical < self.count():
                    curr_vis = self.visualIndex(logical)
                    if curr_vis != target_vis and curr_vis >= 0:
                        self.moveSection(curr_vis, target_vis)
        finally:
            self.blockSignals(False)

    # ── 鼠标事件 — 跟踪拖拽状态 ───────────────────

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton:
            logical = self.logicalIndexAt(event.pos())
            if logical >= 0:
                self._pressed_logical = logical
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event):
        if event.buttons() & Qt.LeftButton and self._pressed_logical >= 0:
            self._dragging = True
            self._update_indicator(event.pos().x())
            self.update()
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event):
        self._dragging = False
        self._indicator_x = -1
        self._pressed_logical = -1
        self.update()
        super().mouseReleaseEvent(event)

    # ── 指示线位置计算 ─────────────────────────────

    def _update_indicator(self, x: int):
        """根据鼠标 x 坐标计算指示线的像素位置"""
        if self.count() == 0:
            self._indicator_x = -1
            return

        visual = self.visualIndexAt(x)
        if visual >= 0:
            pos = self.sectionViewportPosition(visual)
            w = self.sectionSize(visual)
            # 鼠标在左半侧 → 插入到该列之前；右半侧 → 之后
            if x < pos + w // 2:
                self._indicator_x = pos
            else:
                self._indicator_x = pos + w
        else:
            # 超出最右侧 → 插入到末尾
            last = self.count() - 1
            self._indicator_x = self.sectionViewportPosition(last) + self.sectionSize(last)

    # ── 绘制指示线 ─────────────────────────────────

    def paintEvent(self, event):
        super().paintEvent(event)
        if self._dragging and self._indicator_x >= 0 and self.count() > 0:
            painter = QPainter(self)
            painter.setRenderHint(QPainter.Antialiasing)

            pen = QPen(QColor(0, 120, 215), 2)
            painter.setPen(pen)
            h = self.height()
            x = self._indicator_x

            # 主竖线（上下留边距）
            painter.drawLine(x, 6, x, h - 6)

            # 顶部三角形箭头（指向下方）
            tri_size = 5
            painter.setBrush(QColor(0, 120, 215))
            painter.setPen(Qt.NoPen)
            painter.drawPolygon([
                QPoint(x - tri_size, 6 + tri_size),
                QPoint(x + tri_size, 6 + tri_size),
                QPoint(x, 6),
            ])
            # 底部三角形箭头（指向上方）
            painter.drawPolygon([
                QPoint(x - tri_size, h - 6 - tri_size),
                QPoint(x + tri_size, h - 6 - tri_size),
                QPoint(x, h - 6),
            ])


class UiStyleManager:
    """UI 样式统一管理器（单例）"""

    _instance = None

    DEFAULTS = {
        "row_height": 32,
        "column_widths": {},
    }

    def __new__(cls):
        if cls._instance is None:
            cls._instance = super().__new__(cls)
            cls._instance._initialized = False
        return cls._instance

    def __init__(self):
        if self._initialized:
            return
        self._initialized = True
        self._row_height = self.DEFAULTS["row_height"]
        self._column_widths: dict[str, dict[str, int]] = {}
        self._save_timer = QTimer()
        self._save_timer.setSingleShot(True)
        self._save_timer.timeout.connect(self._flush)
        self._load()

    # ── 加载 / 保存 ──────────────────────────────────

    def _load(self):
        """从 ClinicConfig 加载 UI 设置"""
        config = ClinicConfig()
        raw = config.get("ui", {})
        if not isinstance(raw, dict):
            raw = {}
        self._row_height = raw.get("row_height", self.DEFAULTS["row_height"])
        self._column_widths = raw.get("column_widths", {})

    def _flush(self):
        """将 UI 设置持久化到 ClinicConfig（合并写入，不覆盖其他字段）"""
        config = ClinicConfig()
        existing = config.get("ui", {})
        if not isinstance(existing, dict):
            existing = {}
        existing.update({
            "row_height": self._row_height,
            "column_widths": self._column_widths,
        })
        config.set("ui", existing)

    def _schedule_save(self):
        """防抖保存（500ms 内多次写入只触发一次磁盘 I/O）"""
        if not self._save_timer.isActive():
            self._save_timer.start(500)

    # ── 字体 ─────────────────────────────────────────

    def get_font(self, size: int = None, bold: bool = False) -> QFont:
        """获取配置的字体

        Args:
            size: 字号，为 None 则使用全局配置 font_size
            bold: 是否加粗
        """
        config = ClinicConfig()
        family = "微软雅黑"
        sz = size if size is not None else config.font_size
        font = QFont(family, sz)
        font.setBold(bold)
        return font

    @property
    def font_size(self) -> int:
        """全局字号"""
        return ClinicConfig().font_size

    @property
    def font_family(self) -> str:
        return "微软雅黑"

    # ── 行高 ─────────────────────────────────────────

    @property
    def row_height(self) -> int:
        return self._row_height

    @row_height.setter
    def row_height(self, value: int):
        self._row_height = value
        self._schedule_save()

    # ── 列宽 ─────────────────────────────────────────

    def _load_column_widths(self, table_name: str) -> dict[str, int]:
        """读取某个表格的全部已保存列宽"""
        return dict(self._column_widths.get(table_name, {}))

    def save_column_width(self, table_name: str, col: int, width: int):
        """保存某一列的宽度"""
        if table_name not in self._column_widths:
            self._column_widths[table_name] = {}
        self._column_widths[table_name][str(col)] = width
        self._schedule_save()

    # ── 表格统一配置 ─────────────────────────────────

    def setup_table(
        self,
        table: QTableWidget,
        table_name: str,
        default_widths: dict[int, int] = None,
        *,
        reorderable: bool = False,
    ):
        """统一配置 QTableWidget 的行高和列宽，并连接列宽保存信号

        应在 _setup_ui 阶段调用一次。之后刷新数据时不需重复调用，
        Qt 会自动保持列宽（除非主动调 resizeColumnsToContents）。

        Args:
            table: QTableWidget 实例
            table_name: 表格标识常量（用于持久化 key）
            default_widths: {col_index: width} 初始列宽（无保存值时使用）
            reorderable: True = 启用拖拽调整列顺序（自动保存/恢复顺序）
        """
        # 如果启用拖拽排序，替换表头为 ReorderableHeader
        if reorderable and not isinstance(table.horizontalHeader(), ReorderableHeader):
            header = ReorderableHeader(table_name, table)
            table.setHorizontalHeader(header)

        # 行高
        table.verticalHeader().setDefaultSectionSize(self._row_height)

        # 列头模式
        header = table.horizontalHeader()
        header.setSectionResizeMode(QHeaderView.Interactive)
        header.setStretchLastSection(False)

        # 恢复/设置列宽（先阻断裂宽信号的递归）
        header.blockSignals(True)
        try:
            saved = self._load_column_widths(table_name)
            if saved:
                for col_str, w in saved.items():
                    col_idx = int(col_str)
                    if col_idx < table.columnCount():
                        table.setColumnWidth(col_idx, w)
            elif default_widths:
                for col, w in default_widths.items():
                    if col < table.columnCount():
                        table.setColumnWidth(col, w)
        finally:
            header.blockSignals(False)

        # 连接列宽变化保存（只连接一次）
        if not getattr(table, '_style_mgr_connected', False):
            header.sectionResized.connect(self._make_save_slot(table_name))
            table._style_mgr_connected = True

    def _make_save_slot(self, table_name: str):
        """生成一个绑定表名的列宽保存回调"""
        def _slot(col: int, _old: int, new: int):
            self.save_column_width(table_name, col, new)
        return _slot

    # ── 全局样式表 ──────────────────────────────────

    @staticmethod
    def global_stylesheet() -> str:
        """返回应用全局的 QSS 样式表"""
        return """
            QTableWidget::item { padding: 6px 4px; }
            QTableWidget { gridline-color: #d0d0d0; }
            QHeaderView::section {
                padding: 6px 4px;
                font-weight: bold;
                border: 1px solid #c0c0c0;
                background: #f0f0f0;
            }
            QPushButton { padding: 6px 16px; }
            QLineEdit { padding: 4px 8px; }
            QComboBox { padding: 4px 8px; }
        """
