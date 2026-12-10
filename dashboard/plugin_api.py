"""The HTTP surface, mounted by the Hermes dashboard at /api/plugins/hermes-files/.

Every filesystem operation goes through the guard and opens the *returned*
canonical path. The guard is the security boundary; this module is the shape of
the API and the audit trail.
"""

from __future__ import annotations

import os

from fastapi import APIRouter, HTTPException, Query, UploadFile
from fastapi.responses import FileResponse

from .audit import Audit
from .guard import Guard, from_env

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
    return {"roots": list(_guard().roots)}


@router.get("/list")
def list_dir(path: str = Query(...), sort: str = "name"):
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
    target = _resolve(path)
    if os.path.exists(target):
        raise HTTPException(status_code=409, detail="already exists")
    os.makedirs(target, mode=0o755)
    _audit().record("mkdir", path=_guard().relative(target))
    return {"path": target}


@router.post("/rename")
def rename(path: str = Query(...), to: str = Query(...)):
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
    return {"entries": _audit().tail(max(1, min(limit, 500)))}
