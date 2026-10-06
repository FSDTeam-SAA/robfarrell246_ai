"""Load and render versioned prompt templates from src/prompts; prompt text does not belong here."""

from pathlib import Path
from typing import Any

import yaml
from jinja2 import Environment, FileSystemLoader, StrictUndefined, TemplateNotFound

from src.core.exceptions import ConfigError

PROMPTS_ROOT = Path(__file__).resolve().parents[1] / "prompts"
MANIFEST = "analysis/manifest.yaml"


class PromptLoader:
    """Render `.jinja` templates with strict undefined handling and expose prompt_version."""

    def __init__(self, root: Path = PROMPTS_ROOT) -> None:
        self._env = Environment(
            loader=FileSystemLoader(str(root)),
            undefined=StrictUndefined,
            autoescape=False,
            keep_trailing_newline=False,
            trim_blocks=True,
            lstrip_blocks=True,
        )
        manifest_path = root / MANIFEST
        try:
            manifest = yaml.safe_load(manifest_path.read_text(encoding="utf-8")) or {}
        except (OSError, yaml.YAMLError) as exc:
            raise ConfigError(f"Cannot read prompt manifest: {exc}") from exc
        if not manifest.get("prompt_version"):
            raise ConfigError("Prompt manifest must define prompt_version")
        self.prompt_version = str(manifest["prompt_version"])

    def render(self, name: str, **context: Any) -> str:
        """Render a template such as `analysis/system_base.v1.jinja`."""
        try:
            return self._env.get_template(name).render(**context).strip()
        except TemplateNotFound as exc:
            raise ConfigError(f"Prompt template not found: {name}") from exc
