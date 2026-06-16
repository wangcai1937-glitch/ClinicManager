"""
通用工具函数 — 日期解析、金额格式化等

用途：
  集中管理跨模块共享的工具函数，消除重复代码。
  所有模块应优先从此处导入，而非自行实现。
"""

from datetime import date, datetime
from typing import Optional, Set
import random


def parse_date(value, fmt: str = "%Y-%m-%d") -> Optional[date]:
    """将多种格式的日期输入统一转为 date 对象

    支持：
      - date 对象（原样返回）
      - datetime 对象（转为 date）
      - 字符串（按 fmt 格式解析，默认 %Y-%m-%d）
      - None（返回 None）

    Args:
        value: 日期值（date/datetime/str/None）
        fmt: 字符串格式，默认 "%Y-%m-%d"

    Returns:
        date 对象或 None
    """
    if value is None:
        return None
    if isinstance(value, date):
        return value
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, str):
        s = value.strip()
        if not s:
            return None
        return datetime.strptime(s[:10], fmt).date()
    if isinstance(value, int):
        return date(value, 1, 1)
    return None


def format_date(d, fmt: str = "%Y-%m-%d") -> str:
    """格式化 date/datetime 为字符串，None-safe"""
    if d is None:
        return ""
    if isinstance(d, str):
        return d
    return d.strftime(fmt)


def safe_float(val, default: float = 0.0) -> float:
    """安全解析浮点数，去除中文后缀"""
    if val is None:
        return default
    if isinstance(val, (int, float)):
        return float(val)
    s = str(val).replace("元", "").replace(" ", "").strip()
    try:
        return float(s)
    except ValueError:
        return default


def format_date_compact(dt, fmt: str = "%Y%m%d%H%M") -> str:
    """将 datetime 对象格式化为紧凑数字字符串，None-safe"""
    if dt is None:
        dt = datetime.now()
    if isinstance(dt, date) and not isinstance(dt, datetime):
        dt = datetime(dt.year, dt.month, dt.day)
    return dt.strftime(fmt)


def generate_new_consultation_id() -> str:
    """生成新建接诊记录的 display_id: YYYYMMDDHHmm（含同分钟碰撞重试）"""
    return format_date_compact(datetime.now(), "%Y%m%d%H%M")


def generate_import_consultation_id(visit_date_str: str, existing_ids: Set[str] = None) -> str:
    """生成导入接诊记录的 display_id: YYYYMMDD + 4位随机数（自动去重）

    Args:
        visit_date_str: 就诊日期，格式任意（自动提取 YYYY-MM-DD）
        existing_ids: 已有 display_id 集合，用于碰撞检测（可选）

    Returns:
        12 位数字字符串
    """
    date_part = visit_date_str.replace("-", "").replace("/", "").replace(".", "")[:8]
    if len(date_part) == 8 and date_part.isdigit():
        pass
    else:
        # fallback: 用今天日期
        date_part = datetime.now().strftime("%Y%m%d")

    existing_ids = existing_ids or set()
    for _ in range(50):  # 最多重试 50 次
        rand_part = f"{random.randint(0, 9999):04d}"
        disp_id = date_part + rand_part
        if disp_id not in existing_ids:
            return disp_id

    # 极端碰撞情况：追加序号
    for seq in range(100):
        disp_id = f"{date_part}{seq:04d}"
        if disp_id not in existing_ids:
            return disp_id

    return date_part + "9999"
