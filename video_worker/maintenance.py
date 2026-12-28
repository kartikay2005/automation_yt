"""Inspect abandoned partial renders under the output directory."""
import argparse
import json
import re
import time
from pathlib import Path
from .production import exclusive
from .queue import default_store

def maintain(apply=False):
    with exclusive():
        store = default_store()
        active = {r["id"] for r in store.list() if r["status"] in ("GENERATING","RENDERING","VALIDATING")}
        candidates = []
        for folder in Path("output").iterdir():
            if not folder.is_dir() or not re.fullmatch(r"[0-9a-f]{32}", folder.name) or folder.name in active:
                continue
            partial = folder / "video.part.mp4"
            if partial.is_file() and time.time() - partial.stat().st_mtime > 7*86400:
                candidates.append(str(partial))
                if apply:
                    partial.unlink()
        return {"removed" if apply else "candidates":candidates}

if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--apply", action="store_true")
    print(json.dumps(maintain(parser.parse_args().apply), indent=2))
