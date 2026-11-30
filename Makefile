.PHONY: install lint test eval demo serve adk-web tf-validate

install:
	uv venv .venv --python 3.12 || true
	uv pip install --python .venv/bin/python -e ".[dev]"

lint:
	.venv/bin/ruff check podcast_swarm tests

test:
	.venv/bin/pytest -v

eval:
	.venv/bin/pytest -v tests/test_eval_suite.py

demo:
	.venv/bin/podcast-swarm run --mode demo --auto-approve

serve:
	.venv/bin/podcast-swarm serve --port 8080

adk-web:
	.venv/bin/adk web .

tf-validate:
	cd infra/terraform && terraform fmt -check && terraform init -backend=false && terraform validate
