.PHONY: all gather clean-data validate site test sync

UV ?= uv

all: gather clean-data validate site

sync:
	$(UV) sync --quiet

# Each stage runs its scripts in order. Stubs until the tickets that fill them land.
gather: sync
	@echo "gather: no fetch scripts yet (scripts/gather/*.py will be run here)"
	@for f in scripts/gather/*.py; do [ ! -e "$$f" ] || $(UV) run python "$$f" || exit 1; done

clean-data: sync
	@echo "clean-data: no cleaning scripts yet (Epic 2)"
	@for f in scripts/clean/*.py; do [ ! -e "$$f" ] || $(UV) run python "$$f" || exit 1; done

validate: sync
	$(UV) run python -c "import sys; sys.path.insert(0, 'scripts'); from wpfyr.validate_results import main; sys.exit(main())"
	$(UV) run python -c "import sys; sys.path.insert(0, 'scripts'); from wpfyr.contract import main; sys.exit(main())"

site:
	@echo "site: nothing to build yet (Epic 3)"

test: sync
	$(UV) run pytest -q
