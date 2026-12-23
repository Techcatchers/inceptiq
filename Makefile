# One entry point for humans, hooks and CI (PRD 15). Recipes use tabs.
.PHONY: setup quickstart demo up dbs down migrate check lint fmt typecheck test test-unit test-int test-contract coverage-critical e2e gen-api seed seed-bigquery eval logs db-clean images audit scan tidy tf-fmt tf-validate tf-plan build-web publish-web

setup:            ## install everything and the git hooks
	uv sync
	cd web && npm ci
	uv run pre-commit install --install-hooks

quickstart:       ## first run: write .env if there is none, then start the local stack (needs only Docker and Python 3)
	@test -f .env || python3 scripts/setup_env.py
	docker compose up -d --build --wait
	@echo "INCEPTIQ is at http://localhost:3000. For the sample project: make demo"
demo:             ## the sample project, on the running local stack
	python3 scripts/demo.py

up:               ## local stack (postgres+pgvector, redis, storage emulator, api, worker, sandbox, web)
	docker compose up -d --build
dbs:              ## the databases to connect (ADR 0013): test-mysql and the sample's demo-erpdb
	uv run python -m synthetic.erp_db
	docker compose --profile dbs up -d test-mysql demo-erpdb
down:
	docker compose down
migrate:          ## alembic upgrade head on DATABASE_URL (.env when present); compose runs its own `migrate`
	uv run $(if $(wildcard .env),--env-file .env,) alembic upgrade head
images:           ## build the production images (api, worker and jobs; the sandbox); the web is a static export
	docker build $(if $(UV_SEED),--build-context uv-seed=$(UV_SEED),) -f docker/api.Dockerfile -t inceptiq-api .   # UV_SEED: a uv cache to start from (CI's)
	docker build -t inceptiq-sandbox sandbox   # ADR 0012 §2: PROTOLAB's code runner

# A known vulnerability you can't fix yet goes in security/audit-accepted.txt, with why and until when.
AUDIT_ACCEPTED := $(shell grep -oE '^[A-Z]+-[^ ]+' security/audit-accepted.txt)
audit:            ## the locked production dependencies (Python and web) against the known-vulnerability databases
	@req=$$(mktemp); uv export --frozen --no-dev --all-packages --no-hashes --no-emit-workspace --quiet -o $$req \
	  && uvx --quiet pip-audit==2.10.1 -r $$req --no-deps --disable-pip --progress-spinner off \
	  $(foreach v,$(AUDIT_ACCEPTED),--ignore-vuln $(v)); status=$$?; rm -f $$req; exit $$status
	cd web && npm audit --omit=dev --json | node ../scripts/npm_audit_gate.mjs ../security/audit-accepted.txt
# Trivy, pinned by digest. A fixable high or critical vulnerability fails.
TRIVY := aquasec/trivy:0.77.0@sha256:6c905f47039ccead7e05e9c452b9a880e02d5a410d7eb6b70fa71fd9f7f54a36
scan:             ## the built images against known vulnerabilities (make images first)
	@for image in inceptiq-api inceptiq-sandbox; do \
	  docker run --rm -v /var/run/docker.sock:/var/run/docker.sock -v trivy-cache:/root/.cache/trivy \
	    -v "$(CURDIR)/security/audit-accepted.txt:/audit-accepted.txt:ro" $(TRIVY) image --quiet --no-progress \
	    --severity HIGH,CRITICAL --ignore-unfixed --ignorefile /audit-accepted.txt --exit-code 1 $$image || exit 1; \
	done

check: lint typecheck test   ## what CI runs (minus integration/e2e)

lint:
	uv run ruff check .
	uv run ruff format --check .
	uv run lint-imports
	uv run python scripts/check_py_module_length.py
	cd web && npm run lint && npm run format:check

fmt:
	uv run ruff format .
	uv run ruff check --fix .
	cd web && npm run format && npm run lint:fix

typecheck:
	uv run pyright
	cd web && npm run typecheck

