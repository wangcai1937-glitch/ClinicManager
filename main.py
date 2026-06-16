"""
诊所管理系统 — 应用入口

用法:
    python main.py              # 正常启动
    python main.py --reset      # 重建数据库（危险！）
"""

import sys
import argparse
import traceback
import logging
from pathlib import Path

from PySide6.QtWidgets import QApplication
from PySide6.QtCore import qInstallMessageHandler, QtMsgType

from clinic.database.engine import init_db, DB_PATH
from clinic.config import ClinicConfig
from clinic.ui.main_window import MainWindow
from clinic.ui.style_manager import UiStyleManager


def parse_args():
    parser = argparse.ArgumentParser(description="诊所管理系统")
    parser.add_argument(
        "--reset", action="store_true",
        help="重置数据库（删除现有数据并重建）"
    )
    return parser.parse_args()


def get_version() -> str:
    """从 version.txt 读取版本号，文件不存在则返回默认值"""
    version_file = Path(__file__).parent / "version.txt"
    try:
        return version_file.read_text(encoding="utf-8").strip()
    except (FileNotFoundError, OSError):
        return "1.0.0"


# ── 全局异常钩子 ──────────────────────────────────

def _excepthook(exc_type, exc_value, exc_tb):
    """未捕获异常的全局钩子：记录日志后弹出提示框，防止静默崩溃"""
    logger = logging.getLogger(__name__)
    logger.critical("未捕获的异常", exc_info=(exc_type, exc_value, exc_tb))

    from PySide6.QtWidgets import QMessageBox
    tb_text = "".join(traceback.format_exception(exc_type, exc_value, exc_tb))
    QMessageBox.critical(
        None, "程序错误",
        f"发生了未预期的错误：\n{exc_value}\n\n"
        f"详细信息已记录到日志。\n\n{tb_text[-500:]}"  # 显示末尾 500 字符
    )


def _qt_message_handler(mode, context, message):
    """Qt 消息处理器 — 将 Qt 的调试/警告/错误输出到 Python logging"""
    logger = logging.getLogger("qt")
    if mode == QtMsgType.QtDebugMsg:
        logger.debug(message)
    elif mode in (QtMsgType.QtWarningMsg, QtMsgType.QtInfoMsg):
        logger.warning(message)
    elif mode == QtMsgType.QtCriticalMsg:
        logger.critical(message)
    elif mode == QtMsgType.QtFatalMsg:
        logger.fatal(message)


def main():
    # 安装全局异常钩子
    sys.excepthook = _excepthook
    qInstallMessageHandler(_qt_message_handler)

    args = parse_args()
    config = ClinicConfig()

    # ── 数据库初始化 ──
    if args.reset:
        reply = input("[!] 这将删除所有数据！确定？(yes/no): ")
        if reply.lower() == "yes":
            if DB_PATH.exists():
                DB_PATH.unlink()
            print("数据库已重置")
        else:
            print("已取消")
            return

    # 初始化数据库（创建表）
    init_db()
    print(f"[OK] 数据库就绪: {DB_PATH}")

    # ── 启动应用 ──
    app = QApplication(sys.argv)
    app.setApplicationName(config.app_title)
    app.setOrganizationName("ClinicManager")

    # 使用 UiStyleManager 统一管理样式
    style_mgr = UiStyleManager()
    app.setFont(style_mgr.get_font())
    app.setStyle("Fusion")
    app.setStyleSheet(style_mgr.global_stylesheet())

    window = MainWindow(version=get_version())
    window.show()

    sys.exit(app.exec())


if __name__ == "__main__":
    main()
