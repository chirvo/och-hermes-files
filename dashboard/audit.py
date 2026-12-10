"""Append-only audit log for hermes-files.

Every write and every secret reveal lands here, one JSON object per line, in the
plugin's own data directory (mode 0600). Values are never logged — a key name and
an action, never the secret.

The log is the answer to "who changed my .env at 2am", so it is append-only by
construction: the only file operation this module performs is `open(..., "a")`.
"""

from __future__ import annotations

import json
import os
import time


def default_path() -> str:
    home = os.environ.get("HERMES_HOME", os.path.expanduser("~/.hermes"))
    return os.path.join(home, "plugin-data", "hermes-files", "audit.jsonl")


class Audit:
    def __init__(self, path: str | None = None):
        self.path = path or default_path()

    def _ensure(self) -> None:
        os.makedirs(os.path.dirname(self.path), exist_ok=True)

    def record(self, action: str, **fields) -> dict:
        row = {"at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "action": action}
        row.update({k: v for k, v in fields.items() if v is not None})
        self._ensure()
        fd = os.open(self.path, os.O_WRONLY | os.O_CREAT | os.O_APPEND, 0o600)
        with os.fdopen(fd, "a") as fh:
            fh.write(json.dumps(row, ensure_ascii=False) + "\n")
        return row

    def tail(self, limit: int = 50) -> list[dict]:
        if not os.path.exists(self.path):
            return []
        with open(self.path, "r", encoding="utf-8") as fh:
            lines = fh.readlines()[-limit:]
        out = []
        for line in lines:
            try:
                out.append(json.loads(line))
            except ValueError:
                continue
        return out
