# One entry point for the whole repo. `make setup` once, then `make test`.
PY ?= .venv/bin/python
NX_TESTS = $(shell $(PY) -c "import networkx, os; print(os.path.dirname(networkx.__file__))" 2>/dev/null)/algorithms

.PHONY: setup test test-flint test-nx-flint test-nx-upstream bench-nx fuzz

setup:
	uv venv --allow-existing --python $${PYTHON_VERSION:-3.13} .venv
	uv pip install --python $(PY) -e packages/flint -e packages/nx-flint pytest numpy scipy

test: test-flint test-nx-flint test-nx-upstream

test-flint:
	$(PY) -m pytest -q packages/flint/tests

test-nx-flint:
	$(PY) -m pytest -q packages/nx-flint/tests

# NetworkX's own tests for every function nx-flint implements, with graphs routed to the flint backend.
test-nx-upstream:
	cd $(NX_TESTS)/.. && $(abspath $(PY)) -m pytest -q -p no:cacheprovider -W ignore --backend flint --fallback-to-nx \
		algorithms/centrality/tests/test_betweenness_centrality.py algorithms/centrality/tests/test_closeness_centrality.py \
		algorithms/tests/test_cluster.py algorithms/tests/test_core.py algorithms/components/tests/test_connected.py \
		algorithms/shortest_paths/tests/test_unweighted.py

# Random programs in the typed subset, run under flint run and python3; any difference is saved,
# minimized, under packages/flint/tests/fuzz/found/. FUZZ_SECONDS=3600 make fuzz for a longer run.
fuzz:
	cd packages/flint/tests/fuzz && $(abspath $(PY)) fuzz.py --seconds $${FUZZ_SECONDS:-600}

bench-nx:
	$(PY) -W ignore packages/nx-flint/bench/bench.py all
