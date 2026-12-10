"""Path confinement for hermes-files.

The only thing standing between a customer's whole disk and a web form. Rules:

  * every path resolves through ``os.path.realpath`` first, and the callers must
    open the *returned* path — never the raw input (that is the symlink swap
    window);
  * the resolved path must sit inside one of the configured roots;
  * ``/`` and the home directory itself may not be roots: a root that contains
    everything is not a whitelist.

Raises ``PermissionError`` for anything outside. Callers turn that into 403.
"""

from __future__ import annotations

import os
from typing import Iterable

DEFAULT_ROOT_NAMES = ("files",)


class Guard:
    def __init__(self, roots: Iterable[str]):
        cleaned = []
        for raw in roots:
            if not raw:
                continue
            path = os.path.realpath(os.path.expanduser(str(raw)))
            if path == os.path.sep or path == os.path.expanduser("~"):
                raise ValueError(f"refusing an over-broad root: {path}")
            cleaned.append(path)
        if not cleaned:
            raise ValueError("at least one root is required")
        self.roots = tuple(cleaned)

    def resolve(self, candidate: str) -> str:
        """Return the canonical path, or raise PermissionError."""
        if candidate is None or str(candidate).strip() == "":
            raise PermissionError("empty path")
        raw = str(candidate)
        if "\x00" in raw:
            raise PermissionError("NUL byte in path")
        expanded = os.path.expanduser(raw)
        if not os.path.isabs(expanded):
            raise PermissionError("path must be absolute")
        real = os.path.realpath(expanded)
        for root in self.roots:
            if real == root or real.startswith(root + os.path.sep):
                return real
        raise PermissionError(f"outside the allowed roots: {raw}")

    def relative(self, candidate: str) -> str:
        """Path relative to its root — what the UI shows."""
        real = self.resolve(candidate)
        for root in self.roots:
            if real == root:
                return "."
            if real.startswith(root + os.path.sep):
                return os.path.relpath(real, root)
        raise PermissionError("outside the allowed roots")


def from_env(env: dict | None = None) -> Guard:
    env = env if env is not None else os.environ
    raw = env.get("HERMES_FILES_ROOTS", "")
    roots = [p for p in raw.split(os.pathsep) if p.strip()] or [
        os.path.join(os.path.expanduser("~"), name) for name in DEFAULT_ROOT_NAMES
    ]
    return Guard(roots)
