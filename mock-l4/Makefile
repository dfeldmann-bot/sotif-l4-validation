# One command per purpose. Heavy jobs take a lock so that only one runs at a time.
PY ?= python3
.PHONY: kernel test test-heavy programme evidence-check audit site verify verify-full clean
kernel:            ## compile the C kernel
	$(PY) -m rx1.kernels --build
test: kernel       ## fast tests (about 2 minutes)
	$(PY) -m pytest
test-heavy: kernel ## all tests, including coverage and truth cross-checks
	tools/heavy.sh $(PY) -m pytest --heavy
programme: kernel  ## run releases R1.0, R1.1 and R1.2 and write evidence/ (refuses to overwrite existing evidence)
	tools/heavy.sh $(PY) -m rx1.process.run --all
evidence-check: kernel  ## repeat a tenth of the simulation, all bounds and outcomes from the stored counts
	rm -rf _check && mkdir _check && cp -r evidence/R* evidence/loop.json _check/
	tools/heavy.sh $(PY) -m rx1.process.run --verify --out _check
audit: kernel      ## collect the metrics from evidence/, write SCORECARD.md
	tools/heavy.sh $(PY) -m rx1.audit.scorecard
site:              ## generate the pages from evidence and knowledge
	$(PY) -m rx1.report.build
verify: test evidence-check site ## from a fresh clone, without a new drive (the programme itself: make programme)
verify-full: kernel ## the whole programme once more into _full/ (hours), every value must agree
	rm -rf _full
	tools/heavy.sh $(PY) -m rx1.process.run --out _full
	$(PY) tools/compare_evidence.py evidence _full
clean:
	rm -rf rx1/_build .pytest_cache _full _check; find . -name __pycache__ -type d -prune -exec rm -rf {} +