test: test-unit coverage-critical

test-unit:        ## fast suites (pre-push hook)
	uv run pytest -q --cov --cov-report=term-missing
	cd web && npm run test

CRITICAL := core/engine core/risk core/lifecycle
# Skipped only while every file there is empty (pytest exits 5 on no tests). The first byte of
# code turns the gate on, and code without tests then fails it.
coverage-critical: ## 90% gate on engine, risk, lifecycle (PRD 13 §6)
	@if find $(CRITICAL) -name '*.py' -size +0c | grep -q .; then \
		uv run pytest -q $(CRITICAL) $(addprefix --cov=,$(CRITICAL)) --cov-fail-under=90; \
	else echo "coverage-critical: skipped, $(CRITICAL) hold no code yet"; fi

test-int:         ## needs `make up` (postgres)
	uv run pytest -m integration

test-contract:
	uv run pytest plugins -m contract

e2e:              ## needs `make up` + synthetic seed
	cd web && npm run e2e

seed:             ## make seed PROJECT=<slug>: CR-1042's synthetic examples into a project (ADR 0004 §8)
	uv run python -m synthetic.cr1042
	uv run python -m core.db.seed synthetic/out/cr1042.json --project $(PROJECT)

seed-bigquery:    ## load synthetic ERP tables; PROJECT_ID required, DATASET/LOCATION optional
	uv run python -m synthetic.bigquery --project $(PROJECT_ID) $(if $(DATASET),--dataset $(DATASET),) $(if $(LOCATION),--location $(LOCATION),)

gen-api:          ## regenerate TS types from FastAPI OpenAPI (CI fails on drift)
	uv run python -m core.api.export_openapi > openapi.json
	cd web && npm run gen:api

eval:             ## make eval AGENT=logiq SUBSET=5   (PRD 08)
	uv run pytest evals $(if $(AGENT),-k $(AGENT),) $(if $(SUBSET),--subset $(SUBSET),) -m eval

logs:             ## make logs CR=CR-1042   (PRD 16)
	docker compose logs --no-color api worker | sed "s/^[^|]*| //" | jq -c "select(.cr_id == \"$(CR)\")"

# Leftovers only. Named volumes stay, the database's included: never `docker volume prune`.
tidy:             ## this project's stopped containers, untagged images and week-old build cache
	-docker compose rm -f -v
	-docker image prune -f --filter label=com.docker.compose.project=inceptiq
	-docker builder prune -f --filter until=168h

db-clean:         ## drop throwaway test/debug schemas
	uv run python -m core.db.tools drop-scratch-schemas

TF_DIR := infra/terraform/gcp
tf-fmt:
	terraform -chdir=$(TF_DIR) fmt -recursive
tf-validate:      ## offline: no backend, no credentials (CI runs the same)
	terraform -chdir=$(TF_DIR) fmt -check -recursive
	terraform -chdir=$(TF_DIR) init -backend=false -input=false >/dev/null
	terraform -chdir=$(TF_DIR) validate
tf-plan:          ## make tf-plan ENV=dev|demo   (needs gcloud credentials; README in infra/terraform/gcp)
	terraform -chdir=$(TF_DIR) init -input=false -reconfigure -backend-config=bucket=iq-$(ENV)-tfstate
	terraform -chdir=$(TF_DIR) plan -input=false -var environment=$(ENV) -var project_id=iq-$(ENV) -var-file=$(ENV).tfvars

build-web:        ## the static export: web/out/
	cd web && npm run build
publish-web: build-web  ## make publish-web ENV=dev|demo
	terraform -chdir=$(TF_DIR) init -input=false -reconfigure -backend-config=bucket=iq-$(ENV)-tfstate >/dev/null
	B=$$(terraform -chdir=$(TF_DIR) output -raw web_bucket) && \
	gcloud storage rsync web/out "gs://$$B" --recursive --delete-unmatched-destination-objects && \
	gcloud storage objects update "gs://$$B/**.html" --cache-control=no-cache
