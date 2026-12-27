"""Timestamped SQLite online backup utility for FashionZone 04.

Usage:
    python3 Database/backup.py
    python3 Database/backup.py --keep 14
"""
from __future__ import annotations

import argparse
import sqlite3
import sys
from datetime import datetime, timezone
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
if str(BASE_DIR) not in sys.path:
    sys.path.insert(0, str(BASE_DIR))

from Backend.config import DATABASE_DIR, Settings

BACKUP_DIR = DATABASE_DIR / "backups"


def create_backup(keep: int = 30) -> Path:
    db_path = Settings.DB_PATH
    if not db_path.exists():
        raise FileNotFoundError(f"Database file not found at {db_path}. Run seed first.")

    BACKUP_DIR.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
    backup_file = BACKUP_DIR / f"fashionzone04_backup_{stamp}.db"

    src = sqlite3.connect(str(db_path))
    dst = sqlite3.connect(str(backup_file))
    try:
        src.backup(dst)
    finally:
        dst.close()
        src.close()

    # Rotate older backups
    backups = sorted(BACKUP_DIR.glob("fashionzone04_backup_*.db"))
    if keep > 0 and len(backups) > keep:
        for old in backups[: len(backups) - keep]:
            old.unlink(missing_ok=True)

    return backup_file


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Create a consistent SQLite backup for FashionZone 04.")
    parser.add_argument("--keep", type=int, default=30, help="Number of recent backups to retain.")
    args = parser.parse_args()
    out = create_backup(keep=args.keep)
    print(f"Backup created successfully: {out}")
