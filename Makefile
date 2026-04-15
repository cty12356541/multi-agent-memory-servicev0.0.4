# Makefile for Multi-Agent Memory Service (v0.0.3)

.PHONY: help install dev lint test check build up down clean migrate

help:
\t@echo "Make targets:"
\t@echo "  install  - pip install -e \".[dev]\""
\t@echo "  dev      - uvicorn memory_service.main:app --reload --port 8000"
\t@echo "  lint     - ruff check src/ && mypy src/"
\t@echo "  test     - pytest tests/ -v"
\t@echo "  check    - lint + test"
\t@echo "  build    - docker-compose build"
\t@echo "  up       - docker-compose up -d"
\t@echo "  down     - docker-compose down"
\t@echo "  clean    - find . -type d -name __pycache__ -exec rm -rf {} +"
\t@echo "  migrate  - python scripts/db/init_postgres.py"

install:
\t@pip install -e ".[dev]"

dev:
\t@uvicorn memory_service.main:app --reload --port 8000

lint:
\t@ruff check src/ && mypy src/

test:
\t@pytest tests/ -v

check:
\t@$(MAKE) lint && $(MAKE) test

build:
\t@docker-compose build

up:
\t@docker-compose up -d

down:
\t@docker-compose down

clean:
\t@find . -type d -name __pycache__ -exec rm -rf {} +

migrate:
\t@python scripts/db/init_postgres.py
