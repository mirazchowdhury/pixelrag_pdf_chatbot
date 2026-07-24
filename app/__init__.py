"""PixelRAG PDF chatbot application package."""

from __future__ import annotations

import ctypes
import sys
from pathlib import Path


def _preload_project_sqlite() -> None:
    """Use the modern SQLite DLL bundled in this Windows virtual environment."""
    if sys.platform != "win32":
        return
    sqlite_dll = Path(sys.executable).resolve().parent / "sqlite3.dll"
    if sqlite_dll.exists():
        ctypes.WinDLL(str(sqlite_dll))


_preload_project_sqlite()
