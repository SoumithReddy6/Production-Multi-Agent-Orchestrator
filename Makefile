.PHONY: setup test smoke eval api docker

setup:
	python3 -m venv .venv
	. .venv/bin/activate && pip install -r requirements.txt

test:
	pytest

smoke:
	python3 scripts/run_smoke_demo.py

eval:
	python3 scripts/run_eval_suite.py

api:
	uvicorn agent_orchestrator.api:app --reload

docker:
	docker compose up --build
