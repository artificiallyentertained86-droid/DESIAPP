# Shortcuts. Run `make help` to list them.

.PHONY: help up down test test-docker lint openapi dev migrate seed seed-check mobile-init mobile-test mobile-run benchmark benchmark-check apk

help:
	@echo "up           Start database and API with Docker (http://localhost:8000/docs)"
	@echo "down         Stop Docker services"
	@echo "test-docker  Run backend tests inside Docker"
	@echo "dev          Run the API locally without Docker (needs local PostgreSQL)"
	@echo "migrate      Apply database migrations locally"
	@echo "seed         Import or update the food table from data/foods_seed.csv"
	@echo "seed-check   Check data/foods_seed.csv without importing"
	@echo "test         Run backend lint and tests locally"
	@echo "openapi      Regenerate openapi.yaml"
	@echo "mobile-init  Generate Android folders with flutter create (run once)"
	@echo "benchmark-check / benchmark  Check or run the M8 accuracy benchmark (benchmark/README.md)"
	@echo "apk          Release APK for the pilot (API_BASE_URL=https://...)"
	@echo "mobile-test  Run Flutter analyze and tests"
	@echo "mobile-run   Run the app on a connected phone or emulator"

up:
	docker compose up --build

down:
	docker compose down

test-docker:
	docker compose --profile test run --rm tests

migrate:
	cd backend && alembic upgrade head

seed:
	cd backend && python -m app.foods.seed

seed-check:
	cd backend && python -m app.foods.seed --dry-run

dev: migrate
	cd backend && python -m app.foods.seed --if-empty
	cd backend && uvicorn app.main:app --reload --port 8000

lint:
	cd backend && ruff check . && ruff format --check .

test: lint
	cd backend && python -m scripts.export_openapi --check && python -m pytest

openapi:
	cd backend && python -m scripts.export_openapi

benchmark-check:
	docker compose --profile tools run --rm benchmark --check

benchmark:
	docker compose --profile tools run --rm benchmark

apk:
	cd mobile && flutter build apk --release --dart-define=API_BASE_URL=$${API_BASE_URL:?set API_BASE_URL to the pilot server, e.g. https://api.desiplate.pk}

mobile-init:
	cd mobile && flutter create --platforms=android --org pk.desiplate --project-name desiplate . && dart run tool/patch_android.dart

mobile-test:
	cd mobile && flutter pub get && flutter analyze --no-fatal-infos && flutter test

mobile-run:
	cd mobile && flutter run --dart-define=API_BASE_URL=$${API_BASE_URL:-http://10.0.2.2:8000}
