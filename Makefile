PYTHON ?= $(shell if [ -x .venv/bin/python ]; then echo .venv/bin/python; else echo python3; fi)
PIP ?= $(shell if [ -x .venv/bin/pip ]; then echo .venv/bin/pip; else echo python3 -m pip; fi)

.PHONY: install install-online seed dev test lint format docker clean

# Offline-friendly install: reuse system packages and skip build isolation.
install:
	@if [ ! -f .venv/pyvenv.cfg ] || ! grep -q "include-system-site-packages = true" .venv/pyvenv.cfg; then \
		echo "Recreating .venv with access to system packages..."; \
		rm -rf .venv; \
		python3 -m venv --system-site-packages .venv; \
	fi
	$(PIP) install -e . --no-build-isolation --no-deps

# Use this only when you have network access and want all optional dev tools.
install-online:
	python3 -m venv .venv
	$(PIP) install -e ".[dev]"

seed:
	PYTHONPATH=src $(PYTHON) -m cv_match.cli seed

dev:
	PYTHONPATH=src $(PYTHON) -m uvicorn cv_match.main:app --reload --host 127.0.0.1 --port 8000

test:
	PYTHONPATH=src $(PYTHON) -m pytest

lint:
	@if command -v ruff >/dev/null 2>&1; then ruff check src tests; \
	elif [ -x .venv/bin/ruff ]; then .venv/bin/ruff check src tests; \
	else echo "ruff is not installed; skipping lint."; fi

format:
	@if command -v ruff >/dev/null 2>&1; then ruff format src tests; \
	elif [ -x .venv/bin/ruff ]; then .venv/bin/ruff format src tests; \
	else echo "ruff is not installed; skipping format."; fi

docker:
	docker compose up --build

clean:
	rm -rf .pytest_cache .ruff_cache build dist *.egg-info
	find . -name "__pycache__" -type d -prune -exec rm -rf {} +
