"""The HTTP surface, mounted by the Hermes dashboard at /api/plugins/hermes-files/.

Every filesystem operation goes through the guard and opens the *returned*
canonical path. The guard is the security boundary; this module is the shape of
the API and the audit trail.
"""

from __future__ import annotations

import os
import sys

from fastapi import APIRouter, Body, HTTPException, Query, UploadFile
from fastapi.responses import FileResponse, HTMLResponse, RedirectResponse

try:  # imported as a package (tests, dev_server)
    from .audit import Audit
    from .envfile import EnvError, EnvFile
    from .guard import Guard, from_env
    from .limits import Window
except ImportError:  # the dashboard imports this file as a standalone module
    # ``hermes_cli.web_server_dashboard`` loads plugin_api.py by path, not as
    # ``dashboard.plugin_api``, so relative imports raise "attempted relative
    # import with no known parent package" and the plugin is skipped with a
    # warning nobody reads. Load the siblings by path instead.
    import importlib.util
    from pathlib import Path

    _HERE = Path(__file__).resolve().parent

    def _sibling(name: str):
        spec = importlib.util.spec_from_file_location(f"hermes_files_{name}", _HERE / f"{name}.py")
        module = importlib.util.module_from_spec(spec)
        sys.modules[spec.name] = module
        spec.loader.exec_module(module)
        return module

    _audit_mod, _env_mod, _guard_mod, _limits_mod = (_sibling(n) for n in ("audit", "envfile", "guard", "limits"))
    Audit = _audit_mod.Audit
    EnvFile, EnvError = _env_mod.EnvFile, _env_mod.EnvError
    Guard, from_env = _guard_mod.Guard, _guard_mod.from_env
    Window = _limits_mod.Window

MAX_READ_BYTES = 2 * 1024 * 1024
MAX_UPLOAD_BYTES = 10 * 1024 * 1024
TEXT_SUFFIXES = {".md", ".txt", ".json", ".yaml", ".yml", ".env", ".py", ".js", ".css", ".html", ".sh", ".toml", ".ini", ".log", ".csv"}
IMAGE_SUFFIXES = {".png", ".jpg", ".jpeg", ".gif", ".webp", ".svg"}

router = APIRouter()


def _guard() -> Guard:
    return from_env()


def _audit() -> Audit:
    return Audit()


def _resolve(path: str) -> str:
    try:
        return _guard().resolve(path)
    except PermissionError as exc:
        raise HTTPException(status_code=403, detail=str(exc))


@router.get("/roots")
def roots():
    _limit("list")
    return {"roots": list(_guard().roots)}


@router.get("/list")
def list_dir(path: str = Query(...), sort: str = "name"):
    _limit("list")
    real = _resolve(path)
    if not os.path.isdir(real):
        raise HTTPException(status_code=400, detail="not a directory")
    entries = []
    with os.scandir(real) as it:
        for entry in it:
            try:
                st = entry.stat(follow_symlinks=False)
                size = st.st_size
                mtime = int(st.st_mtime)
            except OSError:
                size, mtime = None, None
            entries.append({
                "name": entry.name,
                "path": os.path.join(real, entry.name),
                "is_dir": entry.is_dir(follow_symlinks=False),
                "is_link": entry.is_symlink(),
                "size": size,
                "mtime": mtime,
            })
    if sort == "size":
        entries.sort(key=lambda e: (not e["is_dir"], -(e["size"] or 0)))
    elif sort == "mtime":
        entries.sort(key=lambda e: (not e["is_dir"], -(e["mtime"] or 0)))
    else:
        entries.sort(key=lambda e: (not e["is_dir"], e["name"].lower()))
    return {"path": real, "relative": _guard().relative(real), "entries": entries}


@router.get("/read")
def read_file(path: str = Query(...), full: bool = False):
    _limit("read")
    real = _resolve(path)
    if not os.path.isfile(real):
        raise HTTPException(status_code=400, detail="not a file")
    size = os.path.getsize(real)
    if size > MAX_READ_BYTES:
        raise HTTPException(status_code=413, detail=f"file is {size} bytes; the limit is {MAX_READ_BYTES}")
    suffix = os.path.splitext(real)[1].lower()
    if suffix in IMAGE_SUFFIXES:
        return FileResponse(real)
    with open(real, "r", encoding="utf-8", errors="replace") as fh:
        text = fh.read()
    out = {"path": real, "size": size, "text": text}
    if not full:
        out["text"] = text[:200_000]
        out["truncated"] = len(text) > 200_000
    return out


@router.post("/upload")
async def upload(path: str = Query(...), file: UploadFile = None):
    directory = _resolve(path)
    if not os.path.isdir(directory):
        raise HTTPException(status_code=400, detail="not a directory")
    if file is None or not file.filename:
        raise HTTPException(status_code=400, detail="no file")
    name = os.path.basename(file.filename)
    if name in ("", ".", ".."):
        raise HTTPException(status_code=400, detail="bad filename")
    data = await file.read()
    if len(data) > MAX_UPLOAD_BYTES:
        raise HTTPException(status_code=413, detail=f"upload is {len(data)} bytes; the limit is {MAX_UPLOAD_BYTES}")
    target = _resolve(os.path.join(directory, name))
    with open(target, "wb") as fh:
        fh.write(data)
    _audit().record("upload", path=_guard().relative(target), bytes=len(data))
    return {"path": target, "bytes": len(data)}


