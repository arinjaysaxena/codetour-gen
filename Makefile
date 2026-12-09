.PHONY: bench test

# Opt-in: clones real repositories at pinned commits (needs network) and reports timings.
bench:
	uv run python -m bench.run $(REPOS)

test:
	uv run pytest
