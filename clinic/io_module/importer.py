"""
数据导入引擎 — 支持 CSV 和 Excel (.xlsx) 格式

导入流程：
  用户选择文件 → 检测格式 → 解析 → 列名映射 → 预览 → 确认 → 写入数据库

关键设计：
  - 保留 Excel 中所有原始字段（不丢失任何列）
  - 西/成药、中药 同时存原文 + 解析为处方明细
  - 每个药品名自动匹配药品目录，匹配到的自动填入价格
"""

import logging
from pathlib import Path
from datetime import date

from .csv_handler import CsvHandler
from .base import ImportResult
from ..utils import parse_date, safe_float, generate_import_consultation_id

logger = logging.getLogger(__name__)


# ── 门诊日志完整字段映射 ─────────────────────────
# 你的 Excel 格式: 15 列，全部保留
CLINIC_LOG_FIELD_MAP = {
    "就诊时间": "visit_date",
    "患者姓名": "patient_name",
    "患者性别": "patient_gender",
    "患者年龄": "patient_age",
    "患者身份证": "patient_id_number",
    "患者联系电话": "patient_phone",
    "患者联系地址": "patient_address",
    "就诊医生": "doctor_name",
    "初/复诊": "visit_type",
    "诊断": "diagnosis",
    "西/成药": "western_medicine_raw",
    "中药": "chinese_medicine_raw",
    "检查检验": "exam_items",
    "处置项目": "treatment_items",
    "附加费": "extra_fee",
    "门诊费": "consultation_fee",
}

# 导出时中文列名
EXPORT_HEADERS = [
    ("就诊时间", "visit_date"),
    ("患者姓名", "patient_name"),
    ("患者性别", "patient_gender"),
    ("患者年龄", "patient_age"),
    ("患者身份证", "patient_id_number"),
    ("患者联系电话", "patient_phone"),
    ("患者联系地址", "patient_address"),
    ("就诊医生", "doctor_name"),
    ("初/复诊", "visit_type"),
    ("诊断", "diagnosis"),
    ("西/成药", "western_medicine_raw"),
    ("中药", "chinese_medicine_raw"),
    ("检查检验", "exam_items"),
    ("处置项目", "treatment_items"),
    ("附加费", "extra_fee"),
    ("处方明细", "_rx_summary"),
    ("门诊费", "consultation_fee"),
    ("总金额", "total_amount"),
]


