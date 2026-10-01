.PHONY: install run test lint check-arch check-all docker-up

install:
	pip install -e ".[dev]"

run:
	uvicorn api.main:app --reload

test:
	pytest

lint:
	ruff check .
	ruff format --check .

check-arch:
	python scripts/check_architecture.py
	python scripts/check_structure.py

check-all: lint test check-arch

docker-up:
	docker compose up --build
