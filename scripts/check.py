"""Fast offline scaffold checks; deliberately not a substitute for HA validation."""
import ast
import json
from pathlib import Path
import subprocess
import sys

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
assert manifest["dependencies"] == ["bermuda"]
assert manifest["config_flow"] and manifest["requirements"] == []
assert json.loads((component / "strings.json").read_text()) == json.loads(
    (component / "translations/en.json").read_text())
assert (component / "brand/icon.png").read_bytes().startswith(b"\x89PNG\r\n\x1a\n")
subprocess.run([sys.executable, "-m", "unittest", "discover", "-s", "tests", "-v"],
               cwd=root, check=True)
print("Python syntax, JSON, scaffold metadata, branding and adapter smoke checks passed.")
