"""Expose the active config/prompt versions and supported concepts; no module logic here."""

from typing import Any

from src.services.runtime_service import RuntimeService


class MetaService:
    """Describe what this service instance supports."""

    def __init__(self, runtime: RuntimeService) -> None:
        self._runtime = runtime

    def meta(self) -> dict[str, Any]:
        """Return versions and the default concept taxonomy summary."""
        registry = self._runtime.config_registry
        settings = self._runtime.settings
        return {
            "config_version": registry.base_version,
            "prompt_version": self._runtime.prompts.prompt_version,
            "concepts": [
                {"id": c.id, "name": c.name, "category": c.category}
                for c in registry.defaults.concepts.values()
            ],
            "competitor_radii_miles": settings.competitor_radii_miles,
            "render_variations_default": settings.ai_render_variations,
        }