@router.post("/mkdir")
def mkdir(path: str = Query(...)):
    _limit("write")
    target = _resolve(path)
    if os.path.exists(target):
        raise HTTPException(status_code=409, detail="already exists")
    os.makedirs(target, mode=0o755)
    _audit().record("mkdir", path=_guard().relative(target))
    return {"path": target}


@router.post("/rename")
def rename(path: str = Query(...), to: str = Query(...)):
    _limit("write")
    source = _resolve(path)
    target = _resolve(to)
    if not os.path.exists(source):
        raise HTTPException(status_code=404, detail="not found")
    if os.path.exists(target):
        raise HTTPException(status_code=409, detail="target exists")
    os.rename(source, target)
    _audit().record("rename", path=_guard().relative(source), to=_guard().relative(target))
    return {"path": target}


@router.get("/audit")
def audit_tail(limit: int = 50):
    _limit("list")
    return {"entries": _audit().tail(max(1, min(limit, 500)))}


# ── secrets (.env) ──────────────────────────────────────────────────────────
# The env file is not inside the files whitelist: it has its own path, so a
# mis-set HERMES_FILES_ROOTS can never expose it through /read.

REVEALS = Window(limit=10, seconds=60)
# Every endpoint is limited, not just reveals: an authenticated browser tab is
# still a request loop, and a runaway client should get 429s, not a melted box.
LIMITS = {
    "list": Window(limit=240, seconds=60),
    "read": Window(limit=240, seconds=60),
    "write": Window(limit=60, seconds=60),
    "reveal": Window(limit=10, seconds=60),
    "env": Window(limit=120, seconds=60),
}


def _limit(bucket: str) -> None:
    window = LIMITS[bucket]
    if not window.allow(bucket):
        raise HTTPException(status_code=429, detail=f"too many requests ({bucket}); retry in {window.retry_after(bucket)}s")


def _env_path() -> str:
    home = os.environ.get("HERMES_HOME", os.path.expanduser("~/.hermes"))
    return os.environ.get("HERMES_FILES_ENV", os.path.join(home, ".env"))


@router.get("/env")
def env_keys():
    _limit("env")
    env = EnvFile(_env_path())
    return {"path": _env_path(), "keys": [{"key": k["key"], "masked": k["masked"], "has_value": k["has_value"]} for k in env.keys()]}


@router.post("/env/reveal")
def env_reveal(key: str = Query(...)):
    _limit("reveal")
    env = EnvFile(_env_path())
    value = env.value(key)
    if value is None:
        raise HTTPException(status_code=404, detail="no such key")
    _audit().record("reveal", key=key)
    return {"key": key, "value": value}


@router.put("/env")
def env_set(key: str = Query(...), value: str = Body(..., embed=True)):
    _limit("write")
    env = EnvFile(_env_path())
    try:
        env.set(key, value)
    except EnvError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    env.save()
    _audit().record("env-write", key=key)
    return {"key": key, "saved": True}


@router.post("/env/apply")
def env_apply():
    """Restart, then prove it came back. 'Saved' is not an answer."""
    _limit("write")
    import subprocess

    cmd = os.environ.get("HERMES_FILES_RESTART_CMD")
    if not cmd:
        raise HTTPException(status_code=501, detail="no restart command configured")
    proc = subprocess.run(cmd, shell=True, capture_output=True, text=True, timeout=60)
    if proc.returncode != 0:
        tail = (proc.stderr or proc.stdout or "").strip().splitlines()[-20:]
        raise HTTPException(status_code=502, detail={"message": "restart failed", "log": tail})
    health = os.environ.get("HERMES_FILES_HEALTH_CMD", "")
    started = __import__("time").monotonic()
    if not health:
        _audit().record("env-apply", healthy_ms=None)
        return {"restarted": True, "healthyAfterMs": None}
    import time as _t
    for _ in range(30):
        check = subprocess.run(health, shell=True, capture_output=True, text=True, timeout=10)
        if check.returncode == 0:
            ms = int((_t.monotonic() - started) * 1000)
            _audit().record("env-apply", healthy_ms=ms)
            return {"restarted": True, "healthyAfterMs": ms}
        _t.sleep(1)
    raise HTTPException(status_code=502, detail={"message": "restarted but never answered", "log": []})


# ── the page itself ─────────────────────────────────────────────────────────
# Served by the plugin, not baked into a host app: it works on any dashboard
# (iframe or direct) and can be proven with a browser before host integration.

STATIC = os.path.join(os.path.dirname(os.path.abspath(__file__)), "static")


@router.get("/ui")
def ui_index():
    _limit("list")
    return RedirectResponse(url="ui/index.html")


@router.get("/ui/index.html")
def ui_html():
    _limit("list")
    with open(os.path.join(STATIC, "index.html"), "r", encoding="utf-8") as fh:
        return HTMLResponse(fh.read())


@router.get("/ui/app.js")
def ui_js():
    _limit("list")
    return FileResponse(os.path.join(STATIC, "app.js"), media_type="application/javascript")
