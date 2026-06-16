"""
ImportEngine 单元测试

测试字段映射、处方解析、校验、金额计算等纯逻辑。
"""

from clinic.io_module.importer import ImportEngine, CLINIC_LOG_FIELD_MAP


class TestValidateRow:
    def test_valid_row(self):
        engine = ImportEngine()
        errors = engine._validate_row({
            "patient_name": "张三",
            "visit_date": "2024-01-15",
        })
        assert errors == []

    def test_missing_name(self):
        engine = ImportEngine()
        errors = engine._validate_row({
            "patient_name": "",
            "visit_date": "2024-01-15",
        })
        assert "患者姓名为空" in errors

    def test_missing_date(self):
        engine = ImportEngine()
        errors = engine._validate_row({
            "patient_name": "张三",
            "visit_date": "",
        })
        assert "就诊日期为空" in errors

    def test_all_missing(self):
        engine = ImportEngine()
        errors = engine._validate_row({
            "patient_name": "",
            "visit_date": "",
        })
        assert len(errors) == 2


class TestParsePrescriptionItems:
    def test_western_medicine(self):
        engine = ImportEngine()
        items = engine._parse_prescription_items({
            "western_medicine_raw": "阿莫西林, 头孢克肟",
        })
        names = {i["medicine_name"] for i in items}
        assert "阿莫西林" in names
        assert "头孢克肟" in names

    def test_chinese_medicine(self):
        engine = ImportEngine()
        items = engine._parse_prescription_items({
            "chinese_medicine_raw": "金银花, 连翘",
        })
        assert len(items) == 2
        assert items[0]["medicine_name"] == "金银花"

    def test_both_raw(self):
        engine = ImportEngine()
        items = engine._parse_prescription_items({
            "western_medicine_raw": "阿莫西林",
            "chinese_medicine_raw": "金银花",
        })
        assert len(items) == 2

    def test_empty(self):
        engine = ImportEngine()
        items = engine._parse_prescription_items({})
        assert items == []

    def test_chinese_comma(self):
        """中文逗号也应支持分隔"""
        engine = ImportEngine()
        items = engine._parse_prescription_items({
            "western_medicine_raw": "阿莫西林，头孢",
        })
        assert len(items) == 2


class TestCalcTotal:
    def test_only_consultation_fee(self):
        engine = ImportEngine()
        total = engine._calc_total(20.0, [])
        assert total == 20.0

    def test_with_items(self):
        engine = ImportEngine()
        total = engine._calc_total(10.0, [
            {"unit_price": 5.0, "quantity": 2},
            {"unit_price": 10.0, "quantity": 1},
        ])
        assert total == 10.0 + 10.0 + 10.0  # 10 + (5*2) + (10*1)

    def test_item_default_quantity(self):
        """无 quantity 时按 1 算"""
        engine = ImportEngine()
        total = engine._calc_total(0, [
            {"unit_price": 5.0},
        ])
        assert total == 5.0

    def test_zero_values(self):
        engine = ImportEngine()
        total = engine._calc_total(0, [
            {"unit_price": 0, "quantity": 0},
        ])
        assert total == 0.0


class TestApplyFieldMap:
    def test_basic_mapping(self):
        engine = ImportEngine()
        records = [{"就诊时间": "2024-01-15", "患者姓名": "张三"}]
        mapped = engine._apply_field_map(records, CLINIC_LOG_FIELD_MAP)
        assert mapped[0]["visit_date"] == "2024-01-15"
        assert mapped[0]["patient_name"] == "张三"

    def test_unmapped_fields_preserved(self):
        """未映射的原始列保留"""
        engine = ImportEngine()
        records = [{"就诊时间": "2024-01-15", "自定义字段": "some_value"}]
        mapped = engine._apply_field_map(records, CLINIC_LOG_FIELD_MAP)
        assert "自定义字段" in mapped[0]
        assert mapped[0]["自定义字段"] == "some_value"

    def test_empty_values_omitted(self):
        """空值被过滤掉"""
        engine = ImportEngine()
        records = [{"就诊时间": "", "患者姓名": "张三"}]
        mapped = engine._apply_field_map(records, CLINIC_LOG_FIELD_MAP)
        assert "visit_date" not in mapped[0]
        assert mapped[0]["patient_name"] == "张三"
