"""
导入导出抽象基类

所有格式处理器（CSV/Excel/JSON）统一实现此接口
"""

from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import Any


@dataclass
class ImportResult:
    """导入结果"""
    total: int = 0          # 总记录数
    success: int = 0        # 成功数
    skipped: int = 0        # 跳过数（重复数据）
    errors: list[str] = None  # 错误信息列表

    def __post_init__(self):
        if self.errors is None:
            self.errors = []


class ImportExportBase(ABC):
    """导入导出基类"""

    @abstractmethod
    def export(self, records: list[dict], filepath: str) -> str:
        """导出数据到文件，返回文件路径"""
        ...

    @abstractmethod
    def import_data(self, filepath: str) -> list[dict]:
        """从文件导入数据，返回字典列表"""
        ...

    @abstractmethod
    def validate(self, row: dict) -> list[str]:
        """校验单行数据，返回错误信息列表（空列表表示通过）"""
        ...
