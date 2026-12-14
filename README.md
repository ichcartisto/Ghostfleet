# geo-pipeline

[![CI](https://github.com/YOUR_USER/geo-pipeline/actions/workflows/ci.yml/badge.svg)](https://github.com/YOUR_USER/geo-pipeline/actions/workflows/ci.yml)
[![Site](https://github.com/YOUR_USER/geo-pipeline/actions/workflows/pages.yml/badge.svg)](https://YOUR_USER.github.io/geo-pipeline/)
[![License: MIT](https://img.shields.io/badge/license-MIT-green.svg)](LICENSE)

A synthetic geospatial streaming pipeline you can run with one command. Fake vehicles publish GPS
telemetry over **MQTT**, an ingestor stores it in **PostGIS + TimescaleDB**, **Airflow** runs the scheduled ETL
(rollups, geofence events, retention), and **Grafana** draws the live map. Everything is open source.

**Live demo (runs in your browser):** https://YOUR_USER.github.io/geo-pipeline/

## Architecture

```mermaid
flowchart LR
    SIM[Python simulator] -- MQTT --> MQ[Mosquitto broker]
    MQ -- MQTT --> ING[Python ingestor]
    ING --> DB[(PostGIS + TimescaleDB)]
    AF[Airflow] <-- SQL --> DB
    DB --> GF[Grafana dashboard]
```

| Piece | Job |
|---|---|
| `simulator/` | 50 random-walk vehicles publish to `fleet/<device_id>/telemetry` every 2 seconds |
| Mosquitto | MQTT broker: receives messages and delivers them to subscribers |
| `ingestor/` | Subscribes with a persistent session, validates, batches inserts; bad messages go to `telemetry_dead_letter` |
| PostGIS + TimescaleDB | Spatial queries plus time-partitioned storage (`telemetry_raw` hypertable) |
| `dags/` | Airflow DAG `geo_etl`, every 15 minutes: freshness check, quality check, hourly rollup, geofence enter/exit events, 7-day retention |
| `grafana/` | Provisioned data source and dashboard: live geomap, speed trend, geofence event table |
| `docs/` | The GitHub Pages site, with an in-browser version of the simulator |

Streaming ingest deliberately stays outside Airflow, because Airflow is a batch scheduler.

## Quick start

You need Docker with the Compose plugin.

```bash
cp .env.example .env        # optional: change the passwords
docker compose up -d --build
```

| Service | URL | Login |
|---|---|---|
| Grafana | http://localhost:3000 | `admin` / `GRAFANA_PASSWORD` (default `admin`) |
| Airflow | http://localhost:8080 | none (local dev mode) |
| MQTT | `localhost:1883` (WebSockets on `9001`) | anonymous |
| PostgreSQL | `localhost:5432`, database `geo` | `postgres` / `POSTGRES_PASSWORD` |

Check that messages flow:

```bash
mosquitto_sub -h localhost -t 'fleet/+/telemetry' -C 5
docker compose exec db psql -U postgres -d geo -c "SELECT count(*) FROM telemetry_raw;"
```

Open Grafana, then **Dashboards → Geo Pipeline → Fleet overview**. In Airflow, enable the `geo_etl` DAG and
trigger it once. Geofence events appear after vehicles cross the Midtown or Downtown zones.

Start a lighter stack without Airflow:

```bash
docker compose up -d db mosquitto simulator ingestor grafana
```

> The Airflow image tag is set by `AIRFLOW_IMAGE` in `.env`. The DAG targets Airflow 3 (`airflow.sdk`) and
> falls back to the Airflow 2 imports.

## Development

```bash
python -m venv .venv && source .venv/bin/activate
pip install -r requirements-dev.txt
make test    # pytest
make lint    # ruff
```

CI (`.github/workflows/ci.yml`) runs ruff, pytest and `docker compose config` on every push.

## Publish this as a GitHub portfolio

```bash
git init -b main                # skip if the folder is already a git repo
git add .
git commit -m "Initial commit"
gh repo create geo-pipeline --public --source=. --push
```

Without the GitHub CLI, create an empty repo on github.com, then run
`git remote add origin <url> && git push -u origin main`.

Then:

1. Replace `YOUR_USER` in this README and `YOUR NAME` in `LICENSE`.
2. In the repo, open **Settings → Pages → Build and deployment → Source** and choose **GitHub Actions**.
3. Push to `main`. The `Deploy site` workflow publishes `docs/` at `https://YOUR_USER.github.io/geo-pipeline/`.
4. Add the live-demo link to the repo's **About** box and pin the repo on your profile.

GitHub Pages is free for public repositories. Private repositories need a paid plan.

## Roadmap

- Road-snapped movement with `osmnx` instead of a plain random walk
- H3 hexagon aggregation DAG for heat maps
- Browser demo subscribed to the real broker over MQTT WebSockets
- Mosquitto passwords and TLS, plus Timescale continuous aggregates

## License

MIT
