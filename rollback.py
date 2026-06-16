"""
数据库回滚脚本 — 命令行方式从备份恢复

用法:
    python rollback.py                      # 列出所有备份
    python rollback.py <编号>               # 恢复到指定备份
    python rollback.py --latest             # 恢复到最新备份

注意:
    执行回滚前请确保应用已关闭
"""

import sys
from pathlib import Path

# 确保能找到 clinic 包
sys.path.insert(0, str(Path(__file__).parent))

from clinic.backup.backup_manager import BackupManager
from clinic.database.engine import DB_PATH


def main():
    backup_mgr = BackupManager()

    if not DB_PATH.exists():
        print("⚠ 数据库文件不存在，无需恢复")
        return

    backups = backup_mgr.list_backups()

    if not backups:
        print("没有可用的备份")
        return

    # ── 列出备份 ──
    if len(sys.argv) == 1:
        print(f"当前数据库: {DB_PATH}")
        print(f"数据库大小: {DB_PATH.stat().st_size // 1024} KB")
        print(f"\n可用的备份 (共 {len(backups)} 个):")
        print(f"  {'#':>3}  {'时间':<20} {'标签':<15} {'大小':<8}")
        print(f"  {'─'*3}  {'─'*20} {'─'*15} {'─'*8}")
        for i, b in enumerate(backups, 1):
            print(
                f"  {i:>3}  "
                f"{b['timestamp'].strftime('%Y-%m-%d %H:%M:%S'):<20} "
                f"{b['label']:<15} "
                f"{b['size_kb']:>4} KB"
            )
        print(f"\n用法: python rollback.py <编号>")
        print(f"      python rollback.py --latest")
        return

    # ── 选择备份 ──
    if sys.argv[1] == "--latest":
        backup = backups[0]
    else:
        try:
            idx = int(sys.argv[1]) - 1
            backup = backups[idx]
        except (ValueError, IndexError):
            print(f"错误: 无效的编号 '{sys.argv[1]}'")
            sys.exit(1)

    # ── 确认 ──
    print(f"\n将恢复到以下备份:")
    print(f"  时间: {backup['timestamp'].strftime('%Y-%m-%d %H:%M:%S')}")
    print(f"  标签: {backup['label']}")
    print(f"  文件: {backup['filename']}")
    print(f"  大小: {backup['size_kb']} KB")
    print()

    # 检查应用是否可能正在运行
    print("⚠ 请确保诊所管理系统已关闭！")
    confirm = input("确认恢复？(yes/no): ")
    if confirm.lower() != "yes":
        print("已取消")
        return

    try:
        result = backup_mgr.restore(backup["path"])
        print(f"✓ 恢复成功！数据库已替换为: {backup['filename']}")
        print(f"  重新启动应用即可生效")
    except Exception as e:
        print(f"✗ 恢复失败: {e}")
        sys.exit(1)


if __name__ == "__main__":
    main()
