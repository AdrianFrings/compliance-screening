.PHONY: test lint fmt web-build check run

test:
	uv run pytest -q

lint:
	uv run ruff check .

fmt:
	uv run ruff format .

web-build:
	cd web && npm run build

check: lint test web-build

run:
	uv run uvicorn server.main:app --port 8091 --reload
