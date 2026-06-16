"""
ConsultationService 单元测试

测试核心 CRUD + 查询逻辑，使用内存 SQLite 数据库。
"""

import pytest
from datetime import date, timedelta

from clinic.database.models import ConsultationLog


class TestCreate:
    """创建接诊日志"""

    def test_create_minimal(self, consultation_service):
        log = consultation_service.create(patient_name="张三", visit_date=date.today())
        assert log.id is not None
        assert log.patient_name == "张三"

    def test_create_with_items(self, consultation_service):
        log = consultation_service.create(
            patient_name="李四",
            visit_date=date.today(),
            items=[
                {"medicine_name": "阿莫西林", "quantity": 2, "unit_price": 10.0},
                {"medicine_name": "维生素C", "quantity": 1, "unit_price": 5.0},
            ],
        )
        assert len(log.prescription_items) == 2

    def test_create_default_visit_date(self, consultation_service):
        log = consultation_service.create(patient_name="王五")
        assert log.visit_date == date.today()


class TestSearch:
    """查询接诊日志"""

    @pytest.fixture(autouse=True)
    def seed_data(self, consultation_service):
        today = date.today()
        consultation_service.create(patient_name="张三", diagnosis="感冒", visit_date=today)
        consultation_service.create(patient_name="李四", diagnosis="高血压", visit_date=today - timedelta(days=1))
        consultation_service.create(patient_name="王五", diagnosis="感冒", visit_date=today - timedelta(days=2))

    def test_search_all(self, consultation_service):
        results = consultation_service.search()
        assert len(results) == 3

    def test_search_by_keyword_name(self, consultation_service):
        results = consultation_service.search(keyword="张三")
        assert len(results) == 1
        assert results[0].patient_name == "张三"

    def test_search_by_keyword_diagnosis(self, consultation_service):
        results = consultation_service.search(keyword="感冒")
        assert len(results) == 2

    def test_search_by_date_range(self, consultation_service):
        today = date.today()
        results = consultation_service.search(
            date_from=(today - timedelta(days=1)).isoformat(),
            date_to=today.isoformat(),
        )
        assert len(results) == 2  # 张三 + 李四

    def test_search_empty_result(self, consultation_service):
        results = consultation_service.search(keyword="不存在的患者")
        assert len(results) == 0


class TestUpdate:
    """更新接诊日志"""

    def test_update_fields(self, consultation_service):
        log = consultation_service.create(patient_name="张三", diagnosis="初诊")
        consultation_service.update(log.id, diagnosis="复诊", doctor_notes="已好转")
        updated = consultation_service.get_by_id(log.id)
        assert updated.diagnosis == "复诊"
        assert updated.doctor_notes == "已好转"

    def test_update_nonexistent(self, consultation_service):
        result = consultation_service.update(99999, diagnosis="测试")
        assert result is None


class TestUpdateItems:
    """替换处方明细"""

    def test_replace_items(self, consultation_service):
        log = consultation_service.create(
            patient_name="张三",
            items=[{"medicine_name": "阿莫西林"}],
        )
        consultation_service.update_items(
            log.id,
            items=[{"medicine_name": "头孢"}, {"medicine_name": "维生素C"}],
        )
        updated = consultation_service.get_by_id(log.id)
        assert len(updated.prescription_items) == 2
        assert updated.prescription_items[0].medicine_name != "阿莫西林"


class TestDelete:
    """删除接诊日志"""

    def test_delete_existing(self, consultation_service):
        log = consultation_service.create(patient_name="张三")
        result = consultation_service.delete(log.id)
        assert result is True
        assert consultation_service.get_by_id(log.id) is None

    def test_delete_nonexistent(self, consultation_service):
        result = consultation_service.delete(99999)
        assert result is False


class TestCount:
    """统计数据"""

    def test_count(self, consultation_service):
        consultation_service.create(patient_name="A")
        consultation_service.create(patient_name="B")
        assert consultation_service.count() == 2

    def test_today_count(self, consultation_service):
        consultation_service.create(patient_name="A", visit_date=date.today())
        consultation_service.create(patient_name="B", visit_date=date.today() - timedelta(days=1))
        assert consultation_service.get_today_count() == 1
