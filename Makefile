.PHONY: dev test lint format db-reset db-test docker

dev:
	cd backend && uvicorn app.main:app --reload --port 8000 --workers 1

test:
	cd backend && pytest -q

lint:
	cd backend && ruff check . && ruff format --check . && mypy app

format:
	cd backend && ruff check --fix . && ruff format .

db-reset:
	supabase db reset

db-test:
	supabase test db

docker:
	docker build -t aegis-backend:local backend
