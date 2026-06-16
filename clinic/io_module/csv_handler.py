"""
CSV 文件导入导出处理器

支持 UTF-8 BOM 编码（兼容 Excel 打开中文不乱码）
"""

import csv
import os
from pathlib import Path

from .base import ImportExportBase, ImportResult


class CsvHandler(ImportExportBase):
    """CSV 格式的导入导出"""

    def __init__(self, required_fields: list[str] = None):
        self.required_fields = required_fields or []

    # ── 导出 ──────────────────────────────────────

    def export(self, records: list[dict], filepath: str) -> str:
        """导出到 CSV 文件"""
        if not records:
            raise ValueError("没有数据可导出")

        path = Path(filepath)
        path.parent.mkdir(parents=True, exist_ok=True)

        fieldnames = list(records[0].keys())
        with open(path, "w", newline="", encoding="utf-8-sig") as f:
            writer = csv.DictWriter(f, fieldnames=fieldnames)
            writer.writeheader()
            writer.writerows(records)

        return str(path)

    # ── 导入 ──────────────────────────────────────

    def import_data(self, filepath: str) -> list[dict]:
        """从 CSV 文件导入"""
        path = Path(filepath)
        if not path.exists():
            raise FileNotFoundError(f"文件不存在: {filepath}")

        with open(path, "r", encoding="utf-8-sig") as f:
            reader = csv.DictReader(f)
            records = list(reader)

        return records

    # ── 校验 ──────────────────────────────────────

    def validate(self, row: dict) -> list[str]:
        """校验必填字段"""
        errors = []
        for field in self.required_fields:
            if field not in row or not row[field].strip():
                errors.append(f"缺少必填字段: {field}")
        return errors

    def validate_all(self, records: list[dict]) -> ImportResult:
        """批量校验"""
        result = ImportResult(total=len(records))
        for row in records:
            errors = self.validate(row)
            if errors:
                result.errors.extend(errors)
            else:
                result.success += 1
        return result
