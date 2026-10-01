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
    forbidden_api = tuple(policy["forbidden_api_src"])
    errors: list[str] = []
    for path in ROOT.rglob("*.py"):
        if any(part in {".venv", "__pycache__"} for part in path.parts):
            continue
        relative = path.relative_to(ROOT).as_posix()
        modules = imported_modules(path)
        if relative.startswith("api/"):
            for module in modules:
                if module.startswith(forbidden_api):
                    errors.append(f"{relative}: API imports forbidden lower component {module}")
        if relative.startswith(
            ("src/rag/", "src/agents/", "src/chatbot/", "src/llm/", "src/core/")
        ):
            for module in modules:
                if module == "api" or module.startswith(("api.", "src.services")):
                    errors.append(f"{relative}: lower layer imports higher layer {module}")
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
