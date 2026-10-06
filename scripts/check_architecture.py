"""Validate architecture rules; application runtime logic does not belong here."""

from __future__ import annotations

import ast
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
POLICY = ROOT / ".agent" / "context" / "structure.json"


def load_policy() -> dict[str, object]:
    """Read JSON body after required YAML front matter."""
    text = POLICY.read_text(encoding="utf-8")
    parts = text.split("---", 2)
    return json.loads(parts[2])


def imported_modules(path: Path) -> list[str]:
    """Return absolute module names imported by a Python module."""
    tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
    modules: list[str] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            modules.extend(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module:
            modules.append(node.module)
    return modules


def main() -> int:
    """Print all architecture violations and return a non-zero status on failure."""
    policy = load_policy()
    allowed_by_folder: dict[str, list[str]] = policy["allowed_src_imports"]  # type: ignore[assignment]
    errors: list[str] = []
    for path in ROOT.rglob("*.py"):
        if any(part in {".venv", "__pycache__"} for part in path.parts):
            continue
        relative = path.relative_to(ROOT).as_posix()
        modules = imported_modules(path)
        folder = next((f for f in allowed_by_folder if relative.startswith(f)), None)
        if folder is not None:
            allowed = tuple(allowed_by_folder[folder])
            for module in modules:
                if module == "api" or module.startswith("api."):
                    if not folder.startswith("api/"):
                        errors.append(f"{relative}: lower layer imports API module {module}")
                elif module.startswith("src.") and not module.startswith(allowed):
                    errors.append(f"{relative}: forbidden import {module} (allowed: {allowed})")
        if relative != "src/core/config.py" and re.search(
            r"\bos\.getenv\s*\(", path.read_text(encoding="utf-8")
        ):
            errors.append(f"{relative}: os.getenv is only allowed in src/core/config.py")
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"), filename=str(path))):
            if (
                isinstance(node, ast.Constant)
                and isinstance(node.value, str)
                and len(node.value) > 240
            ):
                errors.append(f"{relative}: long string literal may be an inline prompt")
    if errors:
        print("Architecture check failed:")
        print("\n".join(f"- {error}" for error in errors))
        return 1
    print("Architecture check passed.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
