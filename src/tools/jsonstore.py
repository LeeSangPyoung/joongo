"""
스레드 안전 JSON 저장소 — 스케줄러 스레드 + FastAPI 핸들러가 같은 파일을 동시 read-modify-write
할 때 발생하던 lost update/파일 손상 방지.
- 전역 재진입 락(RLock)으로 직렬화
- atomic write: 임시파일에 쓰고 os.replace (쓰다 끊겨도 원본 안 깨짐)
- load: 손상 시 default 폴백 (영구 500 방지)
"""
from __future__ import annotations
import json
import os
import pathlib
import threading

_LOCK = threading.RLock()


def load_json(path, default):
    with _LOCK:
        try:
            return json.loads(pathlib.Path(path).read_text(encoding="utf-8"))
        except Exception:
            return default


def save_json(path, data):
    with _LOCK:
        p = pathlib.Path(path)
        p.parent.mkdir(parents=True, exist_ok=True)
        tmp = p.with_suffix(p.suffix + ".tmp")
        tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
        os.replace(tmp, p)   # 원자적 교체


def update_json(path, default, fn):
    """원자적 read-modify-write: 락 안에서 load→fn(data)→save. fn은 새 data를 반환."""
    with _LOCK:
        data = fn(load_json(path, default))
        save_json(path, data)
        return data
