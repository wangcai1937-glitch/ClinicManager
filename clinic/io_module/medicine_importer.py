"""
药品目录导入导出引擎 — 支持 CSV 和 Excel (.xlsx/.xls)

职责：
  解析文件 → 标准化字段名 → 供 MedicineService.bulk_import 消费
"""

from pathlib import Path

from .csv_handler import CsvHandler


# 中文列名 → 系统字段名映射
COLUMN_MAP = {
    "药品名称": "name",
    "药品规格": "specification",
    "药品剂型": "dosage_form",
    "售卖单位": "unit",
    "药品分类": "category",
    "所属类别": "sub_category",
    "厂家/产地": "manufacturer",
    "售卖单价": "price",
    "进货单价": "purchase_price",
    "拆零单位": "unit_retail",
    "拆零售价": "price_retail",
    "批准文号": "approval_number",
    "条码": "barcode",
    "国家医保编码": "insurance_code",
    "国家医保名称": "generic_name",
    "通用药名": "generic_name",
    "通用名称": "generic_name",
    "医保分类": "insurance_category",
    "限价": "price_limit",
    "处方名称": "prescription_name",
}

EXPORT_COLUMNS = [
    ("药品编号", "id"),
    ("药品名称", "name"),
    ("药品规格", "specification"),
    ("药品剂型", "dosage_form"),
    ("药品分类", "category"),
    ("所属类别", "sub_category"),
    ("厂家/产地", "manufacturer"),
    ("售卖单位", "unit"),
    ("进货单价", "purchase_price"),
    ("售卖单价", "price"),
    ("拆零单位", "unit_retail"),
    ("拆零售价", "price_retail"),
    ("批准文号", "approval_number"),
    ("条码", "barcode"),
    ("国家医保编码", "insurance_code"),
    ("国家医保名称", "generic_name"),
    ("医保分类", "insurance_category"),
    ("限价", "price_limit"),
    ("处方名称", "prescription_name"),
]


class MedicineImportEngine:
    """药品目录导入导出引擎"""

    def __init__(self):
        self.csv_handler = CsvHandler(required_fields=["name"])

    # ── 文件解析 ──────────────────────────────────

    def parse_file(self, filepath: str) -> list[dict]:
        """解析文件为原始行字典列表（中文列名原样保留）"""
        ext = Path(filepath).suffix.lower()

        if ext == ".xls":
            return self._parse_xls(filepath)
        elif ext == ".xlsx":
            return self._parse_xlsx(filepath)
        else:
            return self.csv_handler.import_data(filepath)

    def _parse_xls(self, filepath: str) -> list[dict]:
        import xlrd
        wb = xlrd.open_workbook(filepath)
        ws = wb.sheet_by_index(0)
        headers = [str(ws.cell_value(0, c)).strip() for c in range(ws.ncols)]
        records = []
        for r in range(1, ws.nrows):
            row = {}
            for c in range(ws.ncols):
                val = ws.cell_value(r, c)
                row[headers[c]] = str(val).strip() if val else ""
            if any(row.values()):
                records.append(row)
        return records

    def _parse_xlsx(self, filepath: str) -> list[dict]:
        import openpyxl
        wb = openpyxl.load_workbook(filepath, read_only=True, data_only=True)
        ws = wb.active
        rows = list(ws.iter_rows(values_only=True))
        records = []
        if rows:
            headers = [str(c).strip() if c else f"col{i}" for i, c in enumerate(rows[0])]
            for row in rows[1:]:
                if not any(c is not None for c in row):
                    continue
                records.append(dict(zip(headers, [str(c or "").strip() for c in row])))
        wb.close()
        return records

    # ── 字段标准化 ────────────────────────────────

    @staticmethod
    def _parse_float(val: str) -> float:
        """安全解析金额（去除"元"后缀）"""
        try:
            return float((val or "0").replace("元", "").strip())
        except ValueError:
            return 0.0

    def normalize(self, raw_records: list[dict]) -> list[dict]:
        """将中文列名行记录标准化为 service.bulk_import 所需的字段名"""
        # price 族字段需要 _parse_float
        _MONEY_FIELDS = {"price", "purchase_price", "price_retail", "price_limit"}

        # 支持多列名回退的字段：尝试多个中文列名取第一个非空值
        _FALLBACK = {
            "name": ("药品名称", "name", "Name"),
            "generic_name": ("国家医保名称", "通用药名", "通用名称"),
        }

        records = []
        for row in raw_records:
            # 药品名回退查找
            name = ""
            for key in _FALLBACK["name"]:
                val = row.get(key, "")
                if val and val.strip():
                    name = val.strip()
                    break
            if not name:
                continue

            out = {}
            for cn_key, sys_key in COLUMN_MAP.items():
                if sys_key in _FALLBACK:
                    continue  # 回退字段单独处理
                raw = row.get(cn_key, "")
                if sys_key in _MONEY_FIELDS:
                    en_val = row.get(sys_key)  # 尝试英文列名回退
                    out[sys_key] = self._parse_float(raw or en_val or "0")
                else:
                    out[sys_key] = raw

            # 通用名称回退
            for key in _FALLBACK["generic_name"]:
                val = row.get(key, "")
                if val:
                    out["generic_name"] = val
                    break
            else:
                out["generic_name"] = ""

            out["name"] = name
            records.append(out)
        return records

    # ── 导出 ──────────────────────────────────────

    def export(self, records, filepath: str) -> str:
        """导出药品目录到 CSV"""
        from decimal import Decimal

        rows = []
        for m in records:
            row = {}
            for cn_header, field in EXPORT_COLUMNS:
                if field == "id":
                    row[cn_header] = str(m.id)
                else:
                    val = getattr(m, field, "")
                    if val is None:
                        val = ""
                    elif isinstance(val, (float, Decimal)):
                        val = f"{val:.2f}"
                    else:
                        val = str(val)
                    row[cn_header] = val
            rows.append(row)
        return self.csv_handler.export(rows, filepath)
