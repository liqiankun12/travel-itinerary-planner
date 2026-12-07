"""Usage: python backup_database.py OUTPUT_PATH; preserves source database."""
import sqlite3,sys
from pathlib import Path
source=Path(__file__).with_name("travel.db")
target=Path(sys.argv[1]).resolve()
if not source.exists(): raise SystemExit("Source database does not exist")
if target.exists() or target==source.resolve(): raise SystemExit("Backup target must be new")
target.parent.mkdir(parents=True,exist_ok=True)
with sqlite3.connect(source.as_uri()+"?mode=ro",uri=True) as src,sqlite3.connect(target) as dst:
    src.backup(dst)
print("Backup created:",target)
