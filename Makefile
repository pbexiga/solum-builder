# Single entry point for tests and checks (AGENTS.md).
# By default everything runs inside the dev image (Python 3.12 + libngspice + tools),
# so nothing is installed on the host. `make LOCAL=1 <target>` runs directly instead.

CONTAINER ?= $(shell command -v podman 2>/dev/null || command -v docker 2>/dev/null)
DEV_IMAGE ?= solum-builder:dev

ifdef LOCAL
RUN :=
else
# Docker runs as root by default; keep files written to the repo owned by you.
USER_FLAG := $(if $(findstring docker,$(CONTAINER)),--user $(shell id -u):$(shell id -g),)
# `:z` relabels the mount for SELinux (Fedora); only Linux has it, so a Mac mounts plainly.
MOUNT_OPT := $(if $(filter Linux,$(shell uname -s)),:z,)
RUN := $(CONTAINER) run --rm $(USER_FLAG) -v $(CURDIR):/src$(MOUNT_OPT) -w /src \
	-e PYTHONPATH=/src -e HOME=/tmp -e LIBRARY_DIR=/src/library -e WEB_DIR=/src/web \
	$(DEV_IMAGE)
endif

PYTEST := $(RUN) python -m pytest
# The Python ruff checks: the app, the tests, the scripts and the agent skills (worked/ excluded in pyproject.toml).
PY_DIRS := solum tests scripts .claude/skills
# Tests run on every core (pytest-xdist, D-166); `make JOBS=0 ACCEPT_JOBS=0 ...` runs them one at a time.
# Acceptance and UI tests run on fewer workers, a test file to each: the browsers and audio
# renders time out when 16 share the CPU.
JOBS ?= auto
ACCEPT_JOBS ?= 4
# Each layout test runs 4 processes of its own: one test for every 4 cores, and one at a time
# (0: no workers) on a machine with fewer than 8.
CORES := $(shell getconf _NPROCESSORS_ONLN)
LAYOUT_JOBS ?= $(shell [ $(CORES) -ge 8 ] && expr $(CORES) / 4 || echo 0)
PAR := -n $(JOBS)
ACCEPT_PAR := -n $(ACCEPT_JOBS) --dist loadfile

.PHONY: help dev-image image run test ruff jslint lint check accept layout perf bench hooks schema constraints mac-app links

help:
	@echo "make dev-image  build the dev image (do this first, and after changing dependencies)"
	@echo "make image      build the runtime image solum-builder:latest"
	@echo "make run CMD=.. any command in the dev image (make run CMD=\"python scripts/prof.py ts808\")"
	@echo "make test       unit tests (fast, no ngspice)"
	@echo "make ruff       ruff lint + format check (app, tests, scripts, skills)"
	@echo "make jslint     the browser code's static check (undefined names, unused and wrong imports)"
	@echo "make lint       ruff + jslint + mypy --strict"
	@echo "make check      lint + unit, sim, rules, parity tests + coverage (before every commit)"
	@echo "make accept     acceptance + UI tests (before ending a session)"
	@echo "make layout     the full layouts' rules on every starter (~5 min; accept runs it when layout code changed)"
	@echo "make perf       the timing tests, one at a time (on an idle machine)"
	@echo "make bench      solum bench in the runtime image"
	@echo "make hooks      install the git pre-commit hook"
	@echo "make schema     regenerate docs/circuit.schema.json from the Pydantic models"
	@echo "make constraints  pin what pyproject.toml added in requirements.txt; UPGRADE=1 moves every pin to the newest (D-469)"
	@echo "make mac-app    build the Mac app into dist/ (on an Apple Silicon Mac; docs/maintain/mac-app.md)"

dev-image:
	$(CONTAINER) build --target dev -t $(DEV_IMAGE) .

image:
	$(CONTAINER) build --target runtime -t solum-builder:latest .

# Any command in the dev image, from the repo's top folder: make run CMD="python scripts/prof.py ts808"
run:
	$(RUN) $(CMD)

test:
	$(PYTEST) -q $(PAR) tests/unit

ruff:
	$(RUN) sh -c "ruff check $(PY_DIRS) && ruff format --check $(PY_DIRS)"

