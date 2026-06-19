"""Test isolation: point Fold at a throwaway DB before any app import."""
import os
import tempfile
from pathlib import Path

# Must be set BEFORE fold.config is imported anywhere.
_db = Path(tempfile.gettempdir()) / "fold_test.db"
for suffix in ("", "-wal", "-shm"):
    p = Path(str(_db) + suffix)
    if p.exists():
        p.unlink()
os.environ["FOLD_DB"] = str(_db)
os.environ.setdefault("FOLD_HONEYPOT_WARMUP", "3")
