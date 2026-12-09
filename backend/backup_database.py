"""Usage: python backup_database.py OUTPUT_PATH [--source SOURCE_PATH]."""
import sqlite3,argparse
from contextlib import closing
from pathlib import Path

def backup(source, target):
    source,target=Path(source).resolve(),Path(target).resolve()
    if not source.exists(): raise ValueError("Source database does not exist")
    if target.exists() or target==source: raise ValueError("Backup target must be new")
    target.parent.mkdir(parents=True,exist_ok=True)
    with closing(sqlite3.connect(source.as_uri()+"?mode=ro",uri=True)) as src,closing(sqlite3.connect(target)) as dst:
        src.backup(dst)
    return target

if __name__=="__main__":
    parser=argparse.ArgumentParser();parser.add_argument("output");parser.add_argument("--source",default=Path(__file__).with_name("travel.db"));args=parser.parse_args()
    print("Backup created:",backup(args.source,args.output))
