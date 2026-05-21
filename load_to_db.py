# load_to_db.py
import json, pathlib
from db import init_db, insert_many

def load_all(json_dir: pathlib.Path):
    init_db()
    for f in json_dir.iterdir():
        if f.suffix != ".json":
            continue
        rows = json.loads(f.read_text(encoding="utf-8"))
        insert_many(rows)
        print(f"✅ {f.name} → DB")

if __name__ == "__main__":
    load_all(pathlib.Path("./structured"))