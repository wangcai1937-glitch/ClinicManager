"""
ConsultationGuard 单元测试

测试历史病历判定、操作守卫逻辑、文案生成。
"""

from datetime import date, timedelta
import pytest

from clinic.services.consultation_guard import (
    GuardAction, GuardSnapshot, is_historical, need_confirm, message_for,
    snapshot_from_log,
)


# ═══════════════════════════════════════════════════════
# Fixtures
# ═══════════════════════════════════════════════════════

@pytest.fixture
def today():
    return date.today()

@pytest.fixture
def yesterday(today):
    return today - timedelta(days=1)

@pytest.fixture
def snapshot_today(today):
    return GuardSnapshot(log_id=1, visit_date=today, patient_name="张三")

@pytest.fixture
def snapshot_yesterday(yesterday):
    return GuardSnapshot(log_id=2, visit_date=yesterday, patient_name="李四")


# ═══════════════════════════════════════════════════════
# is_historical
# ═══════════════════════════════════════════════════════

class TestIsHistorical:
    def test_today(self, today):
        assert is_historical(today) is False

    def test_yesterday(self, yesterday):
        assert is_historical(yesterday) is True

    def test_tomorrow(self, today):
        tomorrow = today + timedelta(days=1)
        assert is_historical(tomorrow) is False

    def test_none(self):
        assert is_historical(None) is False

    def test_custom_today(self, yesterday, today):
        """自定义 today 参数"""
        # yesterday < today → historical
        assert is_historical(yesterday) is True
        # yesterday == yesterday → not historical
        assert is_historical(yesterday, today=yesterday) is False
        # yesterday < yesterday + 1 → historical
        assert is_historical(yesterday, today=yesterday + timedelta(days=1)) is True


# ═══════════════════════════════════════════════════════
# need_confirm
# ═══════════════════════════════════════════════════════

class TestNeedConfirm:
    def test_snapshot_none(self):
        """新建模式（snapshot=None）→ False"""
        assert need_confirm(GuardAction.SAVE, None) is False

    def test_disabled(self, snapshot_yesterday):
        """enabled=False → False"""
        assert need_confirm(GuardAction.SAVE, snapshot_yesterday, enabled=False) is False

    def test_today(self, snapshot_today):
        """今日记录 → False"""
        assert need_confirm(GuardAction.SAVE, snapshot_today) is False

    def test_yesterday(self, snapshot_yesterday):
        """历史记录 → True"""
        assert need_confirm(GuardAction.SAVE, snapshot_yesterday) is True

    def test_open_edit(self, snapshot_yesterday):
        """OPEN_EDIT 操作"""
        assert need_confirm(GuardAction.OPEN_EDIT, snapshot_yesterday) is True

    def test_delete(self, snapshot_yesterday):
        """DELETE 操作"""
        assert need_confirm(GuardAction.DELETE, snapshot_yesterday) is True


# ═══════════════════════════════════════════════════════
# message_for
# ═══════════════════════════════════════════════════════

class TestMessageFor:
    def test_open_edit_contains_details(self, snapshot_yesterday):
        title, body = message_for(GuardAction.OPEN_EDIT, snapshot_yesterday)
        assert "李四" in body
        assert str(snapshot_yesterday.visit_date) in body
        assert "#2" in body

    def test_save_has_yes_no_buttons(self, snapshot_yesterday):
        title, body = message_for(GuardAction.SAVE, snapshot_yesterday)
        assert "确认保存" in title
        assert "李四" in body

    def test_delete_has_warning(self, snapshot_yesterday):
        title, body = message_for(GuardAction.DELETE, snapshot_yesterday)
        assert "⚠" in body
        assert "永久删除" in body


# ═══════════════════════════════════════════════════════
# snapshot_from_log
# ═══════════════════════════════════════════════════════

class TestSnapshotFromLog:
    def test_from_mock_log(self):
        class MockLog:
            id = 42
            visit_date = date(2025, 6, 1)
            patient_name = "王五"

        snap = snapshot_from_log(MockLog())
        assert snap.log_id == 42
        assert snap.visit_date == date(2025, 6, 1)
        assert snap.patient_name == "王五"