class ImportEngine:
    """数据导入引擎"""

    def __init__(self):
        self.csv_handler = CsvHandler(required_fields=["patient_name"])

    # ── 解析文件 ──────────────────────────────────

    def _parse_file(self, filepath: str) -> list[dict]:
        ext = Path(filepath).suffix.lower()
        if ext == ".csv":
            return self.csv_handler.import_data(filepath)
        elif ext == ".xlsx":
            return self._parse_xlsx(filepath)
        else:
            raise ValueError(f"不支持的文件格式: {ext}（请使用 CSV 或 .xlsx）")

    def _parse_xlsx(self, filepath: str) -> list[dict]:
        import openpyxl
        wb = openpyxl.load_workbook(filepath, read_only=True, data_only=True)
        ws = wb.active
        rows = list(ws.iter_rows(values_only=True))
        if not rows:
            return []

        headers = [str(h).strip() if h else f"col_{i}" for i, h in enumerate(rows[0])]
        records = []
        for row in rows[1:]:
            if not any(cell is not None for cell in row):
                continue
            record = {}
            for i, val in enumerate(row):
                if i < len(headers):
                    if hasattr(val, 'strftime'):
                        val = val.strftime("%Y-%m-%d")
                    elif val is None:
                        val = ""
                    else:
                        val = str(val).strip()
                    record[headers[i]] = val
            records.append(record)
        wb.close()
        return records

    # ── 列名映射 ──────────────────────────────────

    def _apply_field_map(self, records: list[dict], field_map: dict) -> list[dict]:
        """将外部列名映射到系统字段名，未映射的原始字段也保留"""
        mapped = []
        for row in records:
            m = {}
            for ext_col, sys_col in field_map.items():
                val = row.get(ext_col, "")
                if val:
                    m[sys_col] = val
            # 保留未映射的原始列（如额外自定义字段）
            for k, v in row.items():
                if k not in field_map:
                    m[k] = v
            mapped.append(m)
        return mapped

    # ── 解析处方明细 ──────────────────────────────

    def _parse_prescription_items(self, row: dict) -> list[dict]:
        """从西/成药、中药列解析处方明细（逗号分隔 → 多条明细）"""
        items = []
        for raw_field in ("western_medicine_raw", "chinese_medicine_raw"):
            raw = row.get(raw_field, "")
            if raw:
                names = [n.strip() for n in raw.replace("，", ",").split(",") if n.strip()]
                for name in names:
                    items.append({"medicine_name": name})
        return items

    # ── 计算总金额 ────────────────────────────────

    def _calc_total(self, consultation_fee: float, items: list[dict]) -> float:
        med_total = sum(
            (item.get("unit_price") or 0) * (item.get("quantity") or 1)
            for item in items
        )
        return consultation_fee + med_total

    # ── 预览 ──────────────────────────────────────

    def preview(self, filepath: str) -> dict:
        records = self._parse_file(filepath)
        return {
            "total": len(records),
            "columns": list(records[0].keys()) if records else [],
            "sample": records[:5],
        }

    # ── 批量导入（性能优化版） ────────────────────

    def import_consultations(
        self,
        filepath: str,
        field_map: dict = None,
        on_progress: callable = None,
    ) -> ImportResult:
        """高速导入接诊日志

        优化策略：
        1. 药品目录一次性加载到内存 dict（1 次查询替代 N 次）
        2. 每 500 行批量 COMMIT 一次（替代逐行 COMMIT）
        3. 使用频率累计后在最后一次性更新
        4. 使用 savepoint 单行隔离：失败仅回滚当前行
        """
        from ..database.engine import engine, get_session, close_session
        from ..database.models import ConsultationLog, PrescriptionItem, Medicine
        from ..config import ClinicConfig
        from sqlalchemy import select, update

        config = ClinicConfig()
        field_map = field_map or CLINIC_LOG_FIELD_MAP

        # ── 1. 一次性加载药品目录到内存 ─────────────
        session = get_session()
        try:
            all_meds = {m.name.lower(): m for m in session.execute(select(Medicine)).scalars().all()}
        finally:
            close_session()

        # ── 2. 解析文件 ─────────────────────────────
        raw_records = self._parse_file(filepath)
        mapped = self._apply_field_map(raw_records, field_map)

        # ── 3. 加载已有数据指纹（去重 + display_id 碰撞检测） ──
        session = get_session()
        try:
            existing = set()
            existing_display_ids = set()
            for row in session.execute(
                select(ConsultationLog.patient_name, ConsultationLog.visit_date, ConsultationLog.display_id)
            ).all():
                dt = row.visit_date
                key = (row.patient_name.strip(), dt.strftime("%Y-%m-%d") if hasattr(dt, 'strftime') else str(dt).strip())
                existing.add(key)
                if row.display_id:
                    existing_display_ids.add(row.display_id)
        finally:
            close_session()

        result = ImportResult(total=len(mapped))
        usage_counter = {}  # {medicine_name_lower: count}
        BATCH_SIZE = 500
        pending_success = 0
        canceled = False

        # ── 4. 批量写入（单 session + savepoint 隔离） ──
        session = get_session()
        try:
            for i, row in enumerate(mapped):
                errors = self._validate_row(row)

                # 去重检测：同一患者 + 同一日期 → 跳过
                dup_key = (row.get("patient_name", "").strip(), row.get("visit_date", "").strip())
                if dup_key in existing:
                    result.skipped += 1
                    continue
                if errors:
                    result.errors.append(f"第 {i+1} 行: {'; '.join(errors)}")
                    continue

                if on_progress:
                    if on_progress(i + 1, len(mapped)) is False:
                        canceled = True
                        break

                # 使用 savepoint 包裹单行操作：失败仅回滚当前行
                try:
                    with session.begin_nested():
                        items = self._parse_prescription_items(row)

                        med_total = 0.0
                        for item in items:
                            name_lower = item["medicine_name"].lower().strip()
                            med = all_meds.get(name_lower)
                            if med:
                                item["unit_price"] = float(med.price or 0)
                                usage_counter[name_lower] = usage_counter.get(name_lower, 0) + 1
                            else:
                                item["unit_price"] = 0.0
                            med_total += (item["unit_price"] or 0) * (item.get("quantity") or 1)

                        consultation_fee = safe_float(row.get("consultation_fee")) or config.consultation_fee
                        extra_fee = safe_float(row.get("extra_fee"))

                        total = consultation_fee + med_total + extra_fee
                        parsed_date = parse_date(row.get("visit_date")) or date.today()

                        # 生成 display_id（导入用：YYYYMMDD+4位随机数）
                        disp_id = generate_import_consultation_id(
                            str(parsed_date), existing_display_ids
                        )
                        existing_display_ids.add(disp_id)

                        log = ConsultationLog(
                            display_id=disp_id,
                            patient_name=row.get("patient_name", ""),
                            patient_gender=row.get("patient_gender", ""),
                            patient_age=row.get("patient_age", ""),
                            patient_phone=row.get("patient_phone", ""),
                            patient_id_number=row.get("patient_id_number", ""),
                            patient_address=row.get("patient_address", ""),
                            visit_date=parsed_date,
                            visit_type=row.get("visit_type", ""),
                            doctor_name=row.get("doctor_name", ""),
                            diagnosis=row.get("diagnosis", ""),
                            western_medicine_raw=row.get("western_medicine_raw", ""),
                            chinese_medicine_raw=row.get("chinese_medicine_raw", ""),
                            exam_items=row.get("exam_items", ""),
                            treatment_items=row.get("treatment_items", ""),
                            consultation_fee=consultation_fee,
                            extra_fee=extra_fee,
                            total_amount=total,
                        )
                        session.add(log)
                        session.flush()

                        # 加入去重集合（防止同一文件内重复）
                        existing.add(dup_key)

                        # 添加处方明细
                        for item_data in items:
                            rx_item = PrescriptionItem(
                                consultation_id=log.id,
                                medicine_name=item_data.get("medicine_name", ""),
                                specification=item_data.get("specification", ""),
                                unit_price=item_data.get("unit_price", 0.0),
                                dosage=item_data.get("dosage", ""),
                                frequency=item_data.get("frequency", ""),
                                duration=item_data.get("duration", ""),
                                quantity=item_data.get("quantity", 0),
                                notes=item_data.get("notes", ""),
                            )
                            session.add(rx_item)

                    # savepoint 正常退出 = 单行数据已提交到外层事务
                    pending_success += 1

                    # 每批提交一次外层事务
                    if pending_success >= BATCH_SIZE:
                        session.commit()
                        result.success += pending_success
                        pending_success = 0

                except Exception as e:
                    logger.exception("第 %d 行导入失败", i + 1)
                    # 注意：savepoint 已自动回滚该行，不调用 session.rollback()
                    result.errors.append(f"第 {i+1} 行写入失败: {e}")

            # ── 最终提交 ─────────────────────────────
            if pending_success > 0:
                session.commit()
                result.success += pending_success
            if canceled:
                result.errors.append("用户取消导入，部分数据已保存")

        except Exception as e:
            logger.exception("导入过程异常")
            session.rollback()
            result.errors.append(f"导入异常: {e}")
        finally:
            close_session()

        # ── 5. 批量更新药品使用频率 ─────────────────
        if usage_counter:
            session = get_session()
            try:
                for name_lower, count in usage_counter.items():
                    session.execute(
                        update(Medicine)
                        .where(Medicine.name.ilike(name_lower))
                        .values(usage_count=Medicine.usage_count + count)
                    )
                session.commit()
            except Exception:
                logger.exception("更新药品使用频率失败")
                session.rollback()
            finally:
                close_session()

        return result

    # ── 校验 ──────────────────────────────────────

    def _validate_row(self, row: dict) -> list[str]:
        errors = []
        if not row.get("patient_name", "").strip():
            errors.append("患者姓名为空")
        if not row.get("visit_date", "").strip():
            errors.append("就诊日期为空")
        return errors

    # ── 导出 ──────────────────────────────────────

    def export_consultations(self, records: list, filepath: str) -> str:
        """导出接诊日志到 CSV，包含所有字段"""
        rows = []
        for log in records:
            rx_summary = "; ".join(
                item.medicine_name for item in log.prescription_items
            )
            row = {}
            for cn_header, field in EXPORT_HEADERS:
                if field == "_rx_summary":
                    row[cn_header] = rx_summary
                else:
                    val = getattr(log, field, "")
                    row[cn_header] = val if val else ""
            rows.append(row)

        return self.csv_handler.export(rows, filepath)
