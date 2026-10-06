# Architecture

VisionItForMe AI service: stateless, in-memory only. The backend owns users, auth, projects, storage, credits and usage logs.

```text
api/controllers -> src/services -> src/{analysis, integrations, llm, rag} -> src/{models, utils, core}
       |                 |                         |                                 |
    schemas    use cases + envelope   domain logic / provider adapters      shared types and platform
```

- `analysis`, `integrations` and `llm` never import each other; services compose them.
- `api/` imports only `src.services` and `src.core`; API schemas mirror domain models.
- The full per-folder allowlist is `.agent/context/structure.json`, enforced by `scripts/check_architecture.py`.

## Request flow (sync module)

`controller → ExecutionService.run(request_id, module, overrides, work)`, where:

1. Duplicate in-flight `module:request_id` calls share one execution.
2. The `request_id` is bound to log lines and a usage scope is opened.
3. `ConfigRegistry.resolve(config_overrides)` gives the domain config and `config_version`.
4. `ProjectService` resolves an inline `project` or fetches `project_ref` from the backend.
5. Module work calls providers through interfaces; each provider records a `UsageRecord`.
6. The result is a `ModuleOutcome {status, results, errors[], usage[], config_version, prompt_version}`, which the controller maps to `ModuleResponse`.

## Async flow (M6, full pipeline; built in steps 7 and 9)

Same envelope, run as an in-process background task (semaphore `AI_MAX_CONCURRENT_JOBS`, `AI_JOB_TIMEOUT_SECONDS`). The outcome is POSTed to `callback_url` by `CallbackClient` (HMAC-signed, 5 attempts).

## Images

Input images are downloaded from presigned GET URLs (host allowlist, size cap, magic-byte type check) and sent to Claude/Vertex as bytes. Outputs are PUT to presigned URLs or returned base64 in the callback. The service holds no storage credentials.

## LLM rules

Claude explains; it never computes scores, costs or candidate lists. Every call uses a JSON schema (`output_config.format`), Pydantic validation with one retry, versioned prompt files in `src/prompts/analysis/`, and a cached static system prompt.
