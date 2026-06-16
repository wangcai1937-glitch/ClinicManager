"""
历史病历操作确认框 — QMessageBox 封装

对外暴露一个函数：
  confirm_guard(parent, title, body, *, yes_text, no_text) → bool
"""

from PySide6.QtWidgets import QMessageBox


def confirm_guard(
    parent,
    title: str,
    body: str,
    *,
    yes_text: str = "是",
    no_text: str = "否",
) -> bool:
    """弹出确认框，默认按钮为「否」，返回 True=用户确认继续"""
    msg = QMessageBox(QMessageBox.Warning, title, body, parent=parent)
    msg.setDefaultButton(QMessageBox.No)

    # 自定义按钮文本
    yes_btn = msg.addButton(yes_text, QMessageBox.YesRole)
    no_btn = msg.addButton(no_text, QMessageBox.NoRole)
    msg.setDefaultButton(no_btn)

    msg.exec()
    return msg.clickedButton() == yes_btn
