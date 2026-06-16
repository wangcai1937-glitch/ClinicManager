# 诊所管理系统

个体医生诊所管理软件，支持接诊日志管理、药品目录管理和处方打印。

## 功能

- **接诊日志管理**: 记录每次接诊的患者信息、诊断和处方，支持多维查询
- **药品目录管理**: 管理常用药品信息，支持药品选择
- **处方打印**: A5 格式处方笺打印，支持预览和 PDF 导出
- **数据导入导出**: CSV 格式导入导出，支持批量导入已有数据
- **自动备份**: 启动时自动备份，可随时手动备份和恢复

## 快速开始

### 安装依赖

```bash
pip install -r requirements.txt
```

### 启动

```bash
python main.py
```

### 回滚

```bash
python rollback.py          # 查看备份列表
python rollback.py 1        # 恢复到第 1 个备份
python rollback.py --latest # 恢复到最新备份
```

## 项目结构

```
ClinicManager/
├── main.py                  # 应用入口
├── rollback.py              # 回滚命令行工具
├── requirements.txt         # Python 依赖
├── version.txt              # 版本号
├── data/                    # 数据目录（自动创建）
│   ├── clinic.db           # SQLite 数据库文件
│   └── backups/            # 数据库备份
└── clinic/                  # 核心代码
    ├── database/            # 数据库层 (SQLAlchemy ORM)
    ├── services/            # 业务逻辑层
    ├── ui/                  # 界面层 (PySide6)
    ├── io_module/           # 导入导出
    ├── printing/            # 打印模块
    └── backup/              # 备份恢复
```

## 技术栈

- Python 3.10+
- PySide6 (Qt GUI)
- SQLAlchemy (ORM)
- SQLite (数据库)
