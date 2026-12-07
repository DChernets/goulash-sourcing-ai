# Goulash Sourcing AI — Agent Guide

Food & HoReCa supplier discovery, verification, and procurement decision service (`FastAPI` + `React/TS/Tailwind` + `SQLite` + `Gemini` + `DaData`).

## Project Map

- `backend/api/` & `backend/auth.py` — REST + SSE endpoints (`routes.py`) and cookie session auth/admin (`auth_routes.py`, `backend/auth.py`)
- `backend/connectors/` — parallel discovery (`web_discovery.py`, `maps_discovery.py`, `b2b_directories.py`, `twogis.py`, `sensor_telegram.py`)
- `backend/pipeline/` — crawler (`crawler.py`), LLM extraction (`extractor.py`), code validators (`validators.py`, `telegram_verify.py`), scorer (`scorer.py`), reviews (`reviews.py`), RFQ/comparison (`decision.py`), orchestration (`orchestrator.py`)
- `backend/enrichment/` — DaData ЕГРЮЛ & ФИАС city autocomplete (`dadata.py`)
- `backend/storage/` — SQLite WAL persistence and row hydration (`db.py`)
- `frontend/src/` — React 19 SPA (`App.tsx`, `api.ts`, `decision.ts`, `utils.ts`, `themes.ts`, `components/`)
- `tests/` — `pytest` suite covering validators, connectors, auth isolation, and API endpoints
- `docs/ARCHITECTURE.md`, `README.md` — full pipeline diagram, product scope, and setup

## Verification Commands

Run after code changes and require zero failures:

```bash
uv run ruff check backend tests scripts
uv run pytest -q
cd frontend && npm run build
```

## Architecture Invariants

- **Code over LLM output:** Phones, emails, messengers (`t.me`/`wa.me` + entity kind), 10/12-digit FNS INN checksums, non-fluff prices, and verbatim quotes are enforced deterministically in `backend/pipeline/validators.py` and `backend/pipeline/reviews.py`.
- **Scoped Gemini proxy:** Only `genai.Client` uses `GEMINI_PROXY_URL` (`backend/config.py`). Crawling, DaData, 2GIS, and Sensor Postgres queries connect directly so Russian endpoints bypass foreign proxies.
- **Tenant & CSRF isolation:** Every authenticated endpoint in `backend/api/routes.py` scopes queries by `request.state.user["id"]`; unsafe HTTP methods enforce `same_origin_ok` (`backend/auth.py`).
- **RU localization & Punycode:** Maps addresses localize via `localize_ru_address`, 2GIS redirect wrappers unwrap via `unwrap_review_url` (in pipeline and `Database._hydrate_supplier_row`), and `.рф` Punycode domains decode in `frontend/src/utils.ts`.
- **Deployment safety:** Preserve `.env` and SQLite `data/` on deploy; Postgres integration stays strictly read-only against its dedicated `SELECT` view.

## Security & Stability Invariants

- **SPA path traversal guard:** `serve_spa` (`backend/main.py`) must resolve candidate paths and check `is_relative_to(dist_dir.resolve())` before serving; never serve raw `dist_dir / full_path`.
- **Supplier status/notes single source of truth:** The `suppliers.status`/`notes` columns always mirror `card_json` (`save_supplier` ON CONFLICT updates both); every write path must carry workflow status/notes from the hydrated card before persisting.
- **ProgressBus lifecycle:** `ProgressBus.close()` (`backend/pipeline/orchestrator.py`) must pop both subscriber queues and buffered history; late SSE subscribers get a synthetic terminal event from DB status in `routes.stream_search_progress`.
- **CSV export hardening:** Free-text cells from web sources go through `_csv_safe` (`backend/api/routes.py`) to block Excel formula injection; deterministic phone/email columns are exempt.
- **Search concurrency quota:** `MAX_CONCURRENT_SEARCHES_PER_USER` (`backend/main.py`, enforced in `routes.create_search`/`refresh_search` via `Database.count_active_searches`) caps parallel Gemini-cost pipeline runs per user.
- **Region tiering:** `_score_region` (`backend/pipeline/scorer.py`) classifies every card as `local`/`federal`/`unknown` into `ScoreBreakdown.region_match`; non-local cards carry an unconfirmed-delivery risk flag, and the SPA groups results into sections («Местные», «Федеральные», «Регион не подтверждён») instead of hard-filtering.
- **Logging:** Failures in enrichment/orchestration paths must be logged via `logging.getLogger(__name__)`, never silently swallowed; HTTP requests log through the `goulash` logger in `backend/main.py`.
- **LoginThrottle memory bound:** `LoginThrottle._prune_stale` bounds tracked keys; do not remove the prune call from `register_failure`.
