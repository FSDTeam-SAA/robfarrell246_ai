# Analysis prompts

Versioned VisionItForMe prompt templates (`<name>.v<N>.jinja`) and `manifest.yaml`, which holds the `prompt_version` echoed in every response.
Do not edit a released template in place: add a new `vN+1` file, switch the caller, and bump `prompt_version`.
Fallback templates used when LLM output fails number validation live in `fallback/`.
