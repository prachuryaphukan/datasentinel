# DataSentinel

Data quality monitoring copilot. Profiles warehouse tables, detects anomalies and drift, investigates issues with an LLM-driven agent loop, and generates incident reports with remediation steps. Multi-tenant.

Built with FastAPI, SQLAlchemy (async), LiteLLM, and APScheduler.

## What it does

- **Profiler** — scans tables and computes column-level stats (null rate, distinct count, distribution metrics, freshness). Tracks history over time.
- **Drift detection** — flags anomalies using z-score and percentage-change thresholds. Classifies severity automatically.
- **Agentic investigation** — Plan → Act → Observe → Reflect loop (up to 8 iterations). The agent generates hypotheses, writes SQL to test them, and summarizes findings.
- **Incident reports** — Markdown reports with root cause analysis, impact assessment, and 2-3 safe remediation proposals.
- **Query feedback** — ingests query logs, detects high failure rates, and creates incidents from query health signals.
- **Multi-tenant** — per-tenant warehouse connections, config, and thresholds. Enforced via `contextvars` middleware.

## Project structure

```
datasentinel/
  main.py             # FastAPI app, scheduler setup, static file serving
  config.py           # Settings via pydantic-settings
  database.py         # Async SQLAlchemy engine + session
  models.py           # ORM models (Tenant, Profile, Incident, etc.)
  schemas.py          # Pydantic request/response schemas
  tenant_context.py   # contextvars tenant isolation + middleware
  agent/              # LLM agent orchestrator, tools, memory
  api/                # Route modules (tenants, profiles, incidents, agent, stats)
  profiler/           # Column profiler, drift detector, scheduler
  incidents/          # Report generator, severity classifier, remediation
  feedback/           # Query log ingestion + monitoring
  warehouse/          # ABC connector, SQLite impl, SQL sandbox
dashboard/            # Single-page frontend (HTML + JS + CSS)
demo/
  seed_warehouse.py   # Creates two demo tenants with intentional data issues
tests/                # Unit + integration tests
warehouses/           # Tenant warehouse DB files (gitignored)
```

## Setup

```bash
pip install -r requirements.txt
cp .env.example .env   # edit with your LLM key if you want real agent runs
```

Seed demo data (creates `acme_corp` and `globex_inc` tenants with planted quality issues):

```bash
python -m demo.seed_warehouse
```

Run the server:

```bash
python -m datasentinel.main
```

Dashboard at [http://localhost:8000](http://localhost:8000).

## API

All tenant-scoped endpoints require the `X-Tenant-Id` header.

| Method | Endpoint | Description |
|--------|----------|-------------|
| GET | `/health` | Health check |
| GET | `/api/stats` | Dashboard statistics |
| POST | `/api/scan` | Trigger profiling scan |
| POST | `/api/tenants` | Create tenant |
| GET | `/api/tenants` | List tenants |
| GET | `/api/profiles` | Latest column profiles |
| GET | `/api/profiles/history` | Profile time series |
| GET | `/api/incidents` | List incidents |
| GET | `/api/incidents/{id}` | Incident detail + report |
| POST | `/api/incidents/{id}/acknowledge` | Acknowledge incident |
| POST | `/api/incidents/{id}/resolve` | Resolve incident |
| POST | `/api/agent/investigate` | Trigger investigation |
| GET | `/api/agent/runs/{id}` | Investigation run detail |
| POST | `/api/query-logs` | Ingest query log |

## Tests

```bash
pytest tests/ -v
```

## Config

See `.env.example`. Key variables:

| Variable | Default | Purpose |
|----------|---------|---------|
| `LLM_API_KEY` | — | Required for real agent runs; demo mode if unset |
| `LLM_MODEL` | `gpt-4o-mini` | Model used by the investigation agent |
| `DEFAULT_SCAN_INTERVAL_MINUTES` | `30` | How often the profiler runs |
| `DRIFT_ZSCORE_THRESHOLD` | `3.0` | Z-score cutoff for anomaly detection |
| `DRIFT_PCT_CHANGE_THRESHOLD` | `50.0` | Percentage-change cutoff |
| `MAX_AGENT_ITERATIONS` | `8` | Max steps per investigation |
| `MAX_SQL_ROWS` | `500` | Row limit on sandboxed queries |

## License

MIT
