"""
历史病历操作守卫 — 判定、文案、配置读取

职责：
  判断某条记录是否为「历史病历」
  判断某个操作是否需要历史确认
  生成确认框文案

用法：
  if need_confirm(GuardAction.SAVE, snapshot, enabled=True):
      title, body = message_for(GuardAction.SAVE, snapshot)
      if not confirm_guard(parent, title, body, yes_text="确认保存", no_text="取消"):
          return
"""

from dataclasses import dataclass
from datetime import date
from enum import Enum
from typing import Optional


class GuardAction(str, Enum):
    """需要守卫的操作类型"""
    OPEN_EDIT = "open_edit"
    SAVE = "save"
    DELETE = "delete"


@dataclass(frozen=True)
class GuardSnapshot:
    """编辑对话框打开时缓存的记录快照"""
    log_id: int
    visit_date: date
    patient_name: str


def snapshot_from_log(log) -> GuardSnapshot:
    """从 ORM 对象构造快照"""
    return GuardSnapshot(
        log_id=log.id,
        visit_date=log.visit_date,
        patient_name=log.patient_name or "",
    )


def is_historical(visit_date: date, *, today: Optional[date] = None) -> bool:
    """判断就诊日期是否为历史（visit_date < today）"""
    if not visit_date:
        return False
    today = today or date.today()
    return visit_date < today


def need_confirm(
    action: GuardAction,
    snapshot: Optional[GuardSnapshot],
    *,
    enabled: bool = True,
    today: Optional[date] = None,
) -> bool:
    """判断某操作是否需要触发历史确认

    规则：
      - snapshot is None（新建模式）→ False
      - not enabled → False
      - visit_date >= today → False
      - else → True
    """
    if not enabled:
        return False
    if snapshot is None:
        return False
    return is_historical(snapshot.visit_date, today=today)


# ── 确认框文案 ──────────────────────────────────

_BODIES = {
    GuardAction.OPEN_EDIT: (
        "您即将编辑一条历史就诊记录：\n"
        "  患者：{patient_name}\n"
        "  就诊日期：{visit_date}\n"
        "  记录编号：#{log_id}\n\n"
        "历史病历原则上不应随意修改。确定要继续吗？"
    ),
    GuardAction.SAVE: (
        "您正在保存对历史病历的修改：\n"
        "  患者：{patient_name}\n"
        "  就诊日期：{visit_date}（原始就诊日）\n"
        "  记录编号：#{log_id}\n\n"
        "保存后将覆盖数据库中的原有记录，此操作不可自动撤销。\n"
        "是否确认保存？"
    ),
    GuardAction.DELETE: (
        "⚠ 您即将永久删除一条历史就诊记录：\n"
        "  患者：{patient_name}\n"
        "  就诊日期：{visit_date}\n"
        "  记录编号：#{log_id}\n\n"
        "删除后无法恢复（除非从备份还原）。确定删除吗？"
    ),
}

_TITLES = {
    GuardAction.OPEN_EDIT: "修改历史病历",
    GuardAction.SAVE: "确认保存历史病历",
    GuardAction.DELETE: "删除历史病历",
}

_DEFAULT_BUTTONS = {
    GuardAction.OPEN_EDIT: ("是", "否"),
    GuardAction.SAVE: ("确认保存", "取消"),
    GuardAction.DELETE: ("删除", "取消"),
}


def message_for(action: GuardAction, snapshot: GuardSnapshot) -> tuple[str, str]:
    """返回 (title, body) 供确认框使用"""
    title = _TITLES.get(action, "确认")
    body = _BODIES.get(action, "").format(
        patient_name=snapshot.patient_name,
        visit_date=str(snapshot.visit_date),
        log_id=snapshot.log_id,
    )
    return title, body


def default_buttons_for(action: GuardAction) -> tuple[str, str]:
    """返回 (yes_text, no_text)"""
    return _DEFAULT_BUTTONS.get(action, ("是", "否"))


def is_guard_enabled(config=None) -> bool:
    """从 ClinicConfig 读取守卫总开关"""
    if config is not None:
        return bool(config.get("require_confirm_for_historical_edit", True))
    from ..config import ClinicConfig
    return bool(ClinicConfig().get("require_confirm_for_historical_edit", True))
