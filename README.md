# AI Application Template

A reusable Python 3.11+ scaffold for RAG, agent, and chatbot services. It keeps the HTTP, service, and AI integration layers deliberately separate.

## Quick start

```bash
python -m venv .venv
.venv\\Scripts\\activate
pip install -e ".[dev]"
copy .env.example .env
uvicorn api.main:app --reload
pytest
```

The health endpoint is `GET /api/v1/health`. Docker users can run `docker compose up --build`.

Read [AGENTS.md](AGENTS.md) before changing code. Architecture and conventions live in [docs/](docs/).
