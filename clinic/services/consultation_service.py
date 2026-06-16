"""
接诊日志服务层 — 封装接诊日志及其处方的增删改查逻辑

这是系统的核心服务，处理：
- 接诊日志的 CRUD
- 处方明细的增删改（作为接诊日志的子项）
- 多维查询（按患者、日期、诊断）

事务管理：
- 所有写操作包装在 try/except 中
- 成功时 commit()，失败时 rollback() 并抛出异常
- 多步骤操作（如更新日志+替换明细）在同一事务中
"""

from typing import Optional
from datetime import date
import logging

from sqlalchemy import select, func, delete
from sqlalchemy.orm import joinedload, selectinload

from ..database import get_session
from ..database.models import ConsultationLog, PrescriptionItem, PrescriptionGroup, Medicine
from ..utils import parse_date, generate_new_consultation_id

logger = logging.getLogger(__name__)


class ConsultationService:
    """接诊日志业务逻辑"""

    def __init__(self, session_factory=None):
        self._session_factory = session_factory or get_session

    def _get_session(self):
        return self._session_factory()

    # ── 增 ────────────────────────────────────────

    def create(self,
        patient_name: str = "",
        patient_gender: str = "",
        patient_age: str = "",
        patient_phone: str = "",
        patient_id_number: str = "",
        patient_birth: str = "",
        patient_address: str = "",
        patient_allergy: str = "",
        visit_date=None,
        visit_type: str = "",
        doctor_name: str = "",
        chief_complaint: str = "",
        diagnosis: str = "",
        western_medicine_raw: str = "",
        chinese_medicine_raw: str = "",
        exam_items: str = "",
        treatment_items: str = "",
        extra_fee: float = 0.0,
        doctor_notes: str = "",
        consultation_fee: float = 0.0,
        total_amount: float = 0.0,
        items: list[dict] = None,
        groups: list[dict] = None,
    ) -> ConsultationLog:
        """创建接诊日志（含处方明细）

        visit_date: date 对象 或 yyyy-MM-dd 字符串，默认今天
        groups: 用药方案组列表，每组的格式：
            {
                "usage_method": str,
                "frequency": str,
                "duration": str,
                "group_index": int,
                "items": [{"medicine_id", "medicine_name", "dosage", "quantity", ...}, ...]
            }
        兼容旧风格: items 参数仍可用（无分组，自动创建默认组）
        """
        session = self._get_session()
        try:
            visit_date = parse_date(visit_date) or date.today()

            # 生成 display_id（含同分钟碰撞重试）
            base_id = generate_new_consultation_id()
            display_id = base_id
            for seq in range(100):
                exists = session.execute(
                    select(ConsultationLog).where(ConsultationLog.display_id == display_id)
                ).scalar_one_or_none()
                if exists is None:
                    break
                display_id = f"{base_id}{seq:02d}"
            else:
                display_id = f"{base_id}99"

            log = ConsultationLog(
                display_id=display_id,
                patient_name=patient_name,
                patient_gender=patient_gender,
                patient_age=patient_age,
                patient_phone=patient_phone,
                patient_id_number=patient_id_number,
                patient_birth=patient_birth,
                patient_address=patient_address,
                patient_allergy=patient_allergy,
                visit_date=visit_date,
                visit_type=visit_type,
                doctor_name=doctor_name,
                chief_complaint=chief_complaint,
                diagnosis=diagnosis,
                western_medicine_raw=western_medicine_raw,
                chinese_medicine_raw=chinese_medicine_raw,
                exam_items=exam_items,
                treatment_items=treatment_items,
                extra_fee=extra_fee,
                doctor_notes=doctor_notes,
                consultation_fee=consultation_fee,
                total_amount=total_amount,
            )
            session.add(log)
            session.flush()

            if groups:
                for g_data in groups:
                    self._create_group_with_items(session, log.id, g_data)
            elif items:
                # 旧风格兼容：创建默认组
                default_group = PrescriptionGroup(
                    consultation_id=log.id,
                    group_index=0,
                )
                session.add(default_group)
                session.flush()
                for item_data in items:
                    item = PrescriptionItem(
                        consultation_id=log.id,
                        group_id=default_group.id,
                        **item_data,
                    )
                    session.add(item)

            session.commit()
            return log
        except Exception:
            logger.exception("ConsultationService.create 失败")
            session.rollback()
            raise

    # ── 查 ────────────────────────────────────────

    def get_by_id(self, log_id: int) -> Optional[ConsultationLog]:
        """按 ID 查询（含处方明细）"""
        session = self._get_session()
        return session.execute(
            select(ConsultationLog)
            .options(
                joinedload(ConsultationLog.prescription_items),
                selectinload(ConsultationLog.prescription_groups),
            )
            .where(ConsultationLog.id == log_id)
            .execution_options(populate_existing=True)
        ).unique().scalar_one_or_none()

    def search(
        self,
        keyword: str = "",
        date_from=None,
        date_to=None,
        limit: int = 0,
    ) -> list[ConsultationLog]:
        """多维查询接诊日志 — 不设上限（limit=0 表示不限制）

        支持：按患者姓名/电话/诊断模糊搜索 + 日期范围筛选
        date_from/date_to: date 对象或 yyyy-MM-dd 字符串
        """
        session = self._get_session()
        stmt = (
            select(ConsultationLog)
            .options(selectinload(ConsultationLog.prescription_items))
            .order_by(
                ConsultationLog.visit_date.desc(),
                ConsultationLog.id.desc(),
            )
            .execution_options(populate_existing=True)  # 绕过 identity map，强制读库
        )

        kw = keyword.strip()
        if kw:
            like = f"%{kw}%"
            stmt = stmt.where(
                ConsultationLog.patient_name.like(like)
                | ConsultationLog.patient_phone.like(like)
                | ConsultationLog.diagnosis.like(like)
            )

        if date_from:
            date_from = parse_date(date_from)
            if date_from:
                stmt = stmt.where(ConsultationLog.visit_date >= date_from)
        if date_to:
            date_to = parse_date(date_to)
            if date_to:
                stmt = stmt.where(ConsultationLog.visit_date <= date_to)

        if limit > 0:
            stmt = stmt.limit(limit)

        return session.execute(stmt).scalars().unique().all()

    def get_patient_history(
        self, patient_name: str, patient_phone: str = ""
    ) -> list[ConsultationLog]:
        """查询同一患者的历次就诊记录"""
        session = self._get_session()
        stmt = select(ConsultationLog).where(
            ConsultationLog.patient_name == patient_name
        )
        if patient_phone:
            stmt = stmt.where(ConsultationLog.patient_phone == patient_phone)
        return session.execute(
            stmt.order_by(ConsultationLog.visit_date.desc())
        ).scalars().all()

    # ── 私有工具方法 ───────────────────────────────

    @staticmethod
    def _create_group_with_items(session, consultation_id: int, g_data: dict):
        """创建一组及其药品明细（供 create 和 update_groups 共用）"""
        group = PrescriptionGroup(
            consultation_id=consultation_id,
            usage_method=g_data.get("usage_method", ""),
            frequency=g_data.get("frequency", ""),
            duration=g_data.get("duration", ""),
            group_index=g_data.get("group_index", 0),
            notes=g_data.get("notes", ""),
        )
        session.add(group)
        session.flush()

        for item_data in g_data.get("items", []):
            item = PrescriptionItem(
                consultation_id=consultation_id,
                group_id=group.id,
                medicine_id=item_data.get("medicine_id"),
                medicine_name=item_data.get("medicine_name", ""),
                specification=item_data.get("specification", ""),
                unit_price=item_data.get("unit_price", 0.0),
                dosage=item_data.get("dosage", ""),
                frequency=group.frequency,
                duration=group.duration,
                quantity=item_data.get("quantity", 0),
                notes=item_data.get("notes", ""),
            )
            session.add(item)

    # ── 改 ────────────────────────────────────────

    def update(
        self, log_id: int,
        **kwargs,
    ) -> Optional[ConsultationLog]:
        """更新接诊日志的基本信息

        用法: update(1, diagnosis="新诊断", doctor_notes="新备注")
        不会修改处方明细（请使用 update_items）
        """
        session = self._get_session()
        try:
            log = session.execute(
                select(ConsultationLog).where(ConsultationLog.id == log_id)
            ).scalar_one_or_none()
            if not log:
                return None

            allowed = {
                "patient_name", "patient_gender", "patient_age",
                "patient_phone", "patient_id_number", "patient_birth",
                "patient_address", "patient_allergy",
                "visit_date", "visit_type", "doctor_name",
                "chief_complaint", "diagnosis",
                "western_medicine_raw", "chinese_medicine_raw",
                "exam_items", "treatment_items", "extra_fee",
                "doctor_notes",
                "consultation_fee", "total_amount",
            }
            for key, value in kwargs.items():
                if key in allowed and value is not None:
                    # visit_date 统一转为 date 对象（与 create 保持一致）
                    if key == "visit_date":
                        value = parse_date(value)
                    setattr(log, key, value)

            session.commit()
            return log
        except Exception:
            logger.exception("ConsultationService.update(%d) 失败", log_id)
            session.rollback()
            raise

    def update_items(
        self, log_id: int, items: list[dict]
    ) -> ConsultationLog:
        """替换接诊日志的全部处方明细

        先删除旧明细，再插入新明细（同一事务）
        """
        session = self._get_session()
        try:
            log = session.execute(
                select(ConsultationLog).where(ConsultationLog.id == log_id)
            ).scalar_one_or_none()
            if not log:
                raise ValueError(f"接诊日志 #{log_id} 不存在")

            # 删除旧明细
            session.execute(
                delete(PrescriptionItem).where(
                    PrescriptionItem.consultation_id == log_id
                )
            )

            # 插入新明细
            for item_data in items:
                item = PrescriptionItem(
                    consultation_id=log_id,
                    **item_data,
                )
                session.add(item)

            session.commit()
            return log
        except Exception:
            logger.exception("ConsultationService.update_items(%d) 失败", log_id)
            session.rollback()
            raise

    def update_groups(
        self, log_id: int, groups: list[dict]
    ) -> ConsultationLog:
        """替换接诊日志的全部用药方案组及明细

        先删除旧组（级联删除旧明细），再插入新组及明细（同一事务）
        groups 格式同 create() 的 groups 参数
        """
        session = self._get_session()
        try:
            log = session.execute(
                select(ConsultationLog).where(ConsultationLog.id == log_id)
            ).scalar_one_or_none()
            if not log:
                raise ValueError(f"接诊日志 #{log_id} 不存在")

            # 删除旧组（级联删除旧明细）
            session.execute(
                delete(PrescriptionGroup).where(
                    PrescriptionGroup.consultation_id == log_id
                )
            )

            # 插入新组及明细（使用公共方法）
            for g_data in groups:
                self._create_group_with_items(session, log_id, g_data)

            session.commit()
            return log
        except Exception:
            logger.exception("ConsultationService.update_groups(%d) 失败", log_id)
            session.rollback()
            raise

    # ── 删 ────────────────────────────────────────

    def delete(self, log_id: int) -> bool:
        """删除接诊日志（级联删除处方明细）"""
        session = self._get_session()
        try:
            log = session.execute(
                select(ConsultationLog).where(ConsultationLog.id == log_id)
            ).scalar_one_or_none()
            if not log:
                return False
            session.delete(log)
            session.commit()
            return True
        except Exception:
            logger.exception("ConsultationService.delete(%d) 失败", log_id)
            session.rollback()
            raise

    # ── 统计 ──────────────────────────────────────

    def count(self) -> int:
        """接诊日志总数"""
        session = self._get_session()
        return session.execute(
            select(func.count()).select_from(ConsultationLog)
        ).scalar()

    def get_today_count(self) -> int:
        """今日接诊数"""
        session = self._get_session()
        return session.execute(
            select(func.count()).select_from(ConsultationLog).where(
                ConsultationLog.visit_date == date.today()
            )
        ).scalar()
