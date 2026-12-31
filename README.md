# VeriGate — CI Verification, Test Impact & Flaky Control Engine

Monorepo base structure for **VeriGate** (see [PLAN_CI_VERIFICATION_ENGINE.md](./PLAN_CI_VERIFICATION_ENGINE.md) and [docs/](./docs/README.md)).

## Monorepo Structure

- `api/` — Control Plane API (Python + FastAPI)
- `cli/` — `verigate-cli` (Go single-binary CLI)
- `plugins/`
  - `pytest-verigate/` — Pytest plugin adapter
  - `playwright-reporter/` — `@verigate/playwright-reporter` (TypeScript)
- `web/` — VeriGate Web Dashboard (React + Vite + TypeScript + Tailwind CSS v4)
- `docs/` — Architecture & detailed feature plans ([Phase 1 / P0](./docs/phase-1/README.md))
- `sandbox/` — Isolated Sandbox Runner (planned in P2)
- `infra/` — Deployment & Observability manifests (planned in P3)
- `.github/actions/verigate/` — Composite GitHub Action skeleton
- `docker-compose.yml` — Local PostgreSQL 16 + Redis 7 services

## Quickstart

### Go CLI (`cli`)
```bash
cd cli
go test ./...
go run ./cmd/verigate version
go build -o bin/verigate ./cmd/verigate
```

### Python workspace (`api`, `plugins/pytest-verigate`)
```bash
uv sync --all-packages --dev
uv run pytest
uv run uvicorn verigate_api.main:app --reload
```

### JS/TS workspace (`web`, `plugins/playwright-reporter`)
```bash
pnpm install
pnpm typecheck
pnpm build
pnpm dev:web
```

### 1-Command Self-Host (PostgreSQL + Redis + API auto-migrate + Worker)
```bash
cp .env.example .env
docker compose up -d
```

### Onboard Another Repository in 1 Minute
```bash
# In your target repository:
verigate init
# Then add VERIGATE_API_URL (Variables) and VERIGATE_API_KEY (Secrets) on GitHub.
```
