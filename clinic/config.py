"""
应用配置管理 — 使用 JSON 文件存储持久化设置

配置文件保存在 data/settings.json，包含:
- 诊所名称（影响窗口标题和处方笺）
- 字体大小（老年人友好）
- 门诊费（带记忆功能）
- 最近使用的药品价格等
"""

import json
import threading
from pathlib import Path
from typing import Any

from .database.engine import DATA_DIR

CONFIG_FILE = DATA_DIR / "settings.json"


class ClinicConfig:
    """诊所配置 — 线程安全的单例配置管理器"""

    _instance = None
    _data: dict = {}
    _lock = threading.RLock()
    _singleton_lock = threading.Lock()

    DEFAULTS: dict[str, Any] = {
        "clinic_name": "张永平诊所",
        "app_title": "诊所管理系统",
        "font_size": 14,
        "consultation_fee": 10.0,
        "columns": {},
        "require_confirm_for_historical_edit": True,
    }

    def __new__(cls):
        # 双检锁 — 仅首次创建时加类锁
        if cls._instance is None:
            with cls._singleton_lock:
                if cls._instance is None:
                    cls._instance = super().__new__(cls)
                    cls._instance._load()
        return cls._instance

    def _load(self):
        """从文件加载配置，若文件不存在则用默认值（调用方已持有 _lock）"""
        self._data = dict(self.DEFAULTS)
        if CONFIG_FILE.exists():
            try:
                with open(CONFIG_FILE, "r", encoding="utf-8") as f:
                    saved = json.load(f)
                    self._data.update(saved)
            except (json.JSONDecodeError, OSError):
                pass

    def save(self):
        """保存配置到文件（线程安全）"""
        with self._lock:
            DATA_DIR.mkdir(parents=True, exist_ok=True)
            with open(CONFIG_FILE, "w", encoding="utf-8") as f:
                json.dump(self._data, f, ensure_ascii=False, indent=2)

    def get(self, key: str, default=None):
        with self._lock:
            return self._data.get(key, default)

    def set(self, key: str, value: Any):
        with self._lock:
            self._data[key] = value
        # save 内部自己加锁（可重入锁避免死锁）
        self.save()

    # ── 常用属性的快捷访问 ──

    @property
    def clinic_name(self) -> str:
        with self._lock:
            return self._data.get("clinic_name", "诊所")

    @clinic_name.setter
    def clinic_name(self, value: str):
        self.set("clinic_name", value)

    @property
    def app_title(self) -> str:
        with self._lock:
            return self._data.get("app_title", "诊所管理系统")

    @app_title.setter
    def app_title(self, value: str):
        self.set("app_title", value)

    @property
    def font_size(self) -> int:
        with self._lock:
            return self._data.get("font_size", 14)

    @font_size.setter
    def font_size(self, value: int):
        self.set("font_size", value)

    @property
    def consultation_fee(self) -> float:
        with self._lock:
            return float(self._data.get("consultation_fee", 10.0))

    @consultation_fee.setter
    def consultation_fee(self, value: float):
        self.set("consultation_fee", value)
