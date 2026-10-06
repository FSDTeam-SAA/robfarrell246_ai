"""Verify template files and naming; application runtime logic does not belong here."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
POLICY = ROOT / ".agent" / "context" / "structure.json"
REQUIRED_DIRS = [
    "api/controllers",
    "api/schemas",
    "src/core",
    "src/services",
    "src/llm/providers",
    "src/prompts/system",
    "src/prompts/rag",
    "src/prompts/agent",
    "src/prompts/analysis",
    "src/integrations/providers",
    "src/integrations/clients",
    "src/analysis",
    "configs/visionitforme",
    "src/rag/loaders",
    "src/rag/chunkers",
    "src/rag/embeddings",
    "src/rag/vectorstores",
    "src/rag/retrievers",
    "src/rag/rerankers",
    "src/rag/pipelines",
    "src/agents/tools",
    "src/agents/graphs",
    "src/agents/planners",
    "src/chatbot/memory",
    "src/chatbot/guardrails",
    "tests/unit",
    "tests/integration",
    "tests/e2e",
    ".agent/rules",
    ".agent/workflows",
    ".agent/context",
    ".agent/checklists",
    ".agent/memory",
]
PACKAGE_DIRS = [
    "api",
    "api/controllers",
    "api/schemas",
    "api/middleware",
    "src",
    "src/core",
    "src/services",
    "src/llm",
    "src/llm/providers",
    "src/integrations",
    "src/integrations/providers",
    "src/integrations/clients",
    "src/analysis",
    "src/rag",
    "src/agents",
    "src/chatbot",
    "src/repositories",
    "src/models",
    "src/evaluation",
    "src/utils",
    "tests",
    "tests/unit",
    "tests/integration",
    "tests/e2e",
]


def load_policy() -> dict[str, object]:
    """Read the JSON body after YAML metadata."""
    return json.loads(POLICY.read_text(encoding="utf-8").split("---", 2)[2])


def main() -> int:
    """Validate template paths and conventions."""
    policy = load_policy()
    errors = [f"missing directory: {path}" for path in REQUIRED_DIRS if not (ROOT / path).is_dir()]
    errors += [
        f"missing package marker: {path}/__init__.py"
        for path in PACKAGE_DIRS
        if not (ROOT / path / "__init__.py").is_file()
    ]
    errors += [
        f"missing required path: {path}"
        for path in policy["required_paths"]
        if not (ROOT / path).exists()
    ]
    for agent_file in (ROOT / ".agent").rglob("*"):
        if agent_file.is_file() and not agent_file.read_text(encoding="utf-8").startswith("---\n"):
            errors.append(f"agent file lacks YAML front matter: {agent_file.relative_to(ROOT)}")
    for folder, folder_policy in policy["folder_policies"].items():
        expected_suffix = folder_policy["pattern"]
        for source_file in (ROOT / folder).glob("*.py"):
            if source_file.name != "__init__.py" and not source_file.name.endswith(expected_suffix):
                message = (
                    f"wrong role suffix: {source_file.relative_to(ROOT)} "
                    f"should end with {expected_suffix}"
                )
                errors.append(message)
    if errors:
        print("Structure check failed:")
        print("\n".join(f"- {error}" for error in errors))
        return 1
    print("Structure check passed.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
