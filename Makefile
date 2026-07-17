.DEFAULT_GOAL := help
.PHONY: test test-format test-lint test-types test-python test-js test-frontend test-syntax test-build format fix-lint help

SRC_DIRS = ./tutorestimatedtime ./tests
BACKEND_DIR = ./tutorestimatedtime/templates/estimatedtime/build/backend
FRONTEND_DIR = ./tutorestimatedtime/templates/estimatedtime/build/frontend

test: test-format test-lint test-types test-syntax test-python test-js test-frontend test-build ## Run all plugin checks.

test-format: ## Check Python formatting.
	ruff format --check --diff ${SRC_DIRS}

test-lint: ## Run Python lint checks.
	ruff check ${SRC_DIRS}

test-types: ## Type-check the installable Tutor plugin package.
	mypy tutorestimatedtime/__about__.py tutorestimatedtime/plugin.py

test-syntax: ## Compile rendered backend Python sources.
	python -m compileall -q ${BACKEND_DIR}

test-python: ## Run behavioral Python tests.
	python -m pytest -q

test-js: ## Validate MFE patch scripts and their fail-fast utilities.
	node --check tutorestimatedtime/templates/estimatedtime/build/frontend/patches/patch-authoring-mfe.js
	node --check tutorestimatedtime/templates/estimatedtime/build/frontend/patches/patch-learning-mfe.js
	node --test tutorestimatedtime/templates/estimatedtime/build/frontend/patches/patch-utils.test.js

test-frontend: ## Install and run the standalone frontend Jest suite.
	npm --prefix ${FRONTEND_DIR} install --ignore-scripts --no-audit --no-fund --package-lock=false
	npm --prefix ${FRONTEND_DIR} test

test-build: ## Build wheel and source distributions.
	python -m build --no-isolation

format: ## Format Python sources.
	ruff format ${SRC_DIRS}

fix-lint: ## Fix safe lint findings.
	ruff check --fix ${SRC_DIRS}

version: ## Print the plugin version.
	@python -c 'from tutorestimatedtime.__about__ import __version__; print(__version__)'

help: ## Print this help.
	@grep -E '^([a-zA-Z_-]+:.*?## .*)$$' Makefile | awk 'BEGIN {FS = ":.*?## "}; {printf "\033[33m%-30s\033[0m %s\n", $$1, $$2}'
