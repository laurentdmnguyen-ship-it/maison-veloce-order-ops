.PHONY: install hooks lint fmt test check seed mcp-smoke demo demo-1 demo-2 demo-3 evals evals-quick evals-oracle scenarios judge-calibrate theater site serve-site anon

PY := uv run python

install:            ## install dependencies and the git hook
	uv sync
	$(MAKE) hooks

hooks:              ## activate the pre-commit anonymization hook
	git config core.hooksPath .githooks

lint:
	uv run ruff check .
	uv run ruff format --check .

fmt:
	uv run ruff format .
	uv run ruff check --fix .

test:
	uv run pytest -q

check: lint test anon

anon:               ## scan every tracked file for forbidden terms
	scripts/check_anonymization.sh --all

seed:               ## (re)generate the synthetic OMS database
	$(PY) scripts/seed.py

mcp-smoke:          ## call every MCP tool from a test MCP client
	$(PY) scripts/mcp_smoke.py

demo: seed theater-bg   ## run the three scripted demos
	$(PY) -m agent.demos all

demo-1: seed
	$(PY) -m agent.demos 1
demo-2: seed
	$(PY) -m agent.demos 2
demo-3: seed
	$(PY) -m agent.demos 3

evals:              ## full eval run (models x prompt versions x trials) + report
	$(PY) -m evals.runner
	$(PY) -m evals.report

evals-oracle:       ## no API: replay the reference solutions through the whole harness
	$(PY) -m evals.runner --models oracle --trials 1 --run-id oracle
	$(PY) -m evals.report oracle --out evals/reports/oracle.md

scenarios:          ## regenerate evals/scenarios/*.yaml from scripts/make_scenarios.py
	$(PY) scripts/make_scenarios.py

judge-calibrate:    ## agreement between the LLM judge and hand labels (needs an API key)
	$(PY) -m evals.judge --calibrate

evals-quick:        ## one model, one trial: quick sanity check
	$(PY) -m evals.runner --models claude-sonnet-5-5 --trials 1
	$(PY) -m evals.report

theater:            ## live Agent Theater on http://127.0.0.1:7777
	$(PY) -m agent.theater_server

theater-bg:
	@($(PY) -m agent.theater_server >/dev/null 2>&1 &) ; sleep 1

site:               ## build the static demo site (Vercel output) into site/
	$(PY) scripts/build_site.py

serve-site: site
	$(PY) -m http.server 8080 -d site
