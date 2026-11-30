"""Fast offline scaffold checks; deliberately not a substitute for HA validation."""

import ast
import json
import subprocess
import sys
from pathlib import Path

root = Path(__file__).resolve().parents[1]
for path in root.rglob("*.py"):
    if ".git" not in path.parts:
        ast.parse(path.read_text(), filename=str(path))
for path in root.rglob("*.json"):
    if ".git" not in path.parts:
        json.loads(path.read_text())
component = root / "custom_components/bermuda_map"
manifest = json.loads((component / "manifest.json").read_text())
assert manifest["domain"] == component.name
assert "bermuda" in manifest["dependencies"]
hacs = json.loads((root / "hacs.json").read_text())
assert not hacs.get("zip_release", False), (
    "Development branch installation must use the repository archive, not an unpublished release asset"
)
assert "filename" not in hacs, (
    "Do not route branch installs to a release-only ZIP filename"
)
assert len(list((root / "custom_components").iterdir())) == 1

constants = {}
exec((component / "const.py").read_text(), constants)
assert constants["VERSION"] == manifest["version"]
assert manifest["config_flow"] and manifest["requirements"] == []
assert json.loads((component / "strings.json").read_text()) == json.loads(
    (component / "translations/en.json").read_text()
)
assert (component / "brand/icon.png").read_bytes().startswith(b"\x89PNG\r\n\x1a\n")
for path in (component / "frontend").glob("*.js"):
    subprocess.run(["node", "--check", str(path)], check=True)
subprocess.run(
    [sys.executable, "-m", "unittest", "discover", "-s", "tests", "-v"],
    cwd=root,
    check=True,
)
print(
    "Python syntax, JSON, metadata, branding, ES module syntax and focused synthetic checks passed."
)
