# Uptime Watch

[![CI](https://github.com/Maaz667/uptime-watch/actions/workflows/ci.yml/badge.svg)](https://github.com/Maaz667/uptime-watch/actions/workflows/ci.yml)

A small service-uptime monitor with a live dashboard. It checks a list of URLs on a schedule,
records status and latency, shows uptime and incident history, and exposes Prometheus metrics.
Built to practise a complete delivery pipeline: tested code, a container image, and CI/CD that
lints, tests, builds, smoke-tests and publishes the image on every push.

![Dashboard screenshot](docs/dashboard.png)

*Screenshot uses local demo services: one healthy, one slow, one that fails in bursts, one that is down.*

## Features

- Concurrent HTTP checks every 30 seconds (configurable), with a timeout per request
- Status, latency, 24-hour uptime and a latency sparkline for each target
- Incident log: runs of failed checks become incidents, with duration and last error
- `/metrics` endpoint in Prometheus format, ready to scrape and graph in Grafana
- Light and dark dashboard themes; status is always shown with an icon and a label, not colour alone
- SQLite storage with automatic pruning (7 days by default)

## Architecture

```mermaid
flowchart LR
    Browser["Dashboard (HTML + JS)"] -->|GET /api/*| API
    Prometheus -->|scrape /metrics| API
    subgraph Container
        API["FastAPI app"]
        Checker["Background checker (asyncio + httpx)"]
        DB[("SQLite")]
        API --> DB
        Checker --> DB
    end
    Checker -->|HTTP GET| Targets["Monitored sites"]
```

The checker and the API share one process: a background task runs the checks, and the API only
reads from SQLite. The dashboard is plain HTML, CSS and JavaScript served by the same app, so
there is no build step.

## Quick start

With Docker:

```bash
docker compose up --build
# open http://localhost:8000
```

Or run the published image:

```bash
docker run -p 8000:8000 -v uptime-data:/data ghcr.io/maaz667/uptime-watch:latest
```

Without Docker (Python 3.12+):

```bash
python -m venv .venv && source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -r requirements-dev.txt
uvicorn app.main:create_app --factory --reload
```

By default it monitors three demo URLs. To monitor your own, copy `targets.example.json` to
`targets.json` and edit it (with Docker, uncomment the two lines in `docker-compose.yml`).

## Configuration

| Variable | Default | Meaning |
|---|---|---|
| `TARGETS_FILE` | `targets.json` | JSON list of `{"name", "url"}`; falls back to demo targets if missing |
| `CHECK_INTERVAL_SECONDS` | `30` | Time between check rounds |
| `CHECK_TIMEOUT_SECONDS` | `5` | Per-request timeout |
| `DB_PATH` | `data/uptime.db` | SQLite file (`/data/uptime.db` in the image) |
| `RETENTION_DAYS` | `7` | How long check history is kept |
| `CHECKER_ENABLED` | `1` | Set to `0` to serve the API without running checks |

## API

| Method and path | Description |
|---|---|
| `GET /api/targets` | Every target with current status, latency, 24h uptime and recent checks |
| `GET /api/targets/{id}/history?limit=100` | Recent checks for one target |
| `GET /api/incidents?limit=20` | Incidents across all targets, newest first |
| `POST /api/check-now` | Run all checks immediately (rate-limited to once per 5 seconds) |
| `GET /metrics` | Prometheus metrics: `uptime_target_up`, `uptime_target_latency_ms` |
| `GET /health` | Liveness probe, used by the container health check |

Interactive API docs are available at `/docs`.

## Development

```bash
pytest              # 24 tests: config, checker, incident logic, API
ruff check .        # lint
ruff format .       # format
```

The tests never touch the network: the checker takes an injectable `httpx` transport, and the
suite runs against a fake internet (one healthy site, one returning 503, one unreachable).

## CI/CD

`.github/workflows/ci.yml` runs on every push and pull request:

1. **Lint and test**: `ruff check`, `ruff format --check`, `pytest` on Python 3.12.
2. **Build, smoke test and publish** (only after step 1 passes):
   - builds the Docker image with layer caching,
   - starts the container and waits for `/health` to respond,
   - on pushes to `main`, logs in to GitHub Container Registry with the built-in `GITHUB_TOKEN`
     and pushes `latest` and a commit-SHA tag to `ghcr.io/maaz667/uptime-watch`.

Pull requests build and smoke-test the image but never publish it. Dependabot opens weekly
updates for Python packages, the base image and the Actions themselves.

## Design notes and limitations

- **SQLite** keeps the project dependency-free and easy to run; a single process owns the file,
  so this is not designed to scale horizontally. A real deployment would use Postgres or a
  time-series database.
- **No authentication.** The dashboard and API are open, so run it on a trusted network or put it
  behind a reverse proxy that handles auth and TLS.
- **Checks run from one location**, so a network problem on the monitor's side looks like an outage.
  Multi-region checking would be the next step.
- Failures are counted per check (HTTP status 400 and above, timeouts, connection errors); there is
  no retry or "N failures in a row" threshold yet.

## License

MIT
