"""Build a Marketplace/HACS release candidate ZIP; never publish or deploy."""

import json
import sys
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile

root = Path(__file__).resolve().parents[1]
component = root / "custom_components/bermuda_map"
version = json.loads((component / "manifest.json").read_text())["version"]
if len(sys.argv) > 1 and sys.argv[1].removeprefix("v") != version:
    raise SystemExit("Tag/manifest version mismatch")
out = root / "dist/bermuda_map.zip"
out.parent.mkdir(exist_ok=True)
with ZipFile(out, "w", ZIP_DEFLATED) as archive:
    for path in sorted(component.rglob("*")):
        if path.is_file() and "__pycache__" not in path.parts and path.suffix != ".pyc":
            archive.write(path, path.relative_to(component))
print(f"{out} ({version}); local artifact only, not a published release")
