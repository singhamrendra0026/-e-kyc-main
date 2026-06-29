#!/usr/bin/env python3
"""Tiny CLI viewer for the JSONL audit log."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from audit_sink import read_audit_events


def _existing_audit_files(base_path: Path, max_files: int) -> list[Path]:
    files = [base_path]
    for idx in range(1, max_files):
        rotated = base_path.with_name(f"{base_path.stem}.{idx}{base_path.suffix}")
        if rotated.exists():
            files.append(rotated)
    return files


def _load_events(path: Path, event: str | None, tail: int, include_rotated: bool, max_files: int) -> list[dict]:
    if not include_rotated:
        return read_audit_events(str(path), tail=tail, event=event)

    events: list[dict] = []
    for file_path in _existing_audit_files(path, max_files=max(2, max_files)):
        events.extend(read_audit_events(str(file_path), tail=10_000, event=event))
    return events[-tail:]


def main() -> int:
    parser = argparse.ArgumentParser(description="View the eKYC audit JSONL log")
    parser.add_argument("--path", default=None, help="Path to the JSONL audit log")
    parser.add_argument("--tail", type=int, default=50, help="Number of recent records to show")
    parser.add_argument("--event", default=None, help="Filter by event name")
    parser.add_argument("--pretty", action="store_true", help="Pretty-print JSON output")
    parser.add_argument("--include-rotated", action="store_true", help="Include rotated audit files")
    parser.add_argument("--max-files", type=int, default=5, help="Maximum number of retained audit files to scan")
    args = parser.parse_args()

    path = Path(args.path or "./logs/ekyc_audit.jsonl").expanduser()
    events = _load_events(path, args.event, max(1, args.tail), args.include_rotated, max(2, args.max_files))

    for entry in events:
        if args.pretty:
            print(json.dumps(entry, indent=2, ensure_ascii=False))
        else:
            print(json.dumps(entry, ensure_ascii=False))

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
