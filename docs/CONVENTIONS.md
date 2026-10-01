# Conventions

Use complete type hints and a module docstring explaining purpose, belongs, and does-not-belong. File names are `snake_case` with a role suffix; classes are matching PascalCase.

Raise `AppError` subclasses for anticipated application failures and log structured, safe context through `src.core.logger`. Never log secrets or raw sensitive content.

Use async only for genuinely async I/O and keep a call chain consistently async. Keep synchronous CPU work synchronous or explicitly offload it. Formatting/linting is managed by Ruff.
