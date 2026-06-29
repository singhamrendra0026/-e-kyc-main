import json
import os
import threading
from collections import deque
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


_LOCK = threading.Lock()
_SENSITIVE_KEYS = {
    "token",
    "authorization",
    "api_key",
    "apikey",
    "password",
    "secret",
    "frame",
    "data",
    "image",
    "images",
}

_MORPH_AUDIT_KEYS = {
    "score",
    "label",
    "confidence",
    "decision_margin",
    "threshold",
    "domain_scores",
    "feature_flags",
    "decision_reason",
    "hybrid_enabled",
    "execution_time_ms",
    "total_execution_time_ms",
    "successful_domains",
    "failed_domains",
}


def _env_bool(name: str, default: bool) -> bool:
    raw = str(os.getenv(name, "")).strip().lower()
    if not raw:
        return default
    return raw in {"1", "true", "yes", "y", "on"}


def _default_path() -> Path:
    root = Path(__file__).resolve().parent
    return root / "logs" / "ekyc_audit.jsonl"


def _env_int(name: str, default: int) -> int:
    raw = os.getenv(name, "").strip()
    if not raw:
        return default
    try:
        return max(0, int(raw))
    except ValueError:
        return default


def _sanitize(value: Any, key_hint: str = "") -> Any:
    if isinstance(value, dict):
        out = {}
        for k, v in value.items():
            lk = str(k).lower()
            if lk in _SENSITIVE_KEYS:
                if isinstance(v, str):
                    out[k] = f"<redacted:{len(v)}chars>"
                elif isinstance(v, list):
                    out[k] = f"<redacted:list:{len(v)}>"
                else:
                    out[k] = "<redacted>"
            else:
                out[k] = _sanitize(v, key_hint=lk)
        return out
    if isinstance(value, list):
        return [_sanitize(v, key_hint=key_hint) for v in value]
    if isinstance(value, str):
        if "base64" in value.lower() and len(value) > 64:
            return f"<redacted_base64:{len(value)}chars>"
        return value if len(value) <= 512 else f"{value[:160]}...<truncated:{len(value)}chars>"
    return value


def _augment_morph_payload(payload: dict[str, Any]) -> dict[str, Any]:
    """Normalize morph_detect_completed payload to include known additive fields when present."""
    if not isinstance(payload, dict):
        return {}

    out = dict(payload)
    decision = out.get("decision")
    if isinstance(decision, dict):
        for key in _MORPH_AUDIT_KEYS:
            if key in decision and key not in out:
                out[key] = decision[key]
    return out


def _rotate_jsonl_if_needed(target: Path) -> None:
    max_bytes = _env_int("AUDIT_LOG_MAX_BYTES", 5 * 1024 * 1024)
    max_files = _env_int("AUDIT_LOG_MAX_FILES", 5)

    if max_bytes <= 0 or max_files <= 1 or not target.exists():
        return

    try:
        if target.stat().st_size < max_bytes:
            return
    except OSError:
        return

    oldest = target.with_name(f"{target.stem}.{max_files - 1}{target.suffix}")
    if oldest.exists():
        try:
            oldest.unlink()
        except OSError:
            pass

    for idx in range(max_files - 2, 0, -1):
        src = target.with_name(f"{target.stem}.{idx}{target.suffix}")
        dst = target.with_name(f"{target.stem}.{idx + 1}{target.suffix}")
        if src.exists():
            try:
                src.rename(dst)
            except OSError:
                pass

    rotated = target.with_name(f"{target.stem}.1{target.suffix}")
    try:
        target.rename(rotated)
    except OSError:
        return


def log_audit_event(event_type: str, payload: dict | None = None) -> None:
    if not _env_bool("AUDIT_LOG_ENABLED", False):
        return

    target = Path(os.getenv("AUDIT_LOG_PATH", str(_default_path()))).expanduser()
    target.parent.mkdir(parents=True, exist_ok=True)

    safe_payload = payload or {}
    if event_type == "morph_detect_completed":
        safe_payload = _augment_morph_payload(safe_payload)

    record = {
        "ts": datetime.now(timezone.utc).isoformat(),
        "event": event_type,
        "payload": _sanitize(safe_payload),
    }

    line = json.dumps(record, ensure_ascii=True)
    with _LOCK:
        _rotate_jsonl_if_needed(target)
        with target.open("a", encoding="utf-8") as f:
            f.write(line + "\n")


def read_audit_events(path: str | None = None, tail: int = 50, event: str | None = None) -> list[dict[str, Any]]:
    target = Path(path or os.getenv("AUDIT_LOG_PATH", str(_default_path()))).expanduser()
    if not target.exists():
        return []

    tail = max(1, int(tail))
    recent: deque[dict[str, Any]] = deque(maxlen=tail)
    with target.open("r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            try:
                entry = json.loads(line)
            except json.JSONDecodeError:
                continue
            if event and entry.get("event") != event:
                continue
            recent.append(entry)
    return list(recent)
