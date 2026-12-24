.PHONY: lint check up up-https

lint:
	.venv/bin/ruff check .
	.venv/bin/ruff format --check .
	cd frontend && npm run lint

check: lint
	.venv/bin/pytest -q
	cd frontend && npm run test
	cd frontend && npm run build

# Plain HTTP on :8000 (the default). Stops the HTTPS front if it was running.
up:
	docker compose up --build -d
	docker compose --profile https rm -s -f caddy

# Same, plus HTTPS on the home network via Caddy's local CA (see "Using it
# from your phone" in the README).
up-https:
	docker compose --profile https up --build -d
