# Targets run this uv release through uvx, whatever uv is installed: uv before 0.9.17 cannot read a wait given in days.
UV_VERSION := 0.14.0
PINNED_UV := uvx uv@$(UV_VERSION)
PRUNE_EXCEPTIONS = $(PINNED_UV) run --no-project --python '>=3.11' scripts/release_wait.py prune
# Extra uv flags for compile-requirements, e.g. UPGRADE="--upgrade-package requests"
UPGRADE ?=

# The lowest Python uv.lock supports, from its requires-python: check-pins resolves the lock from there up.
LOCK_PYTHON = $(shell sed -n 's/^requires-python = "[=>]=\([0-9.]*[0-9]\).*/\1/p' uv.lock)

compile = $(PINNED_UV) pip compile --generate-hashes --universal --quiet $(UPGRADE)

.PHONY: update-deps upgrade-package export-requirements compile-requirements check-pins

# Upgrades uv.lock and every compiled requirements file, within the wait set in pyproject.toml.
update-deps:
	$(PRUNE_EXCEPTIONS)
	$(PINNED_UV) lock --upgrade
	$(MAKE) export-requirements
	$(MAKE) compile-requirements UPGRADE=--upgrade

# Upgrades one package in uv.lock and every compiled requirements file, such as to take a CVE fix sooner.
upgrade-package:
	$(PRUNE_EXCEPTIONS)
	$(PINNED_UV) lock --upgrade-package $(PACKAGE)
	$(MAKE) export-requirements
	$(MAKE) compile-requirements UPGRADE="--upgrade-package $(PACKAGE)"

export-requirements:
	$(PINNED_UV) export --locked --no-dev --no-emit-project --no-hashes --no-annotate --output-file requirements.txt --quiet

# Each compiled requirements file, as $(call req,<directory>,<name without extension>,<flags>). Each target that
# expands it sets req.
# requirements-test.txt takes its shared versions from enforcer/requirements.txt, so it comes after it.
define requirements
$(call req,.github,build-requirements,--python-version 3.11 --no-annotate)
$(call req,enforcer,requirements,--python-version 3.10)
$(call req,enforcer,requirements-test,--python-version 3.10)
endef

# Compiles each requirements file from the .in file beside it, keeping the pins that still fit.
compile-requirements: req = cd $(1) && $(compile) $(3) $(2).in -o $(2).txt
compile-requirements:
	$(requirements)

# Fails a version in uv.lock or a pin in a compiled requirements file that the wait and its exceptions don't allow,
# however it was made. It resolves from the repository root, so a uv config in a subdirectory doesn't apply.
check-pins: req = $(PINNED_UV) pip compile --quiet --universal $(3) $(1)/$(2).txt > /dev/null
check-pins:
	pins=$$(mktemp) && trap 'rm -f "$$pins"' EXIT && \
	$(PINNED_UV) export --quiet --frozen --all-groups --all-extras --no-hashes --no-emit-project -o "$$pins" && \
	$(PINNED_UV) pip compile --quiet --universal --python-version $(LOCK_PYTHON) "$$pins" > /dev/null
	$(requirements)
