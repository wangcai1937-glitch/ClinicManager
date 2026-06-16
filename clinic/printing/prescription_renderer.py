"""
处方绘制器 — 用 QPainter 将接诊日志渲染为 A5 处方笺

A5 尺寸: 148mm × 210mm
使用 QPrinter 直接绘制，同时支持物理打印和 PDF 输出
"""

import logging
from dataclasses import dataclass
from typing import Optional

from PySide6.QtCore import Qt, QRectF, QPointF
from PySide6.QtGui import QPainter, QFont, QFontInfo, QPen, QColor, QPageSize

logger = logging.getLogger(__name__)


@dataclass
class PrescriptionData:
    """处方数据 — 由 ConsultationLog + 明细 转换而来"""
    clinic_name: str = "诊所处方笺"
    prescription_no: str = ""
    patient_name: str = ""
    patient_gender: str = ""
    patient_age: str = ""
    diagnosis: str = ""
    visit_date: str = ""
    doctor_notes: str = ""
    items: list[dict] = None  # [{medicine_name, specification, dosage, frequency, duration, quantity}]
    groups: list[dict] = None  # [{usage_method, frequency, duration, items: [...]}]


class PrescriptionRenderer:
    """用 QPainter 将处方数据绘制到打印机或 PDF"""

    # A5 尺寸 (毫米)
    PAGE_WIDTH_MM = 148
    PAGE_HEIGHT_MM = 210
    MARGIN_MM = 12  # 边距

    # 颜色
    COLOR_LINE = QColor(180, 180, 180)
    COLOR_TEXT = QColor(40, 40, 40)
    COLOR_TITLE = QColor(0, 80, 160)

    # 字体回退链 — 优先用微软雅黑，不行就宋体、黑体、Arial
    FONT_FAMILIES = ["Microsoft YaHei", "SimSun", "SimHei", "Arial", "sans-serif"]

    def __init__(self):
        self._mm_to_px = 1.0
        self._fonts = {}  # 缓存已创建的字体

    def _make_font(self, size: int, bold: bool = False) -> QFont:
        """创建字体（带回退链）"""
        key = (size, bold)
        if key in self._fonts:
            return self._fonts[key]

        font = QFont(self.FONT_FAMILIES[0], size)
        font.setBold(bold)
        # QFont 会自动回退相近字体，不用手动遍历
        self._fonts[key] = font

        # 记录实际解析到的字体族（需要绑定到 paint device 才准确）
        info = QFontInfo(font)
        logger.info(
            f"Font resolved: requested='{self.FONT_FAMILIES[0]}' "
            f"size={size} bold={bold} -> family='{info.family()}'"
        )

        return font

    def render(self, painter: QPainter, data: PrescriptionData):
        """绘制完整处方"""
        # 根据打印机分辨率计算毫米→像素转换
        dpi_x = painter.device().logicalDpiX()
        self._mm_to_px = dpi_x / 25.4

        painter.setRenderHint(QPainter.Antialiasing)

        mm = self._mm_to_px  # 简写

        # 页面矩形（像素坐标）
        page_rect = QRectF(0, 0, self.PAGE_WIDTH_MM * mm, self.PAGE_HEIGHT_MM * mm)
        margin = self.MARGIN_MM * mm
        content_rect = page_rect.adjusted(margin, margin, -margin, -margin)

        y = content_rect.top()

        # 1. 标题
        y = self._draw_title(painter, content_rect, y, data)

        # 2. 患者信息 + 诊断
        y = self._draw_info_block(painter, content_rect, y, data)

        # 3. 处方表格头
        y = self._draw_table_header(painter, content_rect, y)

        # 4. 处方明细（按组分批，每组下方印用法）
        y = self._draw_items(painter, content_rect, y, data)

        # 5. 分割线
        y += mm * 3
        painter.setPen(QPen(self.COLOR_LINE, 0.5, Qt.DashLine))
        painter.drawLine(
            QPointF(content_rect.left(), y),
            QPointF(content_rect.right(), y),
        )
        y += mm * 3

        # 6. 签名区
        y = self._draw_signature_area(painter, content_rect, y)

        # 7. 备注
        if data.doctor_notes:
            y += mm * 2
            painter.setPen(self.COLOR_TEXT)
            painter.setFont(self._make_font(9))
            painter.drawText(
                QRectF(content_rect.left(), y, content_rect.width(), mm * 8),
                Qt.AlignLeft | Qt.TextWordWrap,
                f"备注: {data.doctor_notes}",
            )

        # 8. 页脚
        self._draw_footer(painter, content_rect, data)

    # ── 各部分绘制 ─────────────────────────────────

    def _draw_title(self, painter, rect, y, data):
        mm = self._mm_to_px

        # 诊所名称
        painter.setPen(self.COLOR_TITLE)
        painter.setFont(self._make_font(20, bold=True))
        painter.drawText(
            QRectF(rect.left(), y, rect.width(), mm * 14),
            Qt.AlignCenter,
            data.clinic_name,
        )
        y += mm * 14

        # 处方编号 + 日期
        painter.setPen(self.COLOR_TEXT)
        painter.setFont(self._make_font(8))
        painter.drawText(
            QRectF(rect.left(), y, rect.width(), mm * 6),
            Qt.AlignCenter,
            f"编号: {data.prescription_no}    日期: {data.visit_date}",
        )
        y += mm * 8

        # 装饰横线
        painter.setPen(QPen(self.COLOR_TITLE, 1.5))
        painter.drawLine(
            QPointF(rect.left(), y),
            QPointF(rect.right(), y),
        )
        y += mm * 4

        return y

    def _draw_info_block(self, painter, rect, y, data):
        mm = self._mm_to_px
        painter.setFont(self._make_font(11))
        painter.setPen(self.COLOR_TEXT)

        info_text = (
            f"姓名: {data.patient_name}    "
            f"性别: {data.patient_gender}    "
            f"年龄: {data.patient_age}"
        )
        painter.drawText(
            QRectF(rect.left(), y, rect.width(), mm * 8),
            Qt.AlignLeft,
            info_text,
        )
        y += mm * 8

        # 诊断
        if data.diagnosis:
            painter.drawText(
                QRectF(rect.left(), y, rect.width(), mm * 8),
                Qt.AlignLeft,
                f"诊断: {data.diagnosis}",
            )
            y += mm * 8

        # Rp 标记
        painter.setFont(self._make_font(10, bold=True))
        painter.drawText(
            QRectF(rect.left(), y, mm * 15, mm * 7),
            Qt.AlignLeft | Qt.AlignVCenter,
            "Rp:",
        )
        y += mm * 7

        return y

    def _draw_table_header(self, painter, rect, y):
        mm = self._mm_to_px
        painter.setFont(self._make_font(9, bold=True))
        painter.setPen(self.COLOR_TEXT)

        # 表头列宽
        cols = [
            (rect.left(), mm * 8, "序号"),
            (rect.left() + mm * 8, mm * 40, "药品名称"),
            (rect.left() + mm * 48, mm * 20, "规格"),
            (rect.left() + mm * 68, mm * 15, "用量"),
            (rect.left() + mm * 83, mm * 15, "频次"),
            (rect.left() + mm * 98, mm * 12, "天数"),
            (rect.left() + mm * 110, mm * 10, "数量"),
        ]

        for x, w, text in cols:
            painter.drawText(
                QRectF(x, y, w, mm * 7),
                Qt.AlignLeft | Qt.AlignVCenter,
                text,
            )

        # 表头下划线
        painter.setPen(QPen(self.COLOR_LINE, 0.5))
        painter.drawLine(
            QPointF(rect.left(), y + mm * 7),
            QPointF(rect.right(), y + mm * 7),
        )

        return y + mm * 7 + mm * 2

    def _draw_items(self, painter, rect, y, data):
        mm = self._mm_to_px

        # 判断是否使用分组数据
        groups = data.groups
        have_groups = groups is not None and len(groups) > 0

        if not have_groups and (not data.items):
            painter.setFont(self._make_font(9))
            painter.setPen(self.COLOR_TEXT)
            painter.drawText(
                QRectF(rect.left() + mm * 8, y, rect.width(), mm * 7),
                Qt.AlignLeft,
                "（无处方明细）",
            )
            return y + mm * 9

        seq = 0  # 全局序号

        if have_groups:
            # ── 按组渲染 ──
            for gi, g in enumerate(groups):
                g_items = g.get("items", [])
                if not g_items:
                    continue

                # 组标题：用法信息
                usage_parts = []
                for k in ("usage_method", "frequency", "duration"):
                    v = g.get(k, "")
                    if v:
                        usage_parts.append(v)
                group_label = "    ".join(usage_parts) if usage_parts else f"（组{gi + 1}）"
                g_notes = g.get("notes", "")
                if g_notes:
                    group_label += f"    {g_notes}"

                painter.setFont(self._make_font(9, bold=True))
                painter.setPen(QColor(0, 80, 160))
                painter.drawText(
                    QRectF(rect.left(), y, rect.width(), mm * 7),
                    Qt.AlignLeft,
                    group_label,
                )
                y += mm * 7

                # 组内明细
                painter.setFont(self._make_font(9))
                painter.setPen(self.COLOR_TEXT)
                for item in g_items:
                    seq += 1
                    if y > self.PAGE_HEIGHT_MM * mm - self.MARGIN_MM * mm - mm * 15:
                        break

                    dosage_text = item.get("dosage", "")
                    qty_text = str(item.get("quantity", ""))
                    row_items = [
                        (rect.left(), mm * 8, str(seq)),
                        (rect.left() + mm * 8, mm * 40, item.get("medicine_name", "")),
                        (rect.left() + mm * 48, mm * 20, item.get("specification", "")),
                        (rect.left() + mm * 68, mm * 15, dosage_text),
                        (rect.left() + mm * 83, mm * 15, f"每次{dosage_text}" if dosage_text else ""),
                        (rect.left() + mm * 110, mm * 10, qty_text),
                    ]

                    line_height = mm * 7
                    for x, w, text in row_items:
                        painter.drawText(
                            QRectF(x, y, w, line_height),
                            Qt.AlignLeft | Qt.AlignVCenter,
                            text,
                        )
                    y += line_height

                # 组下方印用法完整说明
                if usage_parts:
                    painter.save()
                    painter.setFont(self._make_font(8))
                    painter.setPen(QColor(100, 100, 100))
                    painter.drawText(
                        QRectF(rect.left() + mm * 8, y, rect.width(), mm * 5),
                        Qt.AlignLeft,
                        f"用法：{'、'.join(usage_parts)}",
                    )
                    y += mm * 5
                    painter.restore()

                y += mm * 2
        else:
            # ── 无分组（旧数据兼容） ──
            painter.setFont(self._make_font(9))
            painter.setPen(self.COLOR_TEXT)
            for i, item in enumerate(data.items, 1):
                if y > self.PAGE_HEIGHT_MM * mm - self.MARGIN_MM * mm - mm * 15:
                    break

                row_items = [
                    (rect.left(), mm * 8, str(i)),
                    (rect.left() + mm * 8, mm * 40, item.get("medicine_name", "")),
                    (rect.left() + mm * 48, mm * 20, item.get("specification", "")),
                    (rect.left() + mm * 68, mm * 15, item.get("dosage", "")),
                    (rect.left() + mm * 83, mm * 15, item.get("frequency", "")),
                    (rect.left() + mm * 98, mm * 12, item.get("duration", "")),
                    (rect.left() + mm * 110, mm * 10, str(item.get("quantity", ""))),
                ]

                line_height = mm * 7
                for x, w, text in row_items:
                    painter.drawText(
                        QRectF(x, y, w, line_height),
                        Qt.AlignLeft | Qt.AlignVCenter,
                        text,
                    )
                y += line_height

                notes = item.get("notes", "")
                if notes:
                    painter.save()
                    painter.setFont(self._make_font(8))
                    painter.setPen(QColor(100, 100, 100))
                    painter.drawText(
                        QRectF(rect.left() + mm * 8, y, rect.width(), mm * 5),
                        Qt.AlignLeft,
                        f"  └ {notes}",
                    )
                    y += mm * 5
                    painter.restore()

        return y + mm * 2

    def _draw_signature_area(self, painter, rect, y):
        mm = self._mm_to_px
        painter.setFont(self._make_font(9))
        painter.setPen(self.COLOR_TEXT)

        sig_text = (
            f"医师签名: ___________    "
            f"调配: ___________    "
            f"核对: ___________"
        )
        painter.drawText(
            QRectF(rect.left(), y, rect.width(), mm * 8),
            Qt.AlignLeft,
            sig_text,
        )
        y += mm * 10

        return y

    def _draw_footer(self, painter, rect, data):
        mm = self._mm_to_px
        painter.setFont(self._make_font(7))
        painter.setPen(QColor(150, 150, 150))
        painter.drawText(
            QRectF(rect.left(), self.PAGE_HEIGHT_MM * mm - self.MARGIN_MM * mm - mm * 6, rect.width(), mm * 6),
            Qt.AlignCenter,
            "本处方仅限本诊所使用 | 请按医嘱用药，如有不适请及时复诊",
        )
