FROM python:3.11-slim
WORKDIR /app
COPY pyproject.toml README.md ./
COPY api ./api
COPY src ./src
COPY configs ./configs
RUN pip install --no-cache-dir .
RUN useradd --create-home --uid 10001 appuser
USER appuser
EXPOSE 8000
# Stateless: no volumes, DB or storage. Pass secrets such as GOOGLE_API_KEY as env vars.
CMD ["uvicorn", "api.main:app", "--host", "0.0.0.0", "--port", "8000"]
