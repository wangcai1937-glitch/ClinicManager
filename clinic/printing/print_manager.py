"""
打印管理器 — 统一管理打印设置和操作

将 ConsultationLog 对象转换为 PrescriptionData，然后渲染打印
"""

from typing import Optional
from pathlib import Path

from PySide6.QtGui import QPainter, QPageSize, QPageLayout
from PySide6.QtCore import QMarginsF
from PySide6.QtPrintSupport import QPrinter, QPrintDialog, QPrintPreviewDialog

from ..database.models import ConsultationLog
from .prescription_renderer import PrescriptionRenderer, PrescriptionData


def create_a5_printer(margin_mm: float = 0) -> QPrinter:
    """创建统一配置的 A5 打印机对象（打印、预览、PDF 共享）

    Args:
        margin_mm: 页边距（毫米），默认 0（打印时由打印机控制），
                   PDF 导出建议传 12mm 让内容不贴边。
    """
    printer = QPrinter(QPrinter.HighResolution)
    printer.setPageLayout(QPageLayout(
        QPageSize(QPageSize.A5),
        QPageLayout.Portrait,
        QMarginsF(margin_mm, margin_mm, margin_mm, margin_mm),
        QPageLayout.Millimeter,
    ))
    return printer


class PrintManager:
    """处方打印管理器"""

    def __init__(self):
        self.renderer = PrescriptionRenderer()
        self._config = None  # 延迟加载

    @property
    def _clinic_name(self) -> str:
        if self._config is None:
            from ..config import ClinicConfig
            self._config = ClinicConfig()
        return self._config.clinic_name

    # ── 数据转换 ──────────────────────────────────

    def _to_prescription_data(self, log: ConsultationLog) -> PrescriptionData:
        """将接诊日志转换为处方数据（含用药方案组）"""
        items = []
        groups = None

        # 优先从组构建数据
        if hasattr(log, 'prescription_groups') and log.prescription_groups:
            groups = []
            for pg in log.prescription_groups:
                g_items = []
                for item in pg.items:
                    if item is None:
                        continue
                    g_items.append({
                        "medicine_name": (item.medicine_name or ""),
                        "specification": (item.specification or ""),
                        "dosage": (item.dosage or ""),
                        "quantity": (item.quantity or ""),
                        "notes": (item.notes or ""),
                    })
                    # 同时加入平面列表（show all 回退）
                    items.append(g_items[-1])
                groups.append({
                    "usage_method": (pg.usage_method or ""),
                    "frequency": (pg.frequency or ""),
                    "duration": (pg.duration or ""),
                    "notes": (pg.notes or ""),
                    "items": g_items,
                })
        else:
            # 旧数据兼容：平面列表
            if log.prescription_items:
                for item in log.prescription_items:
                    if item is None:
                        continue
                    items.append({
                        "medicine_name": (item.medicine_name or ""),
                        "specification": (item.specification or ""),
                        "dosage": (item.dosage or ""),
                        "frequency": (item.frequency or ""),
                        "duration": (item.duration or ""),
                        "quantity": (item.quantity or ""),
                        "notes": (item.notes or ""),
                    })

        # 计算年龄：优先从出生年份粗算，忽略 log.patient_age（如"74岁9月"）
        age = ""
        if log.patient_birth:
            try:
                from datetime import date
                parts = str(log.patient_birth).split("-")
                birth_year = int(parts[0])
                age = str(date.today().year - birth_year)
            except (ValueError, IndexError, TypeError):
                pass

        return PrescriptionData(
            clinic_name=self._clinic_name,
            prescription_no=f"P{log.id:08d}" if log.id else "",
            patient_name=(log.patient_name or ""),
            patient_gender=(log.patient_gender or ""),
            patient_age=age,
            diagnosis=(log.diagnosis or ""),
            visit_date=log.visit_date.strftime("%Y-%m-%d") if log.visit_date else "",
            doctor_notes=(log.doctor_notes or ""),
            items=items,
            groups=groups,
        )

    # ── 打印 ──────────────────────────────────────

    def print_prescription(self, log: ConsultationLog, parent=None):
        """打印处方 — 弹出打印对话框"""
        data = self._to_prescription_data(log)
        printer = self._create_printer()

        dialog = QPrintDialog(printer, parent)
        if dialog.exec() != QPrintDialog.Accepted:
            return

        painter = QPainter(printer)
        self.renderer.render(painter, data)
        painter.end()

    def preview_prescription(self, log: ConsultationLog, parent=None):
        """打印预览"""
        data = self._to_prescription_data(log)
        printer = self._create_printer()

        preview = QPrintPreviewDialog(printer, parent)
        preview.paintRequested.connect(
            # paintRequested 信号传递的是 QPrinter，先包装为 QPainter
            lambda pr: self.renderer.render(QPainter(pr), data)
        )
        preview.exec()

    # ── PDF 导出 ──────────────────────────────────

    def save_as_pdf(self, log: ConsultationLog, filepath: str = "") -> str:
        """将处方另存为 PDF，返回文件路径"""
        if not filepath:
            filepath = f"处方_{log.id}_{log.patient_name}.pdf"

        data = self._to_prescription_data(log)
        printer = create_a5_printer(margin_mm=12)
        printer.setOutputFormat(QPrinter.PdfFormat)
        printer.setOutputFileName(filepath)

        painter = QPainter(printer)
        self.renderer.render(painter, data)
        painter.end()

        return filepath

    # ── 工具 ──────────────────────────────────────

    def _create_printer(self) -> QPrinter:
        """创建配置好的打印机对象（A5 纸张）—— 委托给模块级函数"""
        return create_a5_printer()

    # ── HTML 导出（最可靠的回退方案） ───────────────

    def generate_html(self, log: ConsultationLog) -> str:
        """生成处方的 HTML 字符串，可作为 .html 保存或在浏览器打印"""
        data = self._to_prescription_data(log)

        items_html = ""
        have_groups = data.groups and len(data.groups) > 0

        if have_groups:
            seq = 0
            for gi, g in enumerate(data.groups):
                g_items = g.get("items", [])
                if not g_items:
                    continue
                # 组标题
                usage_parts = []
                for k in ("usage_method", "frequency", "duration"):
                    v = g.get(k, "")
                    if v:
                        usage_parts.append(v)
                group_label = "、".join(usage_parts) if usage_parts else f"组{gi + 1}"
                g_notes = g.get("notes", "")
                if g_notes:
                    group_label += f"（{g_notes}）"
                items_html += f'<div class="group-header" style="margin-top:10px; font-weight:bold; color:#003366;">📋 {group_label}</div>'
                items_html += """<table class="items"><thead><tr>
                    <th>序号</th><th>药品名称</th><th>规格</th><th>每次用量</th><th>数量</th>
                </tr></thead><tbody>"""
                for item in g_items:
                    seq += 1
                    dosage = item.get('dosage', '')
                    items_html += (
                        f"<tr>"
                        f"<td>{seq}</td>"
                        f"<td>{item.get('medicine_name', '')}</td>"
                        f"<td>{item.get('specification', '')}</td>"
                        f"<td>{dosage}</td>"
                        f"<td>{item.get('quantity', '')}</td>"
                        f"</tr>"
                    )
                    notes = item.get("notes", "")
                    if notes:
                        items_html += f'<tr class="notes-row"><td colspan="5" style="color:#666; font-size:12px;">  &#9492; {notes}</td></tr>'
                items_html += "</tbody></table>"
                # 组下方印用法
                if usage_parts:
                    items_html += f'<div class="group-usage" style="color:#666; font-size:12px; margin-bottom:4px;">用法：{"、".join(usage_parts)}</div>'
        elif data.items:
            items_html = """<table class="items">
            <thead><tr>
                <th>序号</th><th>药品名称</th><th>规格</th><th>用量</th><th>频次</th><th>天数</th><th>数量</th>
            </tr></thead><tbody>"""
            for i, item in enumerate(data.items, 1):
                items_html += (
                    f"<tr>"
                    f"<td>{i}</td>"
                    f"<td>{item.get('medicine_name', '')}</td>"
                    f"<td>{item.get('specification', '')}</td>"
                    f"<td>{item.get('dosage', '')}</td>"
                    f"<td>{item.get('frequency', '')}</td>"
                    f"<td>{item.get('duration', '')}</td>"
                    f"<td>{item.get('quantity', '')}</td>"
                    f"</tr>"
                )
                notes = item.get("notes", "")
                if notes:
                    items_html += f'<tr class="notes-row"><td colspan="7" style="color:#666; font-size:12px;">  &#9492; {notes}</td></tr>'
            items_html += "</tbody></table>"
        else:
            items_html = '<p style="color:#999;">（无处方明细）</p>'

        html = f"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="UTF-8">
