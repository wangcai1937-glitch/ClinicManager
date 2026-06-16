"""
MedicineService 单元测试

测试药品 CRUD、搜索、批量导入。
"""

import pytest

from clinic.database.models import Medicine


class TestCreate:
    def test_create_minimal(self, medicine_service):
        med = medicine_service.create(name="阿莫西林")
        assert med.id is not None
        assert med.name == "阿莫西林"

    def test_create_full(self, medicine_service):
        med = medicine_service.create(
            name="头孢克肟",
            specification="0.1g×6片",
            unit="盒",
            category="抗生素",
            price=15.50,
        )
        assert med.price == 15.50
        assert med.specification == "0.1g×6片"


class TestSearch:
    @pytest.fixture(autouse=True)
    def seed(self, medicine_service):
        medicine_service.create(name="阿莫西林")
        medicine_service.create(name="阿奇霉素")
        medicine_service.create(name="头孢克肟")

    def test_search_all(self, medicine_service):
        results = medicine_service.search()
        assert len(results) == 3

    def test_search_by_keyword(self, medicine_service):
        results = medicine_service.search(keyword="阿莫")
        assert len(results) == 1
        assert results[0].name == "阿莫西林"

    def test_search_by_partial(self, medicine_service):
        results = medicine_service.search(keyword="头孢")
        assert len(results) == 1

    def test_search_empty_result(self, medicine_service):
        results = medicine_service.search(keyword="不存在的药")
        assert len(results) == 0


class TestFindByNameSpecManufacturer:
    def test_find_exact_match(self, medicine_service):
        medicine_service.create(
            name="阿莫西林", specification="0.25g", manufacturer="厂商A"
        )
        result = medicine_service.find_by_name_spec_manufacturer(
            "阿莫西林", "0.25g", "厂商A"
        )
        assert result is not None
        assert result.name == "阿莫西林"

    def test_no_match(self, medicine_service):
        result = medicine_service.find_by_name_spec_manufacturer(
            "不存在的药", "", ""
        )
        assert result is None


class TestBulkImport:
    def test_import_new_only(self, medicine_service):
        records = [
            {"name": "阿莫西林", "price": 10.0},
            {"name": "头孢克肟", "price": 20.0},
        ]
        result = medicine_service.bulk_import(records)
        assert result["created"] == 2
        assert result["updated"] == 0
        assert medicine_service.count() == 2

    def test_import_update_existing(self, medicine_service):
        medicine_service.create(name="阿莫西林", price=10.0)
        records = [{"name": "阿莫西林", "price": 15.0}]
        result = medicine_service.bulk_import(records)
        assert result["created"] == 0
        assert result["updated"] == 1

        updated = medicine_service.search(keyword="阿莫西林")[0]
        assert updated.price == 15.0

    def test_import_mixed(self, medicine_service):
        medicine_service.create(name="已有药品", price=5.0)
        records = [
            {"name": "已有药品", "price": 8.0},
            {"name": "新药品", "price": 12.0},
        ]
        result = medicine_service.bulk_import(records)
        assert result["created"] == 1
        assert result["updated"] == 1
        assert medicine_service.count() == 2

    def test_import_skip_empty_name(self, medicine_service):
        records = [
            {"name": "", "price": 10.0},
            {"name": "有效药品", "price": 5.0},
        ]
        result = medicine_service.bulk_import(records)
        assert result["created"] == 1
        assert result["skipped"] == 1


class TestUpdate:
    def test_update_price(self, medicine_service):
        med = medicine_service.create(name="阿莫西林", price=10.0)
        medicine_service.update(med.id, price=20.0)
        updated = medicine_service.get_by_id(med.id)
        assert updated.price == 20.0


class TestDelete:
    def test_delete_existing(self, medicine_service):
        med = medicine_service.create(name="阿莫西林")
        assert medicine_service.delete(med.id) is True
        assert medicine_service.get_by_id(med.id) is None

    def test_delete_nonexistent(self, medicine_service):
        assert medicine_service.delete(99999) is False
