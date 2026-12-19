PYTHON ?= python
SCENARIO ?= bad_deploy

.PHONY: run replay eval test

run:
	$(PYTHON) -m scripts.run --scenario $(SCENARIO)

replay:
	$(PYTHON) -m scripts.replay --all

eval:
	$(PYTHON) -m scripts.eval

test:
	$(PYTHON) -m pytest -v
