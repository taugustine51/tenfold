PYTHON ?= python3
VENV := .venv/bin/python
PORT ?= 8765

.PHONY: setup run private test simulate replay

setup:
	$(PYTHON) -m venv .venv
	$(VENV) -m pip install -r requirements.txt

run:
	$(VENV) -m arena.web --port $(PORT)

private:
	$(VENV) -m arena.web --private --port $(PORT)

replay:
	$(VENV) -m arena.replay

test:
	$(VENV) -m unittest discover -s tests -v

simulate:
	$(VENV) -m arena.simulate --players 1000 --seed 42 --rate 1
