test:            ## grade the agent's solution in app/
	pytest -q
test-reference:  ## the reference solution must pass 100%
	SOLUTION_DIR=solution pytest -q
test-baseline:   ## the naive baseline must fail the edge cases
	-SOLUTION_DIR=baselines pytest -q
test-mutants:    ## every spec rule must be graded: all mutants of the reference must fail
	python scripts/mutation_check.py
data:            ## regenerate fictional data and golden output
	python scripts/generate_data.py
	python solution/screen.py data/customers.csv data/watchlist.csv data/equivalences.csv tests/fixtures/expected_hits.csv
