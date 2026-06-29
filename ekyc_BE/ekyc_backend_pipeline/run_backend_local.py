#!/usr/bin/env python3
"""Local backend launcher for Windows/macOS/Linux.

This script replaces the manual PowerShell command sequence for running the
backend without Docker.

Usage:
  python run_backend_local.py
  python run_backend_local.py --host 0.0.0.0 --port 8765
  python run_backend_local.py --skip-install
"""

from __future__ import annotations

import argparse
import subprocess
import sys
from pathlib import Path


def _run(cmd: list[str], cwd: Path) -> None:
    print(">", " ".join(cmd))
    subprocess.run(cmd, cwd=str(cwd), check=True)


def _check_python_version() -> bool:
    v = sys.version_info
    if v.major != 3 or v.minor not in (11, 12):
        print(
            "[WARN] Recommended Python version is 3.11 or 3.12 for this backend.",
            file=sys.stderr,
        )
        print(
            f"[WARN] Current interpreter: {sys.executable} (Python {v.major}.{v.minor}.{v.micro})",
            file=sys.stderr,
        )
        if v.minor >= 13:
            print(
                "[ERROR] Python 3.13 has known NumPy/OpenCV issues in this project.",
                file=sys.stderr,
            )
            print(
                "[ERROR] Please run this script with Python 3.12, for example:",
                file=sys.stderr,
            )
            print(
                "        py -3.12 run_backend_local.py",
                file=sys.stderr,
            )
            return False
    return True


def main() -> int:
    parser = argparse.ArgumentParser(description="Run eKYC backend locally without Docker")
    parser.add_argument("--host", default="0.0.0.0", help="WebSocket host (default: 0.0.0.0)")
    parser.add_argument("--port", type=int, default=8765, help="WebSocket port (default: 8765)")
    parser.add_argument(
        "--skip-install",
        action="store_true",
        help="Skip pip install -r requirements.txt",
    )
    args = parser.parse_args()

    repo_dir = Path(__file__).resolve().parent
    requirements = repo_dir / "requirements.txt"
    server = repo_dir / "websocket_server.py"

    if not requirements.exists():
        print(f"[ERROR] Missing requirements file: {requirements}", file=sys.stderr)
        return 1
    if not server.exists():
        print(f"[ERROR] Missing server file: {server}", file=sys.stderr)
        return 1

    if not _check_python_version():
        return 2

    try:
        if not args.skip_install:
            _run([sys.executable, "-m", "pip", "install", "--upgrade", "pip", "setuptools", "wheel"], repo_dir)
            _run([sys.executable, "-m", "pip", "install", "-r", str(requirements)], repo_dir)

        _run(
            [
                sys.executable,
                str(server),
                "--host",
                args.host,
                "--port",
                str(args.port),
            ],
            repo_dir,
        )
    except subprocess.CalledProcessError as exc:
        print(f"[ERROR] Command failed with exit code {exc.returncode}", file=sys.stderr)
        return exc.returncode
    except KeyboardInterrupt:
        print("\n[INFO] Backend stopped by user")
        return 0

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
