---
title: Prompts and configuration
purpose: Centralize mutable instructions and settings.
when_to_read: When introducing a prompt, provider option, or setting.
last_updated: 2026-10-01
---
# Prompts and Config

Place template files under `src/prompts/system`, `rag`, or `agent`; load them through a loader, never inline prompts in Python. Read all settings through `src/core/config.py`; only that module may read the environment.

For `NEW_PROVIDER_TIMEOUT`, add a typed `Settings` field and `.env.example` entry. Never commit a real secret.
