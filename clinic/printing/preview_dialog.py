"""
处方打印预览 — 使用 QPrintPreviewDialog 实现
"""

from pathlib import Path

from PySide6.QtWidgets import (
    QDialog, QVBoxLayout, QHBoxLayout, QPushButton,
    QFileDialog, QMessageBox,
)
from PySide6.QtPrintSupport import QPrinter, QPrintPreviewDialog, QPrintDialog
from PySide6.QtGui import QPageSize, QPageLayout, QPainter
from PySide6.QtCore import QMarginsF

from ..database.models import ConsultationLog
from .print_manager import PrintManager, create_a5_printer


class PrescriptionPreviewDialog(QDialog):
    """处方打印预览对话框"""

    def __init__(self, log: ConsultationLog, parent=None):
        super().__init__(parent)
        self.log = log
        self.print_mgr = PrintManager()
        self.setWindowTitle(f"处方预览 - {log.patient_name}")
        self.setMinimumSize(500, 400)

        self._setup_ui()

    def _setup_ui(self):
        layout = QVBoxLayout(self)

        # 操作按钮
        btn_layout = QHBoxLayout()

        preview_btn = QPushButton("👁 预览处方")
        preview_btn.clicked.connect(self._show_preview)
        btn_layout.addWidget(preview_btn)

        print_btn = QPushButton("🖨 打印")
        print_btn.clicked.connect(self._do_print)
        btn_layout.addWidget(print_btn)

        pdf_btn = QPushButton("📄 另存为 PDF")
        pdf_btn.clicked.connect(self._save_pdf)
        btn_layout.addWidget(pdf_btn)

        html_btn = QPushButton("🌐 导出为 HTML")
        html_btn.clicked.connect(self._save_html)
        btn_layout.addWidget(html_btn)

        btn_layout.addStretch()

        close_btn = QPushButton("关闭")
        close_btn.clicked.connect(self.accept)
        btn_layout.addWidget(close_btn)

        layout.addLayout(btn_layout)

        # 提示信息
        info = (
            f"处方编号: P{self.log.id:08d}\n"
            f"患者: {self.log.patient_name}\n"
            f"日期: {self.log.visit_date}\n"
            f"处方药品: {len(self.log.prescription_items)} 种\n\n"
            f"点击「预览处方」查看打印效果\n"
            f"点击「打印」直接打印到打印机\n"
            f"点击「另存为 PDF」保存为文件\n"
            f"点击「导出为 HTML」保存为网页（最可靠的回退方案）"
        )
        from PySide6.QtWidgets import QLabel
        info_label = QLabel(info)
        info_label.setStyleSheet("font-size: 14px; padding: 20px; background: #f9f9f9; border-radius: 6px;")
        layout.addWidget(info_label)

        layout.addStretch()

    def _show_preview(self):
        """打开系统打印预览对话框"""
        try:
            data = self.print_mgr._to_prescription_data(self.log)
            printer = create_a5_printer()

            preview = QPrintPreviewDialog(printer, self)
            preview.paintRequested.connect(
                # paintRequested 信号传递的是 QPrinter，需要先包装为 QPainter
                lambda pr: self.print_mgr.renderer.render(QPainter(pr), data)
            )
            preview.exec()
        except ImportError as e:
            QMessageBox.warning(
                self, "预览失败",
                f"打印预览模块不可用:\n{str(e)}\n\n"
                f"请尝试「导出为 HTML」方式，在浏览器中查看和打印。",
            )
        except RuntimeError as e:
            QMessageBox.warning(
                self, "预览失败",
                f"打印预览运行时错误（可能缺少打印机驱动）:\n{str(e)}\n\n"
                f"请尝试「导出为 HTML」方式，在浏览器中查看和打印。",
            )
        except Exception as e:
            QMessageBox.warning(
                self, "预览失败",
                f"无法打开打印预览:\n{str(e)}\n\n"
                f"请尝试「另存为 PDF」或「导出为 HTML」方式。",
            )

    def _do_print(self):
        """直接打印"""
        try:
            self.print_mgr.print_prescription(self.log, self)
        except ImportError as e:
            QMessageBox.warning(
                self, "打印失败",
                f"打印模块不可用:\n{str(e)}\n\n"
                f"请尝试「导出为 HTML」然后在浏览器中打印。",
            )
        except RuntimeError as e:
            QMessageBox.warning(
                self, "打印失败",
                f"打印运行时错误（可能缺少打印机驱动或未安装打印机）:\n{str(e)}\n\n"
                f"请尝试「导出为 HTML」然后在浏览器中打印。",
            )
        except Exception as e:
            QMessageBox.warning(
                self, "打印失败",
                f"打印出错:\n{str(e)}\n\n"
                f"请尝试「导出为 HTML」然后在浏览器中打印。",
            )

    def _save_pdf(self):
        """另存为 PDF"""
        default_name = f"处方_{self.log.patient_name}_{self.log.visit_date}.pdf"
        filepath, _ = QFileDialog.getSaveFileName(
            self, "另存为 PDF", default_name, "PDF 文件 (*.pdf)",
        )
        if filepath:
            try:
                self.print_mgr.save_as_pdf(self.log, filepath)
                QMessageBox.information(self, "导出成功", f"处方已保存到:\n{filepath}")
            except ImportError as e:
                QMessageBox.warning(
                    self, "导出失败",
                    f"PDF 导出模块不可用:\n{str(e)}\n\n"
                    f"请尝试「导出为 HTML」方式。",
                )
            except PermissionError as e:
                QMessageBox.warning(
                    self, "导出失败",
                    f"无法写入文件（权限不足）:\n{str(e)}\n\n"
                    f"请尝试保存到其他位置，或使用「导出为 HTML」方式。",
                )
            except Exception as e:
                QMessageBox.warning(
                    self, "导出失败",
                    f"PDF 导出出错:\n{str(e)}\n\n"
                    f"请尝试「导出为 HTML」方式。",
                )

    def _save_html(self):
        """另存为 HTML — 最可靠的回退方案"""
        default_name = f"处方_{self.log.patient_name}_{self.log.visit_date}.html"
        filepath, _ = QFileDialog.getSaveFileName(
            self, "导出为 HTML", default_name, "HTML 文件 (*.html *.htm)",
        )
        if filepath:
            try:
                html = self.print_mgr.generate_html(self.log)
                with open(filepath, "w", encoding="utf-8") as f:
                    f.write(html)
                QMessageBox.information(
                    self, "导出成功",
                    f"处方已保存为 HTML 文件:\n{filepath}\n\n"
                    f"用浏览器打开即可查看和打印。",
                )
            except PermissionError as e:
                QMessageBox.warning(
                    self, "导出失败",
                    f"无法写入文件（权限不足）:\n{str(e)}\n\n"
                    f"请尝试保存到其他位置。",
                )
            except Exception as e:
                QMessageBox.warning(
                    self, "导出失败",
                    f"HTML 导出出错:\n{str(e)}",
                )
