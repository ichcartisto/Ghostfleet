"""Scheduled ETL for the geo pipeline.

Streaming ingest is done by the ingestor service, not Airflow. Airflow handles the
batch work: health checks, rollups, geofence events and retention.
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

from airflow.providers.common.sql.operators.sql import SQLExecuteQueryOperator

try:  # Airflow 3
    from airflow.sdk import dag, task
except ImportError:  # Airflow 2.x
    from airflow.decorators import dag, task

import geo_sql

CONN_ID = "geo_db"  # defined by AIRFLOW_CONN_GEO_DB in docker-compose.yml


@dag(
    dag_id="geo_etl",
    schedule="*/15 * * * *",
    start_date=datetime(2026, 1, 1, tzinfo=UTC),
    catchup=False,
    max_active_runs=1,
    default_args={"retries": 2, "retry_delay": timedelta(minutes=1)},
    tags=["geo", "mqtt", "postgis"],
)
def geo_etl():
    @task
    def check_freshness():
        from airflow.providers.postgres.hooks.postgres import PostgresHook

        n = PostgresHook(CONN_ID).get_first(geo_sql.FRESHNESS_SQL)[0]
        if n == 0:
            raise ValueError("No telemetry in the last 5 minutes: is the ingestor running?")

    @task
    def check_quality():
        from airflow.providers.postgres.hooks.postgres import PostgresHook

        bad_share = float(PostgresHook(CONN_ID).get_first(geo_sql.QUALITY_SQL)[0])
        if bad_share > 0.01:
            raise ValueError(f"{bad_share:.1%} of the last hour's rows have impossible values")

    hourly_rollup = SQLExecuteQueryOperator(
        task_id="hourly_rollup", conn_id=CONN_ID, sql=geo_sql.HOURLY_ROLLUP_SQL
    )
    geofence_events = SQLExecuteQueryOperator(
        task_id="geofence_events", conn_id=CONN_ID, sql=geo_sql.GEOFENCE_EVENTS_SQL
    )
    retention = SQLExecuteQueryOperator(task_id="retention", conn_id=CONN_ID, sql=geo_sql.RETENTION_SQL)

    check_freshness() >> check_quality() >> [hourly_rollup, geofence_events] >> retention


geo_etl()