<title>处方 - {data.patient_name}</title>
<style>
    @page {{ size: A5; margin: 12mm; }}
    body {{ font-family: "Microsoft YaHei", "SimSun", "SimHei", "Arial", sans-serif; font-size: 14px; color: #222; }}
    .container {{ max-width: 148mm; margin: 0 auto; }}
    h1 {{ color: #003366; text-align: center; font-size: 22px; margin-bottom: 4px; }}
    .meta {{ text-align: center; font-size: 12px; color: #555; margin-bottom: 8px; }}
    hr {{ border: none; border-top: 2px solid #003366; }}
    .info {{ font-size: 15px; margin: 12px 0; }}
    .rp {{ font-weight: bold; font-size: 14px; margin: 8px 0 4px; }}
    table.items {{ width: 100%; border-collapse: collapse; font-size: 13px; }}
    table.items th {{ background: #f0f4f8; border-bottom: 1px solid #ccc; padding: 4px 2px; text-align: left; font-size: 12px; }}
    table.items td {{ border-bottom: 1px solid #eee; padding: 3px 2px; }}
    .notes-row td {{ padding: 0 2px 4px 2px; }}
    .signature {{ margin-top: 20px; font-size: 13px; }}
    .footer {{ text-align: center; font-size: 10px; color: #999; margin-top: 24px; }}
</style>
</head>
<body>
<div class="container">
    <h1>{data.clinic_name}</h1>
    <div class="meta">编号: {data.prescription_no} &nbsp;&nbsp; 日期: {data.visit_date}</div>
    <hr>
    <div class="info">
        姓名: {data.patient_name} &nbsp;&nbsp;
        性别: {data.patient_gender} &nbsp;&nbsp;
        年龄: {data.patient_age}
    </div>"""
        if data.diagnosis:
            html += f'<div class="info">诊断: {data.diagnosis}</div>'

        html += f"""
    <div class="rp">Rp:</div>
    {items_html}
    <div class="signature">
        医师签名: ___________ &nbsp;&nbsp;
        调配: ___________ &nbsp;&nbsp;
        核对: ___________
    </div>"""
        if data.doctor_notes:
            html += f'<div style="margin-top:8px; font-size:13px;"><strong>备注:</strong> {data.doctor_notes}</div>'

        html += f"""
    <div class="footer">本处方仅限本诊所使用 | 请按医嘱用药，如有不适请及时复诊</div>
</div>
</body>
</html>"""

        return html
