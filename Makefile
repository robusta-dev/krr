# Targets run this uv release through uvx, whatever uv is installed: uv before 0.9.17 cannot read a wait given in days.
UV_VERSION := 0.14.0
PINNED_UV := uvx uv@$(UV_VERSION)
PRUNE_EXCEPTIONS = $(PINNED_UV) run --no-project --python '>=3.11' scripts/release_wait.py prune
# Extra uv flags for compile-requirements, e.g. UPGRADE="--upgrade-package requests"
UPGRADE ?=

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

# Each compiled requirements file, as $(call req,<directory>,<name without extension>,<flags>).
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

# Fails a pin in a compiled requirements file that the wait and its exceptions don't allow, however the file
# was made. Run from the repository root, uv reads only the root config.
check-pins: req = $(PINNED_UV) pip compile --quiet --universal $(3) $(1)/$(2).txt -o /dev/null
check-pins:
	$(requirements)
