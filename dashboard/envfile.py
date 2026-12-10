"""A .env editor that does not reformat the file.

A naive `dict` round-trip reorders keys, drops comments and normalises quotes —
which makes every later diff noise and, worse, can change the meaning of a value.
So the file is handled as a list of lines: only the line being changed is
rewritten, everything else is preserved byte for byte.
"""

from __future__ import annotations

import os
import re
import tempfile

KEY_RE = re.compile(r"^(?:export\s+)?([A-Za-z_][A-Za-z0-9_]*)\s*=(.*)$")


class EnvError(ValueError):
    """Bad input, refused before anything touches the disk."""


class EnvFile:
    def __init__(self, path: str):
        self.path = path
        self.lines: list[str] = []
        self._read()

    def _read(self) -> None:
        if not os.path.exists(self.path):
            self.lines = []
            return
        with open(self.path, "r", encoding="utf-8", newline="") as fh:
            self.lines = fh.readlines()

    # --- reads ---------------------------------------------------------
    def keys(self) -> list[dict]:
        out = []
        for idx, line in enumerate(self.lines):
            m = KEY_RE.match(line.rstrip("\n"))
            if not m:
                continue
            key, raw = m.group(1), m.group(2).strip()
            out.append({"key": key, "masked": self._mask(raw), "line": idx, "has_value": bool(raw)})
        return out

    def value(self, key: str) -> str | None:
        for line in self.lines:
            m = KEY_RE.match(line.rstrip("\n"))
            if m and m.group(1) == key:
                return self._unquote(m.group(2).strip())
        return None

    @staticmethod
    def _unquote(raw: str) -> str:
        if len(raw) >= 2 and raw[0] == raw[-1] and raw[0] in ("\"", "'"):
            return raw[1:-1]
        return raw

    @staticmethod
    def _mask(raw: str) -> str:
        value = EnvFile._unquote(raw)
        if not value:
            return ""
        if len(value) <= 6:
            return "•" * len(value)
        return value[:2] + "•" * (len(value) - 4) + value[-2:]

    # --- writes --------------------------------------------------------
    def set(self, key: str, value: str) -> None:
        if not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", key):
            raise EnvError(f"invalid key name: {key!r}")
        if "\n" in value or "\r" in value:
            raise EnvError("a value may not contain a newline")
        needs_quotes = any(c in value for c in " #\t\"'") or value == ""
        rendered = f'{key}="{value}"' if needs_quotes else f"{key}={value}"
        for idx, line in enumerate(self.lines):
            m = KEY_RE.match(line.rstrip("\n"))
            if m and m.group(1) == key:
                prefix = "export " if line.lstrip().startswith("export ") else ""
                self.lines[idx] = f"{prefix}{rendered}\n"
                return
        if self.lines and not self.lines[-1].endswith("\n"):
            self.lines[-1] += "\n"
        self.lines.append(f"{rendered}\n")

    def save(self) -> None:
        """Atomic: write a sibling temp file, fsync, then os.replace."""
        directory = os.path.dirname(self.path) or "."
        os.makedirs(directory, exist_ok=True)
        # Always 0600: this file holds provider keys. A .env that was created
        # world-readable stays that way until something rewrites it, so rewriting
        # is our chance to tighten it rather than pass the mistake along.
        mode = 0o600
        fd, tmp = tempfile.mkstemp(dir=directory, prefix=".env.", suffix=".tmp")
        try:
            with os.fdopen(fd, "w", encoding="utf-8", newline="") as fh:
                fh.writelines(self.lines)
                fh.flush()
                os.fsync(fh.fileno())
            os.chmod(tmp, mode)
            os.replace(tmp, self.path)
        except BaseException:
            if os.path.exists(tmp):
                os.unlink(tmp)
            raise

    def text(self) -> str:
        return "".join(self.lines)
