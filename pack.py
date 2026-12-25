"""python3 pack.py <file>: all country results in one compressed file."""
import gzip, json, sys
from pathlib import Path
out = Path(sys.argv[1]); out.parent.mkdir(parents=True, exist_ok=True)
files = {f.name: json.loads(f.read_text("utf8")) for f in sorted(Path("site/data").glob("*.json"))}
if not files.get("index.json"): sys.exit("no results")
out.write_bytes(gzip.compress(json.dumps(files, ensure_ascii=False, separators=(",", ":")).encode(), 9, mtime=0))