# The browser code: names never declared or imported, unused and wrong imports (D-286).
jslint:
	$(RUN) scripts/jscheck.sh

lint: ruff jslint
	$(RUN) mypy

check: lint
	$(PYTEST) -q $(PAR) -m "not timing" tests/unit tests/sim tests/rules tests/parity \
		--cov --cov-report=term-missing

# What the layout tests depend on, by folder (a new module is covered without editing
# this): the stripboard package (check and footprints in it), the circuit model, the
# simulation that finds the high-gain inputs, the library's footprints, models and starters.
LAYOUT_PATHS := solum/stripboard solum/circuit solum/sim solum/analysis solum/rules \
	solum/probe.py solum/simulate.py solum/netlist.py solum/stages.py \
	library/guides library/models library/starters tests/acceptance/test_stand_needed.py
LAYOUT_BASE ?= main

# Exit code 5 means "no tests collected": fine until Phase 1 adds acceptance circuits.
# The layout tests run too when this branch (committed or not) changes what they depend on.
accept:
	$(PYTEST) -q $(ACCEPT_PAR) -m "not timing and not layout" tests/acceptance tests/ui; \
		status=$$?; if [ $$status -eq 5 ]; then echo "(no acceptance/UI tests yet)"; status=0; fi; \
		if [ $$status -ne 0 ]; then exit $$status; fi; \
		if git diff --quiet $(LAYOUT_BASE) -- $(LAYOUT_PATHS); then \
			echo "(layout code unchanged since $(LAYOUT_BASE): make layout skipped)"; \
		else $(MAKE) layout; fi

# The full layouts' rules on every starter (D-405): before merging any layout change, and
# after changing a footprint or the simulation.
layout:
	$(PYTEST) -q -n $(LAYOUT_JOBS) -m layout tests/acceptance

# Every model record's datasheet link still answers (D-489): a step of every release.
links:
	$(RUN) python scripts/check_links.py

# Timing tests only, one at a time, on an idle machine: check and accept never fail on a
# busy one (D-405).
perf:
	$(PYTEST) -q -m timing tests/unit tests/sim tests/acceptance tests/ui; status=$$?; \
		if [ $$status -eq 5 ]; then exit 0; fi; exit $$status

# The cache timings need the disk the app's cache is on (D-126 hid on tmpfs): compose's
# default ./cache, or `make BENCH_CACHE=/path/to/cache bench`.
BENCH_CACHE ?= $(CURDIR)/cache
bench:
	mkdir -p $(BENCH_CACHE)
	$(CONTAINER) run --rm -v $(BENCH_CACHE):/cache$(if $(filter Linux,$(shell uname -s)),:z,) \
		solum-builder:latest solum bench

hooks:
	install -m 755 scripts/pre-commit .git/hooks/pre-commit

# The circuit JSON Schema is generated from solum/circuit/schema.py (D-032).
schema:
	$(RUN) python -m solum.circuit.schema > docs/circuit.schema.json

# Every Python package the image, the dev image and the Mac app install, pinned (D-469):
# one file for Linux and the Mac (--universal), resolved by uv in its own image, the uv
# version scripts/mac_app.sh pins. Pins already in the file stay unless UPGRADE=1.
# Rebuild the dev image and run make check after it.
UV_IMAGE ?= ghcr.io/astral-sh/uv:0.11.8-python3.12-trixie-slim
constraints:
	$(CONTAINER) run --rm $(USER_FLAG) -v $(CURDIR):/src$(MOUNT_OPT) -w /src -e UV_CACHE_DIR=/tmp/uv \
		$(UV_IMAGE) uv pip compile --universal --python-version 3.12 --quiet --no-annotate --custom-compile-command "make constraints   (pins for pip -c, not an install list: D-469)" \
		--extra dev --extra mac $(if $(UPGRADE),--upgrade,) pyproject.toml -o requirements.txt

# The Mac app (D-326): outside the dev image, on the Mac itself. It brings its own Python,
# ngspice and libraries into build/mac/ and runs the tests against them.
mac-app:
	scripts/mac_app.sh
