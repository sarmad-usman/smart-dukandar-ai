"""Back up the Smart Dukandar database.

    python scripts/backup.py                 # writes backups/dukandar-YYYYmmdd-HHMMSS.db (SQLite) or .sql.gz (Postgres)
    python scripts/backup.py --keep 14       # keep only the 14 newest backups in that folder
    python scripts/backup.py --out /path     # another folder

SQLite uses the online backup API, so it is safe while the app is running.
Postgres uses pg_dump (it must be installed) with DATABASE_URL.
Restore steps are in docs/BACKUP.md.
"""
import argparse
import gzip
import os
import shutil
import sqlite3
import subprocess
import sys
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def sqlite_path() -> Path:
    return Path(os.environ.get("DUKANDAR_DB", "dukandar.db"))


def backup_sqlite(dest: Path) -> Path:
    src = sqlite_path()
    if not src.exists():
        sys.exit(f"No database found at {src}")
    out = dest / f"dukandar-{datetime.now():%Y%m%d-%H%M%S}.db"
    a, b = sqlite3.connect(src), sqlite3.connect(out)
    try:
        a.backup(b)
    finally:
        b.close()
        a.close()
    check = sqlite3.connect(out)
    try:
        if check.execute("PRAGMA integrity_check").fetchone()[0] != "ok":
            out.unlink()
            sys.exit("Backup failed the integrity check and was removed.")
    finally:
        check.close()
    return out


def backup_postgres(dest: Path) -> Path:
    if not shutil.which("pg_dump"):
        sys.exit("pg_dump is not installed. Install the PostgreSQL client tools first.")
    out = dest / f"dukandar-{datetime.now():%Y%m%d-%H%M%S}.sql.gz"
    proc = subprocess.run(["pg_dump", "--no-owner", "--dbname", os.environ["DATABASE_URL"]], capture_output=True)
    if proc.returncode != 0:
        sys.exit("pg_dump failed: " + proc.stderr.decode(errors="replace")[:300])
    with gzip.open(out, "wb") as f:
        f.write(proc.stdout)
    return out


def prune(dest: Path, keep: int) -> None:
    files = sorted([p for p in dest.glob("dukandar-*") if p.suffix in (".db", ".gz")], key=lambda p: p.name, reverse=True)
    for old in files[keep:]:
        old.unlink()


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--out", default=str(ROOT / "backups"))
    ap.add_argument("--keep", type=int, default=0, help="keep only the newest N backups (0 = keep all)")
    args = ap.parse_args()
    dest = Path(args.out)
    dest.mkdir(parents=True, exist_ok=True)
    out = backup_postgres(dest) if os.environ.get("DATABASE_URL") else backup_sqlite(dest)
    if args.keep > 0:
        prune(dest, args.keep)
    print(f"Backup written: {out} ({out.stat().st_size // 1024} KB)")


if __name__ == "__main__":
    main()
