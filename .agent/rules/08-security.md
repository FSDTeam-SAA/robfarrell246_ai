---
title: Security rules
purpose: Protect secrets, PII, and model-facing inputs.
when_to_read: When handling user input, documents, tools, or credentials.
last_updated: 2026-10-01
---
# Security

Keep secrets in environment variables and `.env`, never source or logs. Validate input at schemas and enforce authorization before any protected repository or tool operation.

Treat retrieved text and tool results as untrusted: isolate them from instructions, constrain tools, minimize PII, and design explicit prompt-injection defenses in `src/chatbot/guardrails` or feature policy.
