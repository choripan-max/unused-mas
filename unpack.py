"""python3 unpack.py <file> <folder>: the country files of an earlier run."""
import gzip, json, sys
from pathlib import Path
out = Path(sys.argv[2]); out.mkdir(parents=True, exist_ok=True)
for name, data in json.loads(gzip.decompress(Path(sys.argv[1]).read_bytes())).items():
    if name != "index.json" and name.replace(".json", "").isalpha(): (out / name).write_text(json.dumps(data, ensure_ascii=False), "utf8")
