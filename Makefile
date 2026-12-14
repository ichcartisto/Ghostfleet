.PHONY: up down logs test lint fmt tail

up:
	docker compose up -d --build

down:
	docker compose down

logs:
	docker compose logs -f --tail=50

test:
	pytest -q

lint:
	ruff check .
	ruff format --check .

fmt:
	ruff check --fix .
	ruff format .

tail:
	mosquitto_sub -h localhost -t 'fleet/+/telemetry' -C 5
