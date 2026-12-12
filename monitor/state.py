from __future__ import annotations

import json
import time
from pathlib import Path
from typing import Any


class StateStore:
    def __init__(self, state_dir: str | Path) -> None:
        self.root = Path(state_dir)
        self.root.mkdir(parents=True, exist_ok=True)
        self.path = self.root / "state.json"
        self.baseline_path = self.root / "baseline.json"
        self._data: dict[str, Any] = self._load(self.path)
        self._baseline: dict[str, Any] = self._load(self.baseline_path)

    @staticmethod
    def _load(path: Path) -> dict[str, Any]:
        if not path.exists():
            return {}
        try:
            return json.loads(path.read_text(encoding="utf-8"))
        except (json.JSONDecodeError, OSError):
            return {}

    def save(self) -> None:
        self.path.write_text(
            json.dumps(self._data, indent=2, ensure_ascii=False) + "\n",
            encoding="utf-8",
        )

    def save_baseline(self) -> None:
        self.baseline_path.write_text(
            json.dumps(self._baseline, indent=2, ensure_ascii=False) + "\n",
            encoding="utf-8",
        )

    def get(self, key: str, default: Any = None) -> Any:
        return self._data.get(key, default)

    def set(self, key: str, value: Any) -> None:
        self._data[key] = value

    def get_baseline(self, url: str) -> dict[str, Any]:
        return self._baseline.get(url, {})

    def set_baseline(self, url: str, payload: dict[str, Any]) -> None:
        self._baseline[url] = payload
        self.save_baseline()

    def in_cooldown(self, alert_key: str, cooldown_minutes: int) -> bool:
        last = self._data.get("last_alerts", {}).get(alert_key)
        if last is None:
            return False
        return (time.time() - float(last)) < cooldown_minutes * 60

    def mark_alert(self, alert_key: str) -> None:
        last = self._data.setdefault("last_alerts", {})
        last[alert_key] = time.time()
        self.save()

    def bump_fail(self, url: str) -> int:
        fails = self._data.setdefault("fail_counts", {})
        fails[url] = int(fails.get(url, 0)) + 1
        self.save()
        return fails[url]

    def reset_fail(self, url: str) -> None:
        fails = self._data.setdefault("fail_counts", {})
        if url in fails:
            fails[url] = 0
            self.save()
