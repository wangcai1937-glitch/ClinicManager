"""
药品目录服务层 — 封装药品的增删改查逻辑

事务管理：
- 所有写操作包装在 try/except 中
- 成功时 commit()，失败时 rollback() 并抛出异常
- 批量操作在同一事务中完成
"""

import logging
from typing import Optional

from sqlalchemy import select, func, update, delete, desc

from ..database import get_session
from ..database.models import Medicine

logger = logging.getLogger(__name__)


class MedicineService:
    """药品目录业务逻辑"""

    def __init__(self, session_factory=None):
        self._session_factory = session_factory or get_session

    def _get_session(self):
        return self._session_factory()

    def create(self,
        name: str,
        specification: str = "",
        unit: str = "",
        category: str = "",
        manufacturer: str = "",
        price: float = 0.0,
        dosage_form: str = "",
        sub_category: str = "",
        purchase_price: float = 0.0,
        approval_number: str = "",
        barcode: str = "",
        insurance_code: str = "",
        generic_name: str = "",
        unit_retail: str = "",
        price_retail: float = 0.0,
        insurance_category: str = "",
        price_limit: float = 0.0,
        prescription_name: str = "",
    ) -> Medicine:
        """新增药品"""
        session = self._get_session()
        try:
            medicine = Medicine(
                name=name,
                specification=specification,
                unit=unit,
                category=category,
                manufacturer=manufacturer,
                price=price,
                dosage_form=dosage_form,
                sub_category=sub_category,
                purchase_price=purchase_price,
                approval_number=approval_number,
                barcode=barcode,
                insurance_code=insurance_code,
                generic_name=generic_name,
                unit_retail=unit_retail,
                price_retail=price_retail,
                insurance_category=insurance_category,
                price_limit=price_limit,
                prescription_name=prescription_name,
            )
            session.add(medicine)
            session.commit()
            return medicine
        except Exception:
            logger.exception("MedicineService.create(%s) 失败", name)
            session.rollback()
            raise

    def get_by_id(self, medicine_id: int) -> Optional[Medicine]:
        """按 ID 查询"""
        session = self._get_session()
        return session.execute(
            select(Medicine).where(Medicine.id == medicine_id)
        ).scalar_one_or_none()

    def search(self, keyword: str = "") -> list[Medicine]:
        """搜索药品（按名称模糊匹配），空关键词按使用频率排序返回全部"""
        session = self._get_session()
        stmt = select(Medicine).order_by(desc(Medicine.usage_count), desc(Medicine.id))
        if keyword.strip():
            like = f"%{keyword.strip()}%"
            stmt = stmt.where(Medicine.name.like(like))
        return session.execute(stmt).scalars().all()

    def search_with_frequency(self, keyword: str = "", limit: int = 30) -> list[Medicine]:
        """搜索药品，按使用频率降序排列（用于自动补全推荐）"""
        session = self._get_session()
        stmt = select(Medicine).order_by(desc(Medicine.usage_count), desc(Medicine.id))
        if keyword.strip():
            like = f"%{keyword.strip()}%"
            stmt = stmt.where(Medicine.name.like(like))
        return session.execute(stmt.limit(limit)).scalars().all()

    def get_most_used(self, limit: int = 30) -> list[Medicine]:
        """获取最常用的药品（按使用频率排序，同频次的新品优先）"""
        session = self._get_session()
        return session.execute(
            select(Medicine)
            .order_by(desc(Medicine.usage_count), desc(Medicine.id))
            .limit(limit)
        ).scalars().all()

    def find_by_name_spec_manufacturer(self, name: str, specification: str, manufacturer: str) -> Optional[Medicine]:
        """按名称 + 规格 + 厂家联合查找已有药品（用于导入去重）"""
        if not name:
            return None
        session = self._get_session()
        return session.execute(
            select(Medicine).where(
                Medicine.name == name,
                Medicine.specification == (specification or ""),
                Medicine.manufacturer == (manufacturer or ""),
            )
        ).scalar_one_or_none()

    def increment_usage(self, medicine_name: str, count: int = 1):
        """增加某个药品的使用次数（按名称回退匹配）"""
        session = self._get_session()
        try:
            medicine = session.execute(
                select(Medicine).where(Medicine.name == medicine_name)
            ).scalar_one_or_none()
            if medicine:
                medicine.usage_count = (medicine.usage_count or 0) + count
                session.commit()
                return True
            return False
        except Exception:
            logger.exception("MedicineService.increment_usage(%s) 失败", medicine_name)
            session.rollback()
            raise

    def bulk_increment_usage(self, med_ids: list[int | None]):
        """批量增加药品使用次数（按 medicine_id，单事务）"""
        session = self._get_session()
        try:
            for mid in med_ids:
                if not mid:
                    continue
                session.execute(
                    update(Medicine)
                    .where(Medicine.id == mid)
                    .values(usage_count=Medicine.usage_count + 1)
                )
            session.commit()
        except Exception:
            logger.exception("MedicineService.bulk_increment_usage 失败")
            session.rollback()
            raise

    def update(self, 
        medicine_id: int,
        name: str = None,
        specification: str = None,
        unit: str = None,
        category: str = None,
        manufacturer: str = None,
        price: float = None,
        dosage_form: str = None,
        sub_category: str = None,
        purchase_price: float = None,
        approval_number: str = None,
        barcode: str = None,
        insurance_code: str = None,
        generic_name: str = None,
        unit_retail: str = None,
        price_retail: float = None,
        insurance_category: str = None,
        price_limit: float = None,
        prescription_name: str = None,
    ) -> Optional[Medicine]:
        """更新药品信息"""
        session = self._get_session()
        try:
            medicine = session.execute(
                select(Medicine).where(Medicine.id == medicine_id)
            ).scalar_one_or_none()
            if not medicine:
                return None

            if name is not None:
                medicine.name = name
            if specification is not None:
                medicine.specification = specification
            if unit is not None:
                medicine.unit = unit
            if category is not None:
                medicine.category = category
            if manufacturer is not None:
                medicine.manufacturer = manufacturer
            if price is not None:
                medicine.price = price
            if dosage_form is not None:
                medicine.dosage_form = dosage_form
            if sub_category is not None:
                medicine.sub_category = sub_category
            if purchase_price is not None:
                medicine.purchase_price = purchase_price
            if approval_number is not None:
                medicine.approval_number = approval_number
            if barcode is not None:
                medicine.barcode = barcode
            if insurance_code is not None:
                medicine.insurance_code = insurance_code
            if generic_name is not None:
                medicine.generic_name = generic_name
            if unit_retail is not None:
                medicine.unit_retail = unit_retail
            if price_retail is not None:
                medicine.price_retail = price_retail
            if insurance_category is not None:
                medicine.insurance_category = insurance_category
            if price_limit is not None:
                medicine.price_limit = price_limit
            if prescription_name is not None:
                medicine.prescription_name = prescription_name

            session.commit()
            return medicine
        except Exception:
            logger.exception("MedicineService.update(%d) 失败", medicine_id)
            session.rollback()
            raise

    def delete(self, medicine_id: int) -> bool:
        """删除药品"""
        session = self._get_session()
        try:
            medicine = session.execute(
                select(Medicine).where(Medicine.id == medicine_id)
            ).scalar_one_or_none()
            if not medicine:
                return False
            session.delete(medicine)
            session.commit()
            return True
        except Exception:
            logger.exception("MedicineService.delete(%d) 失败", medicine_id)
            session.rollback()
            raise

    def bulk_import(self, 
        records: list[dict],
        on_progress=None,
    ) -> dict:
        """批量导入药品（单事务）

        records: 已解析的药品数据列表
        on_progress: fn(current, total) → bool（返回 False 表示用户取消）
        返回: {"created": N, "updated": N, "skipped": N}
        """
        session = self._get_session()
        try:
            created = 0
            updated = 0
            skipped = 0
            total = len(records)
            canceled = False

            for i, row in enumerate(records):
                name = (row.get("name") or "").strip()
                if not name:
                    skipped += 1
                    if on_progress:
                        on_progress(i + 1, total)
                    continue

                specification = row.get("specification", "")
                manufacturer = row.get("manufacturer", "")

                existing = session.execute(
                    select(Medicine).where(
                        Medicine.name == name,
                        Medicine.specification == (specification or ""),
                        Medicine.manufacturer == (manufacturer or ""),
                    )
                ).scalar_one_or_none()

                if existing:
                    for field in (
                        "price", "purchase_price", "price_retail", "price_limit",
                        "generic_name", "insurance_code", "barcode",
                        "insurance_category", "prescription_name",
                        "unit_retail", "approval_number",
                    ):
                        val = row.get(field)
                        if val is not None:
                            setattr(existing, field, val)
                    updated += 1
                else:
                    medicine = Medicine(
                        name=name,
                        specification=specification,
                        dosage_form=row.get("dosage_form", ""),
                        unit=row.get("unit", ""),
                        category=row.get("category", ""),
                        sub_category=row.get("sub_category", ""),
                        manufacturer=manufacturer,
                        price=row.get("price", 0.0),
                        purchase_price=row.get("purchase_price", 0.0),
                        unit_retail=row.get("unit_retail", ""),
                        price_retail=row.get("price_retail", 0.0),
                        approval_number=row.get("approval_number", ""),
                        barcode=row.get("barcode", ""),
                        insurance_code=row.get("insurance_code", ""),
                        generic_name=row.get("generic_name", ""),
                        insurance_category=row.get("insurance_category", ""),
                        price_limit=row.get("price_limit", 0.0),
                        prescription_name=row.get("prescription_name", ""),
                    )
                    session.add(medicine)
                    created += 1

                if on_progress:
                    if on_progress(i + 1, total) is False:
                        canceled = True
                        break

            session.commit()
            result = {"created": created, "updated": updated, "skipped": skipped}
            if canceled:
                result["canceled"] = True
            return result
        except Exception:
            logger.exception("MedicineService.bulk_import 失败")
            session.rollback()
            raise

    def get_all(self) -> list[Medicine]:
        """获取全部药品，按药品编号倒序（新增的在最上面）"""
        session = self._get_session()
        return session.execute(
            select(Medicine).order_by(desc(Medicine.id))
        ).scalars().all()

    def count(self) -> int:
        """药品总数"""
        session = self._get_session()
        return session.execute(
            select(func.count()).select_from(Medicine)
        ).scalar()
